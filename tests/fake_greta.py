import asyncio

from greta_client import SpeechEvent
from pipecat.frames.frames import (
    InterruptionFrame,
    LLMFullResponseEndFrame,
    LLMFullResponseStartFrame,
    LLMTextFrame,
)
from pipecat.tests.utils import SleepFrame

SPEECH_S = 0.5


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


FAST = 0.05  # between chunks: the whole reply comes before REPLY_WAIT
SLOW = 0.4  # longer than REPLY_WAIT: the first sentence goes alone


def response(*chunks: str, gap: float = FAST, end: bool = True) -> list:
    """An LLM reply streamed chunk by chunk, as a real LLM does."""
    streamed = [f for c in chunks for f in (LLMTextFrame(c), SleepFrame(gap))]
    end_frame = [LLMFullResponseEndFrame()] if end else []
    return [LLMFullResponseStartFrame(), *streamed, *end_frame]


def interrupted_slow_reply() -> list:
    """The user cuts in while the first sentence of a slow reply is spoken."""
    chunks = ("Il fait beau. ", "Le ciel est bleu. ", "On sort ?")
    streamed = response(*chunks, gap=SLOW, end=False)[:-1]
    return [*streamed, SleepFrame(FAST), InterruptionFrame()]
