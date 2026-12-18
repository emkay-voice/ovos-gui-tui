import time

from ovos_gui_tui.keys import parse
from ovos_gui_tui.markdown import markdown
from ovos_gui_tui.pages import big, render_page
from ovos_gui_tui.text import Span, plain, wrap


def words(page):
    return [plain(line) for line in page.lines]


def test_wrap_keeps_styles_and_hangs_under_the_bullet():
    lines = wrap([Span("one two "), Span("three", "bold"), Span(" four five six")], 12, first="• ", rest="  ")
    assert [plain(l) for l in lines] == ["• one two", "  three four", "  five six"]
    assert any(s.style == "bold" and s.text.strip() == "three" for s in lines[1])


def test_markdown_blocks():
    out = [plain(l) for l in markdown("# Title\n\nSome **bold** and `code`.\n\n- a\n  - b\n1. one\n\n> said\n\n---\n"
                                      "| Day | °C |\n| --- | ---: |\n| Sat | 4 |\n\n```\nx = 1\n```", 30)]
    assert out[0] == "Title" and "Some bold and code." in out
    assert "• a" in out and "  • b" in out and "1. one" in out and "│ said" in out
    assert "─" * 30 in out and "Day │ °C" in out and "Sat │  4" in out and "  x = 1" in out


def test_markdown_is_never_anything_but_text():
    assert [plain(l) for l in markdown("<script>alert(1)</script> [a](javascript:x) ![cat](x.png)", 60)] == \
        ["<script>alert(1)</script> a ▣ cat"]


def test_text_pages():
    assert words(render_page("SYSTEM_text", {"title": "T", "text": "a\nb"}, 40, 0)) == ["T", "", "a", "b"]
    md = render_page("SYSTEM_text", {"text": "## Hi\n\n- x", "format": "markdown"}, 40, 0)
    assert words(md) == ["Hi", "", "• x"]
    assert words(render_page("SYSTEM_list", {"title": "L", "items": [{"title": "a", "subtitle": "b"}]}, 40, 0)) == \
        ["L", "", "• a – b"]
    assert "Hi" in words(render_page("SYSTEM_html", {"html": "<h1>Hi</h1><script>bad()</script>"}, 40, 0))


def test_answers_are_the_interaction_events_gui1_names():
    confirm = render_page("SYSTEM_confirm", {"question": "Sure?", "yes_label": "Do it"}, 40, 0)
    assert [(c.label, c.event, c.data) for c in confirm.choices] == \
        [("Do it", "confirm", {"answer": True}), ("No", "confirm", {"answer": False})] and confirm.side_by_side
    select = render_page("SYSTEM_select", {"prompt": "Which?", "items": [{"label": "Blue", "value": "b"},
                                                                         {"label": "bad"}]}, 40, 0)
    assert [(c.label, c.data) for c in select.choices] == [("Blue", {"value": "b"})]
    field = render_page("SYSTEM_input", {"prompt": "Name?", "secret": True}, 40, 0).field
    assert field.prompt == "Name?" and field.secret


def test_a_system_template_this_client_lacks_leaves_the_face_and_a_skills_own_page_shows_its_words():
    assert render_page("SYSTEM_hologram", {"text": "x"}, 40, 0) is None
    assert render_page("SYSTEM_idle", {}, 40, 0) is None
    assert words(render_page("my_page.qml", {"title": "T", "text": "x"}, 40, 0)) == ["T", "", "x"]
    assert render_page("my_page.qml", {"image": "x.png"}, 40, 0) is None


def test_clock_timer_weather_player():
    assert len(big("12:34")) == 3
    timer = render_page("SYSTEM_timer", {"label": "Eggs", "end_time": time.time() - 5}, 40, 0)
    assert any("Time's up" in w for w in words(timer))
    weather = words(render_page("SYSTEM_weather", {"location": "Kvistgård", "current_temp": 4, "condition": "Cloudy"},
                                40, 0))
    assert weather[0] == "Kvistgård" and "4°  Cloudy" in weather
    ocp = words(render_page("OVOSSyncPlayer", {"title": "B", "status": "Playing", "position": 60000, "length": 120000,
                                               "playlist": [{"title": "B"}, {"title": "C"}]}, 40, 0))
    assert "1:00" in "".join(ocp) and "  C" in ocp
    player = render_page("SYSTEM_audio_player", {"title": "Song", "playing": True}, 40, 0)
    assert player.choices[0].event == "ovos.common_play.pause"


def test_keys():
    assert parse("a\x1b[A\x1b[B\x1b[C\x1b[D\r\x7f\x1b\t\x1b[Z\x03") == \
        ["a", "up", "down", "right", "left", "enter", "backspace", "escape", "tab", "backtab", "ctrl-c"]
    assert parse("\x1b[1;5C") == []  # a sequence it doesn't know is skipped, not typed
