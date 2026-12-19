"""Ties it together: frames in from the client, the face and the words out to the terminal, keys back.

With nothing on screen but the face:     With a skill's page:

    ┌──────────────────────────────┐      ┌──────────────────────────────┐
    │                              │      │          (the face)          │
    │      the face (pixels)       │      │            ‹ 1/3 ›           │
    │                              │      │   the page, as text          │
    │   ╭──────╯ ╰──────────╮      │      │   [ Yes ]  [ No ]            │
    │   │ what is said …    │      │      │   ╭─╯ ╰─ a spoken question ╮ │
    │   ╰───────────────────╯      │      │   ╰──────────────────────╯   │
    │ ● connected        Emkay     │      │ ● connected   skill · page   │
    └──────────────────────────────┘      └──────────────────────────────┘

On a wide terminal the page goes beside the face instead of under it.
What is said comes word by word, as fast as it is spoken. Over a page only a
question is shown (``expect_response``), and only when the page doesn't say it already.
"""
import asyncio
import math
import time

from . import __version__
from . import protocol as p
from .canvas import Canvas
from .client import Gui1Client
from .face import FaceModel
from .faces import FACES, Place, load
from .keys import parse
from .pages import render_page
from .panel import LocalScreen
from .described import call_now
from .settingsview import SettingsView
from .screen import DIM, RESET, fit, width_of
from .state import GuiState
from .status import role_of
from .text import Span, line_width, render, wrap
from . import settings as screen

FPS = 15
LINGER = 8.0            # what was said stays this long after it has been said
WORDS_PER_SECOND = 2.6  # how fast words come when no visemes say how long the line takes
PAGE_WIDTH = 76         # a page is never wider than this, so lines stay easy to read
BUBBLE_LINES = 4        # at most this many lines in a speech bubble; the newest words win
SIDE_RATIO = 2.4        # a terminal this many times wider (in cells) than tall puts a page beside the face …
SIDE_MIN_COLS = 90      # … when it also has room for both


class App:
    def __init__(self, connect, face: str = None, session_id: str = p.DEFAULT_SESSION,
                 where: str = "", clock=time.monotonic, truecolor: bool = True, core=None,
                 settings: dict = None, save=lambda settings: None, local=time.localtime, panel=None,
                 lang: str = "en"):
        self.clock = clock
        self.local = local              # the time of day, for bedtime
        self.core = core                # a CoreLink (core.py) for talking and typing, or None
        # the screen's own settings (settings.py): kept with `save`, asked and changed from the control panel
        self.settings, self.save_settings = {**screen.DEFAULTS, **(settings or {})}, save
        face = face or self.settings["face"]
        self.where = where
        self.panel, self.lang = panel, lang   # the control panel (panel.Panel) and the reader's language, for ⚙
        self.gear = None                      # ⚙ when it is open (settingsview.py)
        self.truecolor = truecolor
        self.state = GuiState()
        self.face_model = FaceModel(clock())
        self.face_name = face
        self.face = load(face)
        # what is being said: the words, a question or not, and when and how fast they are revealed
        self.caption, self.question, self.caption_until = "", False, None
        self.asked_on = None
        self.reveal = (clock(), 0.0)
        # the page on screen and what the user is doing on it
        self.page, self.page_key, self.selected, self.typed = None, None, 0, ""
        self.notice, self.notice_until = "", 0.0
        self.reply = None               # what is being typed to OVOS (core bus), or None when not typing
        self.last_sent = None
        self.connected, self.fault = False, ""
        self.client = Gui1Client(connect, self.on_frame, session_id, f"ovos-gui-tui/{__version__}",
                                 on_status=self.on_status, on_fault=self.on_fault)
        self.drawn = None
        self.face_rows = []
        self.done = asyncio.Event()
        self.last_active = clock()      # when something last happened: the face sleeps at bedtime after a while
        if core:
            core.handlers[screen.PREFIX + "get"] = lambda data: self.screen_settings()
            core.handlers[screen.PREFIX + "set"] = self.change_settings

    # ---- the screen's own settings (the control panel's Screen page) -------------

    def screen_settings(self) -> dict:
        names = list(FACES) if self.face_name in FACES else [self.face_name, *FACES]
        faces = [{"value": n, "label": load(n).title} for n in names]
        return {**self.settings, "face": self.face_name, "faces": faces}

    def change_settings(self, data: dict) -> dict:
        changes = screen.take(data, [f["value"] for f in self.screen_settings()["faces"]])
        if "face" in changes and changes["face"] != self.face_name:
            self.face_name, self.face = changes["face"], load(changes["face"])
        self.settings.update(changes)
        self.save_settings(self.settings)
        return self.screen_settings()

    def open_settings(self) -> None:
        self.gear = SettingsView(LocalScreen(self.screen_settings, self.change_settings), self.panel, self.lang,
                                 later=self.later, clock=self.clock)

    def later(self, fn, done) -> None:
        """A request to the control panel, in a thread so the face keeps moving; ``done(ok, answer)`` after."""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:  # no loop running (a test): at once
            call_now(fn, done)
            return

        def landed(task):
            if task.exception() is None:
                done(True, task.result())
            else:
                done(False, task.exception())
        loop.run_in_executor(None, fn).add_done_callback(landed)

    # ---- from the client ------------------------------------------------------

    def on_status(self, up: bool) -> None:
        self.connected = up
        if up:
            self.fault = ""

    def on_fault(self, message: str) -> None:
        self.fault = message

    def on_frame(self, frame) -> None:
        self.state.apply(frame)
        if not isinstance(frame, p.Status) or role_of(frame.event_name):
            self.last_active = self.clock()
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
            ns = self.state.current
            self.asked_on = (ns.skill_id, ns.template) if ns else None   # a question belongs to the page it was asked on
            self.reveal = (now, len(self.caption.split()) / WORDS_PER_SECOND)
            self.caption_until = now + LINGER + self.reveal[1]   # in case no audio says when it ends
        elif role == "visemes":
            ends = [v[1] for v in frame.data.get("visemes") or [] if isinstance(v, (list, tuple)) and len(v) == 2]
            if ends:
                self.reveal = (now, float(max(ends)))
        elif role == "speak_start":
            self.reveal = (now, self.reveal[1])
            self.caption_until = None
        elif role == "speak_end":
            self.caption_until = now + LINGER
        elif role in ("listen_start", "think_start", "stopped"):   # something new is asked: the old answer goes
            self.caption, self.caption_until = "", None

    # ---- what the user does ------------------------------------------------------

    def send(self, frame: dict, notice: str) -> None:
        """A frame back to the adapter, and a word in the status line that it went."""
        self.last_sent = frame
        self.notice, self.notice_until = notice, self.clock() + 2.5
        try:
            asyncio.get_running_loop().create_task(self.client.send(frame))
        except RuntimeError:  # no loop running (a test): it is only recorded
            pass

    def talk(self, what) -> None:
        """Something for the core bus (core.py): start listening, or say what was typed."""
        try:
            asyncio.get_running_loop().create_task(what)
        except RuntimeError:  # no loop running (a test)
            what.close()

    @property
    def asking(self) -> bool:
        """A spoken question waits for an answer, and it can be typed (the core bus is there)."""
        return bool(self.core and self.core.up and self.question and self.caption)

    def key(self, name: str) -> None:
        self.last_active = self.clock()
        page, ns = self.page, self.state.current
        if name == "ctrl-c":
            self.done.set()
        elif self.gear:                                # ⚙ is open: the keys are its own, Esc goes back
            if not self.gear.key(name):
                self.gear = None
        elif self.reply is not None:                   # typing to OVOS: letters are letters
            if name == "enter":
                if self.reply.strip():
                    self.talk(self.core.say(self.reply.strip()))
                    self.notice, self.notice_until = f"→ “{self.reply.strip()}”", self.clock() + 2.5
                self.reply = None
            elif name == "backspace":
                self.reply = self.reply[:-1]
            elif name == "escape":
                self.reply = None
            elif len(name) == 1:
                self.reply += name
        elif page and page.field:                      # typing in a page's field: letters are letters
            if name == "enter":
                self.send(p.interaction_frame(ns.skill_id, "input", {"text": self.typed}), "→ sent")
                self.typed = ""
            elif name == "backspace":
                self.typed = self.typed[:-1]
            elif name == "escape":
                self.typed = ""
            elif len(name) == 1:
                self.typed += name
        elif self.asking and len(name) == 1 and name != " ":   # a spoken question: typing answers it
            self.reply = name
        elif name in ("q", "Q", "escape"):
            self.done.set()
        elif name == " " and self.core and self.core.up:
            self.talk(self.core.listen())
            self.notice, self.notice_until = "→ listening", self.clock() + 2.5
        elif name in ("s", "S"):
            self.open_settings()
        elif name in ("f", "F"):
            names = list(FACES) if self.face_name in FACES else [self.face_name, *FACES]
            self.change_settings({"face": names[(names.index(self.face_name) + 1) % len(names)]})
        elif page and page.choices and name in ("up", "down", "tab", "backtab", "left", "right"):
            if name in ("left", "right") and not page.side_by_side:
                self.turn(-1 if name == "left" else 1)
            else:
                step = -1 if name in ("up", "backtab", "left") else 1
                self.selected = (self.selected + step) % len(page.choices)
        elif name in ("left", "right", "pageup", "pagedown"):
            self.turn(-1 if name in ("left", "pageup") else 1)
        elif name == "enter" and page and page.choices:
            choice = page.choices[self.selected % len(page.choices)]
            self.send(p.interaction_frame(ns.skill_id, choice.event, choice.data), f"→ {choice.label}")
        elif name == "enter" and self.core and self.core.up:
            self.reply = ""

    def turn(self, step: int) -> None:
        """To the page before or after, when the skill has more than one: a ``focus`` frame, as a swipe sends."""
        ns = self.state.current
        if ns and ns.entry and ns.entry.count > 1 and 0 <= ns.entry.index + step < ns.entry.count:
            self.send(p.focus_frame(ns.skill_id, ns.entry.index + step), f"page {ns.entry.index + step + 1}")

    # ---- to the terminal ---------------------------------------------------------

    def lines(self, cols: int, rows: int) -> list:
        """The whole screen as ``rows`` terminal lines."""
        now = self.clock()
        if self.caption_until is not None and now > self.caption_until:
            self.caption, self.caption_until = "", None

        # On a wide screen a page goes beside the face, as on a screen lying down in ovos-gui-web;
        # on a narrow one the face sits small above the page.
        side = cols >= SIDE_RATIO * rows and cols >= SIDE_MIN_COLS
        face_cols = max(24, min(60, int(cols * 0.38))) if side else cols
        right = cols - face_cols if side else cols
        ns = self.state.current
        width = max(10, min(right - 4, PAGE_WIDTH))
        self.page = render_page(ns.template, ns.data, width, now, ns.skill_id) if ns else None
        # bedtime: the face sleeps at night once nothing has happened for a while and nothing is on the screen
        t, s = self.local(), self.settings
        self.face_model.night = bool(s["sleep"] and not self.page and now - self.last_active >= screen.SLEEP_AFTER
                                     and screen.in_bedtime(t.tm_hour, t.tm_min, s["sleep_from"], s["sleep_to"]))
        key = (ns.skill_id, ns.template, id(ns.data)) if ns and self.page else None
        if key != self.page_key:                      # a new page: nothing chosen or typed on it yet
            self.page_key, self.selected, self.typed = key, 0, ""

        typing = self.reply_lines(cols) if self.reply is not None else []
        room = rows - 1 - len(typing)
        if self.gear:                                 # ⚙ takes the page's place, the face stays
            if side:
                column = self.settings_lines(width, room)
                out = [f + render(c, right, 2, self.truecolor)
                       for f, c in zip(self.face_lines(face_cols, room, now), column)]
            else:
                face_height = max(4, min(rows // 4 + 1, room // 3))
                out = self.face_lines(cols, face_height, now)
                left = max(0, (cols - width) // 2)
                out += [render(c, cols, left, self.truecolor) for c in self.settings_lines(width, room - face_height)]
        elif not self.page:
            shown = self.caption and (self.settings["speech"] or self.question)   # speech bubbles off: questions only
            bubble = self.bubble(self.caption, width, cols, now) if shown else []
            out = self.face_lines(cols, max(3, room - len(bubble)), now) + bubble
        else:
            body = self.page_body(ns, width)
            asked = (self.question and self.caption and self.asked_on == (ns.skill_id, ns.template)
                     and self.caption.lower() not in self.page.says.lower())
            bubble = self.bubble(self.caption, width, right, now, accent=True, tail="left" if side else "up") \
                if asked else []
            if side:
                column = self.page_column(body, width, right, room - len(bubble), centred=True) + bubble
                column += [""] * (room - len(column))
                face = self.face_lines(face_cols, room, now)
                out = [f + c for f, c in zip(face, column)]
            else:
                face_height = max(4, min(rows // 3 + 2, room - len(body) - len(bubble) - 1))
                out = self.face_lines(cols, face_height, now)
                out += self.page_column(body, width, cols, room - len(out) - len(bubble)) + bubble
        out = out[:room] + [""] * (room - len(out)) + typing
        out.append(self.status_line(cols, ns, now))
        return out

    def settings_lines(self, width: int, height: int) -> list:
        """⚙ in ``height`` lines: where it is, the page, and the keys at the foot."""
        head = [[Span("⚙ " + self.gear.title(), "bold accent")], []]
        foot = [[], [Span(self.gear.words["tui.help"], "dim")]]
        body = self.gear.lines(width, max(1, height - len(head) - len(foot)))
        return (head + body + [[]] * (height - len(head) - len(foot) - len(body)) + foot)[:height]

    def reply_lines(self, cols: int) -> list:
        """The line to type to OVOS in, above the status line."""
        line = [Span("› ", "accent bold"), Span(fit(self.reply, cols - 6)), Span("█", "accent")]
        return [render(line, cols, 2, self.truecolor),
                render([Span("Enter says it · Esc stops", "dim")], cols, 4, self.truecolor)]

    def page_column(self, body: list, width: int, cols: int, height: int, centred: bool = False) -> list:
        """The page's lines in a column ``cols`` wide and ``height`` high: the text block in the middle across, and
        down too when ``centred``; cut with … when it is too long."""
        if len(body) > height:
            body = body[:max(0, height - 1)] + [[Span("…", "dim")]]
        left = max(0, (cols - min(width, max([line_width(line) for line in body] + [1]))) // 2)
        top = (height - len(body)) // 2 if centred else 0
        lines = [render(line, cols, left, self.truecolor) for line in body]
        return [" " * cols] * top + lines + [""] * (height - top - len(lines))

    def page_body(self, ns, width: int) -> list:
        """The page's lines, with the pager, the answers to choose from and the field to type in."""
        page, body = self.page, []
        if ns.entry and ns.entry.count > 1:
            body += [[Span(f"‹ {ns.entry.index + 1} / {ns.entry.count} ›", "dim"), Span("   ← → turns the page", "dim")], []]
        body += page.lines
        if page.choices:
            body.append([])
            if page.side_by_side:
                row = []
                for n, choice in enumerate(page.choices):
                    row += [Span("  ")] if row else []
                    row.append(Span(f"[ {choice.label} ]", "reverse bold" if n == self.selected else "bold"))
                body.append(row)
                body.append([Span("← → choose · Enter answers", "dim")])
            else:
                for n, choice in enumerate(page.choices):
                    mark = "›" if n == self.selected else " "
                    body += wrap([Span(choice.label, "reverse" if n == self.selected else "")], width,
                                 first=f"{mark} ", rest="  ", style="accent")
                body.append([Span("↑ ↓ choose · Enter answers", "dim")])
        if page.field:
            f = page.field
            body += wrap([Span(f.prompt, "bold")], width) + [[]]
            shown = "•" * len(self.typed) if f.secret else self.typed
            box = max(12, min(width - 4, 50))
            inside = [Span(fit(shown, box - 1)), Span("█", "accent")] if shown or not f.placeholder else \
                [Span("█", "accent"), Span(fit(f.placeholder, box - 1), "dim")]
            pad = box - sum(width_of(s.text) for s in inside)
            body.append([Span("▏", "dim")] + inside + [Span(" " * max(0, pad)), Span("▕", "dim")])
            body.append([Span("type · Enter sends · Esc clears", "dim")])
        return body

    def bubble(self, text: str, width: int, cols: int, now: float, accent: bool = False, tail: str = "up") -> list:
        """A speech bubble from the face, the words shown as far as they have been said. Its tail points ``up``
        to a face above it, or ``left`` to a face beside it."""
        words = text.split()
        start, seconds = self.reveal
        shown = len(words) if seconds <= 0 else max(1, math.ceil(len(words) * min(1.0, (now - start) / seconds)))
        # the bubble is as big as the whole line will be, so it doesn't grow while the words come
        inner = max([4] + [line_width(line) for line in wrap([Span(text)], width - 4)])
        lines = wrap([Span(" ".join(words[:shown]))], inner)[-BUBBLE_LINES:]
        edge = "accent" if accent else "dim"
        left = max(0, (cols - inner - 4) // 2)
        mid = (inner + 2) // 2
        top = "╭" + ("─" * (mid - 1) + "╯ ╰" + "─" * (inner - mid) if tail == "up" else "─" * (inner + 2)) + "╮"
        rows = [[Span("  " + top, edge)]]
        for n, line in enumerate(lines):
            lead = "─┤ " if tail == "left" and n == (len(lines) - 1) // 2 else "  │ "
            pad = inner - line_width(line)
            rows.append([Span(lead.rjust(4), edge)] + [Span(s.text, "bold") for s in line] + [Span(" " * pad + " │", edge)])
        rows.append([Span("  ╰" + "─" * (inner + 2) + "╯", edge)])
        return [render(row, cols, max(0, left - 2), self.truecolor) for row in rows]

    def face_lines(self, cols: int, height: int, now: float) -> list:
        """The face, drawn again only when its pose, the size or the face itself changed."""
        pose = self.face_model.pose(now)
        key = (pose, cols, height, self.face_name)
        if key != self.drawn:
            canvas = Canvas(cols, height * 2, self.face.background)
            self.face.draw(canvas, pose, Place(self.face.box, cols, height * 2))
            self.face_rows, self.drawn = canvas.rows(self.truecolor), key
        return list(self.face_rows)

    def status_line(self, cols: int, ns, now: float) -> str:
        if self.connected:
            left = f"● {self.where}"
        else:
            left = f"○ {self.where} – {self.fault or 'connecting…'}"
        if now < self.notice_until:
            right = self.notice
        elif self.asking and self.reply is None:
            right = "type an answer"
        elif self.gear:
            right = "settings"
        elif ns and self.page:
            right = f"{ns.skill_id} · {ns.template}"
        elif self.core and self.core.up:
            right = f"{self.face.title}   space talk  ↵ type  s settings  q quit"
        else:
            right = f"{self.face.title}   s settings  f face  q quit"
        room = cols - width_of(right) - 2
        if room < 10:
            return DIM + fit(left, cols) + RESET
        return DIM + fit(left, room).ljust(room) + "  " + right + RESET

    # ---- running -----------------------------------------------------------------

    async def run(self, screen, read=None) -> None:
        """Connects, and draws at up to FPS frames a second until a quit key."""
        client = asyncio.ensure_future(self.client.run())
        core = asyncio.ensure_future(self.core.run()) if self.core else None
        try:
            with screen:
                while not self.done.is_set():
                    if read:
                        for name in parse(read()):
                            self.key(name)
                    cols, rows = screen.measure()
                    screen.show(self.lines(cols, rows))
                    try:
                        await asyncio.wait_for(self.done.wait(), 1 / FPS)
                    except asyncio.TimeoutError:
                        pass
        finally:
            client.cancel()
            if core:
                core.cancel()
