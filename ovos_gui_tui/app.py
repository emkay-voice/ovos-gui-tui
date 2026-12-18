"""Ties it together: frames in from the client, the face and the words out to the terminal.

    ┌──────────────────────────────┐
    │                              │
    │      the face (pixels)       │   faces/, drawn from face.py's Pose
    │                              │
    │  a skill's page, as words    │   state.py: the namespace on screen
    │   what is said (caption)     │   the last ovos.utterance.speak
    │ ● connected · skill:template │   status line
    └──────────────────────────────┘
"""
import asyncio
import time

from . import __version__
from . import protocol as p
from .canvas import Canvas
from .client import Gui1Client
from .face import FaceModel
from .faces import FACES, Place
from .screen import BOLD, DIM, RESET, centre, fit, wrap
from .state import GuiState, page_lines
from .status import role_of

FPS = 15
LINGER = 8.0        # what was said stays this long after it has been said
QUIT_KEYS = ("q", "Q", "\x1b")


class App:
    def __init__(self, connect, face: str = "emkay", session_id: str = p.DEFAULT_SESSION,
                 where: str = "", clock=time.monotonic, truecolor: bool = True):
        self.clock = clock
        self.where = where
        self.truecolor = truecolor
        self.state = GuiState()
        self.face_model = FaceModel(clock())
        self.face_name = face
        self.face = FACES[face]()
        self.caption, self.question, self.caption_until = "", False, None
        self.connected, self.fault = False, ""
        self.client = Gui1Client(connect, self.on_frame, session_id, f"ovos-gui-tui/{__version__}",
                                 on_status=self.on_status, on_fault=self.on_fault)
        self.drawn = None           # (pose, size, face) of the face rows in `face_rows`
        self.face_rows = []
        self.done = asyncio.Event()

    # ---- from the client ------------------------------------------------------

    def on_status(self, up: bool) -> None:
        self.connected = up
        if up:
            self.fault = ""

    def on_fault(self, message: str) -> None:
        self.fault = message

    def on_frame(self, frame) -> None:
        self.state.apply(frame)
        if isinstance(frame, p.Error):
            self.fault = f"the adapter said: {frame.reason}"
        if not isinstance(frame, p.Status):
            return
        role = role_of(frame.event_name)
        if role is None:
            return
        now = self.clock()
        self.face_model.handle(role, frame.data, now)
        if role == "said":
            self.caption = str(frame.data.get("utterance", "")).strip()
            self.question = frame.data.get("expect_response") is True
            self.caption_until = now + LINGER + len(self.caption) / 15   # in case no audio says when it ends
        elif role == "speak_start":
            self.caption_until = None
        elif role == "speak_end":
            self.caption_until = now + LINGER
        elif role in ("listen_start", "stopped"):
            self.caption, self.caption_until = "", None

    # ---- to the terminal ---------------------------------------------------------

    def next_face(self) -> None:
        names = list(FACES)
        self.face_name = names[(names.index(self.face_name) + 1) % len(names)]
        self.face = FACES[self.face_name]()

    def lines(self, cols: int, rows: int) -> list:
        """The whole screen as ``rows`` terminal lines."""
        now = self.clock()
        if self.caption_until is not None and now > self.caption_until:
            self.caption, self.caption_until = "", None

        ns = self.state.current
        page = page_lines(ns) if ns else []
        page_text = [line for text in page for line in wrap(text, cols - 4)][: max(0, rows // 2 - 1)]
        caption = wrap(("? " if self.question else "") + self.caption, cols - 4)[:2] if self.caption else []
        face_height = max(3, rows - 1 - len(caption) - (len(page_text) + 1 if page_text else 0))

        out = self.face_lines(cols, face_height, now)
        if page_text:
            out.append("")
            out += [centre(line, cols, BOLD if i == 0 else "") for i, line in enumerate(page_text)]
        out += [centre(line, cols, "\x1b[38;2;245;245;245m" if self.truecolor else "") for line in caption]
        out = out[: rows - 1]
        out += [""] * (rows - 1 - len(out))
        out.append(self.status_line(cols, ns))
        return out

    def face_lines(self, cols: int, height: int, now: float) -> list:
        """The face, drawn again only when its pose, the size or the face itself changed."""
        pose = self.face_model.pose(now)
        key = (pose, cols, height, self.face_name)
        if key != self.drawn:
            canvas = Canvas(cols, height * 2, self.face.background)
            self.face.draw(canvas, pose, Place(self.face.box, cols, height * 2))
            self.face_rows, self.drawn = canvas.rows(self.truecolor), key
        return list(self.face_rows)

    def status_line(self, cols: int, ns) -> str:
        if self.connected:
            left = f"● {self.where}"
        else:
            left = f"○ {self.where} – {self.fault or 'connecting…'}"
        right = f"{ns.skill_id} · {ns.template}" if ns else f"{self.face.title}   f face  q quit"
        room = cols - len(right) - 2
        if room < 10:
            return DIM + fit(left, cols) + RESET
        return DIM + fit(left, room).ljust(room) + "  " + right + RESET

    # ---- running -----------------------------------------------------------------

    def key(self, ch: str) -> None:
        if ch in QUIT_KEYS or ch == "\x03":
            self.done.set()
        elif ch in ("f", "F"):
            self.next_face()

    async def run(self, screen, keys=None) -> None:
        """Connects, and draws at up to FPS frames a second until a quit key."""
        client = asyncio.ensure_future(self.client.run())
        try:
            with screen:
                while not self.done.is_set():
                    if keys:
                        for ch in keys():
                            self.key(ch)
                    cols, rows = screen.measure()
                    screen.show(self.lines(cols, rows))
                    try:
                        await asyncio.wait_for(self.done.wait(), 1 / FPS)
                    except asyncio.TimeoutError:
                        pass
        finally:
            client.cancel()
