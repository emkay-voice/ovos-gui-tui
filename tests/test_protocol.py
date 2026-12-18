import pytest

from ovos_gui_tui import protocol as p


def test_hello_names_protocol_version_and_session():
    assert p.hello_frame("kitchen", "x/1") == {
        "type": "hello", "protocol": "ovos-gui-1", "version": 1, "session_id": "kitchen", "client": "x/1"}


def test_client_frames():
    assert p.interaction_frame("skill", "clicked") == {"type": "interaction", "namespace": "skill", "event": "clicked", "data": {}}
    assert p.focus_frame("skill", 2) == {"type": "focus", "namespace": "skill", "page_number": 2}


def test_every_server_frame():
    s = {"session_id": "default"}
    assert p.parse_frame({"type": "welcome", "protocol": "ovos-gui-1", "version": 1, "server": "a", **s}) == \
        p.Welcome("ovos-gui-1", 1, "default", "a")
    assert p.parse_frame({"type": "error", "reason": "no"}) == p.Error("no")
    t = p.parse_frame({"type": "template", "skill_id": "k", "template": "SYSTEM_text", "data": {"text": "hi"},
                       "index": 0, "page_count": 2, **s})
    assert t == p.Template("k", "SYSTEM_text", {"text": "hi"}, "default", p.Entry(0, 2))
    assert p.parse_frame({"type": "session_update", "skill_id": "k", "data": {}, **s}) == p.SessionUpdate("k", {}, "default")
    assert p.parse_frame({"type": "activated", "skill_id": "k", **s}) == p.Activated("k", "default")
    assert p.parse_frame({"type": "deactivated", "skill_id": "k", **s}) == p.Deactivated("k", "default")
    assert p.parse_frame({"type": "idle", **s}) == p.Idle("default")
    assert p.parse_frame({"type": "status", "event_name": "speak", "data": {}, **s}) == p.Status("speak", {}, "default")
    snap = p.parse_frame({"type": "snapshot", "stack": [{"skill_id": "k", "template": None, "data": {}}],
                          "ambient": {"gui.ambient.x": {"a": 1}}, **s})
    assert snap.stack == [p.StackEntry("k", None, {})] and snap.ambient == {"gui.ambient.x": {"a": 1}}


@pytest.mark.parametrize("bad", [
    [], {"type": "nope"}, {"type": "idle"},
    {"type": "welcome", "protocol": "ovos-gui-1", "version": "1", "session_id": "d", "server": "s"},
    {"type": "template", "skill_id": "k", "template": "t", "data": [], "session_id": "d"},
    {"type": "template", "skill_id": "k", "template": "t", "data": {}, "session_id": "d", "index": 2, "page_count": 2},
    {"type": "template", "skill_id": "k", "template": "t", "data": {}, "session_id": "d", "index": 0},
    {"type": "snapshot", "session_id": "d", "stack": {}},
])
def test_malformed_frames_are_refused(bad):
    with pytest.raises(p.FrameError):
        p.parse_frame(bad)
