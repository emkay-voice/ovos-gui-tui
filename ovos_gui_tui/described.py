"""A page described by a ``controlpanel.json``, drawn as text and worked with the keys.

The page comes as the control panel checked it (panel.py): blocks, each with a ``ref`` to ask and act by. This draws
the blocks a text screen can do and says where to find the rest:

    text      a paragraph, or numbered steps
    status    a card with the answer to its query: a text, rows of label and value, buttons; asked again on refresh
    list      rows from the answer to its query, each with its buttons; empty, split and rename as well
    actions   a row of buttons
    form      its fields (text, password, url, number, slider, checkbox, select, lines, time) and Save
    choice    tabs; the chosen value goes with every query on the page
    others    (upload, qr, module, provider, a newer block) a line saying the panel in a browser has them

Lines that can be chosen are *items*: ↑ ↓ moves between them, Enter does what an item does (presses a button, ticks
a box, starts typing in a field), ← → changes a choice or picks a button in a row. Requests go out through ``later``
(the settings view runs them in a thread); the answers land in ``self.answers`` and the next frame draws them.
"""
import re
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

from .panel import PanelError
from .text import Span, cut, wrap

# The words this screen needs, in English; the panel's own (common.*, in the reader's language) go over them.
COMMON = {
    "common.save": "Save", "common.play": "Play", "common.stop": "Stop", "common.delete": "Delete",
    "common.download": "Download", "common.upload": "Upload", "common.name": "Name", "common.saved": "Saved.",
    "common.done": "Done.", "common.loading": "Loading …",
    "common.none": "Nothing here yet.", "common.sure": "Are you sure?", 
    "common.rename": "Save name", "common.advanced": "Advanced",
    "common.needed": "Fill in: {fields}", "common.nomatch": "That did not match, so nothing was sent.",
    "common.noanswer": "The skill or plugin did not answer. Is it running?",
    "common.type": "Type {word} to go on",
    "tui.browser": "This part is only in the control panel in a browser: {url}",
    "tui.locked": "The settings are locked.", "tui.unlock": "Unlock", "tui.token": "The access token:",
    "tui.wrong": "That token didn't open them.",
    "tui.again": "Enter again to go on · Esc cancels", "tui.changed": "Changed – Save keeps it.",
    "tui.rename": "Rename",
}

TEMPLATE = re.compile(r"\{([a-z_][a-z0-9_.]*)(?::(date|time))?(?:@([A-Za-z0-9_.-]+))?\}")
TIME = re.compile(r"^([01]?\d|2[0-3]):[0-5]\d$")


def get_in(data, path: str):
    for part in path.split("."):
        data = data.get(part) if isinstance(data, dict) else None
    return data


def when(cond: Optional[str], data) -> bool:
    """A condition: ``"field"`` is true when the field is (a list when it has items), ``"!field"`` when it isn't."""
    if not cond:
        return True
    seen = get_in(data, cond.lstrip("!"))
    return bool(seen) != cond.startswith("!")


@dataclass
class Item:
    """A line that can be chosen, and what the keys do on it."""
    lines: list
    enter: Callable = None
    left: Callable = None
    right: Callable = None


@dataclass
class Answer:
    state: str = "loading"          # loading, ok or error
    value: dict = field(default_factory=dict)
    error: str = ""
    at: float = 0.0


def call_now(fn, done):
    """Runs a request at once (tests, and anything that needs no thread)."""
    try:
        got = fn()
    except Exception as e:  # noqa: BLE001 - a failed request is shown on the page, never fatal
        done(False, e)
    else:
        done(True, got)


class PageView:
    def __init__(self, source, page_id: str, lang: str = "en", later=call_now, common: dict = None,
                 browser: str = "", clock=time.monotonic):
        self.source, self.id, self.lang, self.later = source, page_id, lang, later
        self.common = {**COMMON, **(common or {})}
        self.browser = browser               # the page's address in the panel, for what can't be drawn here
        self.clock = clock
        self.got, self.error = None, ""
        self.answers = {}                    # a block's ref → Answer (status, list)
        self.values, self.saved = {}, {}     # a form's ref → its values: as on screen, and as last read
        self.shown = {}                      # a form's ref → False when its `show` condition says so
        self.options = {}                    # (form ref, field) → [(value, label)]
        self.params = {}                     # the choices' values, sent with every query
        self.chosen = {}                     # an item's id → the button chosen in it
        self.focus = 0
        self.edit = None                     # typing: {"prompt", "text", "secret", "done"}
        self.confirm = None                  # an item id waiting for a second Enter, and what it then does
        self.advanced = False
        self.locked, self.retry = False, None
        self.note, self.note_until = "", 0.0
        self.load()

    # ---- words ----

    def t(self, label, data=None) -> str:
        """A label's text in the reader's language, with values from ``data`` in its templates."""
        if isinstance(label, dict):
            key, fallback = label.get("key", ""), label.get("label") or label.get("en")
        else:
            key, fallback = str(label or ""), None
        page = (self.got or {}).get("page", {})
        text = ((self.got or {}).get("strings") or {}).get(key) or (page.get("en") or {}).get(key) \
            or self.common.get(key) or fallback or key
        return self.fill(text, data) if data is not None else text

    def fill(self, text: str, data) -> str:
        def one(m):
            name, fmt, prefix = m.groups()
            value = get_in(data, name)
            if value is None:
                return ""
            if prefix:
                key = f"{prefix}.{value}"
                return self.t(key, data) if key in (self.got or {}).get("strings", {}) or key in self.common else ""
            if fmt and isinstance(value, (int, float)):
                return time.strftime("%Y-%m-%d" if fmt == "date" else "%Y-%m-%d %H:%M", time.localtime(value))
            if isinstance(value, list):
                return ", ".join(str(v) for v in value)
            return str(value)
        return TEMPLATE.sub(one, str(text))

    def say(self, text: str, seconds: float = 4.0) -> None:
        self.note, self.note_until = text, self.clock() + seconds

    def failed(self, e: Exception, again=None) -> str:
        """What a refused request says, and for a locked one, what to do once it is unlocked."""
        if not isinstance(e, PanelError):
            return str(e) or type(e).__name__
        if e.locked:
            self.locked, self.retry = True, again
            if self.source.token:            # a token was given, and it didn't open them
                return self.t("tui.wrong")
            return self.t("tui.locked")
        if e.status == 504:
            return self.t("common.noanswer")
        return str(e)

    # ---- asking ----

    @property
    def blocks(self) -> list:
        return (self.got or {}).get("page", {}).get("blocks", [])

    def load(self) -> None:
        def done(ok, got):
            if ok:
                self.got, self.error = got, ""
                for block in self.blocks:      # the choices start at their first option
                    if block["type"] == "choice" and block.get("options"):
                        self.params.setdefault(block["param"], block["options"][0]["value"])
                self.ask_all()
            else:
                self.error = self.failed(got, again=self.load)
        self.later(lambda: self.source.page(self.id, self.lang), done)

    def ask_all(self) -> None:
        for block in self.blocks:
            if block["type"] in ("status", "list"):
                self.ask(block)
            elif block["type"] == "form":
                self.read_form(block)

    def ask(self, block) -> None:
        ref, answer = block["ref"], self.answers.setdefault(block["ref"], Answer())
        answer.at = self.clock()

        def done(ok, got):
            if ok and isinstance(got, dict) and "error" in got:
                self.answers[ref] = Answer("error", {}, self.t(got["error"]), self.clock())
            elif ok:
                self.answers[ref] = Answer("ok", got if isinstance(got, dict) else {}, "", self.clock())
            else:
                self.answers[ref] = Answer("error", {}, self.failed(got, again=lambda: self.ask(block)), self.clock())
        self.later(lambda: self.source.query(self.id, ref, dict(self.params)), done)

    def read_form(self, block) -> None:
        ref = block["ref"] + ".form"

        def done(ok, got):
            if not ok:
                self.answers[ref] = Answer("error", {}, self.failed(got, again=lambda: self.read_form(block)))
                return
            self.answers[ref] = Answer("ok")
            values = dict(got.get("values") or {})
            self.values[ref], self.saved[ref] = values, dict(values)
            self.shown[ref] = got.get("shown", True)
        self.answers[ref] = Answer()
        self.later(lambda: self.source.form(self.id, ref), done)
        for f in block.get("fields", []):
            if f.get("type") == "select" and f.get("options_from"):
                self.read_options(ref, f)

    def read_options(self, ref: str, f: dict) -> None:
        src = f["options_from"]

        def done(ok, got):
            if ok:
                rows = get_in(got, src.get("items", "options")) or []
                self.options[(ref, f["name"])] = [
                    (r.get(src.get("value", "value")), str(r.get(src.get("label", "label")) or r.get("value")))
                    if isinstance(r, dict) else (r, str(r)) for r in rows]
        self.later(lambda: self.source.options(self.id, ref, f["name"]), done)

    def tick(self) -> None:
        """Asks again the parts that say ``refresh``, once their time has come."""
        now = self.clock()
        for block in self.blocks:
            answer = self.answers.get(block.get("ref"))
            if block.get("refresh") and answer and now - answer.at >= block["refresh"]:
                self.ask(block)

    # ---- doing ----

    def act(self, action: dict, key=None, block=None) -> None:
        """A button: asks first when it says so, then sends it, and asks its block (or the page) again."""
        if action.get("download"):
            self.say(self.t("tui.browser", {"url": self.browser}))
            return
        if action.get("confirm_text"):
            word = action["confirm_text"]
            prompt = self.t(action.get("confirm") or "common.type", {"word": word})

            def typed(text):
                if text == word:
                    self.send(action, key, block)
                else:
                    self.say(self.t("common.nomatch"))
            self.edit = {"prompt": prompt, "text": "", "secret": False, "done": typed}
            return
        if action.get("confirm") and self.confirm is None:
            self.confirm = lambda: self.send(action, key, block)
            self.say(f"{self.t(action['confirm'])}  {self.t('tui.again')}", 30)
            return
        self.send(action, key, block)

    def send(self, action: dict, key=None, block=None, value=None) -> None:
        def done(ok, got):
            if not ok:
                self.say(self.failed(got, again=lambda: self.send(action, key, block, value)))
            elif isinstance(got, dict) and "error" in got:
                self.say(self.t(got["error"]))
            else:
                self.say(self.t(action.get("done") or "common.done", got if isinstance(got, dict) else {}))
                self.reask(block)
        ref = action["ref"]
        self.later(lambda: self.source.act(self.id, ref, key, value, action.get("privileged", True)), done)

    def reask(self, block) -> None:
        if block and block["type"] in ("status", "list"):
            self.ask(block)
        else:
            self.ask_all()

    def save(self, block) -> None:
        ref = block["ref"] + ".form"
        values, out, lacking = self.values.get(ref, {}), {}, []
        for f in self.fields(block, values):
            value = values.get(f["name"])
            if f["type"] == "password" and (not value or isinstance(value, dict)):
                continue                      # empty keeps the one that is set
            if f.get("required") and value in (None, "", []):
                lacking.append(self.t(f.get("label") or f["name"]))
            if value is not None:
                out[f["name"]] = value
        if lacking:
            self.say(self.t("common.needed", {"fields": ", ".join(lacking)}))
            return

        def done(ok, got):
            if not ok:
                self.say(self.failed(got, again=lambda: self.save(block)))
            elif isinstance(got, dict) and "error" in got:
                self.say(self.t(got["error"]))
            else:
                self.say(self.t("common.saved"))
                self.read_form(block)
        self.later(lambda: self.source.save(self.id, ref, out), done)

    def unlock(self) -> None:
        def typed(token):
            if token:
                self.source.token, self.locked, self.error = token, False, ""
                again, self.retry = self.retry, None
                (again or self.load)()
        self.edit = {"prompt": self.t("tui.token"), "text": "", "secret": True, "done": typed}

    # ---- the keys ----

    def key(self, name: str, items: list) -> bool:
        """A key, with the items as last drawn. False when the view has no use for it (Esc: back)."""
        if self.edit is not None:
            if name == "enter":
                edit, self.edit = self.edit, None
                edit["done"](edit["text"])
            elif name == "escape":
                self.edit = None
            elif name == "backspace":
                self.edit["text"] = self.edit["text"][:-1]
            elif len(name) == 1:
                self.edit["text"] += name
            return True
        if self.confirm is not None:
            go, self.confirm, self.note_until = self.confirm, None, 0.0
            if name == "enter":
                go()
            return True
        if not items:
            return name != "escape"
        self.focus = max(0, min(self.focus, len(items) - 1))
        item = items[self.focus]
        if name in ("up", "backtab"):
            self.focus = (self.focus - 1) % len(items)
        elif name in ("down", "tab"):
            self.focus = (self.focus + 1) % len(items)
        elif name == "enter" and item.enter:
            item.enter()
        elif name == "left" and item.left:
            item.left()
        elif name == "right" and item.right:
            item.right()
        elif name == "escape":
            return False
        return True

    # ---- drawing ----

    def draw(self, width: int):
        """The page as lines, and its items: ``[(line, item index or None)]`` and ``[Item]``."""
        out, items = [], []

        def text(spans, style="", first="", rest=""):
            for line in wrap(spans if isinstance(spans, list) else [Span(spans, style)], width, first, rest):
                out.append((line, None))

        def item(it: Item):
            for n, line in enumerate(it.lines):
                out.append((line, len(items) if n == 0 else -1))
            items.append(it)

        if self.locked:
            text(self.t("tui.locked"), "bold")
            item(Item([[Span(f"[ {self.t('tui.unlock')} ]", "bold")]], enter=self.unlock))
            out.append(([], None))
        if self.error:
            text(self.error, "dim")
        elif not self.got:
            text(self.t("common.loading"), "dim")
        # the advanced blocks are folded away together at the foot, one Enter from open
        folded = [b for b in self.blocks if b.get("advanced")]
        for block in self.blocks:
            if not block.get("advanced"):
                self.block(block, width, text, item)
        if folded:
            mark = "▾" if self.advanced else "▸"
            item(Item([[Span(f"{mark} {self.t('common.advanced')}", "bold accent")]],
                      enter=lambda: setattr(self, "advanced", not self.advanced)))
            for block in folded if self.advanced else []:
                self.block(block, width, text, item)
        return out, items

    def block(self, block: dict, width: int, text, item) -> None:
        kind = block["type"]
        answer = self.answers.get(block["ref"] + (".form" if kind == "form" else ""))
        data = answer.value if answer else {}
        ready = answer is not None and answer.state == "ok"
        if kind == "status" and block.get("show") and not (ready and when(block["show"], data)):
            return
        if kind == "list" and block.get("hide_empty") and not self.rows(block, data):
            return
        if kind == "form" and self.shown.get(block["ref"] + ".form") is False:
            return
        if block.get("heading"):
            text([Span(self.t(block["heading"]), "bold accent")])
        if kind == "text":
            if block.get("text") is not None:
                text(self.t(block["text"]))
            for n, step in enumerate(block.get("steps") or []):
                text(self.t(step), first=f"{n + 1}. ", rest="   ")
        elif kind in ("status", "list", "form") and (not answer or answer.state != "ok"):
            text(answer.error if answer and answer.state == "error" else self.t("common.loading"), "dim")
        elif kind == "status":
            if block.get("text"):
                text(self.t(block["text"], data))
            for row in block.get("rows") or []:
                if not when(row.get("when"), data):
                    continue
                value = self.fill(row["value"], data) if "value" in row else self.t(row.get("text"), data)
                if not value and row.get("empty"):
                    value = self.t(row["empty"], data)
                if row.get("label"):
                    text([Span(self.t(row["label"], data) + ":", "dim"), Span(" " + value)])
                else:
                    text(value, "dim")
            self.buttons(block, block.get("actions") or [], data, None, item, f"{block['ref']}")
        elif kind == "list":
            self.list(block, data, width, text, item)
        elif kind == "actions":
            self.buttons(block, block.get("actions") or [], {}, None, item, block["ref"])
        elif kind == "form":
            self.form(block, width, text, item)
        elif kind == "choice":
            self.choice(block, item)
        else:
            text(self.t("tui.browser", {"url": self.browser}), "dim")
        text([])

    def rows(self, block, data) -> list:
        rows = get_in(data, block.get("items") or "items") or []
        key = block.get("key") or "id"
        return [r if isinstance(r, dict) else {key: r} for r in rows if r is not None]

    def list(self, block, data, width, text, item) -> None:
        rows, key = self.rows(block, data), block.get("key") or "id"
        if not rows:
            text(self.t(block.get("empty") or "common.none"), "dim")
            return
        split = block.get("split")
        groups = [(None, rows)] if not split else [
            (split.get("true"), [r for r in rows if r.get(split["by"])]),
            (split.get("false"), [r for r in rows if not r.get(split["by"])])]
        for heading, group in groups:
            if heading and group:
                text([Span(self.t(heading), "bold")])
            for row in group:
                title = self.fill(block.get("title") or "{%s}" % key, row) or str(row.get(key, ""))
                actions = [a for a in block.get("actions") or [] if when(a.get("when"), row)]
                rename = block.get("rename")
                if rename and when(rename.get("when"), row):
                    actions.append({"ref": block["ref"] + ".rename", "label": "tui.rename", "rename": rename})
                under = []
                if block.get("text"):
                    under += wrap([Span(self.fill(block["text"], row))], width - 2, "  ", "  ")
                if block.get("meta"):
                    under += wrap([Span(self.t(block["meta"], row), "dim")], width - 2, "  ", "  ")
                self.buttons(block, actions, row, row.get(key), item, f"{block['ref']}/{row.get(key)}",
                             title=title, under=under, width=width)

    def buttons(self, block, actions, data, key, item, item_id, title=None, under=(), width=60) -> None:
        """A line of buttons, or a row's title with its buttons: ← → picks one, Enter presses it."""
        actions = [a for a in actions if when(a.get("when"), data)]
        if not actions and title is None:
            return
        n = self.chosen.get(item_id, 0) % len(actions) if actions else 0
        line = [Span(cut(title, max(8, width - 12 * len(actions))) + "  ", "bold")] if title is not None else []
        for i, a in enumerate(actions):
            line.append(Span(f"[ {self.t(a.get('label'), data)} ]", "reverse" if i == n and len(actions) > 1 else ""))
            line.append(Span(" "))

        def press():
            if not actions:
                return
            a = actions[self.chosen.get(item_id, 0) % len(actions)]
            if a.get("rename"):
                field_ = a["rename"].get("field", "name")

                def typed(text):
                    if text.strip():
                        self.send({**a, "done": "common.done"}, key, block, value=text.strip())
                self.edit = {"prompt": self.t(a["rename"].get("label") or "common.name"),
                             "text": str(data.get(field_) or title or ""), "secret": False, "done": typed}
            else:
                self.act(a, key, block)

        def pick(step):
            def go():
                if actions:   # read now, not when drawn: two keys may come between two frames
                    self.chosen[item_id] = (self.chosen.get(item_id, 0) + step) % len(actions)
            return go
        item(Item([line] + list(under), enter=press, left=pick(-1), right=pick(1)))

    def fields(self, block, values) -> list:
        """The form's fields shown now: a field with ``show_when`` only for that value of another field."""
        shown = []
        for f in block.get("fields", []):
            cond = f.get("show_when")
            if isinstance(cond, dict) and "field" in cond:
                cond = {cond["field"]: cond.get("value")}
            if isinstance(cond, dict) and any(values.get(k) != v for k, v in cond.items()):
                continue
            shown.append(f)
        return shown

    def form(self, block, width, text, item) -> None:
        ref = block["ref"] + ".form"
        values = self.values.setdefault(ref, {})
        for f in self.fields(block, values):
            self.field(ref, f, values, width, item, text)
        save = (block.get("save") or {}).get("label") or "common.save"
        changed = values != self.saved.get(ref, {})
        line = [Span(f"[ {self.t(save)} ]", "bold")]
        if changed:
            line.append(Span("  " + self.t("tui.changed"), "dim"))
        item(Item([line], enter=lambda: self.save(block)))

    def field(self, ref, f, values, width, item, text) -> None:
        name, kind = f["name"], f.get("type", "text")
        label = self.t(f.get("label") or name)
        value = values.get(name)

        def put(v):
            values[name] = v

        if kind == "checkbox":
            def is_on(v):
                return v is True or (f.get("on") is not None and v == f.get("on"))

            def flip():
                put(f.get("off", False) if is_on(values.get(name)) else f.get("on", True))
            item(Item([[Span("[x] " if is_on(value) else "[ ] ", "accent"), Span(label)]], enter=flip))
        elif kind == "select":
            options = self.options.get((ref, name)) or [(o.get("value"), self.t(o.get("label") or o.get("value")))
                                                        for o in f.get("options") or []]
            values_ = [v for v, _ in options]
            shown = next((lbl for v, lbl in options if v == value), "" if value is None else str(value))

            def step(n):
                def go():
                    if values_:
                        now = values.get(name)
                        i = values_.index(now) if now in values_ else -1
                        put(values_[(i + n) % len(values_)])
                return go
            item(Item([[Span(label + "  ", "dim"), Span("‹ ", "accent"), Span(shown, "bold"), Span(" ›", "accent")]],
                      enter=step(1), left=step(-1), right=step(1)))
        else:
            if kind == "password":
                shown = "•" * 8 if isinstance(value, dict) and value.get("set") else "•" * len(str(value or ""))
            elif kind == "lines":
                shown = ", ".join(str(v) for v in value or [])
            else:
                shown = "" if value is None else str(value)

            def typed(t, kind=kind):
                if kind == "lines":
                    put([x.strip() for x in t.split(",") if x.strip()])
                elif kind in ("number", "slider"):
                    try:
                        put(float(t) if "." in t else int(t))
                    except ValueError:
                        self.say(f"{label}: {t}?")
                elif kind == "time" and t and not TIME.match(t):
                    self.say(f"{label}: 22:00?")
                else:
                    put(t)

            def start():
                self.edit = {"prompt": label, "text": "" if kind == "password" else shown,
                             "secret": kind == "password", "done": typed}

            def nudge(n):
                def go():
                    now = values.get(name)
                    if kind in ("number", "slider") and isinstance(now, (int, float)):
                        v = now + n * f.get("step", 1)
                        put(max(f.get("min", v), min(f.get("max", v), v)))
                return go
            item(Item([[Span(label + "  ", "dim"), Span("▏", "dim"), Span(cut(shown, max(6, width - len(label) - 6))),
                        Span("▕", "dim")]], enter=start, left=nudge(-1), right=nudge(1)))
        if f.get("hint"):
            text(self.t(f["hint"]), "dim", "    ", "    ")

    def choice(self, block, item) -> None:
        options = block.get("options") or []
        if not options:
            return
        param = block["param"]
        current = self.params.setdefault(param, options[0]["value"])
        n = next((i for i, o in enumerate(options) if o["value"] == current), 0)
        line = []
        for i, o in enumerate(options):
            line += [Span(f" {self.t(o['label'])} ", "reverse bold" if i == n else "dim"), Span(" ")]

        def step(k):
            def go():
                at = next((i for i, o in enumerate(options) if o["value"] == self.params.get(param)), 0)
                self.params[param] = options[(at + k) % len(options)]["value"]
                for b in self.blocks:
                    if b["type"] in ("status", "list"):
                        self.ask(b)
            return go
        item(Item([line], enter=step(1), left=step(-1), right=step(1)))

    def lines(self, width: int, height: int):
        """The page as at most ``height`` lines, scrolled so the chosen item is in view, and its items."""
        drawn, items = self.draw(width)
        self.focus = max(0, min(self.focus, len(items) - 1)) if items else 0
        out, at = [], 0
        for n, (line, index) in enumerate(drawn):
            if index == self.focus:
                at = n
                line = [Span("› ", "accent bold")] + line
            else:
                line = [Span("  ")] + line
            out.append(line)
        while out and not out[-1]:
            out.pop()
        if self.edit is not None:
            shown = "•" * len(self.edit["text"]) if self.edit["secret"] else self.edit["text"]
            out += [[], [Span(self.edit["prompt"], "bold")],
                    [Span("› ", "accent bold"), Span(cut(shown, width - 4)), Span("█", "accent")]]
            at = len(out) - 1
        if self.note and self.clock() < self.note_until:
            out += [[]] + wrap([Span(self.note, "accent")], width)
        if len(out) > height:
            top = max(0, min(at - height // 3, len(out) - height))
            out = out[top:top + height]
        return out, items
