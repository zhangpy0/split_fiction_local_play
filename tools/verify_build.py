"""Verify a fresh build without historical reports, logs or the reference project."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NATIVE_SUITES = {
    "core": 44, "adapter": 36, "registry": 12, "dll": 12, "gate": 14,
    "topology": 21, "host": 14, "capture": 66, "exports": 10,
    "integration": 116, "observe_detach": 15, "menu": 55, "menu_pump": 22,
    "native_menu": 28, "identification": 24,
}
REPLAY_SUITES = {
    "key_replay.json": 23, "schedule_replay.json": 7, "weak_replay.json": 4,
    "host_profile_replay.json": 17, "type_restore_replay.json": 2,
    "menu_replay.json": 19, "controller_checks.json": 19, "wizard_checks.json": 73,
    "pipeline_checks.json": 17,
}


def sha(path):
    with Path(path).open("rb") as stream:
        digest = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def local_path(root, name):
    path = Path(name)
    resolved = (root / path).resolve()
    if path.is_absolute() or not resolved.is_relative_to(root.resolve()):
        raise ValueError("Nonlocal manifest path: " + name)
    return resolved


def verify(root=ROOT):
    checks = []

    def check(name, condition):
        checks.append({"name": name, "passed": bool(condition)})

    def read(name):
        return json.loads((root / "reports" / name).read_text(encoding="utf8"))

    def hashes(label, mapping):
        check(label + " nonempty", bool(mapping))
        for name, digest in mapping.items():
            check(label + ": " + name, sha(local_path(root, name)) == digest)

    native = read("native_build.json")
    for name, count in NATIVE_SUITES.items():
        check("native suite " + name, native[name]["passed"] == count)
    expected_sources = {p.relative_to(root).as_posix()
                        for folder in ("src", "tests", "generated")
                        for p in (root / folder).rglob("*") if p.is_file()}
    check("complete native source manifest", set(native["sources"]) == expected_sources)
    hashes("native source", native["sources"])
    check("complete build script manifest", set(native["build_scripts"]) ==
          {"tools/build_native.py", "tools/generate_adapter_profile.py"})
    hashes("native build script", native["build_scripts"])
    hashes("native artifact", {"build/" + n: m["sha256"] for n, m in native["artifacts"].items()})
    check("required native tools", {"sf_runtime.dll", "sf_control.exe", "sf_input_probe.exe",
                                    "emit_schedule.exe"} <= set(native["artifacts"]))
    for name, count in REPLAY_SUITES.items():
        report = read(name)
        check(name, report["passed"] == count == len(report["checks"]))
        hashes(name + " source", report["sources"])
    profile = read("adapter_profile.json")
    from replay_native import EXPECTED_SHA
    check("profile supported game", profile["exe_sha256"] == EXPECTED_SHA)
    for name, count in (("native_replay.json", 57), ("pipeline_comparison.json", 210)):
        report = read(name)
        check(name + " exact game", report["exe_sha256"] == profile["exe_sha256"])
        check(name + " all cases", report["passed"] is True and
              report["check_count"] == count == len(report["checks"]) and
              all(c["passed"] is True for c in report["checks"]))
    pipeline = read("pipeline_comparison.json")
    hashes("pipeline source", {"tools/" + n: h for n, h in pipeline["source_sha256"].items()})
    check("pipeline remains offline", not pipeline["game_launched"] and not pipeline["live_process_access"])
    gui = read("gui_build.json")
    check("GUI suite", gui["passed"] == 99 == len(gui["checks"]))
    check("portable GUI", gui["portable_no_python"]["passed"] is True and
          gui["portable_no_python"]["game_access"] is False)
    check("workspace root", Path(gui["workspace_check"]["root"]).resolve() == root.resolve())
    check("complete GUI source manifest", set(gui["sources"]) ==
          {p.relative_to(root).as_posix() for p in (root / "gui").glob("*.cs")} |
          {"tools/build_gui.py", "Start-Dual-KBM.cmd"})
    hashes("GUI source", gui["sources"])
    check("required GUI executable", set(gui["artifacts"]) == {"dist/SplitFictionDualKbm.exe"})
    hashes("GUI artifact", {n: m["sha256"] for n, m in gui["artifacts"].items()})
    hashes("GUI preview", gui["previews"])
    check("complete GUI bundle", {a["name"] for a in gui["bundle"]["assets"]} ==
          {"sf_runtime.dll", "sf_control.exe", "sf_input_probe.exe"})
    for asset in gui["bundle"]["assets"]:
        check("embedded native " + asset["name"],
              asset["hash"] == native["artifacts"][asset["name"]]["sha256"])
    result = {
        "passed": all(c["passed"] for c in checks), "check_count": len(checks), "checks": checks,
        "scope": "fresh build hashes and offline suite reports; not live gameplay acceptance",
        "summary": {"native": sum(NATIVE_SUITES.values()), "gui": gui["passed"],
                    "replay_and_python": sum(REPLAY_SUITES.values()) + 57 + 210},
    }
    return result


def main():
    result = verify()
    (ROOT / "reports/build_verification.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(json.dumps(result if not result["passed"] else
                     {k: result[k] for k in ("passed", "check_count", "summary")}))
    if not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
