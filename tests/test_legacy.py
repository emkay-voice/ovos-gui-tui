"""The legacy bridge: ovos-gui's legacy stream in, GUI-1 frames out."""
import asyncio
import json

from ovos_gui_tui.legacy import LegacyBridge, LegacyState, template_of
from ovos_gui_tui.protocol import hello_frame, parse_frame


class FakeSocket:
    """A websocket the test feeds: ``feed`` a message, read what was ``sent``."""

    def __init__(self):
        self.inbox: asyncio.Queue = asyncio.Queue()
        self.sent = []

    def feed(self, m):
        self.inbox.put_nowait(json.dumps(m))

    async def send(self, text):
        self.sent.append(json.loads(text))

    def __aiter__(self):
        return self

    async def __anext__(self):
        return await self.inbox.get()

    async def close(self):
        pass


def test_template_names():
    assert template_of("SYSTEM_TextFrame.qml") == "SYSTEM_text"
    assert template_of("/skills/x/ui/weather.qml") == "weather"


def show(state, skill, page, data=None):
    state.apply({"type": "mycroft.session.list.insert", "namespace": "mycroft.system.active_skills",
                 "position": 0, "data": [{"skill_id": skill}]})
    if data:
        state.apply({"type": "mycroft.session.set", "namespace": skill, "data": data})
    state.apply({"type": "mycroft.gui.list.insert", "namespace": skill, "position": 0, "data": [{"url": page}]})


def test_state_shows_the_active_skill_first():
    st = LegacyState()
    show(st, "a.skill", "SYSTEM_TextFrame.qml", {"text": "hi"})
    show(st, "b.skill", "SYSTEM_ImageFrame.qml")
    assert [s["skill_id"] for s in st.shown()] == ["b.skill", "a.skill"]
    assert st.shown()[1]["template"] == "SYSTEM_text"
    st.apply({"type": "mycroft.session.list.remove", "namespace": "mycroft.system.active_skills",
              "position": 0, "items_number": 1})
    assert [s["skill_id"] for s in st.shown()] == ["a.skill"]


def frames(bridge):
    out = []
    while not bridge.out.empty():
        out.append(parse_frame(json.loads(bridge.out.get_nowait())))
    return out


def test_bridge_speaks_gui1():
    async def run():
        gui, core = FakeSocket(), FakeSocket()
        b = LegacyBridge(gui, core)
        await b.send(json.dumps(hello_frame()))
        kinds = [type(f).__name__ for f in frames(b)]
        assert kinds == ["Welcome", "Snapshot"]
        gui.feed({"type": "mycroft.session.list.insert", "namespace": "mycroft.system.active_skills",
                  "position": 0, "data": [{"skill_id": "t.skill"}]})
        gui.feed({"type": "mycroft.gui.list.insert", "namespace": "t.skill", "position": 0,
                  "data": [{"url": "SYSTEM_TextFrame.qml"}]})
        gui.feed({"type": "mycroft.session.set", "namespace": "t.skill", "data": {"text": "hello"}})
        await asyncio.sleep(0.1)
        got = frames(b)
        assert [type(f).__name__ for f in got] == ["Template", "Activated"]
        assert got[0].template == "SYSTEM_text" and got[0].data == {"text": "hello"}
        gui.feed({"type": "mycroft.session.set", "namespace": "t.skill", "data": {"text": "again"}})
        core.feed({"type": "recognizer_loop:wakeword", "data": {}})
        core.feed({"type": "something.else", "data": {}})
        await asyncio.sleep(0.1)
        kinds = [type(f).__name__ for f in frames(b)]
        assert sorted(kinds) == ["SessionUpdate", "Status"]
        await b.send(json.dumps({"type": "interaction", "namespace": "t.skill", "event": "ok", "data": {}}))
        assert gui.sent[-1] == {"type": "mycroft.events.triggered", "namespace": "t.skill", "event_name": "ok",
                                "parameters": {}}
        await b.close()
    asyncio.run(run())
