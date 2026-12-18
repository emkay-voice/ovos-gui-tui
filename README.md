# <img src='https://raw.githubusercontent.com/emkay-voice/ovos-gui-tui/main/icon.png' card_color='#000000' width='50' height='50' style='vertical-align:bottom'/> ovos-gui-tui

> **Alpha** – it may still change. Versions are `0.1.0a1`, `0.1.0a2` … until it settles; then `0.1.0`.

OpenVoiceOS' screen in a terminal: the face, drawn in half blocks, that listens, thinks, talks with the visemes,
blinks, laughs and is sad when nothing could answer. What is said is written under it, and a skill's page is shown
as words. Made for [Emkay](https://emkay.ai), works on any OpenVoiceOS.

It is a GUI-1 client, like [ovos-gui-visage](https://github.com/OscillateLabsLLC/ovos-gui-visage) and
[ovos-gui-web](https://github.com/emkay-voice/ovos-gui-web): it talks to the GUI-1 adapter over a WebSocket and
shows what it is told. It is kept small and plain on purpose, so it can also be read as **a reference for the
GUI-1 protocol**: one file for each part, each one saying what it does and why.

![Emkay's face in a terminal: talking with what is said under it, winking, laughing, listening, sad, and the Mark 1 talking](https://raw.githubusercontent.com/emkay-voice/ovos-gui-tui/main/docs/screens.png)

## Run it

```sh
pip install ovos-gui-tui
ovos-gui-tui --demo                    # recorded frames: no OVOS needed
ovos-gui-tui                           # the adapter on this machine, ws://127.0.0.1:18182/gui1
ovos-gui-tui --host 192.168.1.50       # another OVOS
ovos-gui-tui --face mark1              # the Mycroft Mark 1
```

| | |
|---|---|
| `--host`, `--port` | Where the GUI-1 adapter runs (default `127.0.0.1`, `18182`). |
| `--url` | The adapter's whole address instead (`ws://host:18182/gui1`). |
| `--session` | The GUI-1 session to show (default `default`). |
| `--face` | `emkay` (default) or `mark1`. `f` switches while it runs. |
| `--demo [RECORDING]` | Play recorded frames: `tour` (default), `expressions`, or a `.jsonl` file of your own. |
| `--colors` | `24bit` or `256`. By default it goes by what the terminal says (`COLORTERM`). |

`q` quits. It is best in a terminal of at least 60 × 20; bigger is smoother. A console with no desktop at all, such
as a Raspberry Pi with a screen that starts straight into a terminal, works as long as it has 256 colours.

**What OVOS needs.** ovos-gui 1.6 or later with a GUI-1 adapter, such as visage's
[ovos-gui-plugin-visage](https://github.com/OscillateLabsLLC/ovos-gui-plugin-visage), in `mycroft.conf`:

```json
{ "gui": { "adapters": { "ovos-gui-plugin-visage": { "host": "0.0.0.0", "port": 18182, "path": "/gui1" } } } }
```

## The faces

- **emkay** – Emkay's face, from ovos-gui-web's `emkay` pack: round lens eyes, a grey ring with a white arc on top,
  and the smile. Its eyes look up and aside while it thinks, the highlight spins when it waits, a lid slides down to
  blink, ^^ when it is happy. The mouth takes the shape of each viseme while it talks; seven blue bars mean it is
  listening. Asleep, the eyes close and Zs float up.
- **mark1** – the Mycroft Mark 1: two rings of 12 LEDs and the 32 × 8 matrix mouth with the firmware's own bitmaps
  for listening, thinking and each viseme. Blinking turns the LEDs off pair by pair, as the firmware does.

A skill can ask for an expression with `ovos.face.expression` (`{"name": "happy", "seconds": 2}`). All the names on
[Emkay's sheet](https://github.com/emkay-voice/design/tree/main/faces) are understood; a terminal face draws many of
them alike (`face.py` says which), and a name it doesn't know is shown as rest. ovos-gui 1.6.0a1 does not forward
`ovos.face.expression` to its adapters yet, so for now expressions come from the face itself (sad when nothing
could answer) and from replays.

## GUI-1, as this client speaks it

Each part of the protocol is one small file in `ovos_gui_tui/`:

| File | What it is |
|---|---|
| [protocol.py](https://github.com/emkay-voice/ovos-gui-tui/blob/main/ovos_gui_tui/protocol.py) | The wire frames: `hello` and `welcome`, the frames the adapter sends (`template`, `session_update`, `activated`, `deactivated`, `idle`, `status`, `snapshot`, `error`) and the ones a client sends back (`interaction`, `focus`). Pure: no network. |
| [client.py](https://github.com/emkay-voice/ovos-gui-tui/blob/main/ovos_gui_tui/client.py) | The link: say `hello`, wait up to 3 s for `welcome` for the same session, then hand every frame on; frames for another session are reported and ignored; a lost link is tried again after 3 s. |
| [state.py](https://github.com/emkay-voice/ovos-gui-tui/blob/main/ovos_gui_tui/state.py) | What the frames build: a stack of namespaces, the active one first, each with one template and the whole data last sent (replaced, never merged). `SYSTEM_idle` shows the one beneath. |
| [status.py](https://github.com/emkay-voice/ovos-gui-tui/blob/main/ovos_gui_tui/status.py) | The status topics a screen follows (gui-1.md 5.3), with the legacy Mycroft names they replace. |
| [face.py](https://github.com/emkay-voice/ovos-gui-tui/blob/main/ovos_gui_tui/face.py) | The face's timing: status roles in, a pose for any moment out – listening, thinking, waiting, speaking with the visemes, blinking, expressions, asleep. |
| [faces/](https://github.com/emkay-voice/ovos-gui-tui/tree/main/ovos_gui_tui/faces) | The faces, on visage's 480 × 800 frame like ovos-gui-web's face packs. They only draw a pose. |
| [canvas.py](https://github.com/emkay-voice/ovos-gui-tui/blob/main/ovos_gui_tui/canvas.py), [screen.py](https://github.com/emkay-voice/ovos-gui-tui/blob/main/ovos_gui_tui/screen.py) | Pixels as half blocks (`▀`, two pixels a cell) with smooth edges, and the terminal: plain ANSI, only changed lines rewritten. No curses. |
| [app.py](https://github.com/emkay-voice/ovos-gui-tui/blob/main/ovos_gui_tui/app.py) | Ties them together and lays out the screen. |
| [replay.py](https://github.com/emkay-voice/ovos-gui-tui/blob/main/ovos_gui_tui/replay.py) | A pretend adapter that plays recordings, for `--demo` and the tests. |

A real session with ovos-gui-plugin-visage, recorded during the end-to-end test below (one JSON object per
WebSocket message, shortened):

```
→ {"type": "hello", "protocol": "ovos-gui-1", "version": 1, "session_id": "default", "client": "ovos-gui-tui/0.1.0a1"}
← {"type": "welcome", "protocol": "ovos-gui-1", "version": 1, "session_id": "default", "server": "ovos-gui-plugin-visage/1.1.0"}
← {"type": "snapshot", "session_id": "default", "stack": [], "ambient": {}}
← {"type": "status", "event_name": "recognizer_loop:record_begin", "data": {}, "session_id": "default"}
← {"type": "status", "event_name": "recognizer_loop:utterance", "data": {"utterances": ["show me a test"]}, …}
← {"type": "status", "event_name": "speak", "data": {"utterance": "Here is your list."}, …}
← {"type": "status", "event_name": "recognizer_loop:audio_output_start", "data": {}, …}
← {"type": "status", "event_name": "enclosure.mouth.viseme_list", "data": {"visemes": [["0", 0.15], ["3", 0.3], …]}, …}
← {"type": "template", "skill_id": "ovos-skill-e2e.andlo", "template": "SYSTEM_list",
   "data": {"title": "Shopping", "items": [{"title": "Eggs"}, …]}, "index": 0, "page_count": 1, …}
← {"type": "activated", "skill_id": "ovos-skill-e2e.andlo", …}
← {"type": "status", "event_name": "recognizer_loop:audio_output_end", "data": {}, …}
← {"type": "deactivated", "skill_id": "ovos-skill-e2e.andlo", …}
← {"type": "idle", "session_id": "default"}
← {"type": "status", "event_name": "complete_intent_failure", "data": {}, …}
```

The only thing it needs besides Python is [websockets](https://pypi.org/project/websockets/).

## What it shows of a page

A terminal can't show a skill's pictures and buttons well, so every template comes down to its words: the title and
text, and a line for each item of a list, grid or table. The status line names the skill and the template on
screen. It sends no `interaction` or `focus` frames back, and it can't start listening; those can come later.

## Tested against a real OVOS

`e2e/` runs it against a real OVOS GUI stack – `ovos-messagebus`, `ovos-gui` 1.6 and `ovos-gui-plugin-visage`,
pinned in `e2e/requirements.txt`, the same as ovos-gui-web's end-to-end test. `e2e/skill.py` plays a skill and the
listener with OVOS' own `GUIInterface` and bus messages, and `e2e/run.py` checks each step on the terminal's screen:
the handshake, listening, thinking, a list page while it speaks, a text page, and the sad face after
`complete_intent_failure`. It runs in CI on every push.

```sh
pip install -r e2e/requirements.txt -e ".[docs]"
e2e/stack.sh
python e2e/run.py
```

![The end-to-end run: rest, listening, thinking, a list while speaking, a text page, and sad when nothing could answer](https://raw.githubusercontent.com/emkay-voice/ovos-gui-tui/main/docs/e2e.png)

## Develop

```sh
pip install -e ".[test,docs]"
pytest -q tests           # the protocol, the state, the face's timing, the client over replays and a WebSocket
python tools/shots.py     # docs/screens.png, taken from the demo running in a pseudo-terminal
```

## Category
**Developer Tools**

## Tags
#gui #gui-1 #terminal #tui #face #mark1 #emkay

## Questions and ideas

Ask, share an idea or show what you made in [Emkay's discussions](https://github.com/orgs/emkay-voice/discussions) – reading needs no account. Something that doesn't work goes in this repo's [issues](https://github.com/emkay-voice/ovos-gui-tui/issues).

## License

Apache-2.0. Made by [emkay-voice](https://github.com/emkay-voice), maintained by Andreas Lorensen.

The GUI-1 frames, the display state, the status topics, the faces (with the Mark 1's firmware bitmaps), the viseme
shapes and the demo recordings are ported from [ovos-gui-web](https://github.com/emkay-voice/ovos-gui-web) and,
through it, [ovos-gui-visage](https://github.com/OscillateLabsLLC/ovos-gui-visage) by Oscillate Labs, Apache-2.0.
See [NOTICE](https://github.com/emkay-voice/ovos-gui-tui/blob/main/NOTICE).
