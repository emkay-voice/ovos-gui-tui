"""Faces from face packs: round lens eyes and an outline mouth, placed as a pack says.

A face pack (format ``ovos-face/1``, ovos-gui-web's docs/FACE_PACKS.md) is a JSON
manifest saying where the eyes and the mouth go, how thick the mouth is drawn,
how much its corners lift, and the colours. The same pack shows the same face in
ovos-gui-web and here. Two come with it: ``emkay`` (the Emkay app icon) and
``visage`` (ovos-gui-visage's face); ``--face`` also takes the path of your own.

This client draws visage's two core styles: ``lens`` eyes – a grey ring with a
white arc on top, kept round and expressive: a lid slides down to blink, thinking
looks up and aside, waiting spins the highlight, happy closes them to ^^ – and the
``outline`` mouth, shaped by the visemes. Listening shows seven bars in the
accent colour where the mouth is. A pack with other styles (a code pack, like
the Mark 1 – which is drawn by faces/mark1.py instead) is refused with the reason.
"""
import json
import math
from importlib import resources

from ..canvas import hex_colour

FORMAT = "ovos-face/1"
# visage's colours, for what a pack's palette leaves out
VISAGE_PALETTE = {"eye": "#F5F5F5", "eyeDim": "#6D6D6D", "mouth": "#FFFFFF", "accent": "#1E9BFF"}
DEFAULT_BOX = (0, 75, 480, 470)
DEFAULT_STROKE = 24 / (178 / 112)     # visage's outline mouth, in viseme box units

# Mycroft's visemes as mouth outlines in a 200 x 100 box (ovos-gui-visage lib/face/visemes.dart):
# half width, opening up, opening down, roundness, smile.
SHAPES = {
    0: (46, 5, 30, 0.6, 4),     # ae ah iy ay hh: wide open, flat top
    1: (18, 20, 20, 0.5, 0),    # aw: small tall oval
    2: (22, 17, 17, 0.35, 0),   # uh w r ow er: rounded O
    3: (34, 4, 20, 0.7, 3),     # th s sh n t d l k g: half open
    4: (56, 0, 0, 1.0, 7),      # b p m, pause: closed smile (rest)
    5: (34, 11, 11, 0.4, 2),    # f v: narrow lens
    6: (16, 14, 14, 0.5, 0),    # oy ao: tiny round
}
LIP_POINTS = 13


def mouth_outline(code: int, lift: float):
    """The closed outline of one viseme in the 200 x 100 box: the upper lip left to right, then the lower lip back.
    ``lift`` raises the corners (a smile); a negative lift turns them down."""
    w, up, down, round_, smile = SHAPES.get(code, SHAPES[4])
    xs = [-w * math.cos(math.pi * i / (LIP_POINTS - 1)) for i in range(LIP_POINTS)]

    def lip_y(x, opening, sign):
        u = abs(x) / w
        bulge = max(0.0, 1 - u * u) ** round_
        return 50 + sign * opening * bulge - (smile + lift) * u * u

    upper = [(100 + x, lip_y(x, up, -1)) for x in xs]
    lower = [(100 + x, lip_y(x, down, 1)) for x in reversed(xs[1:-1])]
    return upper + lower


class PackError(ValueError):
    """A face pack this client can't draw."""


def _part(value):
    """A pack's ``eyes`` or ``mouth``: a style name, or ``{"style": name, …options}``."""
    return {"style": value} if isinstance(value, str) else dict(value or {})


class PackFace:
    def __init__(self, manifest: dict):
        if manifest.get("format") != FORMAT:
            raise PackError(f"format must be {FORMAT}")
        eyes, mouth = _part(manifest.get("eyes")), _part(manifest.get("mouth"))
        if eyes.get("style") != "lens" or mouth.get("style") != "outline":
            raise PackError(f"this client draws lens eyes and an outline mouth, not {eyes.get('style')} and "
                            f"{mouth.get('style')}")
        full = (manifest.get("layout") or {}).get("full") or {}
        try:
            self.eyes = [(float(e["x"]), float(e["y"]), float(e["r"])) for e in full["eyes"]]
            m = full["mouth"]
            self.mouth = (float(m["x"]), float(m["y"]), float(m["w"]))
        except (KeyError, TypeError, ValueError):
            raise PackError("layout.full needs eyes with x, y and r, and a mouth with x, y and w")
        self.stroke = float(mouth.get("stroke", DEFAULT_STROKE))
        self.lift = float(mouth.get("lift", 0))
        box = manifest.get("box") or {}
        self.box = tuple(float(box.get(k, d)) for k, d in zip("xywh", DEFAULT_BOX))
        palette = {**VISAGE_PALETTE, **(manifest.get("palette") or {})}
        self.eye_colour, self.dim_colour = hex_colour(palette["eye"]), hex_colour(palette["eyeDim"])
        self.mouth_colour, self.accent = hex_colour(palette["mouth"]), hex_colour(palette["accent"])
        self.name = str(manifest.get("name", "pack"))
        self.title = str(manifest.get("title", self.name))
        self.background = (0, 0, 0)

    @classmethod
    def bundled(cls, name: str) -> "PackFace":
        """One of the packs that come with ovos-gui-tui (faces/packs/<name>.json)."""
        text = resources.files("ovos_gui_tui.faces").joinpath("packs", f"{name}.json").read_text(encoding="utf-8")
        return cls(json.loads(text))

    @classmethod
    def from_file(cls, path: str) -> "PackFace":
        with open(path, encoding="utf-8") as f:
            return cls(json.load(f))

    def draw(self, canvas, pose, place) -> None:
        for i, (ex, ey, slot) in enumerate(self.eyes):
            closed_happy = pose.happy or pose.wink == ("left", "right")[min(i, 1)]
            self.eye(canvas, place, ex, ey, slot, pose, closed_happy, mirror=-1 if ex < self.mouth[0] else 1)
        if pose.asleep:
            self.zzz(canvas, place, pose.phase)
        elif pose.mode == "listening":
            self.bars(canvas, place, pose.phase)
        else:
            self.mouth_line(canvas, place, pose)

    def eye(self, canvas, place, ex, ey, slot, pose, closed_happy, mirror) -> None:
        r = slot * 57 / 71 * pose.scale              # the ring's radius and line width, as visage's lens eyes
        width = slot * 28 / 71
        lx, ly = pose.look
        cx, cy = place.x(ex + lx * r * 0.2), place.y(ey + ly * r * 0.2)
        pr, pw = place.s(r), place.s(width)
        if closed_happy:  # ^ : only the top arc, a little higher
            canvas.arc(cx, cy + place.s(12), pr, pw, self.eye_colour, math.pi * 1.08, math.pi * 1.92)
            return
        if pose.lid >= 0.95:  # closed: a soft curve down, ‿
            canvas.arc(cx, cy - place.s(r * 0.35), pr, pw * 0.7, self.eye_colour, math.pi * 0.2, math.pi * 0.8)
            return
        lid_y, slope = None, 0.0
        if pose.lid > 0.05:  # the lid slides down over the ring from the top; sad, it droops towards the outside
            lid_y = cy - pr - pw / 2 + pose.lid * (2 * pr + pw)
            slope = 0.35 * mirror if pose.frown else 0.0   # mirror: -1 for the left eye, 1 for the right
        canvas.arc(cx, cy, pr, pw, self.dim_colour, clip_above=lid_y, clip_slope=slope)
        if pose.glint is not None:  # waiting: the highlight goes round
            start = pose.glint * math.tau
            canvas.arc(cx, cy, pr, pw, self.eye_colour, start, start + math.pi * 0.6, clip_above=lid_y, clip_slope=slope)
        else:  # the white arc on top, turned a little towards where the eyes look
            turn = lx * 0.6
            canvas.arc(cx, cy, pr, pw, self.eye_colour, math.pi + turn, math.tau + turn, clip_above=lid_y, clip_slope=slope)
        if lid_y is not None:  # the lid's edge, across the eye
            reach = pr + pw / 2
            edge = [(cx + dx, lid_y + slope * dx) for dx in (-reach, reach)]
            canvas.line(edge, pw * 0.5, self.eye_colour)

    def mouth_line(self, canvas, place, pose) -> None:
        mx, my, mw = self.mouth
        k = mw / 200
        lift = self.lift + (8 if pose.happy or pose.happy_mouth else 0)
        if pose.frown:
            lift = -(SHAPES[4][4] + self.lift) * 1.4
        points = [(place.x(mx + (x - 100) * k), place.y(my + (y - 50) * k)) for x, y in mouth_outline(pose.viseme, lift)]
        canvas.line(points, place.s(self.stroke * k), self.mouth_colour, closed=True)

    def bars(self, canvas, place, phase) -> None:
        """Listening: seven bars in the accent colour, rising and falling."""
        mx, my, mw = self.mouth
        for i in range(7):
            x = mx + (i - 3) * mw * 0.11
            h = 10 + 32 * abs(math.sin(phase * 0.55 + i * 0.9))
            canvas.line([(place.x(x), place.y(my - h)), (place.x(x), place.y(my + h))], place.s(16), self.accent)

    def zzz(self, canvas, place, phase) -> None:
        """Asleep: a small closed mouth and Zs floating up beside it."""
        mx, my, mw = self.mouth
        canvas.line([(place.x(mx - 30), place.y(my)), (place.x(mx + 30), place.y(my))], place.s(14), self.dim_colour)
        for i, size in enumerate((28, 34, 40)):
            if (phase + i) % 4 == 3:
                continue
            x, y = mx + 80 + i * 42, my - 41 - i * 40
            zig = [(x, y), (x + size, y), (x, y + size), (x + size, y + size)]
            canvas.line([(place.x(a), place.y(b)) for a, b in zig], place.s(9), self.accent)
