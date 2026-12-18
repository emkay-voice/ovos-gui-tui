"""What the screen shows, built from GUI-1 frames.

The pages: a stack of namespaces (one per skill), the active one first. Each has
one template and the whole data the adapter last sent – data is replaced, never
merged. ``SYSTEM_idle`` names no page, so the namespace beneath it shows. This is
how ovos-gui-visage (lib/state/gui1_apply.dart) and ovos-gui-web (src/state.ts)
build it too.

``apply`` is pure: it changes the state and does nothing else. The face follows
the status frames on its own (face.py).
"""
from dataclasses import dataclass, field
from typing import Optional

from . import protocol as p

IDLE_TEMPLATE = "SYSTEM_idle"


@dataclass
class Namespace:
    skill_id: str
    template: Optional[str] = None
    data: dict = field(default_factory=dict)
    entry: Optional[p.Entry] = None


class GuiState:
    def __init__(self):
        self.stack: list = []           # active namespace first
        self.ambient: dict = {}         # the last data of each gui.ambient.* topic

    @property
    def current(self) -> Optional[Namespace]:
        """The namespace on screen: the first one with a template."""
        return next((ns for ns in self.stack if ns.template is not None), None)

    def apply(self, frame) -> None:
        if isinstance(frame, p.Template):
            ns = self._namespace(frame.skill_id)
            ns.data = frame.data
            ns.template = None if frame.template == IDLE_TEMPLATE else frame.template
            ns.entry = frame.entry
            self._activate(frame.skill_id)
        elif isinstance(frame, p.SessionUpdate):
            self._namespace(frame.skill_id).data = frame.data
        elif isinstance(frame, p.Activated):
            self._namespace(frame.skill_id)
            self._activate(frame.skill_id)
        elif isinstance(frame, p.Deactivated):
            self.stack = [ns for ns in self.stack if ns.skill_id != frame.skill_id]
        elif isinstance(frame, p.Idle):
            self.stack = []
        elif isinstance(frame, p.Snapshot):
            self.stack = [Namespace(e.skill_id, None if e.template == IDLE_TEMPLATE else e.template, e.data, e.entry)
                          for e in frame.stack]
            self.ambient.update({k: v for k, v in frame.ambient.items() if k.startswith("gui.ambient.")})
        elif isinstance(frame, p.Status) and frame.event_name.startswith("gui.ambient."):
            self.ambient[frame.event_name] = frame.data

    def _namespace(self, skill_id: str) -> Namespace:
        for ns in self.stack:
            if ns.skill_id == skill_id:
                return ns
        ns = Namespace(skill_id)
        self.stack.append(ns)
        return ns

    def _activate(self, skill_id: str) -> None:
        ns = self._namespace(skill_id)
        self.stack.remove(ns)
        self.stack.insert(0, ns)


# The fields a page's data most often carries its words in, in the order they are shown.
TEXT_KEYS = ("title", "heading", "header", "subtitle", "text", "caption", "body", "message", "label",
             "description", "status", "markdown")


def page_lines(ns: Namespace) -> list:
    """A readable plain version of any page: its words, a line each. A terminal can't show pictures well,
    so this is what every template comes down to here."""
    lines, data = [], ns.data or {}
    for key in TEXT_KEYS:
        value = data.get(key)
        if isinstance(value, (str, int, float)) and str(value).strip():
            lines.append(str(value).strip())
    if not any(kind in (ns.template or "").lower() for kind in ("list", "grid", "select", "table")):
        return lines  # a skill's data may hold more than its page shows: only list pages show their items
    for key in ("items", "options", "rows"):  # lists and choices: a line per item
        for item in data.get(key) or []:
            if isinstance(item, dict):
                words = [str(item[k]) for k in ("title", "label", "text", "name") if item.get(k)]
                if words:
                    lines.append("• " + " – ".join(words))
            elif isinstance(item, (str, int, float)):
                lines.append(f"• {item}")
    return lines
