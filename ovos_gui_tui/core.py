"""The core bus, for what GUI-1 can't do: start listening, say something by typing, and answer the
control panel's questions about the screen's own settings (settings.py).

GUI-1 carries what the screen shows and the answers to its pages. Starting the
microphone and sending an utterance are messages on OVOS' core bus
(``ws://host:8181/core``), the same ones the listener and ovos-tui-client send:

    {"type": "mycroft.mic.listen", "data": {}, "context": {…}}
    {"type": "recognizer_loop:utterance", "data": {"utterances": ["what time is it"]}, "context": {…}}

Of what comes from the bus it only answers the topics it has a handler for (the
screen settings); the rest is read and dropped, so it never piles up. It tries
again every few seconds while it is down.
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
        # topic -> handler(data): the data of the answer (sent as <topic>.response), or None for no answer
        self.handlers = {}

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
                    async for text in socket:
                        await self.receive(text)
            except (OSError, asyncio.TimeoutError, websockets.WebSocketException):
                pass
            if self.socket is not None:
                self.socket = None
                self.on_status(False)
            await asyncio.sleep(RETRY)

    async def receive(self, text) -> None:
        """A message from the bus: answered when there is a handler for its topic, else dropped."""
        try:
            msg = json.loads(text)
            handler = self.handlers.get(msg.get("type"))
        except (ValueError, AttributeError):
            return
        if handler:
            answer = handler(msg.get("data") or {})
            if answer is not None and self.socket:
                reply = {"type": msg["type"] + ".response", "data": answer, "context": msg.get("context") or {}}
                await self.socket.send(json.dumps(reply))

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
