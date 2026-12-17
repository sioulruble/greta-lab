import json
import platform
from collections.abc import Callable
from datetime import datetime
from importlib.metadata import version
from pathlib import Path

from pipecat.frames.frames import (
    Frame,
    InterimTranscriptionFrame,
    InterruptionFrame,
    LLMFullResponseEndFrame,
    LLMTextFrame,
    TranscriptionFrame,
    UserStartedSpeakingFrame,
    UserStoppedSpeakingFrame,
)
from pipecat.observers.base_observer import BaseObserver, FramePushed
from pipecat.processors.frame_processor import FrameDirection

from greta_lab.clock import Clock
from greta_lab.config import Config
from greta_lab.events import (
    AgentSpeech,
    ConfigLoaded,
    Event,
    Interruption,
    LLMResponse,
    Transcript,
    UserSpeechStarted,
    UserSpeechStopped,
)
from greta_lab.greta.output import GretaSpeechFrame

PACKAGES = ("greta-lab", "greta-client", "pipecat-ai")


def new_session_dir(root: Path = Path("sessions")) -> Path:
    return root / datetime.now().strftime("%Y-%m-%d_%H-%M-%S")


class SessionLog(BaseObserver):
    """Turns pipeline frames into our events, one JSON line each."""

    def __init__(
        self,
        directory: Path,
        config: Config,
        clock: Clock,
        on_event: Callable[[Event], None] | None = None,
    ) -> None:
        super().__init__(observe_every_push=False)
        self._clock = clock
        self._on_event = on_event
        self._response: list[str] = []
        self._t_first_text = 0.0
        self._sentences_in_greta = 0
        directory.mkdir(parents=True)
        config_json = config.model_dump(mode="json")
        session = {
            "started": datetime.now().astimezone().isoformat(),
            "config": config_json,
            "versions": {p: version(p) for p in PACKAGES}
            | {"python": platform.python_version()},
        }
        (directory / "session.json").write_text(json.dumps(session, indent=2), "utf-8")
        self._file = (directory / "events.jsonl").open("w", encoding="utf-8")
        self._write(ConfigLoaded(t=clock.now(), config=config_json))

    async def on_push_frame(self, data: FramePushed) -> None:
        # Frames broadcast both ways come as two copies: keep the downstream one.
        if (
            data.frame.broadcast_sibling_id
            and data.direction == FrameDirection.UPSTREAM
        ):
            return
        self._handle(data.frame, self._clock.now())

    def _handle(self, frame: Frame, t: float) -> None:
        match frame:
            case UserStartedSpeakingFrame():
                self._write(UserSpeechStarted(t=t))
            case UserStoppedSpeakingFrame():
                self._write(UserSpeechStopped(t=t))
            case InterimTranscriptionFrame(text=text):
                self._write(Transcript(t=t, text=text, final=False))
            case TranscriptionFrame(text=text):
                self._write(Transcript(t=t, text=text, final=True))
            case LLMTextFrame(text=text):
                if not self._response:
                    self._t_first_text = t
                self._response.append(text)
            case LLMFullResponseEndFrame():
                self._end_response(t)
            case InterruptionFrame():
                # Pipecat sends one at every user turn: only log those that cut
                # Camille's turn (a reply being written or a sentence in Greta).
                if self._response or self._sentences_in_greta:
                    self._end_response(t)
                    self._write(Interruption(t=t))
            case GretaSpeechFrame():
                if frame.state == "sent":
                    self._sentences_in_greta += 1
                elif frame.state in ("end", "stopped"):
                    self._sentences_in_greta -= 1
                self._write(
                    AgentSpeech(
                        t=t,
                        t_source=frame.t_greta,
                        state=frame.state,
                        request_id=frame.request_id,
                        text=frame.sentence,
                    )
                )

    def _end_response(self, t: float) -> None:
        if self._response:
            text = "".join(self._response).strip()
            self._write(LLMResponse(t=t, text=text, t_first_text=self._t_first_text))
            self._response = []

    def _write(self, event: Event) -> None:
        self._file.write(event.model_dump_json() + "\n")
        self._file.flush()
        if self._on_event:
            self._on_event(event)

    def close(self) -> None:
        self._file.close()
