"""The core bus, for the two things GUI-1 can't do: start listening, and say something by typing.

GUI-1 carries what the screen shows and the answers to its pages. Starting the
microphone and sending an utterance are messages on OVOS' core bus
(``ws://host:8181/core``), the same ones the listener and ovos-tui-client send:

    {"type": "mycroft.mic.listen", "data": {}, "context": {…}}
    {"type": "recognizer_loop:utterance", "data": {"utterances": ["what time is it"]}, "context": {…}}

The link only sends; what comes from the bus is read and dropped, so it never
piles up. It tries again every few seconds while it is down.
"""
import asyncio
import json

from .client import RETRY

CLIENT_NAME = "ovos-gui-tui"


def message(kind: str, data: dict, session_id: str) -> dict:
    """A bus message from this screen, for its session."""
    return {"type": kind, "data": data,
            "context": {"source": CLIENT_NAME, "client_name": CLIENT_NAME, "destination": ["skills"],
                        "session": {"session_id": session_id}}}


class CoreLink:
    def __init__(self, url: str, session_id: str = "default", on_status=None):
        self.url, self.session_id = url, session_id
        self.on_status = on_status or (lambda up: None)
        self.socket = None

    @property
    def up(self) -> bool:
        return self.socket is not None

    async def run(self) -> None:
        import websockets
        while True:
            try:
                async with websockets.connect(self.url, max_size=None) as socket:
                    self.socket = socket
                    self.on_status(True)
                    async for _ in socket:     # read and drop: this link only sends
                        pass
            except (OSError, asyncio.TimeoutError, websockets.WebSocketException):
                pass
            if self.socket is not None:
                self.socket = None
                self.on_status(False)
            await asyncio.sleep(RETRY)

    async def send(self, kind: str, data: dict) -> bool:
        if not self.socket:
            return False
        await self.socket.send(json.dumps(message(kind, data, self.session_id)))
        return True

    async def listen(self) -> bool:
        """Start the microphone, as a tap on the face does."""
        return await self.send("mycroft.mic.listen", {})

    async def say(self, text: str) -> bool:
        """Say something to OVOS by typing it: an utterance, as if it was heard."""
        return await self.send("recognizer_loop:utterance", {"utterances": [text]})
