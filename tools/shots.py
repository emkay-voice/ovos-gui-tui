"""The pictures in the README, taken from the real thing: ovos-gui-tui runs its demo in a pseudo-terminal,
pyte plays the terminal, and each cell is painted as it would look.

    pip install -e ".[docs]"
    python tools/shots.py            writes docs/screens.png
"""
import fcntl
import os
import pty
import select
import struct
import sys
import termios
import time
from pathlib import Path

import pyte
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
CELL_W, CELL_H = 8, 16
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"

# (arguments, seconds into the demo) for each picture, in rows of three
SHOTS = [
    (["--demo"], 0.8),                           # talking, what is said under the face
    (["--demo"], 11.0),                          # a wink at the joke
    (["--demo"], 13.0),                          # laughing at it
    (["--demo"], 17.5),                          # listening
    (["--demo"], 20.5),                          # sad: nothing could answer
    (["--demo", "--face", "mark1"], 0.8),        # the Mark 1, talking
]
PER_ROW = 3


def colour(value, default):
    if isinstance(value, str) and len(value) == 6:
        return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))
    return default


def paint(screen) -> Image.Image:
    try:
        font = ImageFont.truetype(FONT, 13)
    except OSError:  # no DejaVu here: Pillow's own font
        font = ImageFont.load_default()
    im = Image.new("RGB", (screen.columns * CELL_W, screen.lines * CELL_H))
    draw = ImageDraw.Draw(im)
    for y in range(screen.lines):
        for x in range(screen.columns):
            ch = screen.buffer[y][x]
            fg, bg = colour(ch.fg, (150, 150, 150)), colour(ch.bg, (0, 0, 0))
            box = (x * CELL_W, y * CELL_H, x * CELL_W + CELL_W - 1, y * CELL_H + CELL_H - 1)
            if ch.data == "▀":
                draw.rectangle((box[0], box[1], box[2], box[1] + CELL_H // 2 - 1), fill=fg)
                draw.rectangle((box[0], box[1] + CELL_H // 2, box[2], box[3]), fill=bg)
            else:
                draw.rectangle(box, fill=bg)
                if ch.data.strip():
                    draw.text((box[0], box[1] + 1), ch.data, font=font, fill=fg)
    return im


class Terminal:
    """ovos-gui-tui running in a pseudo-terminal of ``cols`` x ``rows``, with pyte as the terminal."""

    def __init__(self, args, cols=80, rows=26):
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
            os.environ.update(COLORTERM="truecolor", PYTHONPATH=str(ROOT))
            os.execvp(sys.executable, [sys.executable, "-m", "ovos_gui_tui", *args])
        self.screen = pyte.Screen(cols, rows)
        self.stream = pyte.ByteStream(self.screen)

    def run(self, seconds: float) -> None:
        """Lets it draw for a while."""
        end = time.time() + seconds
        while time.time() < end:
            if select.select([self.fd], [], [], 0.02)[0]:
                self.stream.feed(os.read(self.fd, 65536))

    def text(self) -> str:
        """The words on the screen (the face's half blocks left out)."""
        return "\n".join(line.replace("▀", " ").rstrip() for line in self.screen.display)

    def picture(self) -> Image.Image:
        return paint(self.screen)

    def close(self) -> None:
        os.write(self.fd, b"q")
        os.waitpid(self.pid, 0)


def shoot(args, at) -> Image.Image:
    terminal = Terminal(args)
    terminal.run(at)
    picture = terminal.picture()
    terminal.close()
    return picture


def sheet(pictures, per_row, path) -> None:
    """Pictures in rows, on white, saved as a PNG."""
    gap = 16
    w, h = pictures[0].size
    rows = (len(pictures) + per_row - 1) // per_row
    out = Image.new("RGB", (per_row * (w + gap) - gap, rows * (h + gap) - gap), (255, 255, 255))
    for i, picture in enumerate(pictures):
        out.paste(picture, (i % per_row * (w + gap), i // per_row * (h + gap)))
    path.parent.mkdir(exist_ok=True)
    out.save(path)


def main():
    out = ROOT / "docs" / "screens.png"
    sheet([shoot(args, at) for args, at in SHOTS], PER_ROW, out)
    print(out)


if __name__ == "__main__":
    main()
