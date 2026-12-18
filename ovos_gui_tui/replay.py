"""A pretend adapter that plays recorded GUI-1 frames, for ``--demo`` and the tests.

It behaves like the link to a real adapter (client.py): it answers ``hello`` with
``welcome`` and then sends the recording's frames one by one. Recordings are JSON
lines, one frame a line, the same files ovos-gui-web's demo plays. Two kinds of
line are the recording's own, not GUI-1: ``{"_note": …}`` is skipped and
``{"type": "pause", "ms": 1500}`` waits. Recordings have no audio, so each spoken
line gets a made-up audio start, visemes and audio end, as a real OVOS would send.
A timer's ``end_time`` that is small (below 10^9) means seconds from when it is played.
"""
import asyncio
import json
import time
from importlib import resources

from .protocol import PROTOCOL, VERSION


def recording(name: str) -> list:
    """A bundled recording (``tour``, ``expressions``) or a path to a .jsonl file."""
    if name.endswith(".jsonl"):
        with open(name, encoding="utf-8") as f:
            text = f.read()
    else:
        text = resources.files("ovos_gui_tui").joinpath("demo", f"{name}.jsonl").read_text(encoding="utf-8")
    frames = [json.loads(line) for line in text.splitlines() if line.strip()]
    return [f for f in frames if "_note" not in f]


def fake_visemes(text: str) -> list:
    """Rough visemes for a line: a code per letter, about 70 ms each, ending on the closed mouth."""
    def code(ch):
        return 0 if ch in "aei" else 2 if ch in "ou" else 4 if ch in "bpm" else 5 if ch in "fv" else 1 if ch == "w" else 3
    out, t = [], 0.0
    for ch in text.lower():
        if ch.isalpha():
            t += 0.07
            out.append([code(ch), round(t, 3)])
        elif ch in " ,.":
            t += 0.03 if ch == " " else 0.2
            out.append([4, round(t, 3)])
    out.append([4, round(t + 0.1, 3)])
    return out


class ReplayLink:
    """A link (as client.py uses one) to a pretend adapter playing ``frames``."""

    def __init__(self, frames: list, loop: bool = True, step: float = 0.12, hold: float = 4.0, speed: float = 1.0):
        self.frames, self.loop, self.step, self.hold, self.speed = frames, loop, step, hold, speed
        self.queue = asyncio.Queue()
        self.session_id = "default"
        self.player = None
        self.closed = False

    async def send(self, text: str) -> None:
        frame = json.loads(text)
        if frame.get("type") == "hello":
            self.session_id = frame.get("session_id", "default")
            self.emit({"type": "welcome", "protocol": PROTOCOL, "version": VERSION,
                       "session_id": self.session_id, "server": "ovos-gui-tui replay"})
            self.player = asyncio.ensure_future(self.play())

    async def recv(self) -> str:
        text = await self.queue.get()
        if text is None:
            raise ConnectionError("replay closed")
        return text

    def __aiter__(self):
        return self

    async def __anext__(self) -> str:
        text = await self.queue.get()
        if text is None:
            raise StopAsyncIteration
        return text

    async def close(self) -> None:
        self.closed = True
        if self.player:
            self.player.cancel()
        self.queue.put_nowait(None)

    def emit(self, frame: dict) -> None:
        if not self.closed:
            self.queue.put_nowait(json.dumps({**frame, "session_id": self.session_id}))

    async def play(self) -> None:
        while True:
            for n, frame in enumerate(self.frames):
                kind = frame.get("type")
                if kind == "welcome":
                    continue
                if kind == "pause":
                    await self.sleep(max(0, float(frame.get("ms", 0))) / 1000)
                    continue
                data = frame.get("data") or {}
                if isinstance(data.get("end_time"), (int, float)) and data["end_time"] < 1e9:
                    frame = {**frame, "data": {**data, "end_time": time.time() + data["end_time"]}}
                self.emit(frame)
                wait = self.step
                if kind == "status" and frame.get("event_name") == "ovos.utterance.speak":
                    wait = await self.speak(str(frame.get("data", {}).get("utterance", "")))
                elif kind == "template" and not self.said_next(n):
                    wait = max(wait, self.hold)   # a page stays a while, unless what is said with it comes next
                await self.sleep(wait)
            if not self.loop:
                break
            await self.sleep(self.hold)
        await self.close()

    def said_next(self, n: int) -> bool:
        """Whether something is said right after frame ``n``, before any other page."""
        for frame in self.frames[n + 1:]:
            if frame.get("type") == "status" and frame.get("event_name") == "ovos.utterance.speak":
                return True
            if frame.get("type") in ("template", "pause", "idle"):
                return False
        return False

    async def sleep(self, seconds: float) -> None:
        """Waits, faster than real time when ``speed`` is above 1 (the tests)."""
        await asyncio.sleep(seconds / self.speed)

    async def speak(self, text: str) -> float:
        """Audio start, visemes and, when they are over, audio end; returns a short pause after it."""
        visemes = fake_visemes(text)
        self.emit({"type": "status", "event_name": "ovos.audio.output.started", "data": {}})
        self.emit({"type": "status", "event_name": "ovos.audio.output.visemes", "data": {"visemes": visemes}})
        await self.sleep(visemes[-1][1])
        self.emit({"type": "status", "event_name": "ovos.audio.output.ended", "data": {}})
        return 0.3


def replay_link(frames: list, **options):
    """A ``connect`` for client.py that opens a replay instead of a WebSocket."""
    async def connect():
        return ReplayLink(frames, **options)
    return connect
