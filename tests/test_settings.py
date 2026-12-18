import asyncio
import json
import time

from ovos_gui_tui import protocol as p
from ovos_gui_tui import settings
from ovos_gui_tui.app import App
from ovos_gui_tui.core import CoreLink


def test_take_checks_every_setting():
    assert settings.take({"face": "owl", "speech": "yes", "sleep": False, "sleep_from": "25:00", "sleep_to": "07:30",
                          "other": 1}, faces=["emkay"]) == {"sleep": False, "sleep_to": "07:30"}


def test_bedtime_across_midnight_and_within_a_day():
    assert settings.in_bedtime(23, 30, "22:00", "06:00") and settings.in_bedtime(5, 0, "22:00", "06:00")
    assert not settings.in_bedtime(12, 0, "22:00", "06:00")
    assert settings.in_bedtime(14, 0, "13:00", "15:00") and not settings.in_bedtime(16, 0, "13:00", "15:00")


def test_saved_in_the_config_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert settings.load() == settings.DEFAULTS
    settings.save({**settings.DEFAULTS, "face": "mark1", "speech": False})
    assert settings.load()["face"] == "mark1" and not settings.load()["speech"]
    assert (tmp_path / "ovos-gui-tui" / "screen.json").exists()


def app(**kw):
    clock = [0.0]
    a = App(None, clock=lambda: clock[0], **kw)
    return a, clock


def test_the_control_panel_asks_and_changes_them_over_the_core_bus():
    saved = []
    core = CoreLink("ws://unused")
    a, _ = app(core=core, save=saved.append)
    answer = core.handlers["ovos.screen.settings.get"]({})
    assert answer["face"] == "emkay" and {"value": "mark1", "label": "Mark 1"} in answer["faces"]
    answer = core.handlers["ovos.screen.settings.set"]({"face": "mark1", "speech": False, "face_size": 3})
    assert a.face_name == "mark1" and a.face.title == "Mark 1" and answer["speech"] is False
    assert saved and saved[-1]["face"] == "mark1"


def test_an_answer_goes_back_as_the_response_with_the_asking_context():
    core = CoreLink("ws://unused")
    core.handlers["ovos.screen.settings.get"] = lambda data: {"face": "emkay"}
    sent = []

    class Socket:
        async def send(self, text):
            sent.append(json.loads(text))
    core.socket = Socket()
    asyncio.run(core.receive(json.dumps({"type": "ovos.screen.settings.get", "data": {}, "context": {"x": 1}})))
    asyncio.run(core.receive(json.dumps({"type": "something.else", "data": {}})))
    assert sent == [{"type": "ovos.screen.settings.get.response", "data": {"face": "emkay"}, "context": {"x": 1}}]


def test_speech_bubbles_off_keeps_questions():
    a, clock = app(settings={"speech": False})
    a.on_frame(p.Status("speak", {"utterance": "Hello there"}, "default"))
    clock[0] = 3
    assert not any("Hello there" in l for l in a.lines(60, 20))
    a.on_frame(p.Status("speak", {"utterance": "Your name?", "expect_response": True}, "default"))
    clock[0] = 6
    assert any("Your name?" in l for l in a.lines(60, 20))


def test_the_face_sleeps_at_bedtime_once_nothing_has_happened_for_a_while():
    night = time.struct_time((2026, 12, 18, 23, 30, 0, 4, 352, 0))
    a, clock = app(local=lambda: night)
    a.lines(60, 20)
    assert not a.face_model.pose(clock[0]).asleep
    clock[0] = settings.SLEEP_AFTER + 1
    a.lines(60, 20)
    assert a.face_model.pose(clock[0]).asleep
    a.key("x")                                      # anything wakes it
    a.lines(60, 20)
    assert not a.face_model.pose(clock[0]).asleep
