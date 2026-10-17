"""Build, check and package in a fresh directory; never launch or inject the game."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import importlib.metadata
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import struct
import subprocess
import sys
import uuid
import zipfile

from verify_build import local_path, sha, verify

ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIRS = ("src", "tests", "gui", "tools", "generated", "docs", "patches")
SOURCE_FILES = (".gitignore", ".gitattributes", "README.md", "requirements.txt",
                "Build.cmd", "Start-Dual-KBM.cmd", "Start-Live-Test.cmd")
STEPS = (
    "check_pipeline.py", "build_native.py", "replay_native.py", "compare_pipeline.py",
    "replay_keys.py", "replay_schedule.py", "replay_weak.py", "replay_host_profile.py",
    "replay_type_restore.py", "replay_menu.py", "check_controller.py",
    "check_live_wizard.py", "build_gui.py", "verify_build.py",
)


def atomic_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def source_manifest(root):
    paths = [root / name for name in SOURCE_FILES]
    for folder in SOURCE_DIRS:
        paths.extend(p for p in (root / folder).rglob("*")
                     if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc")
    result = {}
    for path in sorted(paths):
        if not path.resolve().is_relative_to(root.resolve()) or path.is_symlink():
            raise ValueError("Source must be a local regular file: " + str(path))
        result[path.relative_to(root).as_posix()] = sha(path)
    return result


def snapshot(root, destination, manifest):
    for name, digest in manifest.items():
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / name, target)
        if sha(target) != digest:
            raise RuntimeError("Source changed while copying: " + name)
    for directory in ("reports/disasm", "build", "dist"):
        (destination / directory).mkdir(parents=True, exist_ok=True)


def git_info(root):
    def query(*args):
        result = subprocess.run(["git", "-c", "safe.directory=" + str(root), "-C", str(root), *args], capture_output=True,
                                text=True, encoding="utf8", timeout=10)
        return result.stdout.strip() if result.returncode == 0 else None
    try:
        top = query("rev-parse", "--show-toplevel")
        if not top or Path(top).resolve() != root.resolve():
            return {"commit": None, "dirty": None}
        commit, status = query("rev-parse", "HEAD"), query("status", "--porcelain")
        return {"commit": commit, "dirty": bool(status) if commit and status is not None else None}
    except (OSError, subprocess.TimeoutExpired):
        return {"commit": None, "dirty": None}


def preflight(game):
    if os.name != "nt" or struct.calcsize("P") != 8:
        raise RuntimeError("Windows x64 Python is required")
    if sys.version_info[:2] != (3, 12) or sys.flags.optimize:
        raise RuntimeError("Python 3.12 without -O/PYTHONOPTIMIZE is required")
    # Framework tests create fixture and atomic-extraction paths below the stage.
    longest = ROOT / "build/pipeline/00000000/w/build/gui" / ("fixture-" + "0" * 32) / (
        "runtime/gui-" + "0" * 16) / ("sf_input_probe.exe." + "0" * 32 + ".tmp")
    if len(str(longest)) >= 248:
        raise RuntimeError("Workspace path is too long for Framework GUI tests; use a shorter checkout path")
    dependencies = {}
    for line in (ROOT / "requirements.txt").read_text(encoding="utf8").splitlines():
        name, expected = line.split("==")
        actual = importlib.metadata.version(name)
        if actual != expected:
            raise RuntimeError(f"Dependency mismatch: {name} {actual}, expected {expected}")
        dependencies[name] = actual
    from replay_native import EXPECTED_SHA
    exe = game / "Split/Binaries/Win64/SplitFiction.exe"
    if sha(exe) != EXPECTED_SHA:
        raise RuntimeError("Unsupported game executable; no build started")
    from build_native import environment
    env = environment()
    from build_gui import CSC
    if not CSC.is_file():
        raise RuntimeError(".NET Framework x64 csc.exe is missing")
    return {"python": sys.version, "python_executable": sys.executable,
            "platform": platform.platform(), "dependencies": dependencies,
            "game_root": str(game), "game_sha256": EXPECTED_SHA,
            "msvc": env.get("VCTOOLSVERSION"), "windows_sdk": env.get("WINDOWSSDKVERSION"),
            "csharp_compiler_sha256": sha(CSC)}


@contextmanager
def build_lock(path):
    import msvcrt
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as handle:
        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as ex:
            raise RuntimeError("Another pipeline is running in this workspace") from ex
        try:
            yield
        finally:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


def run_step(stage, name, log, env, timeout=900):
    with log.open("wb") as output:
        process = subprocess.Popen([sys.executable, "-u", str(stage / "tools" / name)],
                                   cwd=stage, env=env, stdin=subprocess.DEVNULL,
                                   stdout=output, stderr=subprocess.STDOUT)
        try:
            code = process.wait(timeout=timeout)
        except BaseException:
            # Kill this build's helper tree, never any game or GUI process.
            if process.poll() is None:
                try:
                    subprocess.run([str(Path(os.environ["SystemRoot"]) / "System32/taskkill.exe"),
                                    "/PID", str(process.pid), "/T", "/F"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
                finally:
                    if process.poll() is None:
                        process.kill()
                    process.wait(timeout=15)
            raise
    if code:
        raise RuntimeError(f"{name} failed ({code}); see {log}")


def execute_steps(stage, logs, env, results, runner=run_step):
    for index, name in enumerate(STEPS, 1):
        print(f"[{index}/{len(STEPS)}] {name}", flush=True)
        log = logs / (name + ".log")
        runner(stage, name, log, env)
        results.append({"step": name, "passed": True, "log": str(log)})


def package(stage, run, metadata):
    exe = stage / "dist/SplitFictionDualKbm.exe"
    payload = {"SplitFictionDualKbm.exe": exe.read_bytes(),
               "README.txt": (stage / "docs/PORTABLE_README.txt").read_bytes()}
    manifest = dict(metadata, files={name: {"sha256": hashlib.sha256(data).hexdigest(),
                                          "bytes": len(data)} for name, data in payload.items()})
    payload["manifest.json"] = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf8")
    target = run / ("SplitFictionDualKbm-" + metadata.get("build_id", run.name) + ".zip")
    with zipfile.ZipFile(target, "x", zipfile.ZIP_DEFLATED) as archive:
        for name, data in payload.items():
            archive.writestr(name, data)
    with zipfile.ZipFile(target) as archive:
        if archive.testzip() is not None or set(archive.namelist()) != set(payload):
            raise RuntimeError("Release archive validation failed")
        for name, data in payload.items():
            if archive.read(name) != data:
                raise RuntimeError("Release archive mismatch: " + name)
    return target, manifest


def publish(exe, archive, dist):
    """Publish the immutable archive first; replace the normal EXE atomically last."""
    dist.mkdir(parents=True, exist_ok=True)
    released = dist / archive.name
    if released.exists():
        raise FileExistsError(released)
    for source, destination in ((archive, released), (exe, dist / exe.name)):
        temp = dist / (destination.name + "." + uuid.uuid4().hex + ".tmp")
        try:
            shutil.copyfile(source, temp)
            if sha(temp) != sha(source):
                raise RuntimeError("Publication copy mismatch")
            os.replace(temp, destination)
        finally:
            temp.unlink(missing_ok=True)
    return released


def verify_previous(root):
    latest = json.loads((root / "reports/pipeline_latest.json").read_text(encoding="utf8"))
    run = Path(latest["run"])
    if not run.resolve().is_relative_to((root / "build/pipeline").resolve()):
        raise ValueError("Build record points outside this workspace")
    status = json.loads((run / "status.json").read_text(encoding="utf8"))
    if status["status"] != "passed":
        raise RuntimeError("Recorded build did not pass")
    if source_manifest(root) != status["sources"]:
        raise RuntimeError("Current sources differ from last successful build; run all")
    for name, digest in status["sources"].items():
        if name != "generated/retail_profile.hpp" and sha(local_path(run / "w", name)) != digest:
            raise RuntimeError("Build input changed: " + name)
    result = verify(run / "w")
    if not result["passed"]:
        raise RuntimeError("Build verification failed")
    for artifact in status["release_artifacts"]:
        if sha(local_path(root / "dist", artifact["name"])) != artifact["sha256"]:
            raise RuntimeError("Published artifact changed: " + artifact["name"])
    print(json.dumps({"passed": True, "run": str(run), "check_count": result["check_count"],
                      "tests_rerun": False}, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", nargs="?", choices=("all", "check", "verify"), default="all")
    parser.add_argument("--game-root", type=Path, default=Path(os.environ.get(
        "SPLIT_FICTION_GAME_ROOT", "E:/SteamLibrary/steamapps/common/Split Fiction")))
    args = parser.parse_args()
    if args.command == "verify":
        with build_lock(ROOT / "build/pipeline.lock"):
            verify_previous(ROOT)
        return
    game = args.game_root.resolve()
    with build_lock(ROOT / "build/pipeline.lock"):
        environment = preflight(game)
        if args.command == "check":
            print(json.dumps(environment, ensure_ascii=False, indent=2))
            return
        run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
        run = ROOT / "build/pipeline" / run_id.rsplit("-", 1)[1]
        run.mkdir(parents=True)
        logs = run / "step-logs"
        logs.mkdir()
        status = {"run": str(run), "build_id": run_id, "status": "running", "environment": environment,
                  "git": git_info(ROOT), "steps": [], "game_access": False}
        atomic_json(run / "status.json", status)
        try:
            sources = source_manifest(ROOT)
            status["sources"] = sources
            stage = run / "w"
            snapshot(ROOT, stage, sources)
            env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8",
                       PYTHONNOUSERSITE="1", SPLIT_FICTION_GAME_ROOT=str(game))
            env.pop("PYTHONPATH", None)
            execute_steps(stage, logs, env, status["steps"])
            validation = verify(stage)
            if not validation["passed"]:
                raise RuntimeError("Fresh build validation failed")
            if source_manifest(ROOT) != sources:
                raise RuntimeError("Source changed during build; publication stopped")
            native = json.loads((stage / "reports/native_build.json").read_text(encoding="utf8"))
            gui = json.loads((stage / "reports/gui_build.json").read_text(encoding="utf8"))
            archive, _ = package(stage, run, {
                "build_id": run_id, "git": status["git"], "sources": sources,
                "environment": environment, "native_toolchain": native["toolchain"],
                "gui_compiler": gui["compiler"], "bundle": gui["bundle"],
                "validation": validation["summary"], "live_gameplay_tested": False,
            })
            exe = stage / "dist/SplitFictionDualKbm.exe"
            release = publish(exe, archive, ROOT / "dist")
            status.update(status="passed", validation=validation["summary"],
                          release_artifacts=[{"name": p.name, "sha256": sha(p)} for p in (exe, release)])
            atomic_json(run / "status.json", status)
            atomic_json(ROOT / "reports/pipeline_latest.json", {"run": str(run), "build_id": run_id})
            print("PASS: " + str(release))
        except BaseException as ex:
            status.update(status="failed", error=str(ex))
            atomic_json(run / "status.json", status)
            raise


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("FAILED: " + str(error), file=sys.stderr)
        raise SystemExit(1)
