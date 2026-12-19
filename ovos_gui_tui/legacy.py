"""GUI-1 over ovos-gui's legacy protocol, for an OVOS without a GUI-1 adapter (ovos-gui before 1.6).

``legacy_link(core_url)`` gives a link with the shape client.py expects (``send``, ``recv``,
``async for``, ``close``), so the rest of the screen runs exactly as it does against a real
adapter. Behind it, it does what mycroft-gui and visage do to reach ovos-gui:

    core bus  -> mycroft.gui.connected {gui_id, framework}
    core bus  <- mycroft.gui.port {gui_id, port}
    ws://host:port/gui -> mycroft.gui.connected   (ovos-gui then sends its whole state)

and turns ovos-gui's legacy stream (mycroft.session.*, mycroft.gui.list.*) into the GUI-1
frames an adapter would send. The core bus messages the face follows become ``status``
frames. The client's ``interaction`` and ``focus`` frames go back as mycroft-gui's
``mycroft.events.triggered``. This is a port of ovos-gui-web's src/gui1/legacy.ts, which
follows ovos-gui-visage lib/state/gui_state.dart.
"""
import asyncio
import copy
import json
import uuid
from typing import Dict, List, Optional
from urllib.parse import urlparse

from .protocol import PROTOCOL, VERSION
from .status import role_of

ACTIVE = "mycroft.system.active_skills"
FOCUS = "page_gained_focus"
#: how long to gather one change's legacy messages: ovos-gui may send a page before its data
SETTLE = 0.03

#: legacy page names for the GUI-1 templates (ovos-bus-client's frames, the legacy QML files)
ALIASES = {
    "SYSTEM_TextFrame": "SYSTEM_text",
    "SYSTEM_ImageFrame": "SYSTEM_image",
    "SYSTEM_AnimatedImageFrame": "SYSTEM_animated_image",
    "SYSTEM_HtmlFrame": "SYSTEM_html",
    "SYSTEM_UrlFrame": "SYSTEM_url",
    "SYSTEM_Status": "SYSTEM_status",
    "SYSTEM_Loading": "SYSTEM_loading",
    "SYSTEM_Face": "SYSTEM_face",
    "SYSTEM_InputBox": "SYSTEM_input",
}


def template_of(page: str) -> str:
    """The GUI-1 template a legacy page shows: its canonical name, or the page itself (a skill's own)."""
    name = str(page).split("/")[-1]
    if name.lower().endswith(".qml"):
        name = name[:-4]
    return ALIASES.get(name, name)


def _splice(lst: list, at: int, count: int, items=()) -> list:
    """JavaScript's splice: remove ``count`` at ``at``, put ``items`` there, return what was removed."""
    at = max(0, min(at, len(lst)))
    gone = lst[at:at + count]
    lst[at:at + count] = list(items)
    return gone


class LegacyState:
    """ovos-gui's legacy state as a client sees it. Pure: no network."""

    def __init__(self):
        self.active: List[str] = []
        self.namespaces: Dict[str, dict] = {}
        self.last_insert: Optional[str] = None

    def ns(self, nid: str) -> dict:
        return self.namespaces.setdefault(nid, {"data": {}, "pages": [], "focus": 0})

    def apply(self, m: dict) -> None:
        kind, nid = m.get("type"), m.get("namespace")
        at = int(m.get("position") or 0)
        count = int(m.get("items_number") or 1)
        prop = m.get("property")
        if kind == "mycroft.session.set":
            self.ns(nid)["data"].update(m.get("data") or {})
        elif kind == "mycroft.session.delete":
            self.ns(nid)["data"].pop(prop, None)
        elif kind == "mycroft.session.list.insert":
            if nid == ACTIVE:
                ids = [i.get("skill_id") for i in (m.get("data") or [])]
                _splice(self.active, at, 0, ids)
                self.last_insert = ids[-1] if ids else None
            else:
                _splice(self.ns(nid)["data"].setdefault(prop, []), at, 0, m.get("values") or [])
        elif kind == "mycroft.session.list.update":
            lst = self.ns(nid)["data"].get(prop)
            values = m.get("values") or []
            if isinstance(lst, list):
                _splice(lst, at, len(values), values)
        elif kind == "mycroft.session.list.move":
            lst = self.active if nid == ACTIVE else self.ns(nid)["data"].get(prop)
            if isinstance(lst, list):
                _splice(lst, int(m.get("to") or 0), 0, _splice(lst, int(m.get("from") or 0), count))
        elif kind == "mycroft.session.list.remove":
            if nid == ACTIVE:
                # ovos-gui drops a removed namespace's pages without sending gui.list.remove
                for gone in _splice(self.active, at, count):
                    self.ns(gone)["pages"], self.ns(gone)["focus"] = [], 0
            elif isinstance(self.ns(nid)["data"].get(prop), list):
                _splice(self.ns(nid)["data"][prop], at, count)
        elif kind == "mycroft.gui.list.insert":
            ns = self.ns(nid)
            i = self.active.index(nid) if nid in self.active else -1
            # ovos-gui moves an active namespace to the front before its first pages without saying so
            if not ns["pages"] and i > 0 and nid != self.last_insert:
                self.active.insert(0, self.active.pop(i))
            _splice(ns["pages"], at, 0, [str(p.get("page") or p.get("url")) for p in (m.get("data") or [])])
        elif kind == "mycroft.gui.list.move":
            pages = self.ns(nid)["pages"]
            _splice(pages, int(m.get("to") or 0), 0, _splice(pages, int(m.get("from") or 0), count))
        elif kind == "mycroft.gui.list.remove":
            ns = self.ns(nid)
            _splice(ns["pages"], at, count)
            ns["focus"] = min(ns["focus"], max(0, len(ns["pages"]) - 1))
        elif kind == "mycroft.events.triggered":
            if nid != "system" and m.get("event_name") == FOCUS:
                self.ns(nid)["focus"] = int((m.get("data") or {}).get("number") or 0)

    def shown(self) -> List[dict]:
        """What GUI-1 would hold: the active namespaces with pages, active first, each with its focused page."""
        out = []
        for nid in self.active:
            ns = self.ns(nid)
            if not ns["pages"]:
                continue
            index = min(ns["focus"], len(ns["pages"]) - 1)
            out.append({"skill_id": nid, "template": template_of(ns["pages"][index]), "data": ns["data"],
                        "index": index, "count": len(ns["pages"])})
        return out


class LegacyBridge:
    """A link to ovos-gui's legacy socket and the core bus that speaks GUI-1 to the client."""

    def __init__(self, gui, core, session_id: str = "default"):
        self.gui, self.core, self.session = gui, core, session_id
        self.state = LegacyState()
        self.last: List[dict] = []
        self.welcomed = False
        self.out: asyncio.Queue = asyncio.Queue()
        self.pending: Optional[asyncio.Handle] = None
        self.tasks = [asyncio.create_task(self._read(gui, self.from_gui)),
                      asyncio.create_task(self._read(core, self.from_core))]

    # ---- the link's shape (client.py) ----

    async def send(self, text: str) -> None:
        f = json.loads(text)
        kind = f.get("type")
        if kind == "hello":
            self.emit({"type": "welcome", "protocol": PROTOCOL, "version": VERSION, "session_id": self.session,
                       "server": "ovos-gui-tui legacy bridge"})
            self.welcomed = True
            shown = self.state.shown()
            self.emit({"type": "snapshot", "session_id": self.session, "stack": self._stack(shown)})
            self.last = copy.deepcopy(shown)
        elif kind == "interaction":
            await self._event(str(f.get("namespace")), str(f.get("event")), f.get("data") or {})
        elif kind == "focus":
            nid, n = str(f.get("namespace")), int(f.get("page_number") or 0)
            await self._event(nid, FOCUS, {"number": n, "skillId": nid})
            ns = self.state.ns(nid)
            # another of the namespace's pages: shown at once, as mycroft-gui turns its own pages
            if n != ns["focus"] and 0 <= n < len(ns["pages"]):
                ns["focus"] = n
                self.diff()

    async def recv(self) -> str:
        item = await self.out.get()
        if item is None:
            raise ConnectionError("ovos-gui closed the link")
        return item

    def __aiter__(self):
        return self

    async def __anext__(self) -> str:
        try:
            return await self.recv()
        except ConnectionError:
            raise StopAsyncIteration

    async def close(self) -> None:
        for t in self.tasks:
            t.cancel()
        for ws in (self.gui, self.core):
            try:
                await ws.close()
            except Exception:
                pass

    # ---- inside ----

    def emit(self, frame: dict) -> None:
        self.out.put_nowait(json.dumps(frame))

    async def _read(self, ws, handle) -> None:
        try:
            async for text in ws:
                try:
                    m = json.loads(text)
                except ValueError:
                    continue
                if isinstance(m, dict):
                    handle(m)
        except Exception:
            pass
        self.out.put_nowait(None)   # either socket gone: the client starts again

    async def _event(self, namespace: str, name: str, parameters: dict) -> None:
        """mycroft-gui's event shape: ``parameters``, and system events in the ``system`` namespace."""
        await self.gui.send(json.dumps({"type": "mycroft.events.triggered",
                                        "namespace": "system" if name.startswith("system.") else namespace,
                                        "event_name": name, "parameters": parameters}))

    def _stack(self, shown: List[dict]) -> List[dict]:
        return [{"skill_id": s["skill_id"], "template": s["template"], "data": s["data"], "index": s["index"],
                 "page_count": s["count"]} for s in shown]

    def from_gui(self, m: dict) -> None:
        self.state.apply(m)
        if not self.welcomed:
            return
        if self.pending is None:
            self.pending = asyncio.get_running_loop().call_later(SETTLE, self._settled)

    def _settled(self) -> None:
        self.pending = None
        self.diff()

    def diff(self) -> None:
        """The GUI-1 frames for what changed since last time."""
        nxt, prev, s = self.state.shown(), self.last, self.session
        ids = {n["skill_id"] for n in nxt}
        for old in prev:
            if old["skill_id"] not in ids:
                self.emit({"type": "deactivated", "skill_id": old["skill_id"], "session_id": s})
        for n in reversed(nxt):
            old = next((p for p in prev if p["skill_id"] == n["skill_id"]), None)
            if not old or any(old[k] != n[k] for k in ("template", "index", "count")):
                self.emit({"type": "template", "skill_id": n["skill_id"], "template": n["template"],
                           "data": n["data"], "session_id": s, "index": n["index"], "page_count": n["count"]})
            elif old["data"] != n["data"]:
                self.emit({"type": "session_update", "skill_id": n["skill_id"], "data": n["data"], "session_id": s})
        if nxt and (not prev or prev[0]["skill_id"] != nxt[0]["skill_id"]):
            self.emit({"type": "activated", "skill_id": nxt[0]["skill_id"], "session_id": s})
        if not nxt and prev:
            self.emit({"type": "idle", "session_id": s})
        self.last = copy.deepcopy(nxt)

    def from_core(self, m: dict) -> None:
        """Core bus messages the face follows (and gui.ambient.*, the face's own) become status frames."""
        topic = str(m.get("type") or "")
        if self.welcomed and (role_of(topic) or topic.startswith(("gui.ambient.", "ovos.face.", "visage.face."))):
            self.emit({"type": "status", "event_name": topic, "data": m.get("data") or {}, "session_id": self.session})


#: how long to wait for ovos-gui to answer with its port
PORT_TIMEOUT = 5.0


def legacy_link(core_url: str, session_id: str = "default"):
    """A link maker for client.py: the core bus at ``core_url``, and ovos-gui's legacy socket it names."""
    async def connect():
        import websockets
        gui_id = f"ovos-gui-tui-{uuid.uuid4().hex[:6]}"
        announce = {"gui_id": gui_id, "framework": "qt5"}
        core = await websockets.connect(core_url, max_size=None)
        try:
            await core.send(json.dumps({"type": "mycroft.gui.connected", "data": announce, "context": {}}))

            async def port():
                async for text in core:
                    m = json.loads(text)
                    if m.get("type") == "mycroft.gui.port" and (m.get("data") or {}).get("gui_id") == gui_id:
                        return int(m["data"]["port"])
            p = await asyncio.wait_for(port(), PORT_TIMEOUT)
            gui = await websockets.connect(f"ws://{urlparse(core_url).hostname}:{p}/gui", max_size=None)
        except BaseException:
            await core.close()
            raise
        bridge = LegacyBridge(gui, core, session_id)
        await gui.send(json.dumps({"type": "mycroft.gui.connected", **announce}))
        return bridge
    return connect
