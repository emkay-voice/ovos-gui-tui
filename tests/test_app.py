import re

from ovos_gui_tui import protocol as p
from ovos_gui_tui.app import App
from ovos_gui_tui.canvas import Canvas
from ovos_gui_tui.faces import FACES, Place
from ovos_gui_tui.face import Pose

plain = lambda line: re.sub(r"\x1b\[[0-9;]*m", "", line)


def app():
    clock = [0.0]
    a = App(None, where="test", clock=lambda: clock[0])
    return a, clock


def status(name, **data):
    return p.Status(name, data, "default")


def test_the_screen_fills_the_terminal_with_the_status_line_last():
    a, _ = app()
    lines = a.lines(60, 20)
    assert len(lines) == 20 and plain(lines[-1]).startswith("○ test")


def test_what_is_said_shows_and_goes():
    a, clock = app()
    a.on_frame(status("speak", utterance="Hello there"))
    assert any("│ Hello" in plain(l) and "there" not in plain(l) for l in a.lines(60, 20))   # word by word
    clock[0] = 2
    assert any("│ Hello there │" in plain(l) for l in a.lines(60, 20))                     # in a bubble
    a.on_frame(status("recognizer_loop:audio_output_end"))
    clock[0] = 20
    assert not any("Hello there" in plain(l) for l in a.lines(60, 20))


def test_a_page_shows_as_words_and_names_its_skill():
    a, _ = app()
    a.on_frame(p.Template("weather.skill", "SYSTEM_text", {"title": "Sunny", "text": "21 degrees"}, "default"))
    text = [plain(l) for l in a.lines(60, 20)]
    assert any("Sunny" in l for l in text) and "weather.skill · SYSTEM_text" in text[-1]


def test_every_face_draws_every_pose_in_any_size():
    poses = [Pose(), Pose(mode="listening", phase=3), Pose(mode="thinking", glint=0.5), Pose(mode="speaking", viseme=0),
             Pose(happy=True), Pose(wink="left"), Pose(wink="right"), Pose(lid=0.5, frown=True), Pose(asleep=True, lid=1.0)]
    for make in FACES.values():
        face = make()
        for w, h in ((20, 8), (80, 50), (200, 60)):
            c = Canvas(w, h)
            for pose in poses:
                face.draw(c, pose, Place(face.box, w, h))
            assert len(c.rows()) == h // 2 and len(c.rows(truecolor=False)) == h // 2


def test_256_colours_keep_dark_greys_dark():
    from ovos_gui_tui.canvas import _xterm256
    assert _xterm256(38, (5, 5, 5)) == "38;5;16"
    assert _xterm256(38, (250, 250, 250)) == "38;5;231"
    assert _xterm256(38, (128, 128, 128)) == "38;5;244"


def template(skill, name, data, **entry):
    return p.Template(skill, name, data, "default", p.Entry(**entry) if entry else None)


def test_yes_or_no_goes_back_as_an_interaction():
    a, _ = app()
    a.on_frame(template("lights.skill", "SYSTEM_confirm", {"question": "Lights off?"}))
    assert any("[ Yes ]  [ No ]" in plain(l) for l in a.lines(60, 20))
    a.key("right")
    a.key("enter")
    assert a.last_sent == p.interaction_frame("lights.skill", "confirm", {"answer": False})


def test_choose_from_a_list():
    a, _ = app()
    a.on_frame(template("k", "SYSTEM_select", {"prompt": "Colour?", "items": [{"label": "Blue", "value": "b"},
                                                                          {"label": "Green", "value": "g"}]}))
    a.lines(60, 20)
    a.key("down")
    assert any("› Green" in plain(l) for l in a.lines(60, 20))
    a.key("enter")
    assert a.last_sent == p.interaction_frame("k", "select", {"value": "g"})


def test_type_an_answer_q_and_f_are_letters_there():
    a, _ = app()
    a.on_frame(template("k", "SYSTEM_input", {"prompt": "Your name?"}))
    a.lines(60, 20)
    for name in ["f", "r", "e", "d", "q", "backspace"]:
        a.key(name)
    assert any("fred█" in plain(l) for l in a.lines(60, 20)) and not a.done.is_set()
    a.key("enter")
    assert a.last_sent == p.interaction_frame("k", "input", {"text": "fred"})


def test_turn_the_page():
    a, _ = app()
    a.on_frame(template("recipe", "SYSTEM_text", {"text": "Step 2"}, index=1, count=3))
    assert any("‹ 2 / 3 ›" in plain(l) for l in a.lines(60, 20))
    a.key("right")
    assert a.last_sent == p.focus_frame("recipe", 2)
    a.last_sent = None
    a.on_frame(template("recipe", "SYSTEM_text", {"text": "Step 3"}, index=2, count=3))
    a.lines(60, 20)
    a.key("right")
    assert a.last_sent is None   # there is no page after the last


def test_a_question_over_a_page_unless_the_page_asks_it():
    a, clock = app()
    a.on_frame(template("math", "SYSTEM_text", {"title": "Fractions", "text": "3 of 8 pieces"}))
    a.on_frame(status("speak", utterance="How many are coloured?", expect_response=True))
    clock[0] = 5
    assert any("How many are coloured?" in plain(l) for l in a.lines(60, 24))
    a.on_frame(template("lights", "SYSTEM_confirm", {"question": "Lights off?"}))
    a.on_frame(status("speak", utterance="Lights off?", expect_response=True))
    clock[0] = 10
    assert sum("Lights off?" in plain(l) for l in a.lines(60, 24)) == 1
    a.on_frame(template("colour", "SYSTEM_select", {"prompt": "Which?", "items": [{"label": "Blue", "value": "b"}]}))
    assert not any("Lights off?" in plain(l) for l in a.lines(60, 24))   # asked on another page: gone


def test_on_a_wide_screen_the_page_is_beside_the_face():
    a, _ = app()
    a.on_frame(template("weather.skill", "SYSTEM_text", {"title": "Sunny", "text": "21 degrees"}))
    wide = a.lines(140, 30)
    assert len(wide) == 30 and any("▀" in l and "Sunny" in plain(l) for l in wide)   # face and page, one line
    narrow = a.lines(70, 30)
    assert not any("▀" in l and "Sunny" in plain(l) for l in narrow)                # face above the page


class FakeCore:
    """A core bus link that records what it is asked to send."""
    up = True

    def __init__(self):
        self.sent = []

    async def _nothing(self):
        return True

    def listen(self):
        self.sent.append(("listen",))
        return self._nothing()

    def say(self, text):
        self.sent.append(("say", text))
        return self._nothing()


def test_space_listens_and_enter_types_to_ovos():
    a, _ = app()
    a.core = FakeCore()
    a.key(" ")
    a.key("enter")
    for ch in "what time is it":
        a.key(ch)
    assert any("› what time is it█" in plain(l) for l in a.lines(60, 20))
    a.key("enter")
    assert a.core.sent == [("listen",), ("say", "what time is it")] and a.reply is None


def test_a_spoken_question_is_answered_by_typing():
    a, clock = app()
    a.core = FakeCore()
    a.on_frame(status("speak", utterance="What is your name?", expect_response=True))
    clock[0] = 3
    for ch in "fred":       # f is a letter here, not "next face"
        a.key(ch)
    a.key("enter")
    assert a.core.sent == [("say", "fred")] and a.face_name == "emkay"


def test_without_the_core_bus_keys_do_what_they_did():
    a, _ = app()
    a.key("enter")
    assert a.reply is None
    a.key("f")
    assert a.face_name == "visage"


def test_a_face_pack_of_your_own_and_one_this_client_cant_draw(tmp_path):
    import json
    import pytest
    from ovos_gui_tui.faces import PackError, load
    owl = {"format": "ovos-face/1", "name": "owl", "eyes": {"style": "lens", "expressive": True}, "mouth": "outline",
           "layout": {"full": {"eyes": [{"x": 150, "y": 250, "r": 100}, {"x": 330, "y": 250, "r": 100}],
                               "mouth": {"x": 240, "y": 450, "w": 200}}}, "palette": {"accent": "#FFAA00"}}
    (tmp_path / "owl.json").write_text(json.dumps(owl))
    face = load(str(tmp_path / "owl.json"))
    assert face.title == "owl" and face.accent == (255, 170, 0) and face.box == (0, 75, 480, 470)
    with pytest.raises(PackError):
        load(str((tmp_path / "robot.json"))) if (tmp_path / "robot.json").write_text(
            json.dumps({**owl, "eyes": "robot"})) else None
