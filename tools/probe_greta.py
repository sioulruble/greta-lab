"""Measure how Greta handles FML: latency, two FML in a row, stop during a queue.

Greta must run minimal-headless-activemq with real TTS (no GRETA_TTS_REPLAY).
uv run python tools/probe_greta.py [--runs 10]
"""

import argparse
import asyncio
import statistics
import time
from dataclasses import dataclass, field
from xml.sax.saxutils import escape

from greta_client import GretaClient, SpeechEvent, new_request_id

SENTENCES = {
    "short": "Bonjour !",
    "medium": "Je m'appelle Camille, et je suis ravie de discuter avec vous aujourd'hui.",
    "long": (
        "Avant de commencer, j'aimerais vous expliquer comment va se dérouler notre "
        "conversation, combien de temps elle va durer, et ce que nous allons faire "
        "ensemble pendant ces quelques minutes."
    ),
}

FML = """<?xml version="1.0" encoding="UTF-8"?>
<fml-apml>
<bml>
<speech id="s1" start="0.0" language="english" voice="marytts" type="SAPI4" text="">
<description level="1" type="gretabml"><reference>tmp/from-fml-apml.pho</reference></description>
<tm id="tm1"/>{text}
<tm id="tm2"/>
<boundary type="LL" id="s1b" start="s1:tm2" end="s1:tm2+0.5"/>
</speech>
</bml>
<fml>
</fml>
</fml-apml>
"""

TIMEOUT = 60.0


@dataclass
class Speech:
    label: str
    sent: float
    start: float | None = None
    end: float | None = None
    outcome: str = "pending"
    greta_start: float | None = None
    greta_end: float | None = None
    audio_start: float | None = None
    audio_duration: float | None = None
    started: asyncio.Event = field(default_factory=asyncio.Event)


class Probe:
    def __init__(self, greta: GretaClient) -> None:
        self.greta = greta
        self.speeches: dict[str, Speech] = {}
        self.t0 = time.monotonic()
        greta.on_speech_start(self._on_start)
        greta.on_speech_end(self._on_end)

    def now(self) -> float:
        return time.monotonic() - self.t0

    async def speak(self, label: str) -> str:
        rid = new_request_id()
        self.speeches[rid] = Speech(label, self.now())
        await self.greta.speak(FML.format(text=escape(SENTENCES[label])), rid)
        return rid

    async def started(self, rid: str) -> None:
        await asyncio.wait_for(self.speeches[rid].started.wait(), TIMEOUT)

    async def finish(self, *rids: str, timeout: float = TIMEOUT) -> None:
        await asyncio.gather(*(self._finish(rid, timeout) for rid in rids))

    async def _finish(self, rid: str, timeout: float) -> None:
        s = self.speeches[rid]
        try:
            event = await self.greta.wait(rid, timeout)
        except TimeoutError:
            s.outcome = "timeout"
            return
        s.outcome = event.type
        if s.end is None:
            s.end, s.greta_end = self.now(), event.t

    async def collect_audio(self) -> None:
        async for a in self.greta.audio():
            if s := self.speeches.get(a.request_id):
                s.audio_start, s.audio_duration = a.start, a.duration

    def _on_start(self, e: SpeechEvent) -> None:
        if s := self.speeches.get(e.request_id):
            s.start, s.greta_start = self.now(), e.t
            s.started.set()

    def _on_end(self, e: SpeechEvent) -> None:
        if s := self.speeches.get(e.request_id):
            s.end, s.greta_end = self.now(), e.t

    def timeline(self, *rids: str) -> None:
        print(
            "  local clock (s): sent / start / end | Greta clock (s): start / end, audio"
        )
        for rid in rids:
            s = self.speeches[rid]
            print(
                f"  {s.label:<6} {s.outcome:<8} {fmt(s.sent)} / {fmt(s.start)} / "
                f"{fmt(s.end)} | {fmt(s.greta_start)} / {fmt(s.greta_end)}, "
                f"audio {fmt(s.audio_start)} + {fmt(s.audio_duration)}"
            )


def fmt(x: float | None) -> str:
    return "  -   " if x is None else f"{x:6.2f}"


def verdict(first: Speech, second: Speech) -> str:
    if None in (first.greta_start, first.greta_end, second.greta_start):
        return "incomplete (see timeline)"
    played = first.greta_end - first.greta_start
    if first.outcome == "stopped" or (
        first.audio_duration and played < first.audio_duration - 0.3
    ):
        return f"REPLACES: the 1st is cut after {played:.2f} s"
    gap = second.greta_start - first.greta_end
    if gap < -0.1:
        return f"OVERLAPS: the 2nd starts {-gap:.2f} s before the 1st ends"
    return f"QUEUES: the 2nd starts {gap:.2f} s after the 1st ends"


async def latency(probe: Probe, runs: int) -> None:
    print(f"\n1. Latency speak -> start ({runs} runs per sentence)")
    print("  sentence  words  median   min    max   audio (s)")
    for label, text in SENTENCES.items():
        delays, audio = [], []
        for _ in range(runs):
            rid = await probe.speak(label)
            await probe.finish(rid)
            s = probe.speeches[rid]
            if s.start is not None:
                delays.append(s.start - s.sent)
                audio.append(s.audio_duration or 0.0)
            await asyncio.sleep(0.5)
        if not delays:
            print(f"  {label:<8}  no start received")
            continue
        print(
            f"  {label:<8}  {len(text.split()):>5}  {statistics.median(delays):6.2f} "
            f"{min(delays):6.2f} {max(delays):6.2f}  {statistics.median(audio):6.2f}"
            f"   ({len(delays)}/{runs} started)"
        )


async def pair(probe: Probe, while_speaking: bool) -> None:
    when = (
        "while the 1st is speaking" if while_speaking else "while the 1st is prepared"
    )
    print(f"\n{2 if while_speaking else 3}. Second FML sent {when}")
    first = await probe.speak("medium")
    if while_speaking:
        await probe.started(first)
        await asyncio.sleep(1.0)
    second = await probe.speak("short")
    await probe.finish(first, second)
    probe.timeline(first, second)
    print(f"  -> {verdict(probe.speeches[first], probe.speeches[second])}")


async def stop_queue(probe: Probe) -> None:
    print("\n4. stop() while 3 FML are queued")
    rids = [await probe.speak("medium") for _ in range(3)]
    await probe.started(rids[0])
    await asyncio.sleep(1.0)
    stop_at = probe.now()
    cancelled = await probe.greta.stop()
    print(f"  stop() at {stop_at:.2f} s, cancelled {len(cancelled)}/{len(rids)}")
    await probe.finish(*rids, timeout=15.0)
    probe.timeline(*rids)
    await asyncio.sleep(2.0)
    after = await probe.speak("short")
    await probe.finish(after)
    s = probe.speeches[after]
    delay = "no start" if s.start is None else f"{s.start - s.sent:.2f} s"
    print(f"  next FML after the stop: {s.outcome}, latency {delay}")


async def main(args: argparse.Namespace) -> None:
    async with GretaClient(args.host, args.port) as greta:
        probe = Probe(greta)
        audio = asyncio.create_task(probe.collect_audio())
        print("warm-up...")
        await probe.finish(await probe.speak("short"))
        await latency(probe, args.runs)
        await pair(probe, while_speaking=True)
        await pair(probe, while_speaking=False)
        await stop_queue(probe)
        audio.cancel()
        if any(greta.dropped.values()):
            print(f"\ndropped: {greta.dropped}")


def cli() -> None:
    p = argparse.ArgumentParser(prog="probe_greta")
    p.add_argument("--host", default="localhost")
    p.add_argument("--port", type=int, default=61613)
    p.add_argument("--runs", type=int, default=10)
    asyncio.run(main(p.parse_args()))


if __name__ == "__main__":
    cli()
