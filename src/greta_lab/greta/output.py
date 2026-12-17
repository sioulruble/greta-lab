import asyncio
from dataclasses import dataclass
from typing import Literal

from greta_client import GretaClient, SpeechEvent, new_request_id
from loguru import logger
from pipecat.frames.frames import (
    BotStartedSpeakingFrame,
    BotStoppedSpeakingFrame,
    CancelFrame,
    EndFrame,
    Frame,
    InterruptionFrame,
    LLMFullResponseEndFrame,
    LLMFullResponseStartFrame,
    LLMTextFrame,
    StartFrame,
    SystemFrame,
    TextFrame,
)
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pipecat.utils.text.simple_text_aggregator import SimpleTextAggregator

from greta_lab.greta.fml import to_fml

SENTENCE_TIMEOUT = 60.0


@dataclass
class GretaSpeechFrame(SystemFrame):
    """What Greta did with a sentence, for the session log."""

    request_id: str
    sentence: str
    state: Literal["sent", "start", "end", "stopped"]
    t_greta: float | None = None


# Frames that must reach the context aggregator in order with the spoken text.
ORDERED = (LLMFullResponseStartFrame, LLMFullResponseEndFrame, EndFrame)


class GretaOutput(FrameProcessor):
    """Speaks the LLM text with Greta, one sentence at a time.

    Greta plays FML that overlap instead of queueing them, so the queue is kept
    here. Each sentence goes downstream as a TextFrame when Greta starts saying
    it: after an interruption, the context only holds what was started.
    """

    def __init__(self, greta: GretaClient, language: str, **kwargs) -> None:
        super().__init__(**kwargs)
        self._greta = greta
        self._aggregator = SimpleTextAggregator()
        self._aggregator.set_language(language)
        self._queue: asyncio.Queue[str | Frame] = asyncio.Queue()
        self._sentences: dict[str, str] = {}
        self._sender: asyncio.Task | None = None
        self._speaking = False
        greta.on_speech_start(self._on_speech_start)

    async def process_frame(self, frame: Frame, direction: FrameDirection) -> None:
        await super().process_frame(frame, direction)
        if isinstance(frame, StartFrame):
            await self.push_frame(frame, direction)
            self._sender = self.create_task(self._send_loop())
        elif isinstance(frame, LLMTextFrame):
            async for sentence in self._aggregator.aggregate(frame.text):
                self._queue.put_nowait(sentence.text)
        elif isinstance(frame, LLMFullResponseEndFrame):
            if (rest := await self._aggregator.flush()) and rest.text.strip():
                self._queue.put_nowait(rest.text.strip())
            self._queue.put_nowait(frame)
        elif isinstance(frame, ORDERED):
            self._queue.put_nowait(frame)
        elif isinstance(frame, InterruptionFrame):
            await self._stop()
            await self.push_frame(frame, direction)
            await self._set_speaking(False)
            self._sender = self.create_task(self._send_loop())
        elif isinstance(frame, CancelFrame):
            await self._stop()
            await self.push_frame(frame, direction)
        else:
            await self.push_frame(frame, direction)

    async def _send_loop(self) -> None:
        while True:
            item = await self._queue.get()
            if isinstance(item, str):
                await self._say(item)
                if not self._queue.empty():
                    continue
            await self._set_speaking(False)
            if isinstance(item, Frame):
                await self.push_frame(item)
                if isinstance(item, EndFrame):
                    return

    async def _say(self, sentence: str) -> None:
        request_id = new_request_id()
        self._sentences[request_id] = sentence
        await self._report(request_id, "sent")
        await self._greta.speak(to_fml(sentence), request_id)
        try:
            event = await self._greta.wait(request_id, SENTENCE_TIMEOUT)
            await self._report(request_id, event.type, event.t)
        except TimeoutError:
            logger.warning(f"{self}: no end from Greta for {sentence!r}")
        self._sentences.pop(request_id, None)

    async def _on_speech_start(self, event: SpeechEvent) -> None:
        if sentence := self._sentences.get(event.request_id):
            await self._set_speaking(True)
            await self._report(event.request_id, "start", event.t)
            await self.push_frame(TextFrame(sentence))

    async def _stop(self) -> None:
        if self._sender:
            await self.cancel_task(self._sender)
            self._sender = None
        self._queue = asyncio.Queue()
        for request_id in list(self._sentences):
            await self._report(request_id, "stopped")
        self._sentences.clear()
        await self._aggregator.reset()
        await self._greta.stop()

    async def _report(
        self, request_id: str, state: str, t_greta: float | None = None
    ) -> None:
        frame = GretaSpeechFrame(
            request_id, self._sentences[request_id], state, t_greta
        )
        await self.push_frame(frame)

    async def _set_speaking(self, speaking: bool) -> None:
        if speaking != self._speaking:
            self._speaking = speaking
            frame = BotStartedSpeakingFrame if speaking else BotStoppedSpeakingFrame
            await self.broadcast_frame(frame)
