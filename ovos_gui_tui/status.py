"""The status topics a GUI-1 screen follows, and what each one means for the face.

The adapter forwards some bus messages to the screen as ``status`` frames. Their
GUI-1 names (gui-1.md 5.3) are on the left; older adapters send the legacy
Mycroft bus names, which ``LEGACY`` turns into the GUI-1 names first. The same
table is in ovos-gui-web (src/status.ts) and ovos-gui-visage (lib/status_topics.dart).
"""
from typing import Optional

ROLES = {
    "ovos.listener.wakeword": "listen_start",
    "ovos.listener.record.started": "listen_start",
    "ovos.listener.record.ended": "listen_end",
    "ovos.stt.failed": "failed",
    "ovos.utterance.handle": "think_start",
    "ovos.intent.handler.start": "think_start",
    "ovos.intent.handler.complete": "think_end",
    "ovos.intent.handler.error": "failed",
    # nothing could answer: thinking ends, and the face is sad for a moment
    "ovos.intent.unmatched": "unmatched",
    # … or OVOS' "I don't understand" fallback skill took it
    "ovos.skills.fallback.ovos-skill-fallback-unknown.openvoiceos.start": "unmatched",
    "ovos.skills.fallback.skill-ovos-fallback-unknown.openvoiceos.start": "unmatched",
    "ovos.utterance.handled": "think_end",
    # what is said (data.utterance); data.expect_response is true for a question
    "ovos.utterance.speak": "said",
    "ovos.audio.output.started": "speak_start",
    "ovos.audio.output.ended": "speak_end",
    # the mouth shapes of what is being said: data.visemes = [[code, end_seconds], …]
    "ovos.audio.output.visemes": "visemes",
    "ovos.listener.sleep": "sleep",
    "ovos.listener.awoken": "awoken",
    # a skill asks for an expression: data.name, and data.seconds for how long (Emkay's, as visage's)
    "ovos.face.expression": "expression",
    # GUI-1 §5.5 (draft, OpenVoiceOS/architecture#303): expression, gesture, gaze, duration_ms
    "ovos.face.cue": "cue",
    # "stop": what was said and shown goes
    "ovos.stop": "stopped",
    # the room is dark (data.dark true) or light again (false): a resting face sleeps or wakes
    "ovos.face.dark": "dark",
}

LEGACY = {
    "recognizer_loop:wakeword": "ovos.listener.wakeword",
    "recognizer_loop:record_begin": "ovos.listener.record.started",
    "recognizer_loop:record_end": "ovos.listener.record.ended",
    "recognizer_loop:speech.recognition.unknown": "ovos.stt.failed",
    "recognizer_loop:utterance": "ovos.utterance.handle",
    "mycroft.skill.handler.start": "ovos.intent.handler.start",
    "mycroft.skill.handler.complete": "ovos.intent.handler.complete",
    "mycroft.skill.handler.error": "ovos.intent.handler.error",
    "complete_intent_failure": "ovos.intent.unmatched",
    "speak": "ovos.utterance.speak",
    "recognizer_loop:audio_output_start": "ovos.audio.output.started",
    "recognizer_loop:audio_output_end": "ovos.audio.output.ended",
    "enclosure.mouth.viseme_list": "ovos.audio.output.visemes",
    "recognizer_loop:sleep": "ovos.listener.sleep",
    "mycroft.awoken": "ovos.listener.awoken",
    "visage.face.expression": "ovos.face.expression",
    "mycroft.stop": "ovos.stop",
    "mycroft.audio.speech.stop": "ovos.stop",
}


def role_of(topic: str) -> Optional[str]:
    """What a status topic means for the face, or None for one it does not follow."""
    return ROLES.get(LEGACY.get(topic, topic))
