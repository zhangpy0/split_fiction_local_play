"""Exercise release isolation, integrity and failure behavior without game access."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import pipeline as p
import analyze_resume_log
from verify_build import local_path, sha


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="sf-pipeline-测试-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def sources(self):
        for name in p.SOURCE_FILES:
            (self.root / name).write_text(name, encoding="utf8")
        for folder in p.SOURCE_DIRS:
            (self.root / folder).mkdir()
        (self.root / "src/sample.cpp").write_text("sample", encoding="utf8")

    def test_snapshot_excludes_local_data(self):
        self.sources()
        for name in ("config/devices.bin", "logs/private.json", "reports/stale.json",
                     "dist/old.exe", "tools/__pycache__/old.pyc"):
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b"private")
        manifest = p.source_manifest(self.root)
        dest = self.root / "build/candidate"
        p.snapshot(self.root, dest, manifest)
        self.assertEqual(sha(dest / "src/sample.cpp"), manifest["src/sample.cpp"])
        self.assertFalse((dest / "config").exists())
        self.assertFalse((dest / "reports/stale.json").exists())
        self.assertFalse(any("__pycache__" in name for name in manifest))

    def test_snapshot_rejects_changed_source(self):
        self.sources()
        manifest = p.source_manifest(self.root)
        (self.root / "src/sample.cpp").write_text("changed")
        with self.assertRaisesRegex(RuntimeError, "changed while copying"):
            p.snapshot(self.root, self.root / "candidate", manifest)

    def test_manifest_detects_added_and_removed_sources(self):
        self.sources()
        before = p.source_manifest(self.root)
        added = self.root / "src/extra.cpp"
        added.write_text("extra")
        self.assertNotEqual(before, p.source_manifest(self.root))
        added.unlink()
        (self.root / "src/sample.cpp").unlink()
        self.assertNotEqual(before, p.source_manifest(self.root))

    def test_step_failure_stops_following_steps(self):
        calls, results = [], []

        def runner(stage, name, log, env):
            calls.append(name)
            if len(calls) == 2:
                raise RuntimeError("fixture failure")

        with self.assertRaisesRegex(RuntimeError, "fixture failure"):
            p.execute_steps(self.root, self.root, {}, results, runner)
        self.assertEqual(calls, list(p.STEPS[:2]))
        self.assertEqual(len(results), 1)

    def test_zip_contains_only_release_allowlist(self):
        stage = self.root / "stage"
        (stage / "dist").mkdir(parents=True)
        (stage / "docs").mkdir()
        (stage / "dist/SplitFictionDualKbm.exe").write_bytes(b"fixture executable")
        (stage / "dist/private.json").write_text("must not ship")
        (stage / "docs/PORTABLE_README.txt").write_text("readme")
        archive, manifest = p.package(stage, self.root, {"live_gameplay_tested": False})
        with zipfile.ZipFile(archive) as z:
            self.assertEqual(set(z.namelist()), {"SplitFictionDualKbm.exe", "README.txt", "manifest.json"})
            self.assertFalse(json.loads(z.read("manifest.json"))["live_gameplay_tested"])
        self.assertEqual(manifest["files"]["SplitFictionDualKbm.exe"]["sha256"],
                         sha(stage / "dist/SplitFictionDualKbm.exe"))

    def test_copy_failure_keeps_previous_exe(self):
        dist = self.root / "dist"
        dist.mkdir()
        old = dist / "SplitFictionDualKbm.exe"
        old.write_bytes(b"old")
        exe = self.root / old.name
        exe.write_bytes(b"new")
        archive = self.root / "release.zip"
        archive.write_bytes(b"archive")
        real_copy = p.shutil.copyfile

        def copy(src, dst):
            if src == exe:
                raise PermissionError("copy denied")
            return real_copy(src, dst)

        with patch.object(p.shutil, "copyfile", side_effect=copy):
            with self.assertRaises(PermissionError):
                p.publish(exe, archive, dist)
        self.assertEqual(old.read_bytes(), b"old")
        self.assertFalse(list(dist.glob("*.tmp")))

    def test_locked_exe_keeps_previous_bytes(self):
        dist = self.root / "dist"
        dist.mkdir()
        old = dist / "SplitFictionDualKbm.exe"
        old.write_bytes(b"old")
        exe = self.root / old.name
        exe.write_bytes(b"new")
        archive = self.root / "release.zip"
        archive.write_bytes(b"archive")
        replace = p.os.replace

        def locked(src, dst):
            if dst == old:
                raise PermissionError("in use")
            return replace(src, dst)

        with patch.object(p.os, "replace", side_effect=locked):
            with self.assertRaises(PermissionError):
                p.publish(exe, archive, dist)
        self.assertEqual(old.read_bytes(), b"old")
        self.assertFalse(list(dist.glob("*.tmp")))

    def test_publication_rejects_existing_archive(self):
        dist = self.root / "dist"
        dist.mkdir()
        archive = self.root / "release.zip"
        (dist / archive.name).write_bytes(b"previous")
        with self.assertRaises(FileExistsError):
            p.publish(self.root / "new.exe", archive, dist)
        self.assertEqual((dist / archive.name).read_bytes(), b"previous")

    def test_atomic_json_preserves_previous_on_replace_failure(self):
        target = self.root / "state.json"
        target.write_text("old")
        with patch.object(p.os, "replace", side_effect=PermissionError("locked")):
            with self.assertRaises(PermissionError):
                p.atomic_json(target, {"new": True})
        self.assertEqual(target.read_text(), "old")
        self.assertFalse(list(self.root.glob("*.tmp")))

    def test_manifest_cannot_escape_root(self):
        for name in ("../escape", str(self.root / "absolute")):
            with self.assertRaises(ValueError):
                local_path(self.root, name)

    def test_build_lock_is_exclusive_and_released(self):
        path = self.root / "build.lock"
        with p.build_lock(path):
            with self.assertRaisesRegex(RuntimeError, "Another pipeline"):
                with p.build_lock(path):
                    self.fail("second lock acquired")
        with p.build_lock(path):
            pass

    def test_preflight_rejects_optimized_python(self):
        class Flags:
            optimize = 1
        with patch.object(p.sys, "flags", Flags()):
            with self.assertRaisesRegex(RuntimeError, "without -O"):
                p.preflight(self.root)

    def test_missing_git_metadata_is_not_reported_clean(self):
        class Result:
            returncode, stdout = 128, ""
        with patch.object(p.subprocess, "run", return_value=Result()):
            self.assertEqual(p.git_info(self.root), {"commit": None, "dirty": None})

    def test_long_workspace_rejected_before_build(self):
        with patch.object(p, "ROOT", self.root / ("long" * 40)):
            with self.assertRaisesRegex(RuntimeError, "path is too long"):
                p.preflight(self.root)

    def test_source_archive_does_not_inherit_parent_git_identity(self):
        class Result:
            returncode, stdout = 0, str(self.root.parent)
        with patch.object(p.subprocess, "run", return_value=Result()):
            self.assertEqual(p.git_info(self.root), {"commit": None, "dirty": None})

    def test_child_timeout_invokes_tree_cleanup(self):
        class Process:
            pid = 123456
            def __init__(self):
                self.waits = 0
                self.killed = False
            def wait(self, timeout):
                self.waits += 1
                if self.waits == 1:
                    raise p.subprocess.TimeoutExpired("fixture", timeout)
                return 1
            def poll(self):
                return 1 if self.killed else None
            def kill(self):
                self.killed = True
        child = Process()
        with patch.object(p.subprocess, "Popen", return_value=child), \
             patch.object(p.subprocess, "run") as cleanup:
            with self.assertRaises(p.subprocess.TimeoutExpired):
                p.run_step(self.root, "fixture.py", self.root / "step.log", {}, 1)
        self.assertEqual(cleanup.call_args.args[0][-4:], ["/PID", "123456", "/T", "/F"])
        self.assertTrue(child.killed)

    def test_resume_log_analysis_separates_gate_and_reserved_stops(self):
        path = self.root / "events.jsonl"
        rows = [
            {"time": 1, "kind": "status", "data": {"state": 3, "error": 0, "detail": "running", "frame": 1, "packets": [1, 1]}},
            {"time": 2, "kind": "status", "data": {"state": 1, "error": 0, "detail": "Waiting for two ready local players", "frame": 2, "packets": [1, 1]}},
            {"time": 3, "kind": "command", "data": {"command": "start"}},
            {"time": 4, "kind": "status", "data": {"state": 3, "error": 0, "detail": "running", "frame": 3, "packets": [2, 2]}},
            {"time": 5, "kind": "status", "data": {"state": 1, "error": 2, "detail": "reserved UI key stop", "frame": 4, "packets": [2, 2]}},
        ]
        path.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf8")
        result = analyze_resume_log.analyze(path)
        self.assertEqual((result["running_outage_count"], result["clean_gate_outage_count"],
                          result["reserved_key_outage_count"]), (2, 1, 1))
        self.assertEqual(result["transitions"][0]["next_start_seconds"], 1)


def main():
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(PipelineTests)
    names = [t.id().rsplit(".", 1)[-1] for t in suite]
    result = unittest.TextTestRunner().run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
    report = {"passed": len(names), "checks": names, "game_access": False,
              "sources": {n: sha(p.ROOT / n) for n in
                          ("tools/check_pipeline.py", "tools/pipeline.py", "tools/verify_build.py",
                           "tools/analyze_resume_log.py")}}
    (p.ROOT / "reports").mkdir(exist_ok=True)
    (p.ROOT / "reports/pipeline_checks.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(json.dumps({"passed": len(names)}))


if __name__ == "__main__":
    main()
