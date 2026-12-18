"""Keys from the terminal: the bytes a key sends, as names.

Arrows and a few other keys come as escape sequences (``ESC [ A`` is up); everything
else is the character itself. Names: ``up``, ``down``, ``left``, ``right``,
``enter``, ``tab``, ``backtab``, ``backspace``, ``escape``, ``ctrl-c``,
or the character typed.
"""
SEQUENCES = {
    "\x1b[A": "up", "\x1b[B": "down", "\x1b[C": "right", "\x1b[D": "left", "\x1b[Z": "backtab",
    "\x1bOA": "up", "\x1bOB": "down", "\x1bOC": "right", "\x1bOD": "left",
    "\x1b[5~": "pageup", "\x1b[6~": "pagedown",
}
SINGLE = {"\r": "enter", "\n": "enter", "\t": "tab", "\x7f": "backspace", "\x08": "backspace",
          "\x03": "ctrl-c"}


def parse(raw: str) -> list:
    """The key names in what the terminal sent."""
    keys, i = [], 0
    while i < len(raw):
        if raw[i] == "\x1b":
            for seq, name in SEQUENCES.items():
                if raw.startswith(seq, i):
                    keys.append(name)
                    i += len(seq)
                    break
            else:
                if raw[i + 1:i + 2] in ("[", "O"):   # a sequence this doesn't know: skip it to its final letter
                    j = i + 2
                    while j < len(raw) and not ("@" <= raw[j] <= "~"):
                        j += 1
                    i = j + 1
                else:                                # Esc on its own
                    keys.append("escape")
                    i += 1
            continue
        ch = raw[i]
        keys.append(SINGLE.get(ch, ch if ch.isprintable() else ""))
        i += 1
    return [k for k in keys if k]
