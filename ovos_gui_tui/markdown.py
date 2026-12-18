"""Markdown as terminal lines – the same safe part of it ovos-gui-web draws (its src/markdown.ts).

For a skill that wants a heading, a short list and a table without a template of its
own: ``SYSTEM_text`` with ``"format": "markdown"``. Headings, paragraphs, **bold**,
*italic*, `code`, code blocks, lists (numbered and nested too), quotes, a line
across, tables, links (their text) and pictures (their description). Anything else
is shown as the plain text it is.
"""
import re

from .screen import width_of
from .text import Span, cut, wrap

INLINE = re.compile(
    r"\\(?P<esc>[\\`*_\[\]()#!|>~-])"            # \* : the letter itself
    r"|(?P<tick>`+)(?P<code>.+?)(?P=tick)"        # `code`
    r"|!\[(?P<alt>[^\]]*)\]\([^)]*\)"            # ![a picture](src)
    r"|\[(?P<link>[^\]]+)\]\([^)]*\)"            # [a link](url)
    r"|(?P<b>\*\*|__)(?P<bold>.+?)(?P=b)"         # **bold**
    r"|(?P<i>[*_])(?P<italic>[^*_\s][^*_]*?)(?P=i)"  # *italic*
)
LIST_ITEM = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")
RULE = re.compile(r"^\s*([-*_])(\s*\1){2,}\s*$")


def inline(text: str, style: str = "") -> list:
    """The inline marks of one paragraph as spans, on top of ``style``."""
    spans, at = [], 0
    for m in INLINE.finditer(text):
        if m.start() > at:
            spans.append(Span(text[at:m.start()], style))
        if m.group("esc"):
            spans.append(Span(m.group("esc"), style))
        elif m.group("code"):
            spans.append(Span(m.group("code").strip(), f"{style} code".strip()))
        elif m.group("alt") is not None:
            spans.append(Span(f"▣ {m.group('alt') or 'picture'}", f"{style} dim".strip()))
        elif m.group("link"):
            spans += inline(m.group("link"), f"{style} under".strip())
        elif m.group("bold"):
            spans += inline(m.group("bold"), f"{style} bold".strip())
        elif m.group("italic"):
            spans += inline(m.group("italic"), f"{style} italic".strip())
        at = m.end()
    if at < len(text):
        spans.append(Span(text[at:], style))
    return spans


def markdown(text: str, width: int) -> list:
    """Markdown as lines of spans at most ``width`` cells wide, with a blank line between blocks."""
    out, lines, i = [], text.replace("\t", "    ").split("\n"), 0

    def block(new):
        if out and out[-1]:
            out.append([])
        out.extend(new)

    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
        elif line.lstrip().startswith("```"):                       # a code block, kept as it is
            i += 1
            code = []
            while i < len(lines) and not lines[i].lstrip().startswith("```"):
                code.append([Span("  " + cut(lines[i], width - 2), "code")])
                i += 1
            i += 1
            block(code)
        elif m := re.match(r"^(#{1,6})\s+(.*?)\s*#*$", line):        # a heading
            style = "bold accent" if len(m.group(1)) == 1 else "bold"
            block(wrap(inline(m.group(2), style), width))
            i += 1
        elif RULE.match(line):                                       # a line across
            block([[Span("─" * width, "dim")]])
            i += 1
        elif line.lstrip().startswith("|"):                          # a table
            rows = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                rows.append(lines[i])
                i += 1
            block(table(rows, width))
        elif line.lstrip().startswith(">"):                          # a quote
            said = []
            while i < len(lines) and lines[i].lstrip().startswith(">"):
                said.append(lines[i].lstrip()[1:].strip())
                i += 1
            block(wrap(inline(" ".join(said), "italic"), width, first="│ ", rest="│ ", style="dim"))
        elif LIST_ITEM.match(line):                                  # a list, nested by its indent
            items = []
            while i < len(lines) and (m := LIST_ITEM.match(lines[i])):
                depth = len(m.group(1).replace("\t", "  ")) // 2
                mark = "•" if m.group(2) in "-*+" else m.group(2)
                lead = "  " * depth + mark + " "
                items += wrap(inline(m.group(3)), width, first=lead, rest=" " * width_of(lead))
                i += 1
            block(items)
        else:                                                        # a paragraph: lines until a blank one
            words = []
            while i < len(lines) and lines[i].strip() and not starts_block(lines[i]):
                words.append(lines[i].strip())
                i += 1
            block(wrap(inline(" ".join(words)), width))
    return out


def starts_block(line: str) -> bool:
    s = line.lstrip()
    return s.startswith(("#", "```", "|", ">")) or bool(LIST_ITEM.match(line)) or bool(RULE.match(line))


def table(rows: list, width: int) -> list:
    """A markdown table with its columns lined up; a ``---:`` column is right-aligned."""
    cells = [[c.strip() for c in r.strip().strip("|").split("|")] for r in rows]
    right = []
    if len(cells) > 1 and all(re.fullmatch(r":?-+:?", c) for c in cells[1] if c):
        right = [c.endswith(":") for c in cells[1]]
        cells = [cells[0]] + cells[2:]
    count = max(len(r) for r in cells)
    widths = [max(width_of(r[c]) if c < len(r) else 0 for r in cells) for c in range(count)]
    while sum(widths) + 3 * (count - 1) > width and max(widths) > 4:  # too wide: narrow the widest column
        widths[widths.index(max(widths))] -= 1
    out = []
    for n, row in enumerate(cells):
        line = []
        for c in range(count):
            text = cut(row[c] if c < len(row) else "", widths[c])
            pad = " " * (widths[c] - width_of(text))
            if c:
                line.append(Span(" │ ", "dim"))
            line.append(Span(pad + text if c < len(right) and right[c] else text + pad, "bold" if n == 0 else ""))
        out.append(line)
        if n == 0 and len(cells) > 1:
            out.append([Span("─┼─".join("─" * w for w in widths), "dim")])
    return out
