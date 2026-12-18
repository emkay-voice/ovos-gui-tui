from ovos_gui_tui import protocol as p
from ovos_gui_tui.state import GuiState, Namespace, page_lines

D = "default"


def test_the_last_template_is_on_screen_and_idle_shows_the_one_beneath():
    s = GuiState()
    s.apply(p.Template("a", "SYSTEM_text", {"text": "A"}, D))
    s.apply(p.Template("b", "SYSTEM_text", {"text": "B"}, D))
    assert s.current.skill_id == "b"
    s.apply(p.Template("b", "SYSTEM_idle", {}, D))
    assert s.current.skill_id == "a"


def test_data_is_replaced_not_merged():
    s = GuiState()
    s.apply(p.Template("a", "SYSTEM_text", {"title": "T", "text": "A"}, D))
    s.apply(p.SessionUpdate("a", {"text": "B"}, D))
    assert s.current.data == {"text": "B"}


def test_activate_deactivate_idle_snapshot():
    s = GuiState()
    s.apply(p.Template("a", "x", {}, D))
    s.apply(p.Template("b", "y", {}, D))
    s.apply(p.Activated("a", D))
    assert [ns.skill_id for ns in s.stack] == ["a", "b"]
    s.apply(p.Deactivated("a", D))
    assert s.current.skill_id == "b"
    s.apply(p.Idle(D))
    assert s.current is None
    s.apply(p.Snapshot(D, [p.StackEntry("c", "z", {"n": 1})], {"gui.ambient.clock": {"t": 1}, "other": {}}))
    assert s.current.data == {"n": 1} and s.ambient == {"gui.ambient.clock": {"t": 1}}


def test_a_page_as_words():
    ns = Namespace("k", "SYSTEM_list", {"title": "Shopping", "items": [{"title": "milk"}, "eggs"], "image": "x.png"})
    assert page_lines(ns) == ["Shopping", "• milk", "• eggs"]
