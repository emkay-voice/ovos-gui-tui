"""⚙ on the terminal: this screen's own page first, then the control panel's menu, and its pages drawn as text.

    Settings                    ‹ Esc closes
      › Screen                  this screen, answered here (panel.LocalScreen): works with no panel
        Everyday
          Skills                a page described by a controlpanel.json: opened here (described.py)
          Dashboard ↗           one of the panel's own pages: only in a browser, so its address is shown
        ▸ Advanced              the advanced groups, folded as in the panel's menu

Esc goes one step back: from a page to the menu, from the menu out of ⚙. The same as ovos-gui-web's ⚙, in text.
"""
import time

from .described import COMMON, Item, PageView, call_now
from .panel import LocalScreen
from .text import Span

WORDS = {"tui.settings": "Settings", "tui.nopanel": "No control panel at {url}: only this screen's own page.",
         "nav.advanced": "Advanced", "nav.group.favourites": "Favourites", "tui.help":
         "↑ ↓ move · Enter choose · ← → change · Esc back"}


class Menu(PageView):
    """The pages to choose from. A PageView, so the lock, the keys and the scrolling are the page's own."""

    def __init__(self, view):
        self.view, self.nav = view, None
        super().__init__(view.panel, "", view.lang, view.later, view.words, clock=view.clock)

    def load(self) -> None:
        if not self.source:
            return

        def done(ok, got):
            if ok:
                self.nav, self.error = got, ""
            else:
                self.error = self.failed(got, again=self.load)
                if getattr(got, "status", None) == 0:
                    self.error = self.t("tui.nopanel", {"url": self.view.panel.base})

        def words(ok, got):
            if ok:
                self.common.update(got)
                self.view.words.update(got)
        self.later(lambda: self.source.nav(), done)
        self.later(lambda: self.source.strings(self.lang), words)

    def draw(self, width: int):
        out, items = [], []

        def row(label, style="", enter=None, indent=0):
            if enter:
                out.append(([Span("  " * indent), Span(label, style)], len(items)))
                items.append(Item([], enter=enter))
            else:
                out.append(([Span("  " * indent), Span(label, style)], None))

        local = self.view.local_title()
        row(local, "bold", lambda: self.view.open(LocalScreen.ID, local))
        if self.locked:
            out.append(([], None))
            row(self.t("tui.locked"), "dim")
            row(f"[ {self.t('tui.unlock')} ]", "bold", self.unlock)
        elif self.error:
            out.append(([], None))
            row(self.error, "dim")
        if not self.nav:
            return out, items
        pages = [p for p in self.nav.get("pages", []) if p["id"] != LocalScreen.ID]

        def group(title, members, indent):
            if not members:
                return
            out.append(([], None))
            if title:
                row(title, "dim", indent=indent)
            for p in members:
                name = self.t(p.get("key"), None) if p.get("key") in self.common else p.get("label") or p["id"]
                if p.get("described"):
                    row(name, "", lambda p=p, name=name: self.view.open(p["id"], name), indent + 1)
                else:
                    url = self.source.url(p.get("path", "/"))
                    row(f"{name} ↗", "dim", lambda url=url: self.say(self.t("tui.browser", {"url": url}), 8),
                        indent + 1)

        by_id = {p["id"]: p for p in pages}
        group(self.t("nav.group.favourites"), [by_id[i] for i in self.nav.get("pinned") or [] if i in by_id], 0)
        advanced = []
        for g in self.nav.get("groups", []):
            members = [p for p in pages if p.get("group") == g["id"]]
            title = "" if g["id"] == "everyday" else self.t(g.get("key"), None) if g.get("key") in self.common \
                else g.get("label") or g["id"]
            if g.get("level") == "advanced":
                advanced.append((title, members))
            else:
                group(title, members, 0)
        if any(m for _, m in advanced):
            out.append(([], None))
            mark = "▾" if self.advanced else "▸"
            row(f"{mark} {self.t('nav.advanced')}", "bold accent", lambda: setattr(self, "advanced", not self.advanced))
            for title, members in advanced if self.advanced else []:
                group(title, members, 1)
        return out, items


class SettingsView:
    def __init__(self, local: LocalScreen, panel=None, lang: str = "en", later=call_now, clock=time.monotonic):
        self.local, self.panel, self.lang, self.later, self.clock = local, panel, lang, later, clock
        self.words = {**COMMON, **WORDS}
        self.stack = [Menu(self)]
        self.items = []

    @property
    def top(self) -> PageView:
        return self.stack[-1]

    def local_title(self) -> str:
        try:
            got = self.local.page(LocalScreen.ID, self.lang)
            return got["strings"].get(got["page"]["title"], "Screen")
        except (OSError, KeyError, ValueError):
            return "Screen"

    def open(self, page_id: str, title: str) -> None:
        source = self.local if page_id == LocalScreen.ID else self.panel
        browser = self.panel.url(page_id) if self.panel else ""
        page = PageView(source, page_id, self.lang, self.later, self.words, browser=browser, clock=self.clock)
        page.title = title
        self.stack.append(page)
        self.items = []

    def title(self) -> str:
        names = [self.words.get("tui.settings")] + [getattr(v, "title", "") for v in self.stack[1:]]
        return " › ".join(n for n in names if n)

    @property
    def typing(self) -> bool:
        """Letters are being typed (a field, a token): they are not keys for the screen."""
        return self.top.edit is not None

    def key(self, name: str) -> bool:
        """A key; False once ⚙ is closed."""
        if not self.items:          # not drawn since it changed (keys typed faster than frames): as it is now
            self.items = self.top.lines(80, 1000)[1]
        if self.top.key(name, self.items):
            return True
        if len(self.stack) > 1:
            self.stack.pop()
            self.items = []
            return True
        return False

    def lines(self, width: int, height: int) -> list:
        self.top.tick()
        lines, self.items = self.top.lines(width, height)
        return lines
