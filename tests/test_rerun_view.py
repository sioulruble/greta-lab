from greta_lab.events import (
    AgentSpeech,
    LLMResponse,
    Transcript,
    UserSpeechStarted,
    UserSpeechStopped,
)
from greta_lab.observers.rerun_view import STEP, RerunView


class FakeRecording:
    def __init__(self) -> None:
        self.t = 0.0
        self.logged: list[tuple[float, str, object]] = []

    def set_time(self, timeline: str, duration: float) -> None:
        self.t = duration

    def log(self, path: str, archetype: object, static: bool = False) -> None:
        if not static:
            self.logged.append((self.t, path, archetype))

    def send_blueprint(self, blueprint: object) -> None:
        pass


def value(scalars: object) -> float:
    return scalars.as_component_batches()[0].as_arrow_array()[0].as_py()


def speech(t: float, state: str) -> AgentSpeech:
    return AgentSpeech(t=t, state=state, request_id="gc-1", text="Bonjour !")


def test_turns_and_reply_time() -> None:
    recording = FakeRecording()
    view = RerunView(recording)
    for event in [
        UserSpeechStarted(t=1.0),
        Transcript(t=2.0, text="Salut", final=True),
        UserSpeechStopped(t=2.1),
        LLMResponse(t=2.8, text="Bonjour !", t_first_text=2.6),
        speech(2.8, "sent"),
        speech(3.5, "start"),
        speech(5.0, "end"),
    ]:
        view.log(event)
    lanes: dict[str, list[tuple[float, float]]] = {}
    for t, path, archetype in recording.logged:
        if path.startswith("timeline/"):
            point = (round(t, 6), round(value(archetype), 6))
            lanes.setdefault(path.removeprefix("timeline/"), []).append(point)
    up = STEP
    assert lanes == (
        {
            "you": [(0.0, 5), (1.0, 5 + up), (2.1, 5)],
            "llm": [(0.0, 4), (2.1, 4 + up), (2.6, 4)],
            "wait": [(0.0, 3), (2.6, 3 + up), (2.8, 3)],
            "greta": [(0.0, 2), (2.8, 2 + up), (3.5, 2)],
            "camille": [(0.0, 1), (3.5, 1 + up), (5.0, 1)],
        }
    )
    texts = [
        value(a) for _, path, a in recording.logged if path == "conversation/camille"
    ]
    assert texts == ["Bonjour !   (1.40 s = LLM 0.50 + wait 0.20 + Greta 0.70)"]
