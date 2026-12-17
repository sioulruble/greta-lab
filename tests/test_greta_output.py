from fake_greta import SPEECH_S, FakeGreta, response
from pipecat.frames.frames import (
    BotStartedSpeakingFrame,
    BotStoppedSpeakingFrame,
    InterruptionFrame,
    LLMFullResponseEndFrame,
    LLMFullResponseStartFrame,
    TextFrame,
)
from pipecat.pipeline.pipeline import Pipeline
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (
    LLMContextAggregatorPair,
)
from pipecat.tests.utils import SleepFrame, run_test

from greta_lab.greta.output import GretaOutput, GretaSpeechFrame


def without_reports(frames: list) -> list:
    return [f for f in frames if type(f) is not GretaSpeechFrame]


async def test_sentences_in_order_one_at_a_time() -> None:
    greta = FakeGreta()
    down, _ = await run_test(
        GretaOutput(greta, language="fr"),
        frames_to_send=response("Bonjour. Je m'appelle", " Camille. Et vous ?"),
        expected_up_frames=[BotStartedSpeakingFrame, BotStoppedSpeakingFrame],
    )
    assert [type(f) for f in without_reports(down)] == [
        LLMFullResponseStartFrame,
        BotStartedSpeakingFrame,
        TextFrame,
        TextFrame,
        TextFrame,
        BotStoppedSpeakingFrame,
        LLMFullResponseEndFrame,
    ]
    states = [f.state for f in down if type(f) is GretaSpeechFrame]
    assert states == ["sent", "start", "end"] * 3
    texts = [f.text for f in down if type(f) is TextFrame]
    assert texts == ["Bonjour.", "Je m'appelle Camille.", "Et vous ?"]
    assert all(text in fml for text, fml in zip(texts, greta.spoken, strict=True))


async def test_interruption_stops_greta_and_clears_queue() -> None:
    greta = FakeGreta()
    down, _ = await run_test(
        GretaOutput(greta, language="fr"),
        frames_to_send=[
            *response("Un. Deux. Trois. Quatre."),
            SleepFrame(SPEECH_S / 2),
            InterruptionFrame(),
            SleepFrame(SPEECH_S * 4),
        ],
    )
    assert greta.stops == 1
    assert len(greta.spoken) == 1
    assert [f.text for f in down if type(f) is TextFrame] == ["Un."]
    assert type(without_reports(down)[-1]) is BotStoppedSpeakingFrame
    states = [f.state for f in down if type(f) is GretaSpeechFrame]
    assert states == ["sent", "start", "stopped"]


async def assistant_messages(frames: list) -> list[str]:
    context = LLMContext()
    pipeline = Pipeline(
        [
            GretaOutput(FakeGreta(), language="fr"),
            LLMContextAggregatorPair(context).assistant(),
        ]
    )
    await run_test(pipeline, frames_to_send=frames)
    return [m["content"] for m in context.get_messages() if m["role"] == "assistant"]


async def test_context_holds_the_reply() -> None:
    messages = await assistant_messages(response("Bonjour. Je suis Camille."))
    assert messages == ["Bonjour. Je suis Camille."]


async def test_context_holds_only_started_sentences_after_interruption() -> None:
    frames = [
        *response("Un. Deux. Trois."),
        SleepFrame(SPEECH_S * 1.5),
        InterruptionFrame(),
        SleepFrame(SPEECH_S),
    ]
    assert await assistant_messages(frames) == ["Un. Deux."]
