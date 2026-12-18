"""A GUI-1 client: says ``hello``, waits for ``welcome``, then hands every frame on.

The link itself is anything with the shape of a websockets connection: ``send(text)``,
``recv()``, ``async for text in link`` and ``close()``. Over the network that is
a real WebSocket to the adapter; ``replay.py`` gives one that plays recordings, so
``--demo`` runs exactly this code with no OVOS.
"""
import asyncio
import json
from typing import Awaitable, Callable, Optional

from .protocol import DEFAULT_SESSION, FrameError, Welcome, hello_frame, parse_frame

# The adapter answers the hello at once; a server that stays quiet this long is not one.
WELCOME_TIMEOUT = 3.0
# After a lost or refused link, try again after this many seconds.
RETRY = 3.0


def websocket_link(url: str) -> Callable[[], Awaitable]:
    """Opens a real WebSocket to the adapter (``ws://host:18182/gui1``)."""
    async def connect():
        import websockets  # imported here, so the rest of the package needs nothing but Python
        return await websockets.connect(url, max_size=None)
    return connect


class Gui1Client:
    def __init__(self, connect: Callable[[], Awaitable], on_frame: Callable,
                 session_id: str = DEFAULT_SESSION, client_name: str = "ovos-gui-tui",
                 on_status: Optional[Callable[[bool], None]] = None,
                 on_fault: Optional[Callable[[str], None]] = None):
        self.connect = connect
        self.on_frame = on_frame
        self.session_id = session_id
        self.client_name = client_name
        self.on_status = on_status or (lambda up: None)
        self.on_fault = on_fault or (lambda message: None)
        self.link = None
        self.welcomed = False

    async def run(self, retry: bool = True) -> None:
        """Keeps a link open: one session after another, a pause between them."""
        while True:
            try:
                await self.session()
            except (OSError, asyncio.TimeoutError) as err:
                self.on_fault(f"could not connect: {err or type(err).__name__}")
            except Exception as err:  # a link that broke in some other way: say so and try again
                self.on_fault(f"link lost: {err}")
            if self.welcomed:
                self.welcomed = False
                self.on_status(False)
            if not retry:
                return
            await asyncio.sleep(RETRY)

    async def session(self) -> None:
        """One link: hello, welcome, then frames until the server closes it."""
        self.link = await self.connect()
        try:
            await self.link.send(json.dumps(hello_frame(self.session_id, self.client_name)))
            first = self.decode(await asyncio.wait_for(self.link.recv(), WELCOME_TIMEOUT))
            if not isinstance(first, Welcome) or first.session_id != self.session_id:
                self.on_fault(f"expected welcome for {self.session_id}, got {first}")
                return
            self.welcomed = True
            self.on_status(True)
            async for text in self.link:
                frame = self.decode(text)
                if frame is None:
                    continue
                # "default" is a session like any other, not a wildcard: a frame for another one is not ours
                session = getattr(frame, "session_id", self.session_id)
                if session != self.session_id:
                    self.on_fault(f"frame for session {session} ignored")
                    continue
                self.on_frame(frame)
        finally:
            await self.link.close()
            self.link = None

    async def send(self, frame: dict) -> bool:
        """A client -> server frame (interaction, focus); False when not welcomed."""
        if not (self.welcomed and self.link):
            return False
        await self.link.send(json.dumps(frame))
        return True

    def decode(self, text):
        try:
            return parse_frame(json.loads(text))
        except FrameError as err:
            self.on_fault(f"malformed GUI-1 frame: {err}")
        except ValueError:
            self.on_fault(f"not JSON: {str(text)[:80]}")
        return None
