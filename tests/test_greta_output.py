import asyncio

from greta_client import SpeechEvent
from pipecat.frames.frames import (
    BotStartedSpeakingFrame,
    BotStoppedSpeakingFrame,
    InterruptionFrame,
    LLMFullResponseEndFrame,
    LLMFullResponseStartFrame,
    LLMTextFrame,
    TextFrame,
)
from pipecat.pipeline.pipeline import Pipeline
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (
    LLMContextAggregatorPair,
)
from pipecat.tests.utils import SleepFrame, run_test

from greta_lab.greta.output import GretaOutput

SPEECH_S = 0.05


class FakeGreta:
    def __init__(self) -> None:
        self.spoken: list[str] = []
        self.stops = 0
        self._on_start = []
        self._done: dict[str, asyncio.Future[SpeechEvent]] = {}
        self._playing: asyncio.Task | None = None

    def on_speech_start(self, callback) -> None:
        self._on_start.append(callback)

    async def speak(self, fml: str, request_id: str) -> str:
        assert self._playing is None or self._playing.done(), "two FML in Greta"
        self.spoken.append(fml)
        self._done[request_id] = asyncio.get_running_loop().create_future()
        self._playing = asyncio.create_task(self._play(request_id))
        return request_id

    async def _play(self, request_id: str) -> None:
        for callback in self._on_start:
            await callback(SpeechEvent(request_id, "start", 0.0))
        await asyncio.sleep(SPEECH_S)
        self._done[request_id].set_result(SpeechEvent(request_id, "end", 0.0))

    async def wait(self, request_id: str, timeout: float) -> SpeechEvent:
        return await asyncio.wait_for(self._done[request_id], timeout)

    async def stop(self) -> list[str]:
        self.stops += 1
        if self._playing:
            self._playing.cancel()
        return []


def response(*chunks: str) -> list:
    return [
        LLMFullResponseStartFrame(),
        *(LLMTextFrame(c) for c in chunks),
        LLMFullResponseEndFrame(),
    ]


async def test_sentences_in_order_one_at_a_time() -> None:
    greta = FakeGreta()
    down, _ = await run_test(
        GretaOutput(greta, language="fr"),
        frames_to_send=response("Bonjour. Je m'appelle", " Camille. Et vous ?"),
        expected_down_frames=[
            LLMFullResponseStartFrame,
            BotStartedSpeakingFrame,
            TextFrame,
            TextFrame,
            TextFrame,
            BotStoppedSpeakingFrame,
            LLMFullResponseEndFrame,
        ],
        expected_up_frames=[BotStartedSpeakingFrame, BotStoppedSpeakingFrame],
    )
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
    assert type(down[-1]) is BotStoppedSpeakingFrame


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
