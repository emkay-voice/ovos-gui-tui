"""The GUI-1 adapter wire protocol, version 1.

A GUI-1 client talks to the GUI-1 adapter (ovos-gui-plugin-visage serves it at
``ws://<host>:18182/gui1``) over one WebSocket. Every message is one JSON
object with a ``type``. The client speaks first:

    client -> {"type": "hello", "protocol": "ovos-gui-1", "version": 1,
               "session_id": "default", "client": "ovos-gui-tui/0.1.0"}
    server -> {"type": "welcome", "protocol": "ovos-gui-1", "version": 1,
               "session_id": "default", "server": "..."}

After the welcome the server sends the frames below, and the client may send
``interaction`` and ``focus`` frames back.

This module is pure: it builds the client's frames and turns one decoded server
frame into a typed ``Frame``, or raises ``FrameError``. Nothing here touches the
network. It follows ovos-gui-web's src/gui1/frames.ts and ovos-gui-visage's
lib/protocol/gui1_frames.dart.
"""
from dataclasses import dataclass, field
from typing import Optional, Union

PROTOCOL = "ovos-gui-1"
VERSION = 1
PORT = 18182
PATH = "/gui1"
DEFAULT_SESSION = "default"


# ---- what the client sends -----------------------------------------------------

def hello_frame(session_id: str = DEFAULT_SESSION, client: str = "ovos-gui-tui") -> dict:
    """The first frame: which protocol, which version and which session this client shows."""
    return {"type": "hello", "protocol": PROTOCOL, "version": VERSION,
            "session_id": session_id, "client": client}


def interaction_frame(namespace: str, event: str, data: Optional[dict] = None) -> dict:
    """Something the user did on a page (a button). The adapter emits it on the bus as ``gui.interaction``."""
    return {"type": "interaction", "namespace": namespace, "event": event, "data": data or {}}


def focus_frame(namespace: str, page_number: int) -> dict:
    """The user turned to a page, or touched it. The adapter emits it as ``gui.page.focus``."""
    return {"type": "focus", "namespace": namespace, "page_number": page_number}


# ---- what the server sends -----------------------------------------------------

@dataclass
class Entry:
    """Where the shown page sits in its namespace's pages: ``index`` of ``count``."""
    index: int
    count: int


@dataclass
class Welcome:
    protocol: str
    version: int
    session_id: str
    server: str


@dataclass
class Error:
    """The server refused something (a wrong hello, for one)."""
    reason: str


@dataclass
class Template:
    """A skill (its namespace) shows a template with this data. The data is whole: it replaces, never merges."""
    skill_id: str
    template: str
    data: dict
    session_id: str
    entry: Optional[Entry] = None


@dataclass
class SessionUpdate:
    """New data for the template a namespace already shows (whole, like ``Template``)."""
    skill_id: str
    data: dict
    session_id: str


@dataclass
class Activated:
    """A namespace comes to the front."""
    skill_id: str
    session_id: str


@dataclass
class Deactivated:
    """A namespace is gone."""
    skill_id: str
    session_id: str


@dataclass
class Idle:
    """Nothing is shown any more: back to the face."""
    session_id: str


@dataclass
class Status:
    """Something happened on the bus that a screen follows: listening, speaking, an expression …

    ``event_name`` is a GUI-1 status topic (``ovos.listener.record.started``) or an older
    bus name (``recognizer_loop:record_begin``); status.py says which ones the face follows.
    """
    event_name: str
    data: dict
    session_id: str


@dataclass
class StackEntry:
    skill_id: str
    template: Optional[str]          # None while the namespace has data but no template yet
    data: dict
    entry: Optional[Entry] = None


@dataclass
class Snapshot:
    """The whole screen at once, sent right after the welcome: the stack (active first) and the ambient topics."""
    session_id: str
    stack: list
    ambient: dict = field(default_factory=dict)


Frame = Union[Welcome, Error, Template, SessionUpdate, Activated, Deactivated, Idle, Status, Snapshot]


class FrameError(ValueError):
    """A server frame that is not one of the frames above, or has a missing or mistyped field."""


def _str(f: dict, key: str) -> str:
    v = f.get(key)
    if not isinstance(v, str):
        raise FrameError(f"{key} must be a string")
    return v


def _int(f: dict, key: str) -> int:
    v = f.get(key)
    if not isinstance(v, int) or isinstance(v, bool):
        raise FrameError(f"{key} must be an integer")
    return v


def _obj(f: dict, key: str) -> dict:
    v = f.get(key)
    if not isinstance(v, dict):
        raise FrameError(f"{key} must be an object")
    return v


def _entry(f: dict) -> Optional[Entry]:
    """``index`` and ``page_count`` come together or not at all, with 0 <= index < page_count."""
    index, count = f.get("index"), f.get("page_count")
    if index is None and count is None:
        return None
    if not (isinstance(index, int) and isinstance(count, int) and 0 <= index < count):
        raise FrameError(f"index {index} and page_count {count} must come together, with 0 <= index < page_count")
    return Entry(index, count)


def _stack_entry(e) -> StackEntry:
    if not isinstance(e, dict):
        raise FrameError("stack entries must be objects")
    template = e.get("template")
    if template is not None and not isinstance(template, str):
        raise FrameError("template must be a string or null")
    return StackEntry(_str(e, "skill_id"), template, _obj(e, "data"), _entry(e))


def parse_frame(raw) -> Frame:
    """One decoded server frame (a dict from ``json.loads``) as a typed frame."""
    if not isinstance(raw, dict):
        raise FrameError("not an object")
    f, kind = raw, raw.get("type")
    if kind == "welcome":
        return Welcome(_str(f, "protocol"), _int(f, "version"), _str(f, "session_id"), _str(f, "server"))
    if kind == "error":
        return Error(_str(f, "reason"))
    if kind == "template":
        return Template(_str(f, "skill_id"), _str(f, "template"), _obj(f, "data"), _str(f, "session_id"), _entry(f))
    if kind == "session_update":
        return SessionUpdate(_str(f, "skill_id"), _obj(f, "data"), _str(f, "session_id"))
    if kind == "activated":
        return Activated(_str(f, "skill_id"), _str(f, "session_id"))
    if kind == "deactivated":
        return Deactivated(_str(f, "skill_id"), _str(f, "session_id"))
    if kind == "idle":
        return Idle(_str(f, "session_id"))
    if kind == "status":
        return Status(_str(f, "event_name"), _obj(f, "data"), _str(f, "session_id"))
    if kind == "snapshot":
        stack = f.get("stack")
        if not isinstance(stack, list):
            raise FrameError("stack must be a list")
        ambient = f.get("ambient", {})
        if not isinstance(ambient, dict) or not all(isinstance(v, dict) for v in ambient.values()):
            raise FrameError("ambient must be an object of objects")
        return Snapshot(_str(f, "session_id"), [_stack_entry(e) for e in stack], dict(ambient))
    raise FrameError(f"unknown frame type {kind!r}")
