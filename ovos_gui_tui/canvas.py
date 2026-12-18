"""Pixels in a terminal.

Each character cell holds two pixels, one above the other: the upper half block
``▀`` painted in the top pixel's colour, on a background of the bottom pixel's
colour. A terminal cell is about twice as tall as it is wide, so the pixels come
out roughly square.

Shapes are drawn by distance: for every pixel near a shape the distance to it
decides how much of the pixel it covers, which gives smooth edges even at this
low resolution. That is all a face needs: rings, arcs, discs and lines.
"""
import math

Colour = tuple  # (r, g, b), 0-255


def hex_colour(value: str) -> Colour:
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def _coverage(distance: float, half_width: float) -> float:
    """How much of a pixel a line of this half width covers, the pixel's centre ``distance`` from the line's middle."""
    return min(1.0, max(0.0, half_width - distance + 0.5))


class Canvas:
    def __init__(self, width: int, height: int, background: Colour = (0, 0, 0)):
        self.width, self.height = width, height
        self.background = background
        self.pixels = [[background] * width for _ in range(height)]

    def blend(self, x: int, y: int, colour: Colour, alpha: float) -> None:
        if alpha <= 0 or not (0 <= x < self.width and 0 <= y < self.height):
            return
        if alpha >= 1:
            self.pixels[y][x] = colour
            return
        old = self.pixels[y][x]
        self.pixels[y][x] = tuple(round(o + (c - o) * alpha) for o, c in zip(old, colour))

    def _area(self, x0, y0, x1, y1):
        """The pixels whose centres may fall in a box, clipped to the canvas."""
        for y in range(max(0, int(y0) - 1), min(self.height, int(y1) + 2)):
            for x in range(max(0, int(x0) - 1), min(self.width, int(x1) + 2)):
                yield x, y, x + 0.5, y + 0.5

    # ---- shapes ---------------------------------------------------------------

    def disc(self, cx, cy, r, colour, alpha=1.0) -> None:
        for x, y, px, py in self._area(cx - r, cy - r, cx + r, cy + r):
            d = math.hypot(px - cx, py - cy)
            self.blend(x, y, colour, alpha * min(1.0, max(0.0, r - d + 0.5)))

    def arc(self, cx, cy, r, width, colour, start=None, end=None, clip_above=None, clip_slope=0.0) -> None:
        """A ring of radius ``r``, or the part of it from angle ``start`` to ``end`` (radians, clockwise from
        3 o'clock, since y goes down) with round ends. Pixels above the line through (cx, ``clip_above``) with
        ``clip_slope`` are left alone: an eyelid."""
        half = width / 2
        ends = None
        if start is not None and end - start < math.tau:
            span = (end - start) % math.tau
            ends = ((cx + r * math.cos(start), cy + r * math.sin(start)),
                    (cx + r * math.cos(end), cy + r * math.sin(end)))
        reach = r + half
        for x, y, px, py in self._area(cx - reach, cy - reach, cx + reach, cy + reach):
            if clip_above is not None and py < clip_above + clip_slope * (px - cx):
                continue
            dx, dy = px - cx, py - cy
            if ends is None or (math.atan2(dy, dx) - start) % math.tau <= span:
                d = abs(math.hypot(dx, dy) - r)
            else:
                d = min(math.hypot(px - ex, py - ey) for ex, ey in ends)
            self.blend(x, y, colour, _coverage(d, half))

    def line(self, points, width, colour, closed=False, alpha=1.0) -> None:
        """A line through the points, with round joins and ends."""
        if closed:
            points = list(points) + [points[0]]
        half = width / 2
        xs, ys = [q[0] for q in points], [q[1] for q in points]
        segments = list(zip(points, points[1:])) or [(points[0], points[0])]
        for x, y, px, py in self._area(min(xs) - half, min(ys) - half, max(xs) + half, max(ys) + half):
            d = min(_to_segment(px, py, a, b) for a, b in segments)
            self.blend(x, y, colour, alpha * _coverage(d, half))

    def rounded_box(self, cx, cy, w, h, radius, colour) -> None:
        """A filled box ``w`` x ``h`` around (cx, cy) with round corners."""
        hw, hh = w / 2 - radius, h / 2 - radius
        for x, y, px, py in self._area(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2):
            qx, qy = abs(px - cx) - hw, abs(py - cy) - hh
            outside = math.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0) - radius
            self.blend(x, y, colour, min(1.0, max(0.0, 0.5 - outside)))

    # ---- to the terminal --------------------------------------------------------

    def rows(self, truecolor: bool = True) -> list:
        """The canvas as terminal lines, two pixel rows to a line, each line ending with the colours reset."""
        code = _truecolor if truecolor else _xterm256
        out = []
        for top_row in range(0, self.height, 2):
            top = self.pixels[top_row]
            bottom = self.pixels[top_row + 1] if top_row + 1 < self.height else [self.background] * self.width
            parts, last = [], None
            for upper, lower in zip(top, bottom):
                pair = (upper, lower)
                if pair != last:
                    parts.append(f"\x1b[{code(38, upper)};{code(48, lower)}m")
                    last = pair
                parts.append("▀")
            out.append("".join(parts) + "\x1b[0m")
        return out


def _to_segment(px, py, a, b) -> float:
    (ax, ay), (bx, by) = a, b
    vx, vy = bx - ax, by - ay
    length = vx * vx + vy * vy
    t = 0.0 if length == 0 else max(0.0, min(1.0, ((px - ax) * vx + (py - ay) * vy) / length))
    return math.hypot(px - ax - t * vx, py - ay - t * vy)


def _truecolor(layer: int, c: Colour) -> str:
    return f"{layer};2;{c[0]};{c[1]};{c[2]}"


def _xterm256(layer: int, c: Colour) -> str:
    """The nearest of xterm's 256 colours, for terminals without 24-bit colour."""
    r, g, b = c
    if max(c) - min(c) < 12:  # a grey: the 24-step ramp, or black and white
        level = round((r + g + b) / 3)
        index = 16 if level < 8 else 231 if level > 246 else 232 + min(23, (level - 8) // 10)
    else:
        step = lambda v: 0 if v < 48 else 1 if v < 115 else (v - 35) // 40
        index = 16 + 36 * step(r) + 6 * step(g) + step(b)
    return f"{layer};5;{index}"
