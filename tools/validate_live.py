"""Local validation CLI. No game launch or live operation without --live --pid."""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from steam_paths import default_game_root
from write_bindings import encode
from live_support import (Client, EventJournal, ProcessLease, EXPECTED, atomic_json,
                          atomic_write, run_process, sha, verify_tools)

ROOT = Path(__file__).resolve().parents[1]
NAMES = ["keyboard0", "mouse0", "keyboard1", "mouse1"]


def run(args):
    result = run_process(args, timeout=20)
    if result.returncode:
        raise RuntimeError((result.stderr or result.stdout).strip() or f"exit {result.returncode}")
    return result.stdout


def devices():
    rows = json.loads(run([ROOT / "build/sf_input_probe.exe", "--json"]))
    if not isinstance(rows, list):
        raise ValueError("invalid enumeration")
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"index", "type", "path"} or row["type"] not in ("keyboard", "mouse"):
            raise ValueError("invalid enumeration")
    return rows


def choose(rows, indexes):
    if len(indexes) != 4 or len(set(indexes)) != 4:
        raise ValueError("Choose four distinct device indexes")
    by_index = {r["index"]: r for r in rows}
    result = {}
    for i, (name, index) in enumerate(zip(NAMES, indexes)):
        row = by_index.get(index)
        if not row or row["type"] != ("mouse" if i % 2 else "keyboard"):
            raise ValueError(f"{name}: wrong device type/index")
        result[name] = row["path"]
    encode(list(result.values()))
    return result


def bindings():
    obj = json.loads((ROOT / "config/devices.json").read_text(encoding="utf8"))
    paths = [obj[k] for k in NAMES]
    packet = encode(paths)
    rows = devices()
    for i, path in enumerate(paths):
        if sum(r["path"].casefold() == path.casefold() and r["type"] == ("mouse" if i % 2 else "keyboard")
               for r in rows) != 1:
            raise ValueError(f"{NAMES[i]} is missing or ambiguous; configure again")
    target = ROOT / "config/devices.bin"
    atomic_write(target, packet)
    return target


def preflight(game):
    verify_tools(ROOT)
    if sha(game / "Split/Binaries/Win64/SplitFiction.exe") != EXPECTED:
        raise ValueError("Unsupported game EXE")
    return bindings()


def execute_live(args, client, *, check=preflight):
    """Single-command frontend using the same protection as the interactive wizard."""
    command = args.command
    if command == "status":
        client.status()
        return
    if command == "stop":
        result = client.stop(args.seconds)
    elif command == "detach":
        result = client.detach(args.seconds)
    else:
        packet = None
        if command == "install":
            # Install must never overwrite a previously initialized session.
            loaded = client.lease.runtime_path()
            if loaded is not None:
                raise RuntimeError("宿主已存在，请查看状态；结束后须重启游戏")
            packet = check(args.game)
        elif command == "start":
            bindings()
        try:
            client.call(command, *([packet] if packet is not None else []))
            if command in ("join", "ready", "start"):
                print("请返回游戏窗口。Start 松开全部按键；Join 留在加入页；Ready 留在选角页。", flush=True)
            result = client.wait(command, args.seconds)
        except BaseException:
            if command == "start":
                try:
                    client.stop()
                except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as exc:
                    client.journal.record("cleanup_error", str(exc))
                    print("未确认停止，请正常退出游戏：" + str(exc), file=sys.stderr)
            raise
        if result != "success" and command == "start":
            client.stop()
    if result != "success":
        raise RuntimeError(f"{command} 尚未确认完成：{result}，请查看日志或正常退出游戏")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["devices", "configure", "preflight", "install", "join", "ready",
                                           "start", "stop", "detach", "status"])
    parser.add_argument("--indices", nargs=4, type=int, metavar=("K0", "M0", "K1", "M1"))
    parser.add_argument("--pid", type=int)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--game", type=Path, default=default_game_root())
    parser.add_argument("--seconds", type=int, default=20, help="等待命令回读秒数；不是玩法自动停止时长")
    args = parser.parse_args()
    if not 1 <= args.seconds <= 120:
        raise ValueError("--seconds must be 1..120")
    if args.command in ("devices", "configure"):
        rows = devices()
        for row in rows:
            print(f"{row['index']:2d} {row['type']:8s} {row['path']}")
        if args.command == "devices":
            return
        indexes = args.indices
        if indexes is None:
            print("顺序：P1 键盘、P1 鼠标、P2 键盘、P2 鼠标。")
            indexes = [int(input(name + " index: ")) for name in NAMES]
        obj = choose(rows, indexes)
        dest = ROOT / "config"
        atomic_json(dest / "devices.json", obj)
        atomic_write(dest / "devices.bin", encode(list(obj.values())))
        print("配置已保存：" + str(dest / "devices.json"))
        return
    if args.command == "preflight":
        print("离线检查通过：" + str(preflight(args.game)))
        return
    if not args.live or not args.pid or args.pid < 1:
        raise ValueError("Live commands require --live --pid PID")
    journal = EventJournal(ROOT, "cli")
    journal.record("session", {"python": sys.version, "command": args.command, "pid": args.pid})
    lease = ProcessLease(args.pid)
    try:
        client = Client(lease, journal, root=ROOT)
        # The selected process path is authoritative for Install preflight.
        if args.command == "install":
            if tuple(x.casefold() for x in lease.path.parent.parts[-3:]) != ("split", "binaries", "win64"):
                raise ValueError("游戏路径结构不匹配")
            args.game = lease.path.parents[3]
        execute_live(args, client)
    finally:
        lease.close()
        print(("日志写入失败：" if journal.failure else "诊断日志：") + str(journal.folder))


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf8", errors="replace")
    try:
        main()
    except (ValueError, RuntimeError, OSError, KeyError, subprocess.SubprocessError) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
