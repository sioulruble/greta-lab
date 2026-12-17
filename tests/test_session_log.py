import json
from pathlib import Path

from fake_greta import SPEECH_S, FakeGreta, response
from pipecat.frames.frames import (
    InterimTranscriptionFrame,
    InterruptionFrame,
    TranscriptionFrame,
    UserStartedSpeakingFrame,
    UserStoppedSpeakingFrame,
)
from pipecat.tests.utils import SleepFrame, run_test

from greta_lab.clock import Clock
from greta_lab.config import Config, LLMConfig, STTConfig
from greta_lab.events import read_events
from greta_lab.greta.output import GretaOutput
from greta_lab.observers.session_log import SessionLog


async def run_session(tmp_path: Path, frames: list) -> Path:
    prompt = tmp_path / "prompt.md"
    prompt.write_text("Tu es Camille.", encoding="utf-8")
    config = Config(
        stt=STTConfig(provider="deepgram"),
        llm=LLMConfig(provider="groq", model="m", system_prompt=prompt),
    )
    directory = tmp_path / "session"
    log = SessionLog(directory, config, Clock())
    await run_test(
        GretaOutput(FakeGreta(), language="fr"), frames_to_send=frames, observers=[log]
    )
    log.close()
    return directory


def user_turn(text: str) -> list:
    return [
        UserStartedSpeakingFrame(),
        InterimTranscriptionFrame(text[:5], "user", "t"),
        TranscriptionFrame(text, "user", "t"),
        UserStoppedSpeakingFrame(),
    ]


async def test_log_reconstructs_the_conversation(tmp_path: Path) -> None:
    frames = [*user_turn("Bonjour Camille."), *response("Bonjour. ", "Ça va ?")]
    directory = await run_session(tmp_path, frames)
    events = read_events(directory / "events.jsonl")

    assert [e.kind for e in events][:5] == [
        "config_loaded",
        "user_speech_started",
        "transcript",
        "transcript",
        "user_speech_stopped",
    ]
    assert [e.text for e in events if e.kind == "transcript" and e.final] == [
        "Bonjour Camille."
    ]
    assert [e.text for e in events if e.kind == "llm_response"] == ["Bonjour. Ça va ?"]
    speech = [(e.state, e.text) for e in events if e.kind == "agent_speech"]
    assert speech == [
        ("sent", "Bonjour. Ça va ?"),
        ("start", "Bonjour. Ça va ?"),
        ("end", "Bonjour. Ça va ?"),
    ]
    times = [e.t for e in events]
    assert times == sorted(times)

    session = json.loads((directory / "session.json").read_text("utf-8"))
    assert session["config"]["llm"]["provider"] == "groq"
    assert "pipecat-ai" in session["versions"]


async def test_interruption_only_when_camille_speaks(tmp_path: Path) -> None:
    frames = [InterruptionFrame(), *user_turn("Bonjour."), *response("Salut.")]
    events = read_events(await run_session(tmp_path, frames) / "events.jsonl")
    assert "interruption" not in [e.kind for e in events]


async def test_log_records_the_interruption(tmp_path: Path) -> None:
    frames = [
        *response("Il fait beau. ", "Le ciel est bleu. ", "On sort ?"),
        SleepFrame(SPEECH_S / 2),
        InterruptionFrame(),
        SleepFrame(SPEECH_S),
    ]
    events = read_events(await run_session(tmp_path, frames) / "events.jsonl")
    kinds = [(e.kind, getattr(e, "state", None)) for e in events]
    assert kinds[-2:] == [("interruption", None), ("agent_speech", "stopped")]
