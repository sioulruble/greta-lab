import asyncio
import contextlib
from collections import deque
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
# How long the first sentence waits for the rest of the reply: Groq writes a
# whole reply in well under this, and each extra FML costs a pause of 0.4-0.8 s
# while Greta prepares it (docs/greta-behaviour.md).
REPLY_WAIT = 0.3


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
    """Speaks the LLM reply with Greta, in as few FML as possible.

    Greta plays FML that overlap instead of queueing them, so the queue is kept
    here, and each FML costs a pause while Greta prepares it. The first sentence
    waits up to REPLY_WAIT for the rest of the reply; whatever arrives while an
    FML is spoken goes together in the next one. Each FML goes downstream as a
    TextFrame when Greta starts saying it: after an interruption, the context
    only holds what was started.
    """

    def __init__(self, greta: GretaClient, language: str, **kwargs) -> None:
        super().__init__(**kwargs)
        self._greta = greta
        self._aggregator = SimpleTextAggregator()
        self._aggregator.set_language(language)
        self._items: deque[str | Frame] = deque()
        self._ready = asyncio.Event()
        self._reply_done = asyncio.Event()
        self._reply_done.set()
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
                self._put(sentence.text)
        elif isinstance(frame, LLMFullResponseStartFrame):
            self._reply_done.clear()
            self._put(frame)
        elif isinstance(frame, LLMFullResponseEndFrame):
            if (rest := await self._aggregator.flush()) and rest.text.strip():
                self._put(rest.text.strip())
            self._put(frame)
            self._reply_done.set()
        elif isinstance(frame, ORDERED):
            self._put(frame)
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

    def _put(self, item: str | Frame) -> None:
        self._items.append(item)
        self._ready.set()

    async def _next_item(self) -> str | Frame:
        while not self._items:
            self._ready.clear()
            await self._ready.wait()
        item = self._items.popleft()
        if isinstance(item, str):
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._reply_done.wait(), REPLY_WAIT)
        while isinstance(item, str) and self._items and isinstance(self._items[0], str):
            item += " " + self._items.popleft()
        return item

    async def _send_loop(self) -> None:
        while True:
            item = await self._next_item()
            if isinstance(item, str):
                await self._say(item)
                if self._items:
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
        self._items.clear()
        self._reply_done.set()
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
