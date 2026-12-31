"""Chinese interactive live test wizard. Standard library only; no live action on startup."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from live_support import (Client, ControlError, EventJournal, ProcessLease, STATES,
                          atomic_json, atomic_write, run_process, validate_status, verdict,
                          verify_tools as shared_verify_tools)

import validate_live as live
from steam_paths import default_game_root

ROOT = live.ROOT
DEFAULT_GAME = default_game_root()
ROLES = ("P1 键盘", "P1 鼠标", "P2 键盘", "P2 鼠标")
CHECKLIST = (
    "P2 无手柄加入：画面显示两个本地玩家",
    "角色准备：Mio / Zoe 均准备并进入关卡",
    "仅 P1 移动、跳跃、转视角：P2 不跟随",
    "仅 P2 移动、跳跃、转视角：P1 不跟随",
    "双方同时按同键、反向移动鼠标：输入独立，松开无粘键",
    "F8 停止：输入恢复；再次 Start 可运行",
    "切换窗口／暂停：停止接管，恢复后无粘键",
    "拔出一个设备：停止接管，其他设备仍可操作系统",
)
PROCESS_QUERY = r"""
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$ErrorActionPreference = 'Stop'
$rows = @(Get-CimInstance Win32_Process -Filter "Name='SplitFiction.exe'" |
    ForEach-Object { [pscustomobject]@{pid=[int]$_.ProcessId; path=[string]$_.ExecutablePath} })
ConvertTo-Json -InputObject $rows -Compress
"""


class Journal(EventJournal):
    def __init__(self, root=ROOT):
        super().__init__(root, "wizard")
        self.results = {}
        self.record("session", {"python": sys.version, "scope": "interactive; live only on menu action"})
        self.save_results()

    def save_results(self):
        data = {"basis": "用户观察；未填写不等于通过", "checks": [
            {"name": name, **self.results.get(name, {"result": "未测", "note": ""})}
            for name in CHECKLIST]}
        try:
            atomic_json(self.folder / "results.json", data)
            return True
        except OSError as exc:
            self.warn(exc)
            return False


def verify_tools():
    return shared_verify_tools(ROOT)


def discover_processes(runner=run_process):
    result = runner(["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive",
                     "-Command", PROCESS_QUERY], capture_output=True, text=True,
                    encoding="utf8", errors="replace", timeout=15)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "无法枚举游戏进程")
    rows = json.loads(result.stdout.lstrip("\ufeff"))
    if not isinstance(rows, list) or any(
        not isinstance(r, dict) or not isinstance(r.get("pid"), int) or r["pid"] <= 0
        or not isinstance(r.get("path"), str) for r in rows
    ):
        raise ValueError("游戏进程列表格式异常")
    return rows


def probe_indexes(rows, config):
    indexes = []
    for i, name in enumerate(live.NAMES):
        matches = [r["index"] for r in rows if r["path"].casefold() == config[name].casefold()
                   and r["type"] == ("mouse" if i % 2 else "keyboard")]
        if len(matches) != 1:
            raise ValueError(ROLES[i] + " 已拔出或枚举结果不唯一，请重新配置")
        indexes.append(matches[0])
    live.choose(rows, indexes)
    return indexes


def identified_path(text, kind, selected, current_rows):
    """Validate the native sample and bind by stable device path, not enumeration index."""
    data = json.loads(text)
    if not isinstance(data, dict) or data.get("version") != 1 or data.get("type") != kind:
        raise ValueError("设备识别结果格式异常")
    if data.get("registrations_removed") is not True:
        raise ValueError("设备识别未正常结束，请重开向导")
    status = data.get("status")
    messages = {
        "timeout": "未识别到有效操作。键盘请连续按松 W 至少两次；鼠标请来回移动。",
        "ambiguous": "检测到多个设备同时操作；只操作当前提示的设备后重试。",
        "devices_changed": "识别期间设备连接发生变化，请保持设备连接后重试。",
        "input_error": "读取设备输入失败，请重试。",
        "cleanup_failed": "设备识别未正常结束，请重开向导。",
    }
    if status != "selected":
        raise ValueError(messages.get(status, "未知设备识别状态"))
    rows = data.get("devices")
    if not isinstance(rows, list):
        raise ValueError("设备识别计数异常")
    candidates, seen = [], set()
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("path"), str):
            raise ValueError("设备路径异常")
        for field in ("taps", "motions", "distance"):
            if type(row.get(field)) is not int or row[field] < 0:
                raise ValueError("设备识别计数异常")
        key = row["path"].casefold()
        if key in seen:
            raise ValueError("设备识别路径重复")
        seen.add(key)
        qualified = row["taps"] >= 2 if kind == "keyboard" else row["motions"] >= 4 and row["distance"] >= 60
        if type(row.get("qualified")) is not bool or row["qualified"] != qualified:
            raise ValueError("设备识别判据不一致")
        if qualified:
            candidates.append(row["path"])
    if len(candidates) != 1:
        raise ValueError("没有唯一可用设备，请只操作当前提示的设备")
    path = candidates[0]
    if path.casefold() in {p.casefold() for p in selected.values()}:
        raise ValueError("这台设备已经分配给 P1／之前的角色，请操作另一台设备。")
    if sum(r["path"].casefold() == path.casefold() and r["type"] == kind for r in current_rows) != 1:
        raise ValueError("刚识别的设备已断开或类型不匹配，请重试")
    return path


def clear_console_input():
    # Raw Input observes normal console typing too. Do not let W presses
    # become answers to the next prompt, even when the probe failed.
    if os.name == "nt":
        import msvcrt
        while msvcrt.kbhit():
            msvcrt.getwch()


class Wizard:
    def __init__(self, game, seconds, *, journal=None, read=input):
        self.game, self.seconds = game, seconds
        self.log = journal or Journal()
        self.read = read
        self.client = None

    def connect(self):
        if self.client and self.client.lease.alive():
            return self.client
        verify_tools()
        rows = discover_processes()
        if not rows:
            raise RuntimeError("没有找到游戏。请从 Steam 正常启动，进入本地游玩的玩家加入页后再选 3。")
        for i, row in enumerate(rows, 1):
            print(f"{i}. PID={row['pid']}  {row['path'] or '路径暂不可读'}")
        index = 0 if len(rows) == 1 else int(self.read("选择进程序号（不是 PID）：")) - 1
        if not 0 <= index < len(rows):
            raise ValueError("序号不在列表内")
        lease = ProcessLease(rows[index]["pid"])
        try:
            # Preflight uses the selected process's actual installation, not a stale default path.
            if tuple(x.casefold() for x in lease.path.parent.parts[-3:]) != ("split", "binaries", "win64"):
                raise ValueError("游戏路径结构不匹配")
            game = lease.path.parents[3]
            if live.sha(lease.path) != live.EXPECTED:
                raise ValueError("游戏版本与当前适配版本不一致，不能安装")
            self.log.record("target", {"pid": lease.pid, "exe": str(lease.path), "sha256": live.EXPECTED})
        except BaseException:
            lease.close()
            raise
        try:
            client = Client(lease, self.log, root=ROOT)
        except BaseException:
            lease.close()
            raise
        if self.client:
            self.client.lease.close()
        self.client = client
        self.game = game
        print(f"选中 PID={lease.pid}。游戏目录：{game}")
        return self.client

    def get_client(self):
        # Only initial explicit live menu actions may select a process. If an old
        # target exited, recovery actions must not silently select a replacement.
        if self.client:
            self.client.lease.require_alive()
            return self.client
        return self.connect()

    def configure(self):
        if self.client and self.client.lease.alive() and self.client.touched:
            raise RuntimeError("本进程已访问宿主。设备配置在 Install 时固定，请退出游戏后重新配置。")
        verify_tools()
        print("\n按提示操作两套实体键鼠即可识别，无需选择编号。")
        print("顺序：P1 键盘 → P1 鼠标 → P2 键盘 → P2 鼠标。每一步只操作指定设备。")
        config = {}
        for role, name in enumerate(live.NAMES):
            kind = "mouse" if role % 2 else "keyboard"
            action = "来回移动鼠标（不要点击）" if role % 2 else "连续按下并松开 W 至少两次"
            while True:
                choice = self.read(f"\n准备识别 {ROLES[role]}：{action}。\n"
                                   "按回车开始，输入 Q 回主菜单：").strip().lower()
                if choice == "q":
                    print("已取消，原设备配置保持不变。")
                    return
                if choice:
                    print("准备好后按回车；取消输入 Q。")
                    continue
                print(f"现在请仅操作 {ROLES[role]}：{action}，采集 6 秒……", flush=True)
                try:
                    try:
                        output = live.run([ROOT / "build/sf_input_probe.exe", "--identify", kind, 6])
                    finally:
                        clear_console_input()
                    self.log.record("device_identification", {"role": ROLES[role], "sample": output})
                    path = identified_path(output, kind, config, live.devices())
                except (ValueError, RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
                    self.log.record("device_identification_error", {"role": ROLES[role], "error": str(exc)})
                    print("未绑定：" + str(exc))
                    continue
                config[name] = path
                print(f"已识别 {ROLES[role]}。请停止操作并松开按键。")
                break
        # Re-resolve all four paths after sampling so removal of an earlier
        # device cannot save a partially usable configuration.
        probe_indexes(live.devices(), config)
        packet = live.encode([config[name] for name in live.NAMES])
        folder = ROOT / "config"
        folder.mkdir(exist_ok=True)
        # JSON is authoritative; preflight always regenerates the binary.
        atomic_json(folder / "devices.json", config)
        atomic_write(folder / "devices.bin", packet)
        self.log.record("devices", config)
        print("两套键鼠已自动识别并保存。之后设备不变可直接使用 2。")

    def install(self):
        client = self.connect()
        try:
            data = client.status()
        except ControlError as exc:
            if not exc.not_installed:
                raise
        else:
            if data["state"] == 5:
                raise RuntimeError("本进程已经 Detach；请正常退出游戏并重启，再选 3。")
            if data["state"] in (0, 6):
                raise RuntimeError("宿主未正确安装或处于故障状态；请保留日志，正常退出游戏后重试。")
            print("宿主已存在，未重复安装。请按当前阶段选择 4 / 5 / 6。")
            return
        packet = live.preflight(self.game)
        self.log.record("preflight", {"game": str(self.game), "devices": json.loads(
            (ROOT / "config/devices.json").read_text(encoding="utf8")), "artifacts": verify_tools()})
        client.call("install", packet)
        client.wait("install", 5)

    def menu_action(self, command):
        client = self.get_client()
        data = client.status()
        if data["state"] != 1 or data["menu_pending"]:
            raise RuntimeError("需要 state=1 且没有待处理菜单命令；先选 8 停止或 7 查看状态。")
        print("现在返回游戏：" + ("停留在本地玩家加入页；空席位会先加入主玩家，已有玩家会保留。如有登录弹窗正常完成。"
                                 if command == "join" else "停留在选角页，将两位玩家设为 Mio / Zoe 并准备。"),
              flush=True)
        client.call(command)
        client.wait(command, 65)

    def play(self):
        client = self.get_client()
        data = client.status()
        if data["state"] != 1 or data["menu_pending"]:
            raise RuntimeError("请先选 8 停止当前操作，确认 state=1 后再开始。")
        print(f"\n即将开始：15 秒内返回游戏前台，关闭菜单／暂停，松开所有按键和鼠标按钮。\n"
              f"进入运行状态后采样 {self.seconds} 秒，然后自动请求停止。随时按 F8 提前停止。\n"
              "测试时：依次仅 P1、仅 P2、双方同时移动与转视角，观察是否互相影响。\n"
              "测试期间向导持续记录；F8 停止后切回此窗口查看结果。", flush=True)
        try:
            client.call("start")
            outcome = client.wait("start", 20)
        except BaseException:
            self.stop_after_error(client)
            raise
        if outcome != "success":
            client.stop()
            return
        self.monitor_play(client)
        print("请选 R 记录画面观察结果。包数增加只证明收到输入，不能代替角色行为验证。")

    def stop_after_error(self, client):
        try:
            if client.lease.alive():
                client.stop()
        except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as exc:
            self.log.record("cleanup_error", str(exc))
            print("未确认停止，请按 F8 或正常退出游戏：" + str(exc), flush=True)

    def monitor_play(self, client, *, now=time.monotonic, sleep=time.sleep):
        deadline = now() + self.seconds
        stopped = False
        try:
            while now() < deadline:
                if not client.polling_allowed:
                    raise ControlError("自动采样已暂停，请正常退出游戏", uncertain=True)
                sleep(min(1, max(0, deadline - now())))
                if now() >= deadline:
                    break
                data = client.status(automatic=True)
                if data["state"] != 3:
                    print("输入接管已离开运行状态。")
                    stopped = data["state"] in (1, 5) and not data["menu_pending"] and not client.uncertain
                    return
            print("本轮计时结束，正在停止输入接管。", flush=True)
        finally:
            if not stopped:
                self.stop_after_error(client)

    def detach(self):
        client = self.get_client()
        print("撤销后重新安装需要重启游戏。正常测试可用 8 停止、6 再启动。", flush=True)
        client.detach()

    def record_results(self):
        print("\n填写画面和设备的实际观察：p=通过 f=失败 s=跳过，回车保留原记录。")
        for name in CHECKLIST:
            old = self.log.results.get(name, {}).get("result", "未测")
            while True:
                value = self.read(f"{name} [{old}]：").strip().lower()
                if not value or value in ("p", "f", "s"):
                    break
                print("请输入 p、f、s 或回车。")
            if value:
                result = {"p": "通过", "f": "失败", "s": "跳过"}[value]
                note = self.read("现象／备注（可留空）：").strip() if value == "f" else ""
                self.log.results[name] = {"result": result, "note": note}
                self.log.save_results()
        print(("已保存：" if self.log.save_results() else "结果尚未保存，请恢复文件写入后重试：") + str(self.log.folder / "results.json"))

    def shutdown(self):
        client = self.client
        if not client:
            return
        try:
            if client.touched and client.lease.alive():
                outcome = client.stop()
                self.log.record("exit", {"stop": outcome})
                if outcome != "success":
                    print("退出时停止尚未完整确认；之前结果未知的激活不会重复提交。请正常退出游戏。")
        except (RuntimeError, ValueError, OSError, subprocess.TimeoutExpired) as exc:
            self.log.record("exit_error", str(exc))
            print("未确认停止：" + str(exc) + "\n请按 F8 或正常退出游戏。")
        finally:
            client.lease.close()

    def run(self):
        print("\n《双影奇境》纯双键鼠实测向导\n"
              "无需手柄。先配设备，再手动启动游戏；打开向导本身不安装宿主。\n"
              "菜单由普通键盘操作；两套输入分离从第 6 项开始。\n"
              "3 会向游戏进程加载观察模块；4 / 5 调用原生加入／准备流程。\n"
              "本次日志：" + str(self.log.folder))
        try:
            while True:
                print("\n1 操作设备并自动识别      2 离线检查文件和设备\n"
                      "3 连接游戏并安装观察模块    4 加入 P2（玩家加入页）\n"
                      "5 选角并准备（选角页）      6 开始双键鼠玩法测试\n"
                      "7 查看状态                 8 停止／恢复原生输入\n"
                      "9 撤销 Hook（下次需重启）   R 记录测试结果\n"
                      "L 打开本次日志目录          Q 停止并退出")
                try:
                    choice = self.read("选择：").strip().lower()
                    self.log.record("selection", choice)
                    if choice == "q":
                        break
                    if choice == "1":
                        self.configure()
                    elif choice == "2":
                        packet = live.preflight(self.game)
                        self.log.record("preflight", {"game": str(self.game), "packet": str(packet),
                                                      "artifacts": verify_tools()})
                        print("离线检查通过；尚未证明游戏内可用。")
                    elif choice == "3":
                        self.install()
                    elif choice in ("4", "5"):
                        self.menu_action("join" if choice == "4" else "ready")
                    elif choice == "6":
                        self.play()
                    elif choice == "7":
                        client = self.get_client()
                        client.last_summary = None
                        client.status()
                    elif choice == "8":
                        self.get_client().stop()
                    elif choice == "9":
                        self.detach()
                    elif choice == "r":
                        self.record_results()
                    elif choice == "l":
                        os.startfile(self.log.folder)
                    else:
                        print("请输入菜单中的编号或字母。")
                except (ValueError, RuntimeError, OSError, KeyError, subprocess.TimeoutExpired) as exc:
                    self.log.record("error", {"type": type(exc).__name__, "message": str(exc)})
                    print("\n操作未完成：" + str(exc))
                    if isinstance(exc, ControlError) and exc.not_installed:
                        print("请先选 3 安装观察模块。")
                    print("如已开始输入接管，可按 F8 或选 8 停止。" + ("日志写入失败，请记录屏幕错误。" if self.log.failure else "诊断已保存。"))
        except (KeyboardInterrupt, EOFError):
            print("\n正在结束向导……")
        finally:
            self.shutdown()
            print("本次日志和测试记录：" + str(self.log.folder))


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, default=DEFAULT_GAME, help="离线检查的游戏安装目录")
    parser.add_argument("--seconds", type=int, default=90, help="玩法采样时长 10..600 秒，默认 90")
    parser.add_argument("--check", action="store_true", help="仅检查 Python 和工具完整性；不枚举游戏进程")
    args = parser.parse_args()
    if not 10 <= args.seconds <= 600:
        parser.error("--seconds must be 10..600")
    if args.check:
        print(json.dumps({"ok": True, "python": sys.version, "artifacts": verify_tools(),
                          "live_process_access": False}, ensure_ascii=False, indent=2))
        return
    if not sys.stdin.isatty():
        parser.error("请在交互终端运行，或双击 Start-Live-Test.cmd；脚本检查使用 --check。")
    if os.name != "nt":
        parser.error("实机测试需要 Windows")
    Wizard(args.game, args.seconds).run()


if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError, OSError, subprocess.TimeoutExpired) as error:
        print("无法启动：" + str(error), file=sys.stderr)
        sys.exit(1)
