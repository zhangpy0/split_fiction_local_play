"""Shared protection for the Python live tools. Importing performs no live work."""
from __future__ import annotations

import contextlib
import ctypes
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
import uuid
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = "b5abb4d50776e557264b9436e842179d913b38263c8643eb943d04e8d04617d1"
STATES = {0: "未安装", 1: "观察／已停止", 2: "等待接管", 3: "双键鼠运行中",
          4: "正在清理（尚未完成）", 5: "已撤销", 6: "故障"}
ACTIVATION = {"install", "join", "ready", "start"}
COMMANDS = ACTIVATION | {"stop", "detach", "status-json"}


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def atomic_write(path, data):
    """Publish only a complete packet; preserve the old file if replacement fails."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        with temp.open("xb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass


def atomic_json(path, data):
    atomic_write(path, (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf8"))


class EventJournal:
    def __init__(self, root=ROOT, kind="python"):
        self.root = Path(root)
        self.folder = self.root / "logs" / (time.strftime("%Y%m%d-%H%M%S") + f"-{kind}-{time.time_ns()}")
        self.events = self.folder / "events.jsonl"
        self.failure = None
        self._guard = threading.Lock()

    def warn(self, exc):
        message = str(exc)
        if self.failure != message:
            try:
                print("记录文件写入失败，停止仍可使用：" + message, file=sys.stderr, flush=True)
            except OSError:
                pass
        self.failure = message

    def record(self, kind, data):
        # Diagnostics must never be a prerequisite for cleanup or valid readback.
        with self._guard:
            try:
                self.folder.mkdir(parents=True, exist_ok=True)
                with self.events.open("a", encoding="utf8") as stream:
                    stream.write(json.dumps({"time": time.time(), "kind": kind, "data": data},
                                            ensure_ascii=False) + "\n")
                self.failure = None
                return True
            except OSError as exc:
                self.warn(exc)
                return False


def run_process(args, *, timeout=30, **kwargs):
    """Bound helper execution and pipe draining; kill only the helper on timeout."""
    kwargs.setdefault("capture_output", True)
    kwargs.setdefault("text", True)
    kwargs.setdefault("encoding", "utf8")
    kwargs.setdefault("errors", "replace")
    if kwargs.pop("capture_output", False):
        kwargs.update(stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if os.name == "nt":
        kwargs.setdefault("creationflags", subprocess.CREATE_NO_WINDOW)
    process = subprocess.Popen([str(x) for x in args], **kwargs)
    drained = False
    try:
        try:
            output, error = process.communicate(timeout=timeout)
            drained = True
        except BaseException as original:
            # Do not use Popen.__exit__: its unbounded wait can hide a failed kill.
            try:
                if process.poll() is None:
                    process.kill()
                process.wait(timeout=3)
            except (OSError, subprocess.TimeoutExpired) as cleanup:
                raise RuntimeError("辅助程序退出未确认，请正常退出游戏；原调用结果未知") from cleanup
            try:
                process.communicate(timeout=3)
                drained = True
            except (OSError, subprocess.SubprocessError):
                # An inherited pipe can outlive the helper. Do not wait without a bound.
                pass
            raise original
        return subprocess.CompletedProcess(args, process.returncode, output, error)
    finally:
        if drained:
            for stream in (process.stdin, process.stdout, process.stderr):
                if stream is not None:
                    stream.close()


def verify_tools(root=ROOT, names=("sf_control.exe", "sf_runtime.dll", "sf_input_probe.exe")):
    root = Path(root)
    report = json.loads((root / "reports/native_build.json").read_text(encoding="utf8"))
    hashes = {}
    for name in names:
        digest = sha(root / "build" / name)
        if digest != report["artifacts"][name]["sha256"]:
            raise ValueError(f"{name} 与构建报告不符，请恢复完整构建产物")
        hashes[name] = digest
    return hashes


class ProcessLease:
    """Pin a Windows process object, creation time, and actual runtime module path."""
    def __init__(self, pid):
        if os.name != "nt":
            raise OSError("实机测试需要 Windows")
        if type(pid) is not int or pid <= 0:
            raise ValueError("PID 无效")
        self.pid, self.handle = pid, None
        self.api = ctypes.WinDLL("kernel32", use_last_error=True)
        signatures = {
            "OpenProcess": ([wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], wintypes.HANDLE),
            "CloseHandle": ([wintypes.HANDLE], wintypes.BOOL),
            "WaitForSingleObject": ([wintypes.HANDLE, wintypes.DWORD], wintypes.DWORD),
            "QueryFullProcessImageNameW": ([wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                           ctypes.POINTER(wintypes.DWORD)], wintypes.BOOL),
            "GetProcessTimes": ([wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4, wintypes.BOOL),
            "CreateMutexW": ([ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR], wintypes.HANDLE),
            "ReleaseMutex": ([wintypes.HANDLE], wintypes.BOOL),
            "CreateToolhelp32Snapshot": ([wintypes.DWORD, wintypes.DWORD], wintypes.HANDLE),
        }
        for name, (args, result) in signatures.items():
            fn = getattr(self.api, name)
            fn.argtypes, fn.restype = args, result
        self.handle = self.api.OpenProcess(0x1000 | 0x100000, False, pid)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            buffer = ctypes.create_unicode_buffer(32768)
            size = wintypes.DWORD(len(buffer))
            if not self.api.QueryFullProcessImageNameW(self.handle, 0, buffer, ctypes.byref(size)):
                raise ctypes.WinError(ctypes.get_last_error())
            self.path = Path(buffer.value)
            if self.path.name.casefold() != "splitfiction.exe":
                raise ValueError("选中的进程不是 SplitFiction.exe")
            times = [wintypes.FILETIME() for _ in range(4)]
            if not self.api.GetProcessTimes(self.handle, *(ctypes.byref(t) for t in times)):
                raise ctypes.WinError(ctypes.get_last_error())
            self.started = (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime
            self.require_alive()
        except BaseException:
            self.close()
            raise

    def alive(self):
        if not self.handle:
            return False
        result = self.api.WaitForSingleObject(self.handle, 0)
        if result == 0xFFFFFFFF:
            raise ctypes.WinError(ctypes.get_last_error())
        return result == 258

    def require_alive(self):
        if not self.alive():
            raise RuntimeError("原游戏进程已退出；不会向新进程重放命令。请重新连接新游戏")

    @contextlib.contextmanager
    def control_lock(self):
        handle = self.api.CreateMutexW(None, False, f"Local\\SplitKbmPython-{self.pid}-{self.started}")
        if not handle:
            raise ctypes.WinError(ctypes.get_last_error())
        owns = False
        try:
            owns = self.api.WaitForSingleObject(handle, 0) in (0, 0x80)
            if not owns:
                raise RuntimeError("另一 Python 工具正在控制此游戏，请等待当前操作结束")
            yield
        finally:
            if owns:
                self.api.ReleaseMutex(handle)
            self.api.CloseHandle(handle)

    def runtime_path(self):
        self.require_alive()

        class Module(ctypes.Structure):
            _fields_ = [("dwSize", wintypes.DWORD), ("th32ModuleID", wintypes.DWORD),
                        ("th32ProcessID", wintypes.DWORD), ("GlblcntUsage", wintypes.DWORD),
                        ("ProccntUsage", wintypes.DWORD), ("modBaseAddr", ctypes.c_void_p),
                        ("modBaseSize", wintypes.DWORD), ("hModule", wintypes.HMODULE),
                        ("szModule", wintypes.WCHAR * 256), ("szExePath", wintypes.WCHAR * 260)]
        for name in ("Module32FirstW", "Module32NextW"):
            fn = getattr(self.api, name)
            fn.argtypes = [wintypes.HANDLE, ctypes.POINTER(Module)]
            fn.restype = wintypes.BOOL
        handle = self.api.CreateToolhelp32Snapshot(0x08 | 0x10, self.pid)
        if handle == ctypes.c_void_p(-1).value:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            item = Module()
            item.dwSize = ctypes.sizeof(item)
            have = self.api.Module32FirstW(handle, ctypes.byref(item))
            if not have:
                raise ctypes.WinError(ctypes.get_last_error())
            found = []
            while have:
                if item.szModule.casefold() == "sf_runtime.dll":
                    found.append(Path(item.szExePath).resolve())
                have = self.api.Module32NextW(handle, ctypes.byref(item))
            if ctypes.get_last_error() != 18:  # ERROR_NO_MORE_FILES
                raise ctypes.WinError(ctypes.get_last_error())
            if len(found) > 1:
                raise RuntimeError("游戏中存在多个输入模块，请正常重启游戏")
            self.require_alive()
            return found[0] if found else None
        finally:
            self.api.CloseHandle(handle)

    def close(self):
        if self.handle:
            self.api.CloseHandle(self.handle)
            self.handle = None


class ControlError(RuntimeError):
    def __init__(self, message, *, uncertain=False, not_installed=False):
        super().__init__(message)
        self.uncertain, self.not_installed = uncertain, not_installed


def validate_status(data):
    if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 2:
        raise ValueError("状态版本不支持")
    for name in ("state", "error", "frame", "ticks", "menu_pending"):
        if type(data.get(name)) is not int or not 0 <= data[name] <= 0xffffffffffffffff:
            raise ValueError("状态字段异常：" + name)
    if data["state"] not in STATES or data["menu_pending"] not in (0, 1):
        raise ValueError("状态范围异常")
    if not all(isinstance(data.get(k), str) for k in ("detail", "menu_detail")):
        raise ValueError("状态说明异常")
    packets = data.get("packets")
    if not isinstance(packets, list) or len(packets) != 2 or any(
        type(n) is not int or not 0 <= n <= 0xffffffffffffffff for n in packets
    ):
        raise ValueError("输入包计数异常")
    return data


def verdict(command, data):
    if command not in COMMANDS - {"status-json"}:
        raise ValueError("未知操作")
    state = data["state"]
    if command in ("join", "ready"):
        if data["menu_pending"]:
            return "failed" if state in (5, 6) else "pending"
        prefix = "menu_joined_verified" if command == "join" else "menu_both_ready_verified"
        return "success" if state not in (5, 6) and data["menu_detail"].startswith(prefix) else "failed"
    success = {"install": (1,), "start": (3,), "stop": (1, 5), "detach": (5,)}
    if state in success[command] and not data["menu_pending"]:
        return "success"
    if state == 6 or (command == "start" and state in (1, 4, 5)):
        return "failed"
    return "pending"


class Client:
    def __init__(self, lease, journal, runner=run_process, *, root=ROOT, verify=verify_tools):
        self.lease, self.journal, self.runner = lease, journal, runner
        self.root, self.verify = Path(root), verify
        self.dll = (self.root / "build/sf_runtime.dll").resolve()
        self.record_path = self.root / "runtime" / f"python-session-{lease.pid}-{lease.started}.json"
        self.touched = self.uncertain = False
        self.polling_allowed = True
        self.binding_hash = None
        self.last = self.last_summary = None
        self.storage_failure = None
        with lease.control_lock():
            self._reload()

    def _reload(self):
        self.lease.require_alive()
        loaded = self.lease.runtime_path()
        if loaded is not None and str(Path(loaded).resolve()).casefold() != str(self.dll).casefold():
            raise ControlError("游戏中已加载 GUI 或另一目录的输入模块。请使用原工具清理，或正常重启游戏后使用此工具")
        self.touched |= loaded is not None
        try:
            row = json.loads(self.record_path.read_text(encoding="utf8"))
            if (row.get("version") != 1 or row.get("pid") != self.lease.pid
                    or row.get("started") != self.lease.started
                    or row.get("dll") != str(self.dll)
                    or type(row.get("uncertain")) is not bool
                    or type(row.get("polling_paused")) is not bool):
                raise ValueError("会话记录格式异常")
            binding = row.get("bindings")
            if not isinstance(binding, str) or len(binding) != 64 or any(c not in "0123456789abcdef" for c in binding):
                raise ValueError("会话设备指纹无效")
            if self.binding_hash is not None and self.binding_hash != binding:
                raise ValueError("会话设备指纹改变")
            self.binding_hash = binding
            self.uncertain |= row["uncertain"]
            self.polling_allowed &= not row["polling_paused"]
            self.uncertain |= not self.polling_allowed
        except FileNotFoundError:
            if loaded is not None or self.touched:
                self.uncertain, self.polling_allowed = True, False
        except (OSError, ValueError, TypeError, AttributeError):
            self.uncertain, self.polling_allowed = True, False

    def _save(self, *, uncertain=None, in_flight=False, required=False):
        row = {"version": 1, "pid": self.lease.pid, "started": self.lease.started,
               "dll": str(self.dll), "bindings": self.binding_hash,
               "uncertain": self.uncertain if uncertain is None else uncertain,
               "polling_paused": in_flight or not self.polling_allowed}
        try:
            atomic_json(self.record_path, row)
            self.storage_failure = None
            return True
        except OSError as exc:
            self.storage_failure = str(exc)
            self.journal.record("session_write_error", str(exc))
            if required:
                raise
            try:
                print("会话记录无法写入，停止仍会尝试：" + str(exc), file=sys.stderr)
            except OSError:
                pass
            return False

    def mark_uncertain(self, pause=True):
        self.uncertain = True
        if pause:
            self.polling_allowed = False
        with self.lease.control_lock():
            # The durable marker must survive even if the target exited meanwhile.
            try:
                if self.lease.alive():
                    self._reload()
            except (OSError, RuntimeError, ValueError) as exc:
                self.journal.record("uncertain_identity_read_error", str(exc))
            self._save()

    def _binding(self):
        # Encode authoritative JSON, then compare the actual binary sent to Install.
        from write_bindings import encode
        source = json.loads((self.root / "config/devices.json").read_text(encoding="utf8"))
        packet = encode([source[n] for n in ("keyboard0", "mouse0", "keyboard1", "mouse1")])
        return hashlib.sha256(packet).hexdigest()

    def call(self, command, *args, automatic=False):
        if command not in COMMANDS or len(args) != (1 if command == "install" else 0):
            raise ValueError("操作或参数数量错误")
        with self.lease.control_lock():
            self._reload()
            if automatic and not self.polling_allowed:
                raise ControlError("自动轮询已暂停；请手动查看或停止", uncertain=True)
            if command in ACTIVATION and self.uncertain:
                raise ControlError("前一次调用或原配置无法确认；仅可手动查看、停止、结束。请正常重启游戏后继续",
                                   uncertain=True)
            self.verify(self.root, ("sf_control.exe", "sf_runtime.dll"))
            if command in ACTIVATION:
                digest = self._binding()
                if command == "install":
                    if Path(args[0]).resolve() != (self.root / "config/devices.bin").resolve() or sha(args[0]) != digest:
                        raise ValueError("安装设备包与当前配置不匹配")
                    self.binding_hash = self.binding_hash or digest
                if self.binding_hash != digest:
                    raise ValueError("原会话设备配置缺失或已改变，请正常重启游戏后重新连接")
            mutating = command != "status-json"
            previous = self.uncertain
            if mutating:
                stored = self._save(uncertain=True, in_flight=True, required=command in ACTIVATION)
                previous |= not stored
                self.touched, self.uncertain = True, True
            argv = [self.root / "build/sf_control.exe", "--live", self.lease.pid, self.dll, command, *args]
            self.journal.record("command", {"pid": self.lease.pid, "started": self.lease.started, "command": command})
            try:
                result = self.runner([str(x) for x in argv], capture_output=True, text=True,
                                     encoding="utf8", errors="replace", timeout=30)
            except (KeyboardInterrupt, OSError, RuntimeError, subprocess.SubprocessError) as exc:
                self.mark_uncertain()
                self.journal.record("controller_interrupted", {"command": command, "result": "unknown", "error": str(exc)})
                if isinstance(exc, KeyboardInterrupt):
                    raise
                raise ControlError("控制器未正常完成，自动轮询已停止；可手动停止并正常退出游戏",
                                   uncertain=True) from exc
            message = (result.stderr or result.stdout or "").strip()
            pending = "still pending" in (result.stdout + result.stderr)
            if pending:
                self.mark_uncertain()
            elif mutating:
                if result.returncode == 0 or result.stdout.strip() in ("accepted=0", "install=0"):
                    self.uncertain = previous
                    if not self._save():
                        self.uncertain = True
                else:
                    self.mark_uncertain()
            self.journal.record("controller", {"command": command, "code": result.returncode,
                                               "stdout": result.stdout, "stderr": result.stderr})
            if result.returncode:
                raise ControlError(message or f"exit={result.returncode}", uncertain=self.uncertain,
                                   not_installed="runtime not installed at requested path" in message)
            self.touched = True
            return result.stdout

    def status(self, announce=True, *, automatic=False):
        data = validate_status(json.loads(self.call("status-json", automatic=automatic)))
        self.last = data
        self.journal.record("status", data)
        summary = (data["state"], data["error"], data["detail"], data["menu_pending"], data["menu_detail"])
        if announce and summary != self.last_summary:
            print(f"\n{STATES[data['state']]}  state={data['state']} error={data['error']}"
                  f"  帧={data['frame']} 输入包 P1/P2={data['packets']}", flush=True)
            print("  " + data["detail"], flush=True)
            if data["menu_detail"]:
                print("  菜单：" + data["menu_detail"], flush=True)
            self.last_summary = summary
            if not self.polling_allowed:
                print("自动轮询已暂停；仅可手动查看、停止或结束，请正常退出游戏", flush=True)
        return data

    def wait(self, command, seconds, *, now=time.monotonic, sleep=time.sleep, manual=False):
        deadline = now() + seconds
        while True:
            if not self.polling_allowed and not manual:
                raise ControlError("自动轮询已暂停；可手动查看状态、停止或结束，请正常重启游戏", uncertain=True)
            data = self.status(automatic=not manual)
            outcome = verdict(command, data)
            if outcome != "pending" or now() >= deadline or not self.polling_allowed:
                if outcome == "pending" and command in ACTIVATION:
                    self.mark_uncertain(pause=False)
                self.journal.record("outcome", {"command": command, "result": outcome, "status": data})
                print({"success": "已确认完成：", "failed": "未通过：", "pending": "仍在等待，尚未确认完成："}[outcome] + command,
                      flush=True)
                return outcome
            sleep(1)

    def stop(self, seconds=20):
        # A status outage must not prevent dispatching Stop.
        try:
            data = self.status()
            if verdict("stop", data) == "success" and not self.uncertain:
                print("已确认停止，窗口使用原生输入。", flush=True)
                return "success"
            if data["state"] == 5:
                return "success"
        except (ControlError, ValueError, OSError, subprocess.SubprocessError):
            pass
        self.call("stop")
        result = self.wait("stop", seconds, manual=True)
        if not self.polling_allowed and result == "success":
            print("已回读停止，但之前的远程调用仍不确定；请正常退出游戏", flush=True)
            return "pending"
        return result

    def detach(self, seconds=20):
        self.call("detach")
        return self.wait("detach", seconds, manual=True)
