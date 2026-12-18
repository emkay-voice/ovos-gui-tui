"""The screen's own settings: its face, speech bubbles, and when it sleeps at night.

They are the control panel's **Screen** page (controlpanel.json), the same page
ovos-gui-web answers, so a screen is set up the same way whichever it is – also a
screen with no keyboard, from the panel on a phone. The page asks on OVOS' core bus,
and the screen answers it itself (core.py):

    ovos.screen.settings.get                       → ovos.screen.settings.get.response {the settings}
    ovos.screen.settings.set {what changes}        → ovos.screen.settings.set.response {the settings}

The settings: ``face`` (one of ``faces``, each ``{"value", "label"}``), ``speech``
(what is said in a speech bubble), ``savers`` (screensavers fill the screen – kept,
though a terminal shows none), ``sleep`` with ``sleep_from`` and ``sleep_to``
("22:00" to "06:00": the face sleeps at night once nothing has happened for a while).
docs/SCREEN.md describes the contract.

This screen keeps them in ``~/.config/ovos-gui-tui/screen.json``.
"""
import json
import os
import re
from pathlib import Path

PREFIX = "ovos.screen.settings."
DEFAULTS = {"face": "emkay", "speech": True, "savers": True, "sleep": True, "sleep_from": "22:00", "sleep_to": "06:00"}
TIME = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
SLEEP_AFTER = 10 * 60       # seconds with nothing happening before the face sleeps at bedtime


def path() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return Path(base) / "ovos-gui-tui" / "screen.json"


def load() -> dict:
    """The saved settings over the defaults; a missing or broken file is the defaults."""
    try:
        saved = json.loads(path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    return {**DEFAULTS, **take(saved, faces=None)}


def save(settings: dict) -> None:
    try:
        path().parent.mkdir(parents=True, exist_ok=True)
        path().write_text(json.dumps({k: settings[k] for k in DEFAULTS}, indent=1), encoding="utf-8")
    except OSError:
        pass  # a read-only home: the settings last until it stops


def take(values, faces) -> dict:
    """What of ``values`` is a setting, each checked – a bus message may come from anywhere. A face this screen
    doesn't have (not in ``faces``, when given) is left out, so it keeps its own."""
    v = values if isinstance(values, dict) else {}
    out = {}
    if isinstance(v.get("face"), str) and (faces is None or v["face"] in faces):
        out["face"] = v["face"]
    for key in ("speech", "savers", "sleep"):
        if isinstance(v.get(key), bool):
            out[key] = v[key]
    for key in ("sleep_from", "sleep_to"):
        if isinstance(v.get(key), str) and TIME.match(v[key]):
            out[key] = v[key]
    return out


def in_bedtime(hour: int, minute: int, start: str, end: str) -> bool:
    """"22:00" to "06:00" holds 23:30 and 05:00; "13:00" to "15:00" holds 14:00."""
    def minutes(s):
        h, m = s.split(":")
        return int(h) * 60 + int(m)
    t, a, b = hour * 60 + minute, minutes(start), minutes(end)
    return a <= t < b if a <= b else t >= a or t < b
