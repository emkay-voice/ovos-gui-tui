"""Styled text for the terminal: lines made of spans, wrapped to a width and written with ANSI codes.

A ``Span`` is a piece of text and a style; a line is a list of spans. Styles are
names (``bold``, ``dim``, ``italic``, ``under``, ``reverse``, ``code``,
``accent``), and one span may have several: ``"bold accent"``. Wrapping works
on words, so a bold word stays bold on the next line.
"""
from dataclasses import dataclass

from .screen import width_of

ACCENT = (0x22, 0xA7, 0xF0)     # Emkay's blue
CODE = (0xAD, 0xDE, 0xFB)
SGR = {"bold": "1", "dim": "2", "italic": "3", "under": "4", "reverse": "7"}
COLOURS = {"accent": ACCENT, "code": CODE}


@dataclass(frozen=True)
class Span:
    text: str
    style: str = ""


def plain(line) -> str:
    return "".join(s.text for s in line)


def line_width(line) -> int:
    return sum(width_of(s.text) for s in line)


def wrap(spans, width: int, first: str = "", rest: str = "", style: str = "") -> list:
    """Spans broken between words into lines of at most ``width`` cells. ``first`` starts the first line and
    ``rest`` the others (a bullet, and the room under it), both in ``style``."""
    words, space_before = [], False             # (word, its style, a space before it)
    for span in spans:
        for i, piece in enumerate(span.text.split(" ")):
            if piece:
                words.append((piece, span.style, i > 0 or space_before))
            space_before = False
        space_before = span.text.endswith(" ")
    line = [Span(first, style)] if first else []
    fixed = len(line)                           # the bullet's span is never merged with words
    used = start = width_of(first)
    lines = []
    for word, word_style, spaced in words:
        gap = " " if spaced and used > start else ""
        if used > start and used + len(gap) + width_of(word) > width:
            lines.append(line)
            line = [Span(rest, style)] if rest else []
            fixed = len(line)
            used = start = width_of(rest)
            gap = ""
        word = cut(word, width - used)
        if len(line) > fixed and line[-1].style == word_style:
            line[-1] = Span(line[-1].text + gap + word, word_style)   # one span for a run of the same style
        else:
            line.append(Span(gap + word, word_style))
        used += len(gap) + width_of(word)
    lines.append(line)
    return lines


def cut(text: str, cells: int) -> str:
    """At most ``cells`` cells of a text, with … where it was cut."""
    if width_of(text) <= cells:
        return text
    out, used = "", 0
    for ch in text:
        if used + width_of(ch) > cells - 1:
            break
        out, used = out + ch, used + width_of(ch)
    return out + "…"


def sgr(style: str, truecolor: bool) -> str:
    codes = [SGR[name] for name in style.split() if name in SGR]
    for name in style.split():
        if name in COLOURS:
            r, g, b = COLOURS[name]
            codes.append(f"38;2;{r};{g};{b}" if truecolor else "38;5;" + ("39" if name == "accent" else "153"))
    return f"\x1b[{';'.join(codes)}m" if codes else ""


def render(line, cols: int, left: int = 0, truecolor: bool = True) -> str:
    """A line as terminal text: ``left`` spaces in, cut at ``cols`` cells, colours reset at the end."""
    out, used = [" " * left], left
    for span in line:
        if not span.text:
            continue
        text = cut(span.text, cols - used) if used + width_of(span.text) > cols else span.text
        if not text:
            break
        code = sgr(span.style, truecolor)
        out.append(code + text + ("\x1b[0m" if code else ""))
        used += width_of(text)
        if used >= cols:
            break
    return "".join(out) + "\x1b[0m"
