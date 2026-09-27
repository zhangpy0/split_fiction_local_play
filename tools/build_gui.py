"""Compile a standalone WinForms launcher, embedding the verified native artifacts.
No game process is accessed. The portable check does not launch or inject anything.
"""
import hashlib
import json
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSC = Path(os.environ.get("WINDIR", "C:/Windows")) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def run(argv, **kwargs):
    result = subprocess.run([str(x) for x in argv], cwd=ROOT, capture_output=True, timeout=90, **kwargs)
    if result.returncode:
        raise RuntimeError(f"command failed: {argv[0]}\n{result.stdout.decode('utf8',errors='replace')}\n{result.stderr.decode('utf8',errors='replace')}")
    return result.stdout.decode("utf8")

def main():
    build = ROOT / "build/gui"
    build.mkdir(parents=True, exist_ok=True)
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    native = json.loads((ROOT / "reports/native_build.json").read_text(encoding="utf8"))
    for name, digest in native["sources"].items():
        if sha(ROOT / name) != digest:
            raise RuntimeError("Native source no longer matches tested build: " + name)
    assets = []
    for name in ("sf_runtime.dll", "sf_control.exe", "sf_input_probe.exe"):
        digest = sha(ROOT / "build" / name)
        if digest != native["artifacts"][name]["sha256"]:
            raise RuntimeError("Native artifact mismatch: " + name)
        assets.append({"name": name, "hash": digest})
    version = hashlib.sha256(json.dumps(assets, sort_keys=True).encode()).hexdigest()[:16]
    manifest = build / "bundle.json"
    manifest.write_text(json.dumps({"version": version, "assets": assets}), encoding="utf8")
    common = [CSC, "/nologo", "/warn:4", "/warnaserror+", "/optimize+", "/platform:x64",
              "/codepage:65001", "/langversion:5", "/r:System.Windows.Forms.dll",
              "/r:System.Drawing.dll", "/r:System.Core.dll", "/r:System.Web.Extensions.dll"]
    resources = [f"/resource:{manifest},Bundle.Manifest"] + [
        f"/resource:{ROOT / 'build' / a['name']},Bundle.{a['name']}" for a in assets]
    sources = sorted((ROOT / "gui").glob("*.cs"))
    tests = build / "check_gui.exe"
    run(common + ["/target:exe", "/main:SplitKbm.Tests", "/out:" + str(tests)] + resources + sources)
    test_result = json.loads(run([tests]))
    output = dist / "SplitFictionDualKbm.exe"
    run(common + ["/target:winexe", "/main:SplitKbm.Program", "/out:" + str(output)] + resources +
        [p for p in sources if p.name != "Tests.cs"])

    # The portable EXE must need neither Python nor the source tree.
    portable = build / "独立 运行"
    portable.mkdir(exist_ok=True)
    copy = portable / output.name
    shutil.copy2(output, copy)
    env = dict(os.environ, PATH=str(Path(os.environ.get("WINDIR", "C:/Windows")) / "System32"))
    check_file = portable / "check.json"
    run([copy, "--check", check_file], env=env)
    smoke = json.loads(check_file.read_text(encoding="utf8"))
    if smoke["root"] != str(portable) or not smoke["passed"] or smoke["game_access"]:
        raise RuntimeError("Portable root/check mismatch")
    for asset in assets:
        if sha(portable / "runtime" / ("gui-" + version) / asset["name"]) != asset["hash"]:
            raise RuntimeError("Portable embedded tool mismatch")
    previews = ROOT / "reports/gui_preview"
    run([copy, "--preview", previews], env=env)
    for name in ("main.png", "main-minimum.png", "running.png", "devices.png"):
        if not (previews / name).is_file():
            raise RuntimeError("Missing preview " + name)
    # Also check the normal dist layout resolves the shared workspace config.
    run([output, "--check", build / "workspace-check.json"])
    normal = json.loads((build / "workspace-check.json").read_text(encoding="utf8"))
    if normal["root"] != str(ROOT):
        raise RuntimeError("Workspace config root mismatch")
    source_manifest = {str(p.relative_to(ROOT)).replace("\\", "/"): sha(p) for p in sources}
    source_manifest["tools/build_gui.py"] = sha(__file__)
    source_manifest["Start-Dual-KBM.cmd"] = sha(ROOT / "Start-Dual-KBM.cmd")
    result = {
        "compiler": {"path": str(CSC), "sha256": sha(CSC)},
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "GUI offline tests and portable rendering; no live game access",
        "passed": test_result["passed"],
        "checks": test_result["checks"],
        "portable_no_python": smoke,
        "workspace_check": normal,
        "bundle": {"version": version, "assets": assets},
        "sources": source_manifest,
        "artifacts": {str(output.relative_to(ROOT)).replace("\\", "/"): {"sha256": sha(output), "bytes": output.stat().st_size}},
        "previews": {str(p.relative_to(ROOT)).replace("\\", "/"): sha(p) for p in previews.glob("*.png")},
        "native_rebuilt": False
    }
    (ROOT / "reports/gui_build.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(json.dumps({"passed": result["passed"], "portable_no_python": True, "output": str(output)}, ensure_ascii=False))

if __name__ == "__main__":
    main()
