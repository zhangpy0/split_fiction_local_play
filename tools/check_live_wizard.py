"""Offline wizard workflow tests. Fakes for controller/processes; no game process opened."""
import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import live_test_wizard as w
import validate_live
import live_support as support
from audit_static import ROOT, sha


def state(n=1, **kw):
    return {"version": 2, "state": n, "error": 0, "ticks": 1, "frame": 1,
            "packets": [0, 0], "detail": "", "menu_pending": 0, "menu_detail": "", **kw}


class Lease:
    def __init__(self):
        self.pid = 123
        self.started = 456
        self.loaded = None
        self.running = True
        self.closed = False

    def runtime_path(self):
        return self.loaded

    def control_lock(self):
        return contextlib.nullcontext()

    def alive(self):
        return self.running

    def require_alive(self):
        if not self.running:
            raise RuntimeError("old process exited")

    def close(self):
        self.closed = True


class Clock:
    def __init__(self):
        self.value = 0

    def now(self):
        return self.value

    def sleep(self, seconds):
        self.value += seconds


class WizardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.journal = w.Journal(Path(self.temp.name))
        self.lease = Lease()
        self.root = Path(self.temp.name)
        config = dict(zip(w.live.NAMES, [r"\\?\fixture-k0", r"\\?\fixture-m0", r"\\?\fixture-k1", r"\\?\fixture-m1"]))
        support.atomic_json(self.root / "config/devices.json", config)
        support.atomic_write(self.root / "config/devices.bin", w.live.encode(list(config.values())))
        digest = support.sha(self.root / "config/devices.bin")
        self.lease.loaded = (self.root / "build/sf_runtime.dll").resolve()
        support.atomic_json(self.root / "runtime/python-session-123-456.json",
                            {"version": 1, "pid": 123, "started": 456, "dll": str(self.lease.loaded),
                             "bindings": digest, "uncertain": False, "polling_paused": False})
        self.calls = []
        self.output = io.StringIO()
        self.redirect = contextlib.redirect_stdout(self.output)
        self.redirect.__enter__()
        self.addCleanup(self.redirect.__exit__, None, None, None)

    def client(self, responses):
        queue = iter(responses)

        def run(argv, **kwargs):
            self.calls.append(argv[4])
            response = next(queue)
            if isinstance(response, BaseException):
                raise response
            if isinstance(response, subprocess.CompletedProcess):
                return response
            return subprocess.CompletedProcess(argv, 0, json.dumps(response) if isinstance(response, dict) else response, "")
        return w.Client(self.lease, self.journal, runner=run, root=self.root, verify=lambda *a: {})

    def test_no_live_on_open_and_quit(self):
        wizard = w.Wizard(w.DEFAULT_GAME, 90, journal=self.journal, read=lambda _: "q")
        with patch.object(w, "discover_processes", side_effect=AssertionError("must not enumerate")), \
             patch.object(w.subprocess, "run", side_effect=AssertionError("must not run")):
            wizard.run()

    def test_join_requires_readback(self):
        client = self.client(["accepted=1", state(menu_pending=1),
                              state(menu_detail="menu_joined_verified; provider detail")])
        client.call("join")
        clock = Clock()
        self.assertEqual(client.wait("join", 65, now=clock.now, sleep=clock.sleep), "success")
        self.assertEqual(self.calls, ["join", "status-json", "status-json"])

    def test_join_failure_is_not_accepted_success(self):
        self.assertEqual(w.verdict("join", state(menu_detail="menu_no_distinct_local_identity_for_device_1")),
                         "failed")

    def test_ready_must_finish_pending(self):
        self.assertEqual(w.verdict("ready", state(menu_pending=1, menu_detail="menu_both_ready_verified")),
                         "pending")

    def test_start_requires_running(self):
        self.assertEqual(w.verdict("start", state(2)), "pending")
        self.assertEqual(w.verdict("start", state(3)), "success")
        self.assertEqual(w.verdict("start", state(1)), "failed")

    def test_stop_pending_is_not_success(self):
        client = self.client([state(4), state(4)])
        clock = Clock()
        self.assertEqual(client.wait("stop", 1, now=clock.now, sleep=clock.sleep), "pending")
        self.assertIn("尚未确认完成", self.output.getvalue())

    def test_detach_requires_five(self):
        self.assertEqual(w.verdict("detach", state(4)), "pending")
        self.assertEqual(w.verdict("detach", state(5)), "success")

    def test_stop_cancels_menu_even_if_observing(self):
        client = self.client([state(menu_pending=1), "accepted=1", state()])
        self.assertEqual(client.stop(), "success")
        self.assertEqual(self.calls, ["status-json", "stop", "status-json"])

    def test_stop_without_devices_or_preflight(self):
        client = self.client([state(3), "accepted=1", state()])
        with patch.object(w.live, "bindings", side_effect=AssertionError("no devices")), \
             patch.object(w.live, "preflight", side_effect=AssertionError("no preflight")):
            self.assertEqual(client.stop(), "success")

    def test_idle_stop_does_not_submit_mutation(self):
        client = self.client([state()])
        self.assertEqual(client.stop(), "success")
        self.assertEqual(self.calls, ["status-json"])

    def test_controller_timeout_blocks_retry(self):
        client = self.client([subprocess.TimeoutExpired("controller", 30)])
        with self.assertRaises(w.ControlError):
            client.call("join")
        self.assertTrue(client.uncertain)
        self.assertTrue(client.touched)
        for command in ("join", "ready", "start", "install"):
            with self.assertRaises(RuntimeError):
                client.call(command, *([self.root / "config/devices.bin"] if command == "install" else []))
        self.assertEqual(self.calls, ["join"])

    def test_keyboard_interrupt_marks_remote_result_unknown(self):
        client = self.client([KeyboardInterrupt()])
        with self.assertRaises(KeyboardInterrupt):
            client.call("start")
        self.assertTrue(client.uncertain)
        with self.assertRaises(RuntimeError):
            client.call("start")

    def test_remote_pending_blocks_retry(self):
        result = subprocess.CompletedProcess([], 1, "", "remote call still pending; argument memory retained")
        client = self.client([result, state()])
        with self.assertRaises(w.ControlError) as raised:
            client.call("ready")
        self.assertTrue(raised.exception.uncertain)
        client.status()
        with self.assertRaises(RuntimeError):
            client.call("ready")

    def test_not_installed_does_not_trigger_cleanup_or_block_configuration(self):
        result = subprocess.CompletedProcess([], 1, "", "runtime not installed at requested path")
        self.lease.loaded = None
        (self.root / "runtime/python-session-123-456.json").unlink()
        client = self.client([result])
        with self.assertRaises(w.ControlError) as raised:
            client.status()
        self.assertTrue(raised.exception.not_installed)
        self.assertFalse(client.touched)

    def test_old_process_exit_blocks_command(self):
        client = self.client([])
        self.lease.running = False
        with self.assertRaises(RuntimeError):
            client.call("stop")
        self.assertEqual(self.calls, [])

    def test_recovery_does_not_retarget_new_process(self):
        wizard = w.Wizard(w.DEFAULT_GAME, 90, journal=self.journal)
        wizard.client = self.client([])
        self.lease.running = False
        with patch.object(wizard, "connect", side_effect=AssertionError("must not retarget")):
            with self.assertRaises(RuntimeError):
                wizard.get_client()

    def test_shutdown_only_attempts_cleanup_for_uncertain_command(self):
        wizard = w.Wizard(w.DEFAULT_GAME, 90, journal=self.journal)
        wizard.client = self.client([state(3), "accepted=1", state()])
        wizard.client.touched = wizard.client.uncertain = True
        wizard.client.polling_allowed = False
        wizard.shutdown()
        self.assertEqual(self.calls, ["status-json", "stop", "status-json"])
        self.assertTrue(self.lease.closed)
        self.assertIn("不会重复提交", self.output.getvalue())

    def test_shutdown_requests_stop_once(self):
        wizard = w.Wizard(w.DEFAULT_GAME, 90, journal=self.journal)
        wizard.client = self.client([state(3), "accepted=1", state()])
        wizard.client.touched = True
        wizard.shutdown()
        self.assertEqual(self.calls, ["status-json", "stop", "status-json"])
        self.assertTrue(self.lease.closed)

    def test_monitor_records_active_samples_until_f8(self):
        wizard = w.Wizard(w.DEFAULT_GAME, 10, journal=self.journal)
        client = self.client([state(3, packets=[10, 4]), state(3, packets=[15, 9]), state(1)])
        clock = Clock()
        wizard.monitor_play(client, now=clock.now, sleep=clock.sleep)
        events = [json.loads(s) for s in self.journal.events.read_text(encoding="utf8").splitlines()]
        self.assertEqual([e["data"]["packets"] for e in events if e["kind"] == "status"],
                         [[10, 4], [15, 9], [0, 0]])
        self.assertNotIn("stop", self.calls)  # already stopped in native host

    def test_monitor_duration_auto_stops(self):
        wizard = w.Wizard(w.DEFAULT_GAME, 2, journal=self.journal)
        client = self.client([state(3), state(3), "accepted=1", state()])
        clock = Clock()
        wizard.monitor_play(client, now=clock.now, sleep=clock.sleep)
        self.assertEqual(self.calls.count("stop"), 1)

    def test_wrong_status_abi_or_corrupt_packets_rejected(self):
        for data in [state(version=1), state(packets=[1]), state(state=99), state(menu_pending=9)]:
            with self.assertRaises(ValueError):
                w.validate_status(data)

    def test_device_mapping_uses_paths_not_old_indices(self):
        paths = [r"\\?\fixture-k0", r"\\?\fixture-m0", r"\\?\fixture-k1", r"\\?\fixture-m1"]
        config = dict(zip(w.live.NAMES, paths))
        rows = [{"index": n + 4, "type": "mouse" if n % 2 else "keyboard", "path": p}
                for n, p in enumerate(paths)]
        self.assertEqual(w.probe_indexes(rows[::-1], config), [4, 5, 6, 7])
        with self.assertRaises(ValueError):
            w.probe_indexes(rows[:-1], config)

    def sample(self, path=r"\\?\fixture-k0", kind="keyboard", status="selected", **kw):
        activity = {"path": path, "taps": 2 if kind == "keyboard" else 0,
                    "motions": 4 if kind == "mouse" else 0,
                    "distance": 80 if kind == "mouse" else 0, "qualified": True}
        return json.dumps({"version": 1, "type": kind, "status": status,
                           "registrations_removed": True, "devices": [activity], **kw})

    def device_rows(self):
        return [{"index": i + 10, "type": "mouse" if i % 2 else "keyboard", "path": path}
                for i, path in enumerate((r"\\?\fixture-k0", r"\\?\fixture-m0",
                                          r"\\?\fixture-k1", r"\\?\fixture-m1"))]

    def test_identification_selects_current_path_not_index(self):
        rows = self.device_rows()
        self.assertEqual(w.identified_path(self.sample(), "keyboard", {}, rows), rows[0]["path"])

    def test_identification_ignores_unqualified_noise(self):
        data = json.loads(self.sample())
        data["devices"].append({"path": r"\\?\idle-keyboard", "taps": 1, "motions": 0,
                                "distance": 0, "qualified": False})
        self.assertEqual(w.identified_path(json.dumps(data), "keyboard", {}, self.device_rows()),
                         self.device_rows()[0]["path"])

    def test_identification_rejects_duplicate_player_device(self):
        with self.assertRaisesRegex(ValueError, "已经分配"):
            w.identified_path(self.sample(), "keyboard",
                              {"keyboard0": r"\\?\FIXTURE-K0"}, self.device_rows())

    def test_identification_retry_statuses_and_bad_cleanup(self):
        for status in ("timeout", "ambiguous", "devices_changed", "input_error", "cleanup_failed", "unknown"):
            with self.assertRaises(ValueError):
                w.identified_path(self.sample(status=status), "keyboard", {}, self.device_rows())
        with self.assertRaises(ValueError):
            w.identified_path(self.sample(registrations_removed=False), "keyboard", {}, self.device_rows())

    def test_identification_rejects_removed_device_and_type_mismatch(self):
        with self.assertRaises(ValueError):
            w.identified_path(self.sample(), "keyboard", {}, self.device_rows()[1:])
        with self.assertRaises(ValueError):
            w.identified_path(self.sample(kind="mouse"), "keyboard", {}, self.device_rows())

    def test_identification_rejects_ambiguous_even_if_report_says_selected(self):
        data = json.loads(self.sample())
        other = dict(data["devices"][0], path=self.device_rows()[2]["path"])
        data["devices"].append(other)
        with self.assertRaises(ValueError):
            w.identified_path(json.dumps(data), "keyboard", {}, self.device_rows())

    def test_identification_validates_thresholds_and_schema(self):
        for changes in ({"taps": 1}, {"taps": -1}, {"qualified": "yes"}, {"path": None}):
            data = json.loads(self.sample())
            data["devices"][0].update(changes)
            with self.assertRaises(ValueError):
                w.identified_path(json.dumps(data), "keyboard", {}, self.device_rows())

    def configure_fixture(self, replies, outputs, devices=None):
        root = Path(self.temp.name)
        wizard = w.Wizard(w.DEFAULT_GAME, 90, journal=self.journal, read=lambda _: next(replies))
        with patch.object(w, "ROOT", root), patch.object(w, "verify_tools"), \
             patch.object(w, "clear_console_input") as clear, \
             patch.object(w.live, "devices", side_effect=devices or (lambda: self.device_rows())), \
             patch.object(w.live, "run", side_effect=outputs) as runner:
            wizard.configure()
        return root, runner, clear

    def test_configure_binds_four_by_operation_without_indexes(self):
        rows = self.device_rows()
        root, runner, clear = self.configure_fixture(iter([""] * 4),
            [self.sample(row["path"], row["type"]) for row in rows])
        saved = json.loads((root / "config/devices.json").read_text(encoding="utf8"))
        self.assertEqual(list(saved.values()), [r["path"] for r in rows])
        self.assertEqual((root / "config/devices.bin").read_bytes(), w.live.encode(list(saved.values())))
        self.assertEqual([list(call.args[0][1:]) for call in runner.call_args_list],
                         [["--identify", row["type"], 6] for row in rows])
        self.assertEqual(clear.call_count, 4)

    def test_configure_retries_current_role_on_duplicate(self):
        rows = self.device_rows()
        samples = [self.sample(row["path"], row["type"]) for row in rows]
        samples.insert(2, samples[0])  # P2 accidentally operates P1 keyboard.
        root, runner, clear = self.configure_fixture(iter([""] * 5), samples)
        self.assertEqual(runner.call_count, 5)
        self.assertIn("已经分配", self.output.getvalue())
        saved = json.loads((root / "config/devices.json").read_text(encoding="utf8"))
        self.assertEqual(saved["keyboard1"], rows[2]["path"])

    def test_configure_cancel_or_failure_keeps_old_config(self):
        folder = Path(self.temp.name) / "config"
        folder.mkdir(exist_ok=True)
        (folder / "devices.json").write_text("existing config", encoding="utf8")
        _, runner, clear = self.configure_fixture(iter(["", "q"]), [RuntimeError("probe failed")])
        self.assertEqual((folder / "devices.json").read_text(encoding="utf8"), "existing config")
        self.assertEqual(clear.call_count, 1)
        self.assertEqual(runner.call_count, 1)

    def test_configure_removal_before_commit_keeps_old_config(self):
        folder = Path(self.temp.name) / "config"
        folder.mkdir(exist_ok=True)
        (folder / "devices.json").write_text("existing config", encoding="utf8")
        rows = self.device_rows()
        with self.assertRaises(ValueError):
            self.configure_fixture(iter([""] * 4),
                [self.sample(row["path"], row["type"]) for row in rows],
                devices=[rows, rows, rows, rows, rows[1:]])
        self.assertEqual((folder / "devices.json").read_text(encoding="utf8"), "existing config")

    def test_empty_and_multiple_process_discovery(self):
        def runner(text):
            return lambda *args, **kwargs: subprocess.CompletedProcess([], 0, text, "")
        self.assertEqual(w.discover_processes(runner("[]")), [])
        rows = [{"pid": 5, "path": "a"}, {"pid": 6, "path": "b"}]
        self.assertEqual(w.discover_processes(runner(json.dumps(rows))), rows)

    def test_invalid_process_list_rejected(self):
        with self.assertRaises(ValueError):
            w.discover_processes(lambda *args, **kwargs: subprocess.CompletedProcess([], 0, '{"pid": 1}', ""))

    def test_blank_results_are_unmeasured(self):
        data = json.loads((self.journal.folder / "results.json").read_text(encoding="utf8"))
        self.assertTrue(all(c["result"] == "未测" for c in data["checks"]))

    def test_legacy_cli_stop_pending_returns_failure(self):
        from types import SimpleNamespace
        client = self.client([])
        with patch.object(client, "stop", return_value="pending"):
            with self.assertRaisesRegex(RuntimeError, "尚未确认完成"):
                validate_live.execute_live(SimpleNamespace(command="stop", seconds=1), client)

    def test_log_write_failure_does_not_block_stop(self):
        client = self.client([state(3), "accepted=1", state()])
        original = Path.open

        def opened(path, *args, **kwargs):
            if path == self.journal.events:
                raise PermissionError("locked log")
            return original(path, *args, **kwargs)
        with patch.object(Path, "open", opened):
            self.assertEqual(client.stop(), "success")
        self.assertEqual(self.calls, ["status-json", "stop", "status-json"])
        self.assertIsNotNone(self.journal.failure)
        self.journal.record("recovered", True)
        self.assertIsNone(self.journal.failure)

    def test_result_write_failure_does_not_claim_saved(self):
        with patch.object(w, "atomic_json", side_effect=PermissionError("read only results")):
            self.assertFalse(self.journal.save_results())
        self.assertIsNotNone(self.journal.failure)

    def test_session_write_failure_blocks_activation_but_allows_stop(self):
        client = self.client([state(3), "accepted=1", state()])
        with patch.object(support, "atomic_json", side_effect=PermissionError("disk full")):
            with self.assertRaises(PermissionError):
                client.call("join")
            self.assertEqual(self.calls, [])
            self.assertEqual(client.stop(), "success")
        self.assertTrue(client.uncertain)
        self.assertEqual(self.calls, ["status-json", "stop", "status-json"])

    def test_missing_session_with_loaded_module_only_allows_cleanup(self):
        (self.root / "runtime/python-session-123-456.json").unlink()
        client = self.client([state(3), "accepted=1", state()])
        self.assertTrue(client.uncertain)
        self.assertFalse(client.polling_allowed)
        for op in ("join", "ready", "start"):
            with self.assertRaises(w.ControlError):
                client.call(op)
        self.assertEqual(client.stop(), "pending")
        self.assertEqual(self.calls, ["status-json", "stop", "status-json"])

    def test_corrupt_session_still_allows_detach(self):
        record = self.root / "runtime/python-session-123-456.json"
        for malformed in ("bad json", "[]", '{"version": 1}', '{"bindings": null}'):
            record.write_text(malformed, encoding="utf8")
            client = self.client(["detach_pending_or_complete=1", state(5)])
            self.assertFalse(client.polling_allowed)
            self.assertEqual(client.detach(), "success")
            self.assertTrue(client.uncertain)

    def test_uncertainty_persists_across_new_client_and_cli(self):
        client = self.client([subprocess.TimeoutExpired("helper", 30)])
        with self.assertRaises(w.ControlError):
            client.call("join")
        reopened = self.client([])
        from types import SimpleNamespace
        self.assertTrue(reopened.uncertain)
        self.assertFalse(reopened.polling_allowed)
        with self.assertRaises(w.ControlError):
            validate_live.execute_live(SimpleNamespace(command="ready", seconds=1), reopened)
        self.assertEqual(self.calls, ["join"])
        self.assertIs(validate_live.Client, w.Client)

    def test_timeout_prevents_automatic_poll_dispatch(self):
        client = self.client([subprocess.CompletedProcess([], 1, "", "remote call still pending"), state()])
        with self.assertRaises(w.ControlError):
            client.status()
        before = len(self.calls)
        with self.assertRaises(w.ControlError):
            client.wait("join", 60)
        self.assertEqual(len(self.calls), before)
        self.assertEqual(client.status()["state"], 1)  # explicit read remains possible

    def test_changed_bindings_block_activation_not_stop(self):
        client = self.client([state(3), "accepted=1", state()])
        obj = json.loads((self.root / "config/devices.json").read_text())
        obj["keyboard1"] = r"\\?\different"
        support.atomic_json(self.root / "config/devices.json", obj)
        for op in ("join", "ready", "start"):
            with self.assertRaisesRegex(ValueError, "设备配置"):
                client.call(op)
        self.assertEqual(client.stop(), "success")

    def test_removed_configuration_does_not_block_reopen_cleanup(self):
        (self.root / "config/devices.json").unlink()
        (self.root / "config/devices.bin").unlink()
        client = self.client(["detach_pending_or_complete=1", state(5)])
        self.assertEqual(client.detach(), "success")

    def test_install_packet_must_match_authoritative_json(self):
        client = self.client([])
        packet = self.root / "config/devices.bin"
        packet.write_bytes(b"broken")
        with self.assertRaisesRegex(ValueError, "设备包"):
            client.call("install", packet)
        self.assertEqual(self.calls, [])

    def test_inflight_marker_survives_parent_crash_simulation(self):
        client = self.client([])
        observed = []

        def run(argv, **kwargs):
            row = json.loads(client.record_path.read_text())
            observed.append(row)
            reopened = self.client([])
            self.assertTrue(reopened.uncertain)
            self.assertFalse(reopened.polling_allowed)
            return subprocess.CompletedProcess(argv, 0, "accepted=1", "")
        client.runner = run
        client.call("join")
        self.assertTrue(observed[0]["uncertain"])
        self.assertTrue(observed[0]["polling_paused"])
        self.assertFalse(json.loads(client.record_path.read_text())["uncertain"])

    def test_existing_client_reloads_other_tool_timeout(self):
        earlier = self.client([])
        later = self.client([subprocess.TimeoutExpired("helper", 30)])
        with self.assertRaises(w.ControlError):
            later.call("ready")
        with self.assertRaises(w.ControlError):
            earlier.call("join")
        self.assertTrue(earlier.uncertain)

    def test_stale_client_automatic_poll_observes_other_tools_timeout(self):
        earlier = self.client([])
        later = self.client([subprocess.TimeoutExpired("helper", 30)])
        with self.assertRaises(w.ControlError):
            later.call("ready")
        before = len(self.calls)
        with self.assertRaises(w.ControlError):
            earlier.status(automatic=True)
        self.assertEqual(len(self.calls), before)

    def test_new_process_creation_time_does_not_inherit_old_record(self):
        self.lease.started += 1
        self.lease.loaded = None
        client = self.client([])
        self.assertFalse(client.uncertain)
        self.assertFalse(client.touched)
        self.assertTrue(client.polling_allowed)
        self.assertIn("-457.json", client.record_path.name)

    def test_foreign_gui_runtime_refused_before_any_command(self):
        self.lease.loaded = self.root / "runtime/gui-other/sf_runtime.dll"
        with self.assertRaisesRegex(w.ControlError, "GUI"):
            self.client([])
        self.assertEqual(self.calls, [])

    def test_stop_dispatch_survives_failed_status(self):
        client = self.client([subprocess.CompletedProcess([], 1, "", "readback failure"),
                              "accepted=1", state()])
        self.assertEqual(client.stop(), "success")
        self.assertEqual(self.calls, ["status-json", "stop", "status-json"])

    def test_detached_cleanup_does_not_repeat_native_stop(self):
        client = self.client([state(5)])
        self.assertEqual(client.stop(), "success")
        self.assertEqual(self.calls, ["status-json"])

    def test_monitor_status_error_guarantees_stop_attempt(self):
        wizard = w.Wizard(w.DEFAULT_GAME, 10, journal=self.journal)
        failure = subprocess.CompletedProcess([], 1, "", "readback failure")
        client = self.client([failure, failure, "accepted=1", state()])
        clock = Clock()
        with self.assertRaises(w.ControlError):
            wizard.monitor_play(client, now=clock.now, sleep=clock.sleep)
        self.assertEqual(self.calls.count("stop"), 1)

    def test_monitor_remote_timeout_stops_without_resuming_poll(self):
        wizard = w.Wizard(w.DEFAULT_GAME, 10, journal=self.journal)
        client = self.client([subprocess.TimeoutExpired("helper", 30),
                              state(3), "accepted=1", state()])
        clock = Clock()
        with self.assertRaises(w.ControlError):
            wizard.monitor_play(client, now=clock.now, sleep=clock.sleep)
        self.assertEqual(self.calls, ["status-json", "status-json", "stop", "status-json"])
        self.assertFalse(client.polling_allowed)

    def test_monitor_read_crosses_deadline_then_stops(self):
        wizard = w.Wizard(w.DEFAULT_GAME, 2, journal=self.journal)
        clock = Clock()
        client = self.client([state(3), state(3), "accepted=1", state()])
        original = client.runner

        def delayed(argv, **kwargs):
            response = original(argv, **kwargs)
            clock.value += 3
            return response
        client.runner = delayed
        wizard.monitor_play(client, now=clock.now, sleep=clock.sleep)
        self.assertEqual(self.calls.count("stop"), 1)

    def test_start_submission_timeout_attempts_stop_once(self):
        wizard = w.Wizard(w.DEFAULT_GAME, 10, journal=self.journal)
        client = self.client([state(), subprocess.TimeoutExpired("helper", 30),
                              state(2), "accepted=1", state()])
        wizard.client = client
        with self.assertRaises(w.ControlError):
            wizard.play()
        self.assertEqual(self.calls.count("start"), 1)
        self.assertEqual(self.calls.count("stop"), 1)

    def test_cli_start_submission_timeout_uses_same_cleanup(self):
        from types import SimpleNamespace
        client = self.client([subprocess.TimeoutExpired("helper", 30), state(2), "accepted=1", state()])
        with patch.object(validate_live, "bindings"):
            with self.assertRaises(w.ControlError):
                validate_live.execute_live(SimpleNamespace(command="start", seconds=1), client)
        self.assertEqual(self.calls.count("start"), 1)
        self.assertEqual(self.calls.count("stop"), 1)

    def test_atomic_binding_replace_failure_preserves_original(self):
        path = self.root / "config/devices.bin"
        before = path.read_bytes()
        with patch.object(support.os, "replace", side_effect=PermissionError("locked destination")):
            with self.assertRaises(PermissionError):
                support.atomic_write(path, b"replacement")
        self.assertEqual(path.read_bytes(), before)
        self.assertFalse(list(path.parent.glob("*.tmp")))

    def test_same_process_tool_lock_rejects_overlapping_calls(self):
        client = self.client([])
        with patch.object(self.lease, "control_lock", side_effect=RuntimeError("busy")):
            with self.assertRaisesRegex(RuntimeError, "busy"):
                client.call("join")
        self.assertEqual(self.calls, [])

    def test_snapshot_error_cannot_prevent_durable_uncertainty(self):
        client = self.client([])
        with patch.object(self.lease, "runtime_path", side_effect=OSError("snapshot error")):
            client.mark_uncertain()
        row = json.loads(client.record_path.read_text())
        self.assertTrue(row["uncertain"])
        self.assertTrue(row["polling_paused"])

    def test_current_process_is_not_accepted_as_game(self):
        import os
        with self.assertRaisesRegex(ValueError, "SplitFiction"):
            support.ProcessLease(os.getpid())

    def test_real_helper_timeout_prevents_late_effect(self):
        marker = self.root / "late-marker.txt"
        program = ("import pathlib,time; time.sleep(1); "
                   "pathlib.Path(" + repr(str(marker)) + ").write_text('late')")
        with self.assertRaises(subprocess.TimeoutExpired):
            support.run_process([sys.executable, "-c", program], timeout=0.1)
        import time
        time.sleep(1.1)
        self.assertFalse(marker.exists())

    def test_wait_timeout_blocks_future_activation_but_keeps_status(self):
        client = self.client([state(menu_pending=1)])
        clock = Clock()
        self.assertEqual(client.wait("join", 0, now=clock.now, sleep=clock.sleep), "pending")
        self.assertTrue(client.uncertain)
        self.assertTrue(client.polling_allowed)
        reopened = self.client([])
        with self.assertRaises(w.ControlError):
            reopened.call("join")

    def test_target_exit_during_failed_call_does_not_hide_original_error(self):
        client = self.client([])

        def failure(argv, **kwargs):
            self.lease.running = False
            raise subprocess.TimeoutExpired("helper", 30)
        client.runner = failure
        with self.assertRaises(w.ControlError):
            client.call("join")
        self.assertTrue(client.uncertain)
        self.assertFalse(client.polling_allowed)
        self.assertTrue(json.loads(client.record_path.read_text())["uncertain"])

    def test_real_process_identity_and_module_enumeration_on_test_process(self):
        import os
        import threading
        lease = support.ProcessLease.__new__(support.ProcessLease)
        with self.assertRaises(ValueError):
            support.ProcessLease.__init__(lease, os.getpid())
        lease.handle = lease.api.OpenProcess(0x1000 | 0x100000, False, os.getpid())
        lease.started = 1
        try:
            self.assertTrue(lease.alive())
            self.assertIsNone(lease.runtime_path())
            errors = []

            def collide():
                try:
                    with lease.control_lock():
                        pass
                except RuntimeError as exc:
                    errors.append(str(exc))
            with lease.control_lock():
                thread = threading.Thread(target=collide)
                thread.start()
                thread.join(3)
                self.assertFalse(thread.is_alive())
            self.assertEqual(len(errors), 1)
        finally:
            lease.close()

    def test_helper_termination_failure_does_not_wait_without_bound(self):
        from unittest.mock import MagicMock
        process = MagicMock()
        process.communicate.side_effect = subprocess.TimeoutExpired("helper", 30)
        process.poll.return_value = None
        process.kill.side_effect = PermissionError("cannot kill")
        with patch.object(support.subprocess, "Popen", return_value=process):
            with self.assertRaisesRegex(RuntimeError, "退出未确认"):
                support.run_process(["unused"], timeout=1)
        process.__exit__.assert_not_called()
        process.wait.assert_not_called()

    def test_cli_no_live_flag_never_opens_process(self):
        with patch.object(sys, "argv", ["validate_live.py", "join"]), \
             patch.object(validate_live, "ProcessLease", side_effect=AssertionError("no process")):
            with self.assertRaisesRegex(ValueError, "Live commands require"):
                validate_live.main()

    def test_cli_stop_main_uses_shared_client_and_closes_lease(self):
        client = self.client([state(3), "accepted=1", state()])
        with patch.object(sys, "argv", ["validate_live.py", "stop", "--live", "--pid", "123"]), \
             patch.object(validate_live, "ROOT", self.root), \
             patch.object(validate_live, "ProcessLease", return_value=self.lease), \
             patch.object(validate_live, "Client", return_value=client), \
             patch.object(validate_live, "preflight", side_effect=AssertionError("no preflight")):
            validate_live.main()
        self.assertTrue(self.lease.closed)
        self.assertEqual(self.calls.count("stop"), 1)

    def test_real_entrypoint_check_no_live(self):
        result = subprocess.run([sys.executable, str(ROOT / "tools/live_test_wizard.py"), "--check"],
                                capture_output=True, text=True, encoding="utf8", timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertTrue(data["ok"])
        self.assertFalse(data["live_process_access"])

    def test_real_noninteractive_entry_rejected(self):
        result = subprocess.run([sys.executable, str(ROOT / "tools/live_test_wizard.py")],
                                input="", capture_output=True, text=True, encoding="utf8", timeout=10)
        self.assertNotEqual(result.returncode, 0)

    def test_real_help_no_live(self):
        result = subprocess.run([sys.executable, str(ROOT / "tools/live_test_wizard.py"), "--help"],
                                capture_output=True, text=True, encoding="utf8", timeout=10)
        self.assertEqual(result.returncode, 0)
        self.assertIn("--seconds", result.stdout)


def main():
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(WizardTests)
    checks = [t.id().rsplit(".", 1)[-1] for t in suite]
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
    files = ["tools/live_test_wizard.py", "tools/start_live_test.ps1", "Start-Live-Test.cmd",
             "tools/check_live_wizard.py", "tools/validate_live.py", "tools/write_bindings.py", "tools/live_support.py"]
    report = {"scope": "offline workflow fakes plus real --check/--help; no game opened",
              "passed": len(checks), "checks": checks,
              "sources": {f: sha(ROOT / f) for f in files}}
    (ROOT / "reports/wizard_checks.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(json.dumps({"passed": len(checks), "live_process_access": False}))


if __name__ == "__main__":
    main()
