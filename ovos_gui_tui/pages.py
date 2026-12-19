"""The GUI-1 templates (gui-1.md 3.4) as text.

A template turns its namespace's data into a ``Page``: lines of styled text, and for
the templates that ask something, the answers to choose from or a field to type in.
What the user picks goes back to the skill as an ``interaction`` frame, the same
events ovos-gui-web and visage send:

    SYSTEM_confirm   "confirm"  {"answer": true | false}
    SYSTEM_select    "select"   {"value": <the item's value>}
    SYSTEM_input     "input"    {"text": "<what was typed>"}
    SYSTEM_audio_player, SYSTEM_media_player
                     "ovos.common_play.pause" / "ovos.common_play.resume"

A terminal can't show pictures or video well, so those become a line saying what
they are. A ``SYSTEM_`` template this client doesn't know gives no page, so the face
stays (gui-1.md 6.5); a skill's own page name gives what its data can show.
"""
import html.parser
import re
import time
from dataclasses import dataclass
from dataclasses import field as default_field  # (Page has its own `field`: the one to type in)
from typing import Optional

from .markdown import inline, markdown
from .text import Span, plain, wrap


@dataclass
class Choice:
    label: str
    event: str
    data: dict


@dataclass
class Field:
    prompt: str
    placeholder: str = ""
    secret: bool = False


@dataclass
class Page:
    lines: list = default_field(default_factory=list)
    choices: list = default_field(default_factory=list)
    side_by_side: bool = False      # the choices in a row (yes / no) or one under the other
    field: Optional[Field] = None

    @property
    def says(self) -> str:
        """Every word on the page, so a spoken question that is already on it isn't shown again."""
        return " ".join(plain(line) for line in self.lines) + " " + " ".join(c.label for c in self.choices) + \
            (" " + self.field.prompt if self.field else "")


def text(d: dict, key: str, default: str = "") -> str:
    v = d.get(key)
    return str(v).strip() if isinstance(v, (str, int, float)) and not isinstance(v, bool) else default


def items(d: dict, key: str = "items") -> list:
    v = d.get(key)
    return [i for i in v if isinstance(i, dict)] if isinstance(v, list) else []


def heading(d: dict, width: int, key: str = "title") -> list:
    t = text(d, key)
    return wrap([Span(t, "bold accent")], width) + [[]] if t else []


def paragraphs(body: str, width: int, style: str = "") -> list:
    """Plain text: a line for each of its lines, wrapped; an empty line stays."""
    out = []
    for raw in body.split("\n"):
        out += wrap([Span(raw, style)], width) if raw.strip() else [[]]
    return out


def clock(seconds: float) -> str:
    s = max(0, round(seconds))
    return f"{s // 60}:{s % 60:02d}" if s < 3600 else f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}"


# ---- big digits for the clock and the timer: a 3 x 5 font, two pixel rows to a line ------------------

# each glyph is 5 rows of 3, written one after the other: "0" is ███ / █ █ / █ █ / █ █ / ███
FONT = {k: [v.ljust(15)[r * 3:r * 3 + 3] for r in range(5)] for k, v in {
    "0": "████ ██ ██ ████", "1": " █ ██  █  █ ███", "2": "███  █████  ███", "3": "███  ████  ████",
    "4": "█ ██ ████  █  █", "5": "████  ███  ████", "6": "████  ████ ████", "7": "███  █  █  █  █",
    "8": "████ █████ ████", "9": "████ ████  ████", ":": "    █     █    ", "-": "      ███      ",
}.items()}


def big(digits: str) -> list:
    """Digits as big as five pixel rows, in three lines of half blocks."""
    rows = [" ".join(FONT.get(ch, FONT["-"])[r] for ch in digits) for r in range(5)] + [""]
    out = []
    for top, bottom in zip(rows[0::2], rows[1::2]):
        bottom = bottom.ljust(len(top))
        out.append([Span("".join("█" if a != " " and b != " " else "▀" if a != " " else "▄" if b != " " else " "
                                 for a, b in zip(top, bottom)), "accent")])
    return out


# ---- the templates ------------------------------------------------------------------------------------

def t_text(d, width, now):
    body = text(d, "text")
    if d.get("format") == "markdown":
        return Page(heading(d, width) + markdown(body, width))
    return Page(heading(d, width) + paragraphs(body, width))


def t_loading(d, width, now):
    spin = "◐◓◑◒"[int(now * 4) % 4]
    return Page([[Span(f"{spin} ", "accent"), Span(text(d, "label", "Loading…"))]])


def t_status(d, width, now):
    ok = d.get("success") is not False and d.get("status") is not False
    return Page([[Span("✓ " if ok else "✕ ", "bold accent" if ok else "bold"), Span(text(d, "label"))]])


def t_error(d, width, now):
    return Page([[Span("! ", "bold"), Span(text(d, "label", "Something went wrong"), "bold")]]
                + paragraphs(text(d, "detail"), width, "dim"))


def t_image(d, width, now):
    caption = text(d, "caption")
    return Page(heading(d, width) + [[Span("▣ " + (caption or "a picture"), "dim")]])


def t_list(d, width, now):
    lines = heading(d, width)
    for item in items(d):
        words = [Span(text(item, "title") or text(item, "subtitle"))]
        if text(item, "title") and text(item, "subtitle"):
            words.append(Span(" – " + text(item, "subtitle"), "dim"))
        lines += wrap(words, width, first="• ", rest="  ")
    return Page(lines)


def t_table(d, width, now):
    columns = [str(c) for c in d.get("columns") or []]
    rows = [r if isinstance(r, list) else [r] for r in d.get("rows") or []]
    md = []
    if columns:
        md += ["| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
    md += ["| " + " | ".join(str(c).replace("|", "/") for c in r) + " |" for r in rows]
    return Page(heading(d, width) + (markdown("\n".join(md), width) if md else [[Span("No rows", "dim")]]))


class _Words(html.parser.HTMLParser):
    """The words of an HTML page, for SYSTEM_html: scripts and styles left out."""

    def __init__(self):
        super().__init__()
        self.words, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        self.skip += tag in ("script", "style")
        if tag in ("p", "br", "div", "li", "h1", "h2", "h3", "tr"):
            self.words.append("\n")

    def handle_endtag(self, tag):
        self.skip -= tag in ("script", "style") and self.skip > 0

    def handle_data(self, data):
        if not self.skip:
            self.words.append(data)


def t_html(d, width, now):
    words = _Words()
    words.feed(text(d, "html"))
    body = re.sub(r"\n\s*\n+", "\n\n", re.sub(r"[ \t]+", " ", "".join(words.words))).strip()
    return Page(paragraphs(body, width))


def t_url(d, width, now):
    return Page([[Span("🔗 ", "dim"), Span(text(d, "url"), "under")]])


def t_clock(d, width, now):
    return Page(big(time.strftime("%H:%M")))


def t_timer(d, width, now):
    end = d.get("end_time")
    lines = heading(d, width, "label")
    if not isinstance(end, (int, float)):
        return Page(lines + big("--:--"))
    left = end - time.time()
    if d.get("count_up") is True:
        return Page(lines + big(clock(-left)))
    if left > 0:
        return Page(lines + big(clock(left)))
    return Page(lines + big("0:00") + [[Span(f"Time's up +{clock(-left)}", "bold")]])


def t_weather(d, width, now):
    lines = heading(d, width, "location")
    temp = d.get("current_temp")
    lines.append([Span(f"{temp}°  " if temp is not None else "", "bold accent"), Span(text(d, "condition"))])
    if d.get("min_temp") is not None or d.get("max_temp") is not None:
        lines.append([Span(f"{d.get('min_temp', '–')}° / {d.get('max_temp', '–')}°", "dim")])
    for f in items(d, "forecast")[:3]:
        day = time.strftime("%a", time.localtime(f["time"])) if isinstance(f.get("time"), (int, float)) else ""
        lines.append([Span(f"{day:<4}", "bold"), Span(f"{f.get('min_temp', '')}°–{f.get('max_temp', '')}°")])
    return Page(lines)


def player(title, artist, playing, position=None, length=None, width=40, next_up=()):
    lines = wrap([Span(title or "…", "bold accent")], width)
    if artist:
        lines += wrap([Span(artist, "dim")], width)
    if isinstance(position, (int, float)) and isinstance(length, (int, float)) and length > 0:
        bar = max(8, min(width - 14, 40))
        done = round(bar * min(1.0, position / length))
        lines += [[], [Span(clock(position / 1000) + " "), Span("━" * done, "accent"), Span("─" * (bar - done), "dim"),
                       Span(" " + clock(length / 1000))]]
    lines += [[], [Span("▶ playing" if playing else "❚❚ paused", "dim")]]
    if next_up:
        lines += [[], [Span("Next", "bold")]] + [[Span("  " + n, "dim")] for n in next_up]
    return lines


def t_audio_player(d, width, now):
    playing = d.get("playing") is True
    artist = " · ".join(x for x in (text(d, "artist"), text(d, "album")) if x)
    return Page(player(text(d, "title"), artist, playing, width=width),
                [Choice("❚❚ Pause" if playing else "▶ Play", "ovos.common_play.pause" if playing else
                        "ovos.common_play.resume", {})])


def t_media_player(d, width, now):
    state = d.get("media_playback_state")
    return t_audio_player({"title": d.get("media_title"), "artist": d.get("media_artist"),
                           "album": d.get("media_album"), "playing": state in ("playing", 1)}, width, now)


def t_ocp(d, width, now):
    """OCP's own player page (OVOSSyncPlayer, as ovos-media and Emkay fill it): what plays and what's next."""
    playlist = [i for i in items(d, "playlist")]
    titles = [text(i, "title") for i in playlist]
    here = titles.index(text(d, "title")) if text(d, "title") in titles else -1
    next_up = [t for t in titles[here + 1:here + 4] if t]
    playing = text(d, "status").lower() == "playing"
    # previous, play/pause and next, as OCP's own QML sends them
    return Page(player(text(d, "title"), text(d, "artist"), playing, d.get("position"), d.get("length"), width,
                       next_up),
                [Choice("⏮ Previous", "previous", {}), Choice("❚❚ Pause" if playing else "▶ Play",
                 "pause" if playing else "resume", {}), Choice("⏭ Next", "next", {})], side_by_side=True)


def t_video(d, width, now):
    name = text(d, "title") or str(d.get("uri", "")).split("/")[-1]
    return Page([[Span(name, "bold")], [Span("▶ Video is not shown in a terminal.", "dim")]])


def t_map(d, width, now):
    try:
        where = f"{float(d['latitude']):.4f}, {float(d['longitude']):.4f}"
    except (KeyError, TypeError, ValueError):
        where = "Location unavailable"
    return Page(heading(d, width, "label") + [[Span("⌖ " + where, "dim")]])


def t_confirm(d, width, now):
    return Page(wrap(inline(text(d, "question")), width),
                [Choice(text(d, "yes_label", "Yes"), "confirm", {"answer": True}),
                 Choice(text(d, "no_label", "No"), "confirm", {"answer": False})], side_by_side=True)


def t_select(d, width, now):
    choices = [Choice(text(i, "label"), "select", {"value": i["value"]}) for i in items(d)
               if text(i, "label") and isinstance(i.get("value"), (str, int, float))]
    return Page(wrap(inline(text(d, "prompt")), width), choices)


def t_input(d, width, now):
    return Page(field=Field(text(d, "prompt"), text(d, "placeholder"), d.get("secret") is True))


def t_grid(d, width, now):
    lines = heading(d, width)
    titles = [text(i, "title") or "▣" for i in items(d)]
    cell = min(max([len(t) for t in titles] + [4]) + 3, width)
    per_row = max(1, width // cell)
    for n in range(0, len(titles), per_row):
        lines.append([Span("".join(t.ljust(cell) for t in titles[n:n + per_row]).rstrip())])
    return Page(lines)


def degraded(d, width, now):
    """A skill's own page this client has no drawing for: its title and text, if it has them."""
    title = text(d, "title") or text(d, "header") or text(d, "heading")
    body = text(d, "text") or text(d, "body") or text(d, "description") or text(d, "caption") or text(d, "label")
    if not (title or body):
        return None
    return Page((wrap([Span(title, "bold accent")], width) + [[]] if title else []) + paragraphs(body, width))


TEMPLATES = {
    "SYSTEM_text": t_text, "SYSTEM_TextFrame": t_text,
    "SYSTEM_loading": t_loading, "SYSTEM_Loading": t_loading,
    "SYSTEM_status": t_status, "SYSTEM_Status": t_status, "SYSTEM_error": t_error,
    "SYSTEM_image": t_image, "SYSTEM_ImageFrame": t_image, "SYSTEM_animated_image": t_image,
    "SYSTEM_AnimatedImageFrame": t_image,
    "SYSTEM_list": t_list, "SYSTEM_grid": t_grid, "SYSTEM_table": t_table,
    "SYSTEM_html": t_html, "SYSTEM_HtmlFrame": t_html, "SYSTEM_url": t_url, "SYSTEM_UrlFrame": t_url,
    "SYSTEM_clock": t_clock, "SYSTEM_timer": t_timer, "SYSTEM_weather": t_weather,
    "SYSTEM_audio_player": t_audio_player, "SYSTEM_media_player": t_media_player,
    "OVOSSyncPlayer": t_ocp, "PlayerLoader": t_ocp,
    "SYSTEM_video_player": t_video, "SYSTEM_map": t_map,
    "SYSTEM_confirm": t_confirm, "SYSTEM_select": t_select, "SYSTEM_input": t_input, "SYSTEM_InputBox": t_input,
}
# Templates where the face itself is what is shown.
FACE_TEMPLATES = {"SYSTEM_face", "SYSTEM_Face", "SYSTEM_idle"}


def render_page(template: str, data: dict, width: int, now: float, skill_id: str = "") -> Optional[Page]:
    """The page for a template and its data, or None when there is nothing to show but the face. A skill's own page
    that skills.py knows (``<skill_id>/<page>``, such as the clock of ovos-skill-date-time) is drawn from there."""
    from .skills import SKILL_PAGES  # here, not at the top: skills.py uses this module's helpers
    if template in FACE_TEMPLATES:
        return None
    make = SKILL_PAGES.get(f"{skill_id}/{template}") or TEMPLATES.get(template)
    if make:
        return make(data or {}, width, now)
    return None if template.startswith("SYSTEM_") else degraded(data or {}, width, now)
