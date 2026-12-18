"""The terminal: a full-screen view that only rewrites the lines that changed.

Plain ANSI escape codes, no curses: the alternate screen while it runs, the
cursor hidden, and everything put back on the way out.
"""
import os
import shutil
import sys
import unicodedata

ALT_ON, ALT_OFF = "\x1b[?1049h", "\x1b[?1049l"
CURSOR_OFF, CURSOR_ON = "\x1b[?25l", "\x1b[?25h"
RESET, DIM, BOLD = "\x1b[0m", "\x1b[2m", "\x1b[1m"


def truecolor() -> bool:
    """Whether the terminal says it has 24-bit colour; if not, xterm's 256 colours are used."""
    return os.environ.get("COLORTERM", "").lower() in ("truecolor", "24bit")


def width_of(text: str) -> int:
    """How many cells a plain text takes (wide characters take two)."""
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in text)


def fit(text: str, cells: int) -> str:
    """Cut a plain text to at most ``cells`` cells, with … where it was cut."""
    if width_of(text) <= cells:
        return text
    out, used = "", 0
    for ch in text:
        w = width_of(ch)
        if used + w > cells - 1:
            break
        out, used = out + ch, used + w
    return out + "…"


def wrap(text: str, cells: int) -> list:
    """A plain text in lines of at most ``cells`` cells, broken between words."""
    lines, line = [], ""
    for word in text.split():
        candidate = f"{line} {word}" if line else word
        if width_of(candidate) <= cells:
            line = candidate
        else:
            if line:
                lines.append(line)
            line = fit(word, cells)
    if line:
        lines.append(line)
    return lines


def centre(text: str, cells: int, style: str = "") -> str:
    """A plain text centred in ``cells`` cells, styled."""
    text = fit(text, cells)
    left = max(0, (cells - width_of(text)) // 2)
    return " " * left + style + text + RESET


class Screen:
    def __init__(self, out=sys.stdout):
        self.out = out
        self.shown = []
        self.size = (0, 0)

    def __enter__(self):
        self.out.write(ALT_ON + CURSOR_OFF + "\x1b[2J")
        self.out.flush()
        return self

    def __exit__(self, *exc):
        self.out.write(RESET + CURSOR_ON + ALT_OFF)
        self.out.flush()

    def measure(self) -> tuple:
        """(columns, rows) now; a change means everything is drawn again."""
        size = tuple(shutil.get_terminal_size((80, 24)))
        if size != self.size:
            self.size, self.shown = size, []
            self.out.write("\x1b[2J")
        return size

    def show(self, lines: list) -> None:
        """Writes the lines that differ from what is on screen (each line already fits the width)."""
        parts = []
        for row, line in enumerate(lines):
            if row >= len(self.shown) or self.shown[row] != line:
                parts.append(f"\x1b[{row + 1};1H\x1b[2K{line}")
        for row in range(len(lines), len(self.shown)):
            parts.append(f"\x1b[{row + 1};1H\x1b[2K")
        if parts:
            self.out.write("".join(parts))
            self.out.flush()
        self.shown = list(lines)
