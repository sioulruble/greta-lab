import sys
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, TypeAdapter


class Event(BaseModel):
    t: float
    t_source: float | None = None


class ConfigLoaded(Event):
    kind: Literal["config_loaded"] = "config_loaded"
    config: dict[str, Any]


class UserSpeechStarted(Event):
    kind: Literal["user_speech_started"] = "user_speech_started"


class UserSpeechStopped(Event):
    kind: Literal["user_speech_stopped"] = "user_speech_stopped"


class Transcript(Event):
    kind: Literal["transcript"] = "transcript"
    text: str
    final: bool


class LLMResponse(Event):
    kind: Literal["llm_response"] = "llm_response"
    text: str
    t_first_text: float


class AgentSpeech(Event):
    kind: Literal["agent_speech"] = "agent_speech"
    state: Literal["sent", "start", "end", "stopped"]
    request_id: str
    text: str


class Interruption(Event):
    kind: Literal["interruption"] = "interruption"


AnyEvent = Annotated[
    ConfigLoaded
    | UserSpeechStarted
    | UserSpeechStopped
    | Transcript
    | LLMResponse
    | AgentSpeech
    | Interruption,
    Field(discriminator="kind"),
]
_any_event = TypeAdapter(AnyEvent)


def read_events(path: Path) -> list[AnyEvent]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [_any_event.validate_json(line) for line in lines if line]


def latest_session(root: Path = Path("sessions")) -> Path:
    sessions = sorted(p for p in root.glob("*") if (p / "events.jsonl").exists())
    if not sessions:
        sys.exit(f"no session in {root}/")
    return sessions[-1]
