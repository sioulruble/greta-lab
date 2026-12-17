import pytest

from greta_lab.events import AgentSpeech, LLMResponse, UserSpeechStopped
from greta_lab.latency import ReplyLatency, describe


def speech(t: float, state: str) -> AgentSpeech:
    return AgentSpeech(t=t, state=state, request_id="gc-1", text="Bonjour !")


def reply(latency: ReplyLatency, events: list) -> list:
    return [stages for e in events if (stages := latency.update(e))]


def test_stages_of_a_reply() -> None:
    events = [
        UserSpeechStopped(t=2.1),
        LLMResponse(t=2.8, text="Bonjour !", t_first_text=2.6),
        speech(2.8, "sent"),
        speech(3.5, "start"),
        speech(5.0, "end"),
    ]
    (stages,) = reply(ReplyLatency(), events)
    expected = {"total": 1.4, "llm": 0.5, "wait": 0.2, "greta": 0.7}
    assert stages == pytest.approx(expected)
    assert describe(stages) == "1.40 s = LLM 0.50 + wait 0.20 + Greta 0.70"


def test_slow_llm_has_no_llm_stage() -> None:
    events = [
        UserSpeechStopped(t=2.0),
        speech(2.5, "sent"),
        speech(3.0, "start"),
        LLMResponse(t=3.2, text="Bonjour !", t_first_text=2.4),
    ]
    (stages,) = reply(ReplyLatency(), events)
    assert stages == pytest.approx({"total": 1.0, "greta": 0.5})


def test_one_latency_per_user_turn() -> None:
    events = [UserSpeechStopped(t=1.0), speech(1.2, "sent"), speech(1.5, "start")]
    later = [speech(3.0, "sent"), speech(3.4, "start")]
    assert len(reply(ReplyLatency(), events + later)) == 1
