import asyncio

from greta_client import SpeechEvent
from pipecat.frames.frames import (
    LLMFullResponseEndFrame,
    LLMFullResponseStartFrame,
    LLMTextFrame,
)

SPEECH_S = 0.2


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
