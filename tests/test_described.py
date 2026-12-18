"""⚙ and the control panel's pages as text (panel.py, described.py, settingsview.py), against a stand-in panel."""
import io
import json
import urllib.error

import pytest

from ovos_gui_tui.app import App
from ovos_gui_tui.described import PageView
from ovos_gui_tui.panel import LocalScreen, Panel, PanelError
from ovos_gui_tui.settingsview import SettingsView
from ovos_gui_tui.text import plain

JAMS = {"page": {"id": "jams", "blocks": [
    {"type": "text", "ref": "b0", "text": {"key": "jams.intro"}, "steps": [{"key": "jams.s1"}]},
    {"type": "choice", "ref": "b1", "param": "period",
     "options": [{"value": "today", "label": {"key": "jams.today"}}, {"value": "week", "label": {"key": "jams.week"}}]},
    {"type": "status", "ref": "b2", "query": "ovos.jams.now", "text": {"key": "jams.playing"},
     "rows": [{"label": {"key": "jams.tempo"}, "value": "{bpm} bpm"}],
     "actions": [{"ref": "b2.a0", "label": {"key": "common.stop"}, "send": "ovos.jams.stop", "when": "playing"}]},
    {"type": "list", "ref": "b3", "query": "ovos.jams.list", "items": "jams", "key": "id", "title": "{name}",
     "actions": [{"ref": "b3.a0", "label": {"key": "common.play"}, "send": "ovos.jams.play"},
                 {"ref": "b3.a1", "label": {"key": "common.delete"}, "send": "ovos.jams.delete",
                  "confirm": {"key": "common.sure"}}]},
    {"type": "actions", "ref": "b4", "actions": [{"ref": "b4.a0", "label": {"key": "jams.reset"},
                                                  "send": "ovos.jams.reset", "confirm_text": "RESET"}]},
    {"type": "form", "ref": "b5", "send": "ovos.jams.set", "query": "ovos.jams.get", "fields": [
        {"name": "band", "type": "text", "label": {"key": "jams.band"}, "required": True},
        {"name": "drums", "type": "checkbox", "label": {"key": "jams.drums"}},
        {"name": "style", "type": "select", "label": {"key": "jams.style"},
         "options": [{"value": "rock", "label": "Rock"}, {"value": "jazz", "label": "Jazz"}]},
        {"name": "bpm", "type": "slider", "label": {"key": "jams.tempo"}, "min": 60, "max": 200, "step": 5,
         "show_when": {"field": "drums", "value": True}}]},
    {"type": "qr", "ref": "b6", "advanced": True}]},
    "strings": {"jams.intro": "Play along.", "jams.s1": "Pick a jam.", "jams.today": "Today", "jams.week": "Week",
                "jams.playing": "{name} is playing.", "jams.tempo": "Tempo", "jams.reset": "Forget all",
                "jams.band": "Band", "jams.drums": "With drums", "jams.style": "Style"}}


class StandIn:
    """The panel's answers for one page, and what was asked of it."""

    def __init__(self, token="secret12", given=None):
        self.token, self.needed = given, token
        self.now = {"playing": True, "name": "Blues", "bpm": 120}
        self.jams = [{"id": "a", "name": "Blues"}, {"id": "b", "name": "Funk"}]
        self.values = {"band": "The Emkays", "drums": False, "style": "rock", "bpm": 120}
        self.sent = []

    def page(self, page_id, lang):
        return JAMS

    def query(self, page_id, ref, params):
        self.sent.append(("query", ref, params))
        return dict(self.now) if ref == "b2" else {"jams": list(self.jams)}

    def act(self, page_id, ref, key=None, value=None, privileged=True):
        if privileged and self.token != self.needed:
            raise PanelError(403, "this needs the access token")
        self.sent.append(("act", ref, key))
        if ref == "b3.a1":
            self.jams = [j for j in self.jams if j["id"] != key]
        return {}

    def options(self, page_id, ref, field):
        return {}

    def form(self, page_id, ref):
        return {"values": dict(self.values)}

    def save(self, page_id, ref, values):
        if self.token != self.needed:
            raise PanelError(403, "this needs the access token")
        self.sent.append(("save", values))
        self.values.update(values)
        return {}


def view(source=None):
    source = source or StandIn(given="secret12")
    return PageView(source, "jams", "en", browser="http://device:8500/jams", clock=lambda: 0.0), source


def text(v, width=60):
    lines, items = v.lines(width, 100)
    return "\n".join(plain(line) for line in lines), items


def press(v, *keys):
    for k in keys:
        _, items = v.lines(60, 100)
        v.key(k, items)


def test_every_block_as_text():
    v, source = view()
    shown, items = text(v)
    for words in ("Play along.", "1. Pick a jam.", "Today", "Blues is playing.", "Tempo: 120 bpm", "[ Stop ]",
                  "Blues  [ Play ] [ Delete ]", "[ Forget all ]", "Band  ▏The Emkays▕", "[ ] With drums",
                  "Style  ‹ Rock ›", "[ Save ]", "▸ Advanced"):
        assert words in shown, words
    assert "Tempo  ▏" not in shown                      # shown only with drums
    assert ("query", "b2", {"period": "today"}) in source.sent   # a choice's value goes with every query
    assert "› " in shown.splitlines()[3]                 # the first item is chosen


def test_folded_parts_and_ones_only_a_browser_has():
    v, _ = view()
    press(v, "up", "enter")                              # up from the first item is the last: Advanced
    shown, _ = text(v)
    assert "▾ Advanced" in shown and "only in the control panel in a browser" in shown
    assert "http://device:8500/jams" in shown


def test_a_choice_asks_again():
    v, source = view()
    press(v, "right")
    assert ("query", "b2", {"period": "week"}) in source.sent


def test_a_button_in_a_row_asks_first_and_then_goes():
    v, source = view()
    press(v, "down", "down", "right", "enter")           # Funk's row? no: the first row, Blues; Delete
    assert v.confirm and "Are you sure?" in text(v)[0]
    press(v, "enter")
    assert ("act", "b3.a1", "a") in source.sent and "Blues  [" not in text(v)[0]


def test_esc_takes_back_a_question():
    v, source = view()
    press(v, "down", "down", "right", "enter", "escape")
    assert not [s for s in source.sent if s[0] == "act"]


def test_a_word_to_type_before_it_goes():
    v, source = view()
    press(v, "down", "down", "down", "down", "enter", *"RESE", "enter")
    assert "did not match" in text(v)[0] and not [s for s in source.sent if s[0] == "act"]
    press(v, "enter", *"RESET", "enter")
    assert ("act", "b4.a0", None) in source.sent


def test_a_form_is_changed_and_saved():
    v, source = view()
    press(v, *["down"] * 5)                              # Band
    press(v, "enter", *" 2", "enter", "down", "enter", "down", "right")
    shown, _ = text(v)
    assert "[x] With drums" in shown and "Tempo  ▏120▕" in shown and "Style  ‹ Jazz ›" in shown
    assert "Changed" in shown
    press(v, "down", "right", "right", "down", "enter")  # Tempo up two steps, then Save
    assert ("save", {"band": "The Emkays 2", "drums": True, "style": "jazz", "bpm": 130}) in source.sent
    assert "Saved." in text(v)[0] and "Changed" not in text(v)[0]


def test_a_needed_field():
    v, source = view()
    press(v, *["down"] * 5, "enter", *["backspace"] * 20, "enter")
    press(v, *["down"] * 3, "enter")
    assert "Fill in: Band" in text(v)[0] and not [s for s in source.sent if s[0] == "save"]


def test_locked_asks_for_the_token_and_then_does_it():
    source = StandIn(given=None)
    v, _ = view(source)
    press(v, "down", "down", "enter")                    # Play, without the token
    shown, _ = text(v)
    assert "The settings are locked." in shown and "[ Unlock ]" in shown
    press(v, "up", "up", "up")                           # back to the top: Unlock
    _, items = v.lines(60, 100)
    v.focus = 0
    press(v, "enter", *"nope", "enter")
    assert "didn't open them" in text(v)[0] and v.locked
    v.focus = 0
    press(v, "enter", *"secret12", "enter")
    assert ("act", "b3.a0", "a") in source.sent and not v.locked
    assert "•" * 8 not in text(v)[0]                     # the token isn't left on screen


def test_this_screens_own_page_is_answered_here():
    a = App(None, clock=lambda: 0.0)
    local = LocalScreen(a.screen_settings, a.change_settings)
    got = local.page("screen", "da-DK")
    assert got["strings"]["screen.face"] == "Ansigt" and got["page"]["blocks"][1]["ref"] == "b1"
    v = PageView(local, "screen", "da-DK", clock=lambda: 0.0)
    assert "Ansigt  ‹ Emkay ›" in text(v)[0]
    press(v, "right")                                    # the face, to the next
    press(v, "up", "enter")                              # up from the first item is the last: Save
    assert a.face_name == "visage"


def test_the_menu_puts_this_screen_first_and_says_where_the_others_are():
    class Nav(StandIn):
        def nav(self):
            return {"groups": [{"id": "everyday", "label": "Everyday", "level": "everyday"},
                               {"id": "music", "key": "nav.group.music", "label": "Music", "level": "everyday"},
                               {"id": "maintenance", "label": "Maintenance", "level": "advanced"}],
                    "pages": [{"id": "dashboard", "path": "/", "label": "Dashboard", "group": "everyday"},
                              {"id": "screen", "path": "/screen", "label": "Screen", "group": "screen",
                               "described": True},
                              {"id": "jams", "path": "/jams", "label": "Jam band", "group": "music",
                               "described": True},
                              {"id": "skills", "path": "/skills", "label": "Skills", "group": "maintenance"}]}

        def strings(self, lang):
            return {"nav.group.music": "Musik"}

        def url(self, path):
            return "http://device:8500" + path

    a = App(None, clock=lambda: 0.0)
    gear = SettingsView(LocalScreen(a.screen_settings, a.change_settings), Nav(given="secret12"), "da",
                        clock=lambda: 0.0)
    shown = "\n".join(plain(line) for line in gear.lines(60, 40))
    assert shown.splitlines()[0] == "› Skærm" and shown.count("Screen") == 0
    assert "Dashboard ↗" in shown and "Musik" in shown and "Jam band" in shown and "Skills" not in shown
    gear.key("down")
    gear.lines(60, 40)
    gear.key("enter")                                    # Dashboard: only in a browser
    assert "http://device:8500/" in "\n".join(plain(line) for line in gear.lines(60, 40))
    gear.key("down")
    gear.lines(60, 40)
    gear.key("enter")                                    # Jam band
    assert gear.title() == "Settings › Jam band" and "Play along." in "\n".join(
        plain(line) for line in gear.lines(60, 40))
    assert gear.key("escape") and gear.title() == "Settings"
    assert not gear.key("escape")                        # out of ⚙


def test_s_opens_settings_and_esc_closes_them():
    a = App(None, clock=lambda: 0.0)
    a.key("s")
    assert a.gear and "⚙ Settings" in "".join(a.lines(100, 30))
    a.key("escape")
    assert a.gear is None and not a.done.is_set()


def answer(status, body):
    def opener(request, timeout):
        if status != 200:
            raise urllib.error.HTTPError(request.full_url, status, "no", {}, io.BytesIO(json.dumps(body).encode()))
        return io.BytesIO(json.dumps(body).encode())
    return opener


def test_the_panel_over_http():
    seen = []

    def opener(request, timeout):
        seen.append((request.full_url, request.get_header("Authorization"), request.data))
        return io.BytesIO(b'{"jams": []}')
    panel = Panel("http://device:8500", "secret12", opener=opener)
    assert panel.query("jams", "b3", {"period": "week"}) == {"jams": []}
    assert seen[-1] == ("http://device:8500/api/cp/jams/query", "Bearer secret12",
                        b'{"ref": "b3", "params": {"period": "week"}}')
    panel.act("jams", "b3.a0", "a", privileged=False)
    assert seen[-1][0].endswith("/api/cp/jams/act-open")
    with pytest.raises(PanelError) as e:
        Panel("http://device:8500", opener=answer(403, {"detail": "this needs the access token"})).form("j", "b5.form")
    assert e.value.locked and str(e.value) == "this needs the access token"
