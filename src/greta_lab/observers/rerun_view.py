"""Show a session in Rerun, live or from its events.jsonl (viewing only).

uv run greta-lab-view [sessions/<date-time>]    the latest session by default
"""

import sys
from pathlib import Path

import rerun as rr
import rerun.blueprint as rrb

from greta_lab.events import (
    AgentSpeech,
    AnyEvent,
    Interruption,
    LLMResponse,
    Transcript,
    UserSpeechStarted,
    UserSpeechStopped,
    latest_session,
    read_events,
)
from greta_lab.latency import ReplyLatency, describe

TIMELINE = "session"

# One lane per stage of a turn, top to bottom, each at its own height so that
# the steps never overlap: lane -> (height, name, color).
LANES = {
    "you": (5, "You speak", [80, 160, 255]),
    "llm": (4, "LLM writes", [120, 200, 120]),
    "wait": (3, "Wait for the whole reply", [200, 200, 80]),
    "greta": (2, "Greta prepares", [200, 120, 255]),
    "camille": (1, "Camille speaks", [255, 140, 60]),
}
STEP = 0.6

BLUEPRINT = rrb.Blueprint(
    rrb.Vertical(
        rrb.TimeSeriesView(origin="timeline", name="Turns, stage by stage"),
        rrb.TextLogView(origin="conversation", name="Conversation"),
    ),
    collapse_panels=True,
)


class RerunView:
    def __init__(self, recording: rr.RecordingStream) -> None:
        self._rec = recording
        self._latency = ReplyLatency()
        self._t_user_started: float | None = None
        self._t_user_stopped: float | None = None
        self._t_first_text: float | None = None
        self._t_sent: float | None = None
        self._t_start: float | None = None
        recording.send_blueprint(BLUEPRINT)
        recording.set_time(TIMELINE, duration=0.0)
        for lane, (height, name, color) in LANES.items():
            style = rr.SeriesLines(
                names=name, colors=color, widths=3, interpolation_mode="StepAfter"
            )
            recording.log(f"timeline/{lane}", style, static=True)
            recording.log(f"timeline/{lane}", rr.Scalars(height))

    def log(self, event: AnyEvent) -> None:
        stages = self._latency.update(event)
        match event:
            case UserSpeechStarted():
                self._t_user_started = event.t
            case UserSpeechStopped():
                self._lane("you", self._t_user_started, event.t)
                self._t_user_stopped = event.t
            case Transcript(final=True):
                self._text(event.t, "conversation/you", event.text)
            case LLMResponse():
                self._t_first_text = event.t_first_text
                if self._before(self._t_user_stopped, event.t_first_text):
                    self._lane("llm", self._t_user_stopped, event.t_first_text)
            case AgentSpeech(state="sent"):
                self._t_sent = event.t
                if self._before(self._t_user_stopped, self._t_first_text, event.t):
                    self._lane("wait", self._t_first_text, event.t)
            case AgentSpeech(state="start"):
                self._lane("greta", self._t_sent, event.t)
                self._t_start = event.t
                text = f"{event.text}   ({describe(stages)})" if stages else event.text
                self._text(event.t, "conversation/camille", text)
            case AgentSpeech(state="end" | "stopped"):
                self._lane("camille", self._t_start, event.t)
                self._t_start = None
            case Interruption():
                self._text(
                    event.t, "conversation/interruption", "you interrupt Camille"
                )

    def _lane(self, lane: str, t0: float | None, t1: float) -> None:
        if t0 is None:
            return
        height = LANES[lane][0]
        for t, value in ((t0, height + STEP), (t1, height)):
            self._rec.set_time(TIMELINE, duration=t)
            self._rec.log(f"timeline/{lane}", rr.Scalars(value))

    def _text(self, t: float, path: str, text: str) -> None:
        level = "WARN" if path.endswith("interruption") else "INFO"
        self._rec.set_time(TIMELINE, duration=t)
        self._rec.log(path, rr.TextLog(text, level=level))

    @staticmethod
    def _before(*times: float | None) -> bool:
        """True when every time is known and they come in this order."""
        known = [t for t in times if t is not None]
        return len(known) == len(times) and known == sorted(known)


def spawn_view(name: str) -> RerunView:
    recording = rr.RecordingStream("greta-lab", recording_id=name)
    recording.spawn()
    return RerunView(recording)


def main() -> None:
    directory = Path(sys.argv[1]) if len(sys.argv) > 1 else latest_session()
    view = spawn_view(directory.name)
    for event in read_events(directory / "events.jsonl"):
        view.log(event)
