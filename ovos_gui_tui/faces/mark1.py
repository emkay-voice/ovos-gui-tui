"""The Mycroft Mark 1: two rings of 12 LEDs for eyes and a 32 x 8 LED matrix for a mouth.

The mouth shows the Mark 1 firmware's own bitmaps: the listening loop, the thinking
bounce and one bitmap per viseme while it talks; at rest it is dark. Blinking turns
the rings' LEDs off pair by pair, top and bottom first, as the firmware's narrow does.
Ported from ovos-gui-web's packs/mark1, which ported it from ovos-gui-visage
(lib/face/mark1_theme.dart; Apache-2.0).
"""
import math

from ..canvas import hex_colour

SCALE = 2.6                         # faceplate units to frame units
PLATE = (164.38, 57.37)
CENTRE = (240.0, 300.0)
ORIGIN = (CENTRE[0] - PLATE[0] / 2 * SCALE, CENTRE[1] - PLATE[1] / 2 * SCALE)
RING_LEDS, COLS, ROWS = 12, 32, 8
PITCH = 2.5 * SCALE
BOX = (16, 215, 448, 170)

LED = hex_colour("#70656A")
UNLIT = hex_colour("#12171C")
MATRIX = hex_colour("#E1F3FF")
MATRIX_OFF = hex_colour("#151C21")
RIM = hex_colour("#B4BEC9")
GLASS = hex_colour("#182026")


def at(x, y):
    """Faceplate units to frame units."""
    return ORIGIN[0] + x * SCALE, ORIGIN[1] + y * SCALE


EYES = (at(24.19, 28.69), at(140.19, 28.69))
MOUTH_ORIGIN = at(43.34, 19.84)

# The firmware's mouth bitmaps (ovos-gui-visage lib/face/mark1_images.g.dart): eight rows each,
# bit x of a row is the LED in column x, counted from the viewer's left.
LISTEN = [
    [0, 0, 0, 0, 0x330C30CC, 0x1C924938, 0x00618600, 0],
    [0, 0, 0, 0, 0x3218618C, 0x1D249278, 0x00C30C00, 0],
    [0, 0, 0, 0, 0x3030C30C, 0x1E4924B8, 0x01861840, 0],
    [0, 0, 0, 0, 0x3061860C, 0x1C924938, 0x030C30C0, 0],
    [0, 0, 0, 0, 0x30C30C0C, 0x1D249278, 0x02186180, 0],
    [0, 0, 0, 0, 0x3186184C, 0x1E4924B8, 0x0030C300, 0],
]
THINK = [
    [0, 0, 0, 0x00000004, 0x0000000C, 0x000007F8, 0, 0],
    [0, 0, 0, 0, 0x00000008, 0x00001FF8, 0, 0],
    [0, 0, 0, 0, 0, 0x0000FFE0, 0, 0],
    [0, 0, 0, 0, 0, 0x001FF800, 0, 0],
    [0, 0, 0, 0, 0, 0x07FF0000, 0, 0],
    [0, 0, 0, 0, 0x10000000, 0x1FF80000, 0, 0],
    [0, 0, 0, 0x20000000, 0x30000000, 0x1FE00000, 0, 0],
]
VISEMES = [
    [0, 0, 0x000FF000, 0x00700E00, 0x00800100, 0x00600600, 0x00181800, 0x0007E000],
    [0, 0, 0, 0x00018000, 0x00024000, 0x00042000, 0x00024000, 0x00018000],
    [0, 0, 0, 0x0007E000, 0x00081000, 0x00081000, 0x00081000, 0x0007E000],
    [0, 0, 0, 0, 0x000FF000, 0x00300C00, 0x000C3000, 0x0003C000],
    [0, 0, 0, 0, 0, 0x07FFFFE0, 0, 0],
    [0, 0, 0, 0, 0x000FF000, 0x00100800, 0x000FF000, 0],
    [0, 0, 0, 0, 0x00018000, 0x00066000, 0x00018000, 0],
]


def narrow_depth(lid: float) -> int:
    """How many LED pairs the firmware's narrow has turned off: 0 open, 2 a squint, 3 closed."""
    eye_open = 1 - lid
    return 3 if eye_open <= 0.2 else 2 if eye_open <= 0.75 else 1 if eye_open <= 0.92 else 0


def led_lit(slot: int, depth: int) -> bool:
    """At depth p the LEDs p, 11-p, 6+p and 5-p are off, so the top and bottom close first."""
    return all(slot not in (p, RING_LEDS - 1 - p, RING_LEDS // 2 + p, RING_LEDS // 2 - 1 - p) for p in range(depth))


def mouth_bitmap(pose):
    """The listen loop, the think bounce, the viseme while speaking, nothing at rest."""
    if pose.asleep:
        return None
    if pose.mode == "listening":
        return LISTEN[pose.phase % len(LISTEN)]
    if pose.mode == "thinking":
        steps = len(THINK) * 2
        step = pose.phase % steps
        return THINK[step if step < len(THINK) else steps - 1 - step]
    if pose.mode == "speaking":
        return VISEMES[min(max(pose.viseme, 0), len(VISEMES) - 1)]
    return None


class Mark1Face:
    name = "mark1"
    title = "Mark 1"
    box = BOX
    background = (0, 0, 0)

    def draw(self, canvas, pose, place) -> None:
        # the faceplate: a light rim round dark glass
        w, h = PLATE[0] * SCALE, PLATE[1] * SCALE
        canvas.rounded_box(place.x(CENTRE[0]), place.y(CENTRE[1]), place.s(w), place.s(h), place.s(h / 2), RIM)
        canvas.rounded_box(place.x(CENTRE[0]), place.y(CENTRE[1]), place.s(w - 5.2), place.s(h - 5.2),
                           place.s(h / 2 - 2.6), GLASS)
        # the eyes: 12 LEDs on a ring, counter-clockwise from just past the top
        depth = 3 if pose.asleep else narrow_depth(pose.lid)
        radius, led = 13.5 * SCALE, 1.9 * SCALE
        for ex, ey in EYES:
            for slot in range(RING_LEDS):
                theta = math.radians(90 + 360 / RING_LEDS * (slot + 0.5))
                x, y = ex + radius * math.cos(theta), ey - radius * math.sin(theta)
                canvas.disc(place.x(x), place.y(y), place.s(led), LED if led_lit(slot, depth) else UNLIT)
        # the mouth: 32 x 8 LEDs
        rows = mouth_bitmap(pose)
        x0, y0 = MOUTH_ORIGIN
        size = max(place.s(PITCH * 0.36), 0.45)
        for row in range(ROWS):
            for col in range(COLS):
                on = rows is not None and (rows[row] >> col) & 1
                canvas.disc(place.x(x0 + col * PITCH), place.y(y0 + row * PITCH), size, MATRIX if on else MATRIX_OFF)
