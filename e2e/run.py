"""ovos-gui-tui against a real OVOS GUI stack (start it with e2e/stack.sh): skill.py plays a skill and the
listener over the bus, and each step is checked on the terminal screen. Writes docs/e2e.png.

    pip install -r e2e/requirements.txt -e ".[docs]"
    e2e/stack.sh
    python e2e/run.py
"""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from shots import Terminal, sheet  # noqa: E402

SKILL = "ovos-skill-e2e.andlo"
# what must be on the screen at each step (the face itself is checked by the unit tests)
EXPECT = {
    "rest": ["● ws://127.0.0.1:18182/gui1"],
    "listening": [],
    "thinking": [],
    "speaking": ["Shopping", "• Eggs", "• Milk", f"{SKILL} · SYSTEM_list"],
    "text": ["ovos-gui-tui", "Hello from a real OVOS bus", f"{SKILL} · SYSTEM_text"],
    # what is said with no page: in a speech bubble
    "said": ["│ That was the list. │"],
    # nothing could answer: the page is gone and the face is sad for a moment
    "unmatched": ["Emkay   space talk"],
    # a yes/no question; run.py presses Enter on the first answer
    "confirm": ["Did the test work?", "[ It did ]  [ No ]"],
    # a spoken question; run.py presses space (listen) and types an answer
    "ask": ["What is your favourite colour?", "type an answer"],
}
# what must reach the bus: the answer chosen on the page (GUI-1), and the typed one (core bus)
ANSWER = {"namespace": SKILL, "event": "confirm", "data": {"answer": True}}
HEARD = ["listen", {"utterances": ["blue"]}]


def main():
    terminal = Terminal(["--url", "ws://127.0.0.1:18182/gui1"])
    terminal.run(2)
    skill = subprocess.Popen([sys.executable, str(ROOT / "e2e" / "skill.py"), "2"], stdout=subprocess.PIPE, text=True)
    pictures, failed = [], []
    for line in skill.stdout:
        if not line.startswith("{"):              # OVOS' own log lines
            continue
        step = json.loads(line)
        name = step["step"]
        if name in ("answered", "heard"):
            ok = step["data"] == (ANSWER if name == "answered" else HEARD)
            print(f"{'✓' if ok else '✗'} {name}: {step['data']}")
            if not ok:
                failed.append(name)
            continue
        terminal.run(1.2)
        for _ in range(15):                       # what is said comes word by word: give it up to 3 s more
            screen = terminal.text()
            missing = [want for want in EXPECT[name] if want not in screen]
            if not missing:
                break
            terminal.run(0.2)
        print(f"{'✗' if missing else '✓'} {name}" + (f": missing {missing}" if missing else ""))
        if missing:
            failed.append(name)
            print(screen)
        pictures.append(terminal.picture())
        if name == "confirm":
            os.write(terminal.fd, b"\r")         # Enter: the first answer
        elif name == "ask":
            os.write(terminal.fd, b" ")           # space: listen
            terminal.run(0.3)
            os.write(terminal.fd, b"blue\r")     # and type the answer
    skill.wait()
    terminal.close()
    sheet(pictures, 3, ROOT / "docs" / "e2e.png")
    sys.exit(1 if failed or len(pictures) != len(EXPECT) else 0)


if __name__ == "__main__":
    main()
