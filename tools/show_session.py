"""Print a session log as a timeline (the latest session by default).

uv run python tools/show_session.py [sessions/<date-time>]
"""

import sys
from pathlib import Path
from statistics import median

from greta_lab.events import latest_session, read_events
from greta_lab.latency import ReplyLatency, Stages


def main() -> None:
    sys.stdout.reconfigure(errors="replace")
    directory = Path(sys.argv[1]) if len(sys.argv) > 1 else latest_session()
    print(directory)
    latency = ReplyLatency()
    replies = []
    for e in read_events(directory / "events.jsonl"):
        if stages := latency.update(e):
            replies.append((e.t, stages))
        if e.kind == "transcript" and not e.final:
            continue
        detail = getattr(e, "state", "") or ""
        text = getattr(e, "text", "")
        print(f"{e.t:8.2f}  {e.kind:<20} {detail:<8} {text}")
    print_replies(replies)


def print_replies(replies: list[tuple[float, Stages]]) -> None:
    columns = ("total", "llm", "wait", "greta")
    print("\nReply time (s): end of your turn -> Camille's voice")
    print(f"{'at':>8}  " + "".join(f"{c:>7}" for c in columns))
    for t, stages in replies:
        cells = (f"{stages[c]:7.2f}" if c in stages else f"{'-':>7}" for c in columns)
        print(f"{t:8.2f}  " + "".join(cells))
    if replies:
        medians = (
            median([s[c] for _, s in replies if c in s] or [float("nan")])
            for c in columns
        )
        print(f"{'median':>8}  " + "".join(f"{m:7.2f}" for m in medians))


if __name__ == "__main__":
    main()
