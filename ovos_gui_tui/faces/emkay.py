"""Emkay's face: round lens eyes and a smile, as on the Emkay app icon.

The eyes are visage's lens eyes – a grey ring with a white arc on top – kept round
and expressive as in ovos-gui-web's ``emkay`` pack: a lid slides down to blink,
thinking looks up and aside, waiting spins the highlight, happy closes them to ^^.
The mouth is visage's outline mouth, shaped by the visemes, with the corners
lifted into Emkay's smile. Listening shows seven blue bars where the mouth is.
"""
import math

from ..canvas import hex_colour

# From ovos-gui-web packs/emkay/pack.json (frame units).
EYES = ((127.5, 252.5), (352.5, 252.5))
EYE_SLOT = 87.193
RING = EYE_SLOT * 57 / 71           # the ring's radius and line width, as visage's lens eyes
RING_WIDTH = EYE_SLOT * 28 / 71
MOUTH = (240.0, 461.25, 312.5)      # centre x, centre y, width of the 200 x 100 viseme box
MOUTH_STROKE = 21                   # in viseme box units
MOUTH_LIFT = 13                     # extra lift at the corners: Emkay's smile
BOX = (0, 130, 480, 470)

GREY = hex_colour("#555555")
WHITE = hex_colour("#F5F5F5")
BLUE = hex_colour("#22A7F0")        # Emkay's accent colour
BLACK = (0, 0, 0)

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


class EmkayFace:
    name = "emkay"
    title = "Emkay"
    box = BOX
    background = BLACK

    def draw(self, canvas, pose, place) -> None:
        for i, (ex, ey) in enumerate(EYES):
            closed_happy = pose.happy or (pose.wink and i == 1)
            self.eye(canvas, place, ex, ey, pose, closed_happy, mirror=-1 if i == 0 else 1)
        if pose.asleep:
            self.zzz(canvas, place, pose.phase)
        elif pose.mode == "listening":
            self.bars(canvas, place, pose.phase)
        else:
            self.mouth(canvas, place, pose)

    def eye(self, canvas, place, ex, ey, pose, closed_happy, mirror) -> None:
        r = RING * pose.scale
        lx, ly = pose.look
        cx, cy = place.x(ex + lx * r * 0.2), place.y(ey + ly * r * 0.2)
        pr, pw = place.s(r), place.s(RING_WIDTH)
        if closed_happy:  # ^ : only the top arc, a little higher
            canvas.arc(cx, cy + place.s(12), pr, pw, WHITE, math.pi * 1.08, math.pi * 1.92)
            return
        if pose.lid >= 0.95:  # closed: a soft curve down, ‿
            canvas.arc(cx, cy - place.s(r * 0.35), pr, pw * 0.7, WHITE, math.pi * 0.2, math.pi * 0.8)
            return
        lid_y, slope = None, 0.0
        if pose.lid > 0.05:  # the lid slides down over the ring from the top; sad, it droops towards the outside
            lid_y = cy - pr - pw / 2 + pose.lid * (2 * pr + pw)
            slope = 0.35 * mirror if pose.frown else 0.0   # mirror: -1 for the left eye, 1 for the right
        canvas.arc(cx, cy, pr, pw, GREY, clip_above=lid_y, clip_slope=slope)
        if pose.glint is not None:  # waiting: the highlight goes round
            start = pose.glint * math.tau
            canvas.arc(cx, cy, pr, pw, WHITE, start, start + math.pi * 0.6, clip_above=lid_y, clip_slope=slope)
        else:  # the white arc on top, turned a little towards where the eyes look
            turn = lx * 0.6
            canvas.arc(cx, cy, pr, pw, WHITE, math.pi + turn, math.tau + turn, clip_above=lid_y, clip_slope=slope)
        if lid_y is not None:  # the lid's edge, across the eye
            reach = pr + pw / 2
            edge = [(cx + dx, lid_y + slope * dx) for dx in (-reach, reach)]
            canvas.line(edge, pw * 0.5, WHITE)

    def mouth(self, canvas, place, pose) -> None:
        mx, my, mw = MOUTH
        k = mw / 200
        lift = MOUTH_LIFT + (8 if pose.happy or pose.happy_mouth else 0)
        if pose.frown:
            lift = -(SHAPES[4][4] + MOUTH_LIFT) * 1.4
        points = [(place.x(mx + (x - 100) * k), place.y(my + (y - 50) * k)) for x, y in mouth_outline(pose.viseme, lift)]
        canvas.line(points, place.s(MOUTH_STROKE * k), WHITE, closed=True)

    def bars(self, canvas, place, phase) -> None:
        """Listening: seven blue bars, rising and falling."""
        mx, my, mw = MOUTH
        for i in range(7):
            x = mx + (i - 3) * mw * 0.11
            h = 10 + 32 * abs(math.sin(phase * 0.55 + i * 0.9))
            canvas.line([(place.x(x), place.y(my - h)), (place.x(x), place.y(my + h))], place.s(16), BLUE)

    def zzz(self, canvas, place, phase) -> None:
        """Asleep: a small closed mouth and Zs floating up."""
        mx, my, mw = MOUTH
        canvas.line([(place.x(mx - 30), place.y(my)), (place.x(mx + 30), place.y(my))], place.s(14), GREY)
        for i, (x, y, size) in enumerate(((320, 420, 28), (362, 378, 34), (408, 340, 40))):
            if (phase + i) % 4 == 3:
                continue
            zig = [(x, y), (x + size, y), (x, y + size), (x + size, y + size)]
            canvas.line([(place.x(a), place.y(b)) for a, b in zig], place.s(9), BLUE)
