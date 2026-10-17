"""Summarize one GUI JSONL log without opening or controlling the game."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path


def load(path):
    events = []
    for line, text in enumerate(path.read_text(encoding="utf8").splitlines(), 1):
        if not text.strip():
            continue
        row = json.loads(text)
        row["line"] = line
        events.append(row)
    return events


def analyze(path):
    events = load(path)
    statuses = [row for row in events if row.get("kind") == "status"]
    transitions, previous = [], None
    for row in statuses:
        data = row["data"]
        if previous is not None and previous["state"] == 3 and data["state"] != 3:
            future = [item for item in events if item["line"] > row["line"]]
            start = next((item for item in future if item.get("kind") == "command" and
                          item["data"].get("command") == "start"), None)
            running = next((item for item in statuses if item["line"] > row["line"] and
                            item["data"]["state"] == 3), None)
            transitions.append({
                "line": row["line"], "time": row["time"], "state": data["state"],
                "error": data["error"], "detail": data["detail"], "frame": data["frame"],
                "packets": data["packets"],
                "next_start_seconds": None if start is None else round(start["time"] - row["time"], 3),
                "next_running_seconds": None if running is None else round(running["time"] - row["time"], 3),
            })
        previous = data
    commands = [row for row in events if row.get("kind") == "command" and
                row["data"].get("command") != "status-json"]
    gate = [row for row in transitions if row["error"] == 0 and
            row["detail"].startswith("Waiting for two ready local players")]
    return {
        "created_utc": datetime.now(timezone.utc).isoformat(), "source": str(path.resolve()),
        "scope": "offline GUI JSONL state-transition analysis; no game access",
        "event_count": len(events), "status_count": len(statuses),
        "non_status_commands": [{"line": row["line"], "time": row["time"],
                                 "command": row["data"]["command"]} for row in commands],
        "running_outage_count": len(transitions), "clean_gate_outage_count": len(gate),
        "reserved_key_outage_count": sum(row["detail"] == "reserved UI key stop" for row in transitions),
        "transitions": transitions,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("log", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    report = analyze(args.log)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(json.dumps({key: report[key] for key in ("event_count", "status_count",
          "running_outage_count", "clean_gate_outage_count", "reserved_key_outage_count")},
          ensure_ascii=False))


if __name__ == "__main__":
    main()
