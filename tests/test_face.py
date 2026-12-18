from ovos_gui_tui.face import REST, FaceModel


def model():
    m = FaceModel(0.0)
    m.next_blink = 1e9  # no blinks in the way
    return m


def test_listen_think_speak_rest():
    m = model()
    m.handle("listen_start", {}, 1)
    assert m.pose(1.1).mode == "listening"
    m.handle("listen_end", {}, 2)
    assert m.pose(2.1).mode == "thinking"
    assert m.pose(2.1).glint is None and m.pose(5.0).glint is not None   # waiting after 2.5 s
    m.handle("speak_start", {}, 6)
    m.handle("visemes", {"visemes": [["0", 0.2], ["2", 0.4]]}, 6)
    assert [m.pose(t).viseme for t in (6.1, 6.3, 6.5)] == [0, 2, REST]
    m.handle("speak_end", {}, 7)
    assert m.pose(7.1).mode == "rest"


def test_sad_when_nothing_could_answer_then_back():
    m = model()
    m.handle("unmatched", {}, 1)
    assert m.pose(1.5).frown
    assert not m.pose(10).frown


def test_expressions_last_their_seconds_and_unknown_ones_rest():
    m = model()
    m.handle("expression", {"name": "happy", "seconds": 2}, 1)
    assert m.pose(2).happy and not m.pose(3.5).happy
    m.handle("expression", {"name": "no-such-face"}, 4)
    assert m.pose(5) == m.pose(5.0)


def test_asleep_while_the_listener_sleeps_or_the_room_is_dark():
    m = model()
    m.handle("sleep", {}, 1)
    assert m.pose(2).asleep
    m.handle("awoken", {}, 3)
    assert not m.pose(4).asleep
    m.handle("dark", {"dark": True}, 5)
    assert m.pose(6).asleep
    m.handle("dark", {"dark": False}, 7)
    assert not m.pose(8).asleep


def test_a_blink_now_and_then():
    m = FaceModel(0.0)
    m.next_blink = 3.0
    assert m.pose(3.05).lid == 1.0
    assert m.pose(3.5).lid == 0.0 and m.next_blink > 3.5


def test_a_face_cue_holds_its_expression_and_gaze_for_its_duration():
    m = model()
    m.handle("cue", {"expression": "happy", "gaze": "up_left", "duration_ms": 2000}, 1)
    pose = m.pose(2)
    assert pose.happy and pose.look == (-0.7, -0.7)
    assert not m.pose(3.5).happy and m.pose(3.5).look == (0.0, 0.0)


def test_a_face_cue_falls_back_to_what_the_face_draws():
    from ovos_gui_tui.face import cue_expression
    assert cue_expression(["no-such", "proud"]) == "proud"        # the producer's own list first
    assert cue_expression("skeptical") == "skeptical"
    assert cue_expression(["no-such"]) is None                    # unknown, no chain: neutral
    assert cue_expression("neutral") is None


def test_a_face_cue_leaves_out_what_it_does_not_name():
    m = model()
    m.handle("cue", {"expression": "sad"}, 1)
    m.handle("cue", {"gaze": "left"}, 2)
    pose = m.pose(3)
    assert pose.frown and pose.look == (-1.0, 0.0)
    m.handle("cue", {"expression": "neutral", "gaze": "centre"}, 4)
    assert not m.pose(5).frown and m.pose(5).look == (0.0, 0.0)


def test_face_cue_gestures():
    m = model()
    m.handle("cue", {"gesture": "wink", "side": "right"}, 1)
    assert m.pose(1.1).wink == "right" and m.pose(2).wink == ""
    m.handle("cue", {"gesture": "blink"}, 3)
    assert m.pose(3.05).lid == 1.0
    m.handle("cue", {"gesture": "roll_eyes"}, 4)
    assert m.pose(4.1).look == (0.0, -1.0)
