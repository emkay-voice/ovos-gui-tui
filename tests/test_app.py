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
    assert any("Hello there" in plain(l) for l in a.lines(60, 20))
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
             Pose(happy=True), Pose(wink=True), Pose(lid=0.5, frown=True), Pose(asleep=True, lid=1.0)]
    for face in FACES.values():
        for w, h in ((20, 8), (80, 50), (200, 60)):
            c = Canvas(w, h)
            for pose in poses:
                face().draw(c, pose, Place(face.box, w, h))
            assert len(c.rows()) == h // 2 and len(c.rows(truecolor=False)) == h // 2


def test_256_colours_keep_dark_greys_dark():
    from ovos_gui_tui.canvas import _xterm256
    assert _xterm256(38, (5, 5, 5)) == "38;5;16"
    assert _xterm256(38, (250, 250, 250)) == "38;5;231"
    assert _xterm256(38, (128, 128, 128)) == "38;5;244"
