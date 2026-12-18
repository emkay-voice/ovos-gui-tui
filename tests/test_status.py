from ovos_gui_tui.status import role_of


def test_gui1_names_and_legacy_names_mean_the_same():
    assert role_of("ovos.listener.record.started") == role_of("recognizer_loop:record_begin") == "listen_start"
    assert role_of("speak") == role_of("ovos.utterance.speak") == "said"
    assert role_of("enclosure.mouth.viseme_list") == "visemes"
    assert role_of("complete_intent_failure") == "unmatched"
    assert role_of("something.else") is None
