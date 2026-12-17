"""Print a session log as a timeline (the latest session by default).

uv run python tools/show_session.py [sessions/<date-time>]
"""

import sys
from pathlib import Path

from greta_lab.events import read_events


def main() -> None:
    sys.stdout.reconfigure(errors="replace")
    directory = Path(sys.argv[1]) if len(sys.argv) > 1 else latest_session()
    print(directory)
    for e in read_events(directory / "events.jsonl"):
        if e.kind == "transcript" and not e.final:
            continue
        detail = getattr(e, "state", "") or ""
        text = getattr(e, "text", "")
        print(f"{e.t:8.2f}  {e.kind:<20} {detail:<8} {text}")


def latest_session(root: Path = Path("sessions")) -> Path:
    sessions = sorted(p for p in root.glob("*") if (p / "events.jsonl").exists())
    if not sessions:
        sys.exit(f"no session in {root}/")
    return sessions[-1]


if __name__ == "__main__":
    main()
