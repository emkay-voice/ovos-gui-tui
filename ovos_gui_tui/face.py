"""How the face moves: the status frames in, a ``Pose`` for any moment out.

A face (faces/pack.py, faces/mark1.py) only draws a pose; everything about
timing lives here, so every face listens, thinks, talks and blinks alike:

- listening from ``listen_start`` until the utterance is handled,
- thinking while a skill works on it (after 2.5 s the eyes' highlight spins: waiting),
- speaking from ``speak_start`` to ``speak_end``, the mouth following the visemes,
- a blink every few seconds, sad for a moment when nothing could answer,
- an expression, a gesture or a gaze when a skill asks for one: GUI-1's face cue (``ovos.face.cue``,
  the §5.5 draft in OpenVoiceOS/architecture#303), or Emkay's older ``ovos.face.expression``,
- asleep while the listener sleeps, or when the room is dark and nothing happens.
"""
import random
from dataclasses import dataclass
from typing import Optional

# Mycroft's viseme codes: 0 wide open, 1 tall oval, 2 round O, 3 half open, 4 closed (rest), 5 narrow, 6 tiny round.
REST = 4
# Mouth shapes for talking when no visemes came with the speech.
CHATTER = (0, 3, 2, 4, 3, 0, 5, 4, 1, 3)

BLINK_SECONDS = 0.16
WAITING_AFTER = 2.5      # thinking this long becomes waiting: the highlight spins
SAD_SECONDS = 2.5        # how long the face is sad when nothing could answer

# What each expression on Emkay's sheet looks like here. A terminal face can't draw them all, so many share a look;
# a name not in the table is shown as rest. Keys: lid (0 open, 1 closed), look (x right, y down, in eye radii),
# happy (closed ^^ eyes and a deep smile), wink (one eye ^: "left" or "right", the viewer's), frown, scale (bigger
# eyes), viseme, spin.
EXPRESSIONS = {
    "rest": {},
    "blink": {"lid": 1.0},
    "happy": {"happy": True}, "laughing": {"happy": True, "viseme": 0}, "proud": {"happy": True},
    "loving": {"happy": True}, "singing": {"happy": True, "viseme": 2}, "almost": {"happy": True},
    "wink": {"wink": "right"},
    "sad": {"frown": True, "lid": 0.3}, "shy": {"frown": True, "lid": 0.3, "look": (0.0, 0.6)},
    "tired": {"lid": 0.5, "frown": True}, "sleepy": {"lid": 0.6}, "yawning": {"lid": 0.6, "viseme": 0},
    "surprised": {"scale": 1.18, "viseme": 1},
    "skeptical": {"lid": 0.4}, "evil": {"lid": 0.4, "happy_mouth": True},
    "look-left": {"look": (-1.0, 0.0)}, "look-right": {"look": (1.0, 0.0)},
    "look-up": {"look": (0.0, -1.0)}, "look-down": {"look": (0.0, 1.0)},
    "thinking": {"look": (0.6, -0.8)}, "pondering": {"look": (-0.6, -0.8)}, "working": {"look": (0.0, 0.8)},
    "confused": {"look": (0.6, -0.8), "frown": True},
    "waiting": {"spin": True}, "dizzy": {"spin": True}, "crazy": {"spin": True, "scale": 1.18},
    "cross-eyed": {"spin": True}, "eye-roll": {"look": (0.0, -1.0)}, "panting": {"viseme": 0},
    # GUI-1 §5.5's names that the sheet spells otherwise
    "neutral": {}, "cross_eyed": {"spin": True},
}

# GUI-1 §5.5 (draft): a face cue's expressions fall back along this chain to one the face can draw.
CUE_FALLBACK = {"happy": "neutral", "sad": "neutral", "surprised": "neutral", "sleepy": "neutral",
                "thinking": "neutral", "pondering": "thinking", "confused": "thinking", "skeptical": "confused",
                "waiting": "neutral", "working": "thinking"}
# … and its gaze directions, the face's own (left is the viewer's left), as where the eyes look.
GAZE = {"centre": (0.0, 0.0), "left": (-1.0, 0.0), "right": (1.0, 0.0), "up": (0.0, -1.0), "down": (0.0, 1.0),
        "up_left": (-0.7, -0.7), "up_right": (0.7, -0.7), "down_left": (-0.7, 0.7), "down_right": (0.7, 0.7)}
GESTURE_SECONDS = 0.6   # a wink, a roll of the eyes: a move made once


def cue_expression(value):
    """The expression of a face cue this face draws: the first of the producer's list it knows, then the fallback
    chain of the last one, down to neutral (None: the face at rest)."""
    names = [value] if isinstance(value, str) else [v for v in value or [] if isinstance(v, str)]
    for name in names:
        if name in EXPRESSIONS:
            return None if name == "neutral" else name
    name = names[-1] if names else "neutral"
    while name in CUE_FALLBACK:
        name = CUE_FALLBACK[name]
        if name in EXPRESSIONS:
            return None if name == "neutral" else name
    return None


@dataclass(frozen=True)
class Pose:
    """Everything a face style needs to draw one frame. Equal poses look the same, so nothing is redrawn."""
    mode: str = "rest"                  # rest, listening, thinking or speaking
    lid: float = 0.0                    # 0 open … 1 closed
    look: tuple = (0.0, 0.0)
    glint: Optional[float] = None       # the highlight's angle in turns while it spins, else None
    happy: bool = False
    wink: str = ""                      # one eye closed ^: "left" or "right" (the viewer's)
    happy_mouth: bool = False
    frown: bool = False
    scale: float = 1.0
    viseme: int = REST
    asleep: bool = False
    phase: int = 0                      # a counter for styles that move by themselves (listening bars, Zzz, Mark 1)


class FaceModel:
    def __init__(self, now: float):
        self.started = now
        self.mode = "rest"
        self.mode_since = now
        self.visemes = []               # [(code, end_seconds)] of the line being spoken
        self.speak_since = now
        self.expression = None          # (name, until or None)
        self.listener_asleep = False
        self.dark = False
        self.night = False              # bedtime, as the screen's settings say (app.py)
        self.gaze = None                # (look, until or None) from a face cue
        self.gesture = None             # (pose changes, until) from a face cue
        self.next_blink = now + random.uniform(2.5, 6.0)

    # ---- events --------------------------------------------------------------

    def handle(self, role: str, data: dict, now: float) -> None:
        """One status role (status.py) and its data, at time ``now``."""
        if role == "listen_start":
            self._set("listening", now)
            self.expression = None
        elif role in ("listen_end", "think_start"):
            if self.mode != "speaking":
                self._set("thinking", now)
        elif role == "think_end":
            if self.mode == "thinking":
                self._set("rest", now)
        elif role == "speak_start":
            self._set("speaking", now)
            self.speak_since, self.visemes = now, []
        elif role == "visemes":
            self.visemes = _visemes(data.get("visemes"))
            self.speak_since = now
        elif role == "speak_end":
            self._set("rest", now)
            self.visemes = []
        elif role in ("unmatched", "failed"):
            self._set("rest", now)
            self.expression = ("sad", now + SAD_SECONDS)
        elif role == "stopped":
            self._set("rest", now)
            self.visemes, self.expression = [], None
        elif role == "expression":
            name = str(data.get("name", "rest"))
            seconds = data.get("seconds")
            until = now + float(seconds) if isinstance(seconds, (int, float)) and seconds > 0 else None
            self.expression = None if name == "rest" else (name, until)
        elif role == "cue":
            self.cue(data, now)
        elif role == "sleep":
            self.listener_asleep = True
        elif role == "awoken":
            self.listener_asleep = False
        elif role == "dark":
            self.dark = data.get("dark", True) is not False

    def cue(self, data: dict, now: float) -> None:
        """A GUI-1 face cue (§5.5 draft): ``expression``, ``gesture`` (+ ``side``), ``gaze``, ``duration_ms``.
        A field left out leaves that part of the face as it is."""
        ms = data.get("duration_ms")
        until = now + ms / 1000 if isinstance(ms, (int, float)) and ms > 0 else None
        if "expression" in data:
            name = cue_expression(data["expression"])
            self.expression = (name, until) if name else None
        if isinstance(data.get("gaze"), str):
            look = GAZE.get(data["gaze"]) or GAZE.get(data["gaze"].split("_")[-1], (0.0, 0.0))
            self.gaze = (look, until) if look != (0.0, 0.0) else None
        gesture = data.get("gesture")
        if gesture == "blink":
            self.next_blink = now
        elif gesture == "wink":
            side = "right" if data.get("side") == "right" else "left"
            self.gesture = ({"wink": side}, now + GESTURE_SECONDS)
        elif gesture == "roll_eyes":
            self.gesture = ({"look": GAZE["up"]}, now + GESTURE_SECONDS)
        elif gesture == "cross_eyed":
            self.gesture = ({"glint": 0.25}, now + GESTURE_SECONDS)

    def _set(self, mode: str, now: float) -> None:
        if mode != self.mode:
            self.mode, self.mode_since = mode, now

    # ---- the pose at a moment --------------------------------------------------

    def pose(self, now: float) -> Pose:
        t = now - self.started
        if self.expression and self.expression[1] is not None and now >= self.expression[1]:
            self.expression = None
        asleep = self.listener_asleep or ((self.dark or self.night) and self.mode == "rest" and not self.expression)
        if asleep:
            return Pose(lid=1.0, asleep=True, phase=int(t * 2))

        if self.gaze and self.gaze[1] is not None and now >= self.gaze[1]:
            self.gaze = None
        look = EXPRESSIONS.get(self.expression[0], {}) if self.expression else {}
        pose = dict(mode=self.mode, lid=look.get("lid", 0.0), look=look.get("look", (0.0, 0.0)),
                    happy=look.get("happy", False), wink=look.get("wink", ""),
                    happy_mouth=look.get("happy_mouth", False), frown=look.get("frown", False),
                    scale=look.get("scale", 1.0), viseme=look.get("viseme", REST))

        if self.mode == "listening":
            pose["phase"] = int(t * 12)
        elif self.mode == "thinking":
            if not self.expression:
                pose["look"] = (0.5, -0.7)
            pose["phase"] = int(t * 8)
            if now - self.mode_since > WAITING_AFTER:
                pose["glint"] = round((now - self.mode_since) * 0.75 % 1.0, 2)
        elif self.mode == "speaking":
            pose["viseme"] = self._viseme(now)
        if look.get("spin"):
            pose["glint"] = round(t * 0.75 % 1.0, 2)
        if self.gaze:                                  # a cue's gaze wins over where the expression looks
            pose["look"] = self.gaze[0]
        if self.gesture and now < self.gesture[1]:     # a gesture, for a moment, over all of it
            pose.update(self.gesture[0])

        # a blink now and then, but not while the eyes are already closed or busy with something else
        if now >= self.next_blink:
            if now - self.next_blink < BLINK_SECONDS:
                if not pose["happy"] and pose["lid"] < 0.5:
                    pose["lid"] = 1.0
            else:
                self.next_blink = now + random.uniform(2.5, 6.0)
        return Pose(**pose)

    def _viseme(self, now: float) -> int:
        """The mouth shape of the moment: from the visemes when there are some, else made-up chatter."""
        elapsed = now - self.speak_since
        for code, end in self.visemes:
            if elapsed < end:
                return code
        if self.visemes:
            return REST
        return CHATTER[int(elapsed * 9) % len(CHATTER)]


def _visemes(raw) -> list:
    """``[[code, end_seconds], …]`` (codes may come as strings) as ``[(int, float)]``; nonsense is dropped."""
    out = []
    for item in raw or []:
        try:
            code, end = item
            out.append((int(code), float(end)))
        except (TypeError, ValueError):
            continue
    return out
