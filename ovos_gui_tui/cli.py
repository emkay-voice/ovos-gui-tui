"""``ovos-gui-tui``: the screen, from the command line.

    ovos-gui-tui                          the adapter on this machine (ws://127.0.0.1:18182/gui1)
    ovos-gui-tui --host 192.168.1.50      another OVOS
    ovos-gui-tui --face mark1             the Mark 1 face
    ovos-gui-tui --demo                   recorded frames, no OVOS needed
"""
import argparse
import asyncio
import os
import select
import signal
import sys

from . import __version__
from .app import App
from .client import websocket_link
from .faces import FACES
from .protocol import DEFAULT_SESSION, PATH, PORT
from .replay import recording, replay_link
from .screen import Screen, truecolor


def keys_from(stream):
    """Puts the terminal in cbreak mode and returns a function giving the keys pressed since it was last called."""
    import termios
    import tty
    fd = stream.fileno()
    saved = termios.tcgetattr(fd)
    tty.setcbreak(fd)

    def read():
        # select with no wait instead of a non-blocking stdin: stdin and stdout are often the same terminal,
        # and making one non-blocking makes both, so big screen writes would fail halfway
        keys = ""
        while select.select([fd], [], [], 0)[0]:
            chunk = os.read(fd, 64)
            if not chunk:
                break
            keys += chunk.decode(errors="ignore")
        return keys

    def restore():
        termios.tcsetattr(fd, termios.TCSADRAIN, saved)
    return read, restore


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="ovos-gui-tui", description="An OpenVoiceOS GUI-1 screen in a terminal.")
    ap.add_argument("--host", default="127.0.0.1", help="where the GUI-1 adapter runs (default 127.0.0.1)")
    ap.add_argument("--port", type=int, default=PORT, help=f"the adapter's port (default {PORT})")
    ap.add_argument("--url", help=f"the adapter's whole address instead (default ws://HOST:PORT{PATH})")
    ap.add_argument("--session", default=DEFAULT_SESSION, help="the session to show (default 'default')")
    ap.add_argument("--face", default="emkay", choices=sorted(FACES), help="the face (default emkay)")
    ap.add_argument("--demo", nargs="?", const="tour", metavar="RECORDING",
                    help="play recorded frames instead: tour (default), pages, expressions, or a .jsonl file")
    ap.add_argument("--colors", choices=("auto", "24bit", "256"), default="auto",
                    help="24-bit colour or xterm's 256 (default: what the terminal says)")
    ap.add_argument("--version", action="version", version=f"ovos-gui-tui {__version__}")
    args = ap.parse_args(argv)

    if args.demo:
        connect, where = replay_link(recording(args.demo)), f"demo: {args.demo}"
    else:
        url = args.url or f"ws://{args.host}:{args.port}{PATH}"
        connect, where = websocket_link(url), url
    colours = truecolor() if args.colors == "auto" else args.colors == "24bit"

    app = App(connect, face=args.face, session_id=args.session, where=where, truecolor=colours)
    # Ctrl-C quits, also when started from something that ignores it (a background job does)
    signal.signal(signal.SIGINT, signal.default_int_handler)
    read, restore = keys_from(sys.stdin) if sys.stdin.isatty() else (None, lambda: None)
    try:
        asyncio.run(app.run(Screen(), read))
    except KeyboardInterrupt:
        pass
    finally:
        restore()
