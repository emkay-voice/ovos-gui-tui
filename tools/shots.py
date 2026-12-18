"""The pictures in the README, taken from the real thing: ovos-gui-tui runs its demo in a pseudo-terminal,
pyte plays the terminal, and each cell is painted as it would look.

    pip install -e ".[docs]"
    python tools/shots.py            writes docs/screens.png, pages.png and wide.png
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
    (["--demo"], 4.5),                           # talking, what it says in a speech bubble
    (["--demo"], 11.0),                          # a wink at the joke
    (["--demo"], 13.0),                          # laughing at it
    (["--demo"], 17.5),                          # listening
    (["--demo"], 20.5),                          # sad: nothing could answer
    (["--demo", "--face", "mark1"], 4.7),        # the Mark 1, talking
]
PER_ROW = 3

# a wide terminal: the page beside the face – docs/wide.png
WIDE = [(["--demo", "pages"], 2.5), (["--demo", "pages"], 21.0), (["--demo", "pages"], 35.5), (["--demo", "pages"], 41.0)]

# skills' pages: (arguments, seconds, keys pressed just before) – docs/pages.png
PAGES = [
    (["--demo", "pages"], 2.5, ""),              # markdown
    (["--demo", "pages"], 9.0, ""),              # a recipe's second page of three
    (["--demo", "pages"], 17.5, ""),             # the weather
    (["--demo", "pages"], 21.0, ""),             # a timer
    (["--demo", "pages"], 28.0, ""),             # the player
    (["--demo", "pages"], 35.5, ""),             # a question over a teacher's page
    (["--demo", "pages"], 41.0, ""),             # yes or no
    (["--demo", "pages"], 46.5, "\x1b[B"),       # choose from a list (one down)
    (["--demo", "pages"], 54.0, "Andreas"),      # type an answer
]

# ⚙ – docs/settings.png: the Screen page, in Danish (keys are sent at once, and a page is read in a thread, so a
# picture can't go further into it than opening it)
SETTINGS = [(["--demo", "--lang", "da-DK"], 2.0, "s\r")]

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
            if ch.reverse:
                fg, bg = bg if ch.bg != "default" else (0, 0, 0), fg if ch.fg != "default" else (200, 200, 200)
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
            # a settings folder of its own, so the pictures don't depend on what was chosen on this machine
            os.environ.update(COLORTERM="truecolor", PYTHONPATH=str(ROOT), XDG_CONFIG_HOME="/tmp/ovos-gui-tui-shots")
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
        os.write(self.fd, b"\x03")   # Ctrl-C: quits even when a field takes the letters
        while os.waitpid(self.pid, os.WNOHANG) == (0, 0):  # keep reading, or it may wait to write and never quit
            try:
                if select.select([self.fd], [], [], 0.05)[0]:
                    os.read(self.fd, 65536)
            except OSError:
                pass


def shoot(args, at, keys="", cols=80, rows=26) -> Image.Image:
    terminal = Terminal(args, cols, rows)
    if keys:
        terminal.run(at - 0.8)
        os.write(terminal.fd, keys.encode())
        terminal.run(0.8)
    else:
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
    out = ROOT / "docs" / "pages.png"
    sheet([shoot(args, at, keys) for args, at, keys in PAGES], PER_ROW, out)
    print(out)
    out = ROOT / "docs" / "settings.png"
    sheet([shoot(args, at, keys, cols=130, rows=30) for args, at, keys in SETTINGS], 1, out)
    print(out)
    out = ROOT / "docs" / "wide.png"
    sheet([shoot(args, at, cols=130, rows=30) for args, at in WIDE], 2, out)
    print(out)


if __name__ == "__main__":
    main()
