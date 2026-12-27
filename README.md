# <img src='https://raw.githubusercontent.com/emkay-voice/ovos-gui-tui/main/icon.png' card_color='#000000' width='50' height='50' style='vertical-align:bottom'/> ovos-gui-tui

OpenVoiceOS' screen in a terminal: the face, drawn in half blocks, that listens, thinks, talks with the visemes,
blinks, laughs and is sad when nothing could answer. What it says comes in a speech bubble, word by word. Skills'
pages are shown as text – markdown, lists, tables, the weather, a timer, the player – and a question can be answered
right there: yes or no, a choice from a list, or a typed answer. `s` opens the settings: the screen's own, and the
OVOS control panel's pages as text. Made for [Emkay](https://emkay.ai), works on any
OpenVoiceOS.

It is a GUI-1 client, like [ovos-gui-visage](https://github.com/OscillateLabsLLC/ovos-gui-visage) and
[ovos-gui-web](https://github.com/emkay-voice/ovos-gui-web): it talks to the GUI-1 adapter over a WebSocket and
shows what it is told. It is kept small and plain on purpose, so it can also be read as **a reference for the
GUI-1 protocol**: one file for each part, each one saying what it does and why.

![Emkay's face in a terminal: talking, with what it says in a speech bubble, winking, laughing, listening, sad, and the Mark 1 talking](https://raw.githubusercontent.com/emkay-voice/ovos-gui-tui/main/docs/screens.png)

## Run it

```sh
pip install ovos-gui-tui
ovos-gui-tui --demo                    # recorded frames: no OVOS needed
ovos-gui-tui --demo pages              # skills' pages, questions and answers
ovos-gui-tui                           # the adapter on this machine, ws://127.0.0.1:18182/gui1
ovos-gui-tui --host 192.168.1.50       # another OVOS
ovos-gui-tui --face mark1              # the Mycroft Mark 1
ovos-gui-tui --legacy                  # an OVOS without a GUI-1 adapter (ovos-gui before 1.6)
ovos-gui-tui --face ./owl.json         # a face pack of your own
```

| | |
|---|---|
| `--host`, `--port` | Where the GUI-1 adapter runs (default `127.0.0.1`, `18182`). |
| `--url` | The adapter's whole address instead (`ws://host:18182/gui1`). |
| `--legacy` | For an OVOS without a GUI-1 adapter (ovos-gui before 1.6): reach ovos-gui's legacy protocol through the core bus, as mycroft-gui does, and turn it into GUI-1 here (`legacy.py`, a port of ovos-gui-web's legacy bridge). |
| `--session` | The GUI-1 session to show (default `default`). |
| `--core`, `--no-core` | OVOS' core bus, for talking and typing to OVOS (default `ws://<the adapter's host>:8181/core`), or none. |
| `--panel`, `--no-panel` | The OVOS control panel, for its pages under `s` (default `http://<the adapter's host>:8500/`), or only this screen's own settings. |
| `--lang` | The language of the settings pages (default from `$LANG`, else `en-US`). |
| `--face` | `emkay`, `visage`, `mark1`, or a face pack's `.json` file. By default the one chosen last (`f`, or the control panel's Screen page). |
| `--demo [RECORDING]` | Play recorded frames: `tour` (default), `pages`, `expressions`, or a `.jsonl` file of your own. |
| `--colors` | `24bit` or `256`. By default it goes by what the terminal says (`COLORTERM`). |

| Keys | |
|---|---|
| `↑` `↓` (`←` `→` for yes/no), `Enter` | Choose an answer and send it. |
| typing, `Enter`, `Esc` | In a field: type, send, clear. |
| `←` `→`, `PgUp` `PgDn` | Turn the page, when a skill has more than one. |
| `space` | Start listening, as a tap on the face does (core bus). |
| `Enter`, typing | Say something to OVOS by typing it (core bus). When OVOS has asked a question, just type the answer. |
| `s` | Settings: see [below](#settings). |
| `f` | The next face. |
| `q`, `Esc`, `Ctrl-C` | Quit (while typing only `Ctrl-C`, since letters are typed there). |

It is best in a terminal of at least 60 × 20; bigger is smoother.

**As a device's screen.** A Raspberry Pi or an old PC with a screen can start straight into ovos-gui-tui, with no
desktop and no browser: [docs/CONSOLE.md](https://github.com/emkay-voice/ovos-gui-tui/blob/main/docs/CONSOLE.md)
shows how, on the plain console or full screen in colour, with ready systemd files in `contrib/`.

**What OVOS needs.** With `--legacy`, any ovos-gui. Otherwise ovos-gui 1.6 or later with a GUI-1 adapter, such as visage's
[ovos-gui-plugin-visage](https://github.com/OscillateLabsLLC/ovos-gui-plugin-visage), in `mycroft.conf`:

```json
{ "gui": { "adapters": { "ovos-gui-plugin-visage": { "host": "0.0.0.0", "port": 18182, "path": "/gui1" } } } }
```

## The faces

- **emkay** – Emkay's face, ovos-gui-web's `emkay` face pack: round lens eyes, a grey ring with a white arc on top,
  and the smile. Its eyes look up and aside while it thinks, the highlight spins when it waits, a lid slides down to
  blink, ^^ when it is happy. The mouth takes the shape of each viseme while it talks; seven blue bars mean it is
  listening. Asleep, the eyes close and Zs float up.
- **visage** – ovos-gui-visage's face, from its pack: the same eyes further apart and visage's flatter mouth.
- **mark1** – the Mycroft Mark 1: two rings of 12 LEDs and the 32 × 8 matrix mouth with the firmware's own bitmaps
  for listening, thinking and each viseme. Blinking turns the LEDs off pair by pair, as the firmware does.

**Face packs.** `emkay` and `visage` are drawn from ovos-gui-web's face packs (format `ovos-face/1`, its
[docs/FACE_PACKS.md](https://github.com/emkay-voice/ovos-gui-web/blob/main/docs/FACE_PACKS.md)), so a pack of your
own shows the same face in both: `--face ./owl.json`. This client draws the two core styles, `lens` eyes and the
`outline` mouth, with the pack's places, stroke, lift and colours; a pack with styles of its own (a code pack) is
refused with the reason.

**Expressions.** A skill makes the face react with a face cue, `ovos.face.cue` – an expression, a gesture (blink,
wink, roll the eyes) or where to look, with `duration_ms` – as proposed for GUI-1 §5.5 in
[OpenVoiceOS/architecture#303](https://github.com/OpenVoiceOS/architecture/pull/303). An expression this face
doesn't draw falls back as the proposal says, down to neutral. Emkay's older `ovos.face.expression`
(`{"name": "happy", "seconds": 2}`, every name on [Emkay's sheet](https://github.com/emkay-voice/design/tree/main/faces))
works too; a terminal face draws many of them alike (`face.py` says which). ovos-gui 1.6.0a1 passes neither on to
its adapters yet; [OpenVoiceOS/ovos-gui#147](https://github.com/OpenVoiceOS/ovos-gui/pull/147) does it for the face
cue. Until then expressions come from the face itself (sad when nothing could answer) and from replays.

## Settings

`s` opens ⚙, as the gear does on ovos-gui-web: the screen's own page first, then the OVOS control panel's menu, with
the face beside it on a wide terminal.

- **Screen** – which face, speech bubbles on or off, and when the face sleeps at night. It is answered here, so it
  works with no control panel at all (and in the demo).
- **The control panel's pages.** A page a skill or plugin describes in a `controlpanel.json` is drawn as text and
  works with the keys: texts and steps, status cards (asked again when they say so), lists with their buttons,
  rename and confirmations, tabs, and forms with every field type and Save. A part a terminal can't do (an upload,
  a QR code) says where it is in the panel; so do the panel's own pages, marked `↗`, with their address.
- **Locked.** When the panel has an access token, the menu asks for it; it is kept only while ovos-gui-tui runs.

`↑` `↓` moves, `Enter` chooses (presses a button, ticks a box, starts typing in a field), `←` `→` changes a choice,
a tab or which button in a row, `Esc` goes one step back. It reads the panel over its HTTP API
([for other user interfaces](https://github.com/OpenVoiceOS/ovos-control-panel/blob/dev/docs/for-other-uis.md)):
[panel.py](https://github.com/emkay-voice/ovos-gui-tui/blob/main/ovos_gui_tui/panel.py) asks,
[described.py](https://github.com/emkay-voice/ovos-gui-tui/blob/main/ovos_gui_tui/described.py) draws a page.

![⚙ in the demo: the Screen page, in Danish, beside the face](https://raw.githubusercontent.com/emkay-voice/ovos-gui-tui/main/docs/settings.png)

**The Screen page in the control panel.** It is the same page ovos-gui-web answers, so every screen is set up the
same way, and a screen with no keyboard from the panel on a phone. The page asks on the core bus
(`ovos.screen.settings.get` / `.set`) and the screen answers itself; this one keeps them in
`~/.config/ovos-gui-tui/screen.json`. For the panel to find the page, add `"ovos-gui-tui"` to
`webui.pages.packages` in `mycroft.conf`.
[docs/SCREEN.md](https://github.com/emkay-voice/ovos-gui-tui/blob/main/docs/SCREEN.md) describes the contract.

## Without the control panel

The settings are in `~/.config/ovos-gui-tui/screen.json`:

| Setting | Default | What it does |
|---|---|---|
| `face` | `"emkay"` | `"emkay"`, `"visage"` or `"mark1"` |
| `speech` | `true` | Speech bubbles |
| `savers` | `true` | Screensavers |
| `sleep` | `true` | The face sleeps at night |
| `sleep_from` | `"22:00"` | When the night begins |
| `sleep_to` | `"06:00"` | When it ends |

For example, the Mark 1, awake all night:

```json
{
  "face": "mark1",
  "sleep": false
}
```

Start ovos-gui-tui again afterwards. What you leave out is as it was.

## GUI-1, as this client speaks it

**[docs/HOW-IT-WORKS.md](https://github.com/emkay-voice/ovos-gui-tui/blob/main/docs/HOW-IT-WORKS.md)** walks
through it as a guide to writing a GUI-1 client of your own: connecting, the frames and the state they build, the
status topics, a face whose timing is apart from its drawing, pages from templates, answering back, and testing
with recordings – with the smallest working client to start from.

Each part of the protocol is one small file in `ovos_gui_tui/`:

| File | What it is |
|---|---|
| [protocol.py](https://github.com/emkay-voice/ovos-gui-tui/blob/main/ovos_gui_tui/protocol.py) | The wire frames: `hello` and `welcome`, the frames the adapter sends (`template`, `session_update`, `activated`, `deactivated`, `idle`, `status`, `snapshot`, `error`) and the ones a client sends back (`interaction`, `focus`). Pure: no network. |
| [client.py](https://github.com/emkay-voice/ovos-gui-tui/blob/main/ovos_gui_tui/client.py) | The link: say `hello`, wait up to 3 s for `welcome` for the same session, then hand every frame on; frames for another session are reported and ignored; a lost link is tried again after 3 s. |
| [state.py](https://github.com/emkay-voice/ovos-gui-tui/blob/main/ovos_gui_tui/state.py) | What the frames build: a stack of namespaces, the active one first, each with one template and the whole data last sent (replaced, never merged). `SYSTEM_idle` shows the one beneath. |
| [status.py](https://github.com/emkay-voice/ovos-gui-tui/blob/main/ovos_gui_tui/status.py) | The status topics a screen follows (gui-1.md 5.3), with the legacy Mycroft names they replace. |
| [face.py](https://github.com/emkay-voice/ovos-gui-tui/blob/main/ovos_gui_tui/face.py) | The face's timing: status roles in, a pose for any moment out – listening, thinking, waiting, speaking with the visemes, blinking, expressions, asleep. |
| [faces/](https://github.com/emkay-voice/ovos-gui-tui/tree/main/ovos_gui_tui/faces) | The faces, on visage's 480 × 800 frame like ovos-gui-web's face packs. They only draw a pose. |
| [pages.py](https://github.com/emkay-voice/ovos-gui-tui/blob/main/ovos_gui_tui/pages.py), [markdown.py](https://github.com/emkay-voice/ovos-gui-tui/blob/main/ovos_gui_tui/markdown.py) | The GUI-1 templates as text, and which `interaction` each answer sends. |
| [text.py](https://github.com/emkay-voice/ovos-gui-tui/blob/main/ovos_gui_tui/text.py), [keys.py](https://github.com/emkay-voice/ovos-gui-tui/blob/main/ovos_gui_tui/keys.py) | Styled text wrapped to the screen; the keys a terminal sends. |
| [canvas.py](https://github.com/emkay-voice/ovos-gui-tui/blob/main/ovos_gui_tui/canvas.py), [screen.py](https://github.com/emkay-voice/ovos-gui-tui/blob/main/ovos_gui_tui/screen.py) | Pixels as half blocks (`▀`, two pixels a cell) with smooth edges, and the terminal: plain ANSI, only changed lines rewritten. No curses. |
| [app.py](https://github.com/emkay-voice/ovos-gui-tui/blob/main/ovos_gui_tui/app.py) | Ties them together: lays out the screen, the speech bubbles, and sends what the user chose. |
| [core.py](https://github.com/emkay-voice/ovos-gui-tui/blob/main/ovos_gui_tui/core.py), [settings.py](https://github.com/emkay-voice/ovos-gui-tui/blob/main/ovos_gui_tui/settings.py) | Not GUI-1: the core bus, to start listening, say what was typed, and answer the control panel's Screen page. |
| [panel.py](https://github.com/emkay-voice/ovos-gui-tui/blob/main/ovos_gui_tui/panel.py), [described.py](https://github.com/emkay-voice/ovos-gui-tui/blob/main/ovos_gui_tui/described.py), [settingsview.py](https://github.com/emkay-voice/ovos-gui-tui/blob/main/ovos_gui_tui/settingsview.py) | Not GUI-1 either: ⚙, the control panel's menu and pages as text. |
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

## Speech bubbles and pages

With no page on screen, what is said comes in a speech bubble from the face, word by word as fast as it is spoken
(the visemes say how long the line takes). When a skill shows a page, the page goes beside the face on a wide
terminal (at least 90 columns and 2.4 times as wide as it is tall), as on a screen lying down in ovos-gui-web; on a
narrow one the face moves small to the top. Over a page only a question (`expect_response`) comes in a bubble, and
only when the page doesn't already say it.

![A wide terminal: the face beside a markdown page, a timer, a question over a teacher's page, and a yes/no question](https://raw.githubusercontent.com/emkay-voice/ovos-gui-tui/main/docs/wide.png)

Every GUI-1 template has a text version. A terminal can't show pictures or video, so they become a line saying what
they are.

| Template | Shown as |
|---|---|
| `SYSTEM_text` | The title and the text; with `"format": "markdown"`: headings, **bold**, *italic*, `code`, lists, quotes, tables, code blocks, a line across. Links show their text and pictures their description – nothing in it is ever run. |
| `SYSTEM_list`, `SYSTEM_grid`, `SYSTEM_table` | Bullets, the titles in columns, a table with its columns lined up. |
| `SYSTEM_status`, `SYSTEM_error`, `SYSTEM_loading` | ✓ or ✕ with its label, ! with the detail, a spinner. |
| `SYSTEM_clock`, `SYSTEM_timer` | Big digits; the timer counts down, then says how long ago it ended. |
| `SYSTEM_weather` | The place, the temperature and the weather, low / high, the next days. |
| `SYSTEM_audio_player`, `SYSTEM_media_player`, OCP's `OVOSSyncPlayer` | The title, the artist, how far it has come, what comes next; previous, play / pause and next. |
| `SYSTEM_html`, `SYSTEM_url`, `SYSTEM_map` | The page's words, the address, the coordinates. |
| `SYSTEM_image`, `SYSTEM_video_player` | ▣ with the caption; the title, and that video isn't shown here. |
| `SYSTEM_confirm`, `SYSTEM_select`, `SYSTEM_input` | The question with its answers to choose from, or a field to type in. |
| the pages of the skills OVOS ships with | ovos-skill-date-time's clock (in big digits) and date, ovos-skill-weather's pages, ovos-skill-alerts' timers and alarms (with Cancel and Snooze), OCP's search results and playlist ([skills.py](https://github.com/emkay-voice/ovos-gui-tui/blob/main/ovos_gui_tui/skills.py)). |
| another skill's own page | Its title and text, when its data has them. |

A `SYSTEM_` template it doesn't know leaves the face on screen, as gui-1.md 6.5 asks. A skill with more than one page
shows `‹ 2 / 3 ›`, and turning the page sends a `focus` frame.

**Answers go back as GUI-1 `interaction` frames**, the same events visage and ovos-gui-web send; the adapter emits
them on the bus as `gui.interaction`:

| Template | Event | Data |
|---|---|---|
| `SYSTEM_confirm` | `confirm` | `{"answer": true}` or `{"answer": false}` |
| `SYSTEM_select` | `select` | `{"value": <the item's value>}` |
| `SYSTEM_input` | `input` | `{"text": "<what was typed>"}` |
| `SYSTEM_audio_player`, `SYSTEM_media_player` | `ovos.common_play.pause` / `ovos.common_play.resume` | `{}` |

![Skills' pages: markdown, a recipe's second page, the weather, a timer, the player, a question over a teacher's page, yes or no, a choice, a typed answer](https://raw.githubusercontent.com/emkay-voice/ovos-gui-tui/main/docs/pages.png)

**Talking and typing to OVOS** isn't GUI-1, so it goes over OVOS' core bus
([core.py](https://github.com/emkay-voice/ovos-gui-tui/blob/main/ovos_gui_tui/core.py)): space sends
`mycroft.mic.listen`, and what is typed goes as `recognizer_loop:utterance`, as if it was heard – also the answer to
a spoken question. Without the core bus (`--no-core`, or it can't be reached) it only shows.

## Tested against a real OVOS

`e2e/` runs it against a real OVOS GUI stack – `ovos-messagebus`, `ovos-gui` 1.6 and `ovos-gui-plugin-visage`,
pinned in `e2e/requirements.txt`, the same as ovos-gui-web's end-to-end test. `e2e/skill.py` plays a skill and the
listener with OVOS' own `GUIInterface` and bus messages, and `e2e/run.py` checks each step on the terminal's screen:
the handshake, listening, thinking, a list page while it speaks, a text page, what is said in a speech bubble, the
sad face after `complete_intent_failure`, a `SYSTEM_confirm` question answered on the screen with Enter, and a
spoken question answered by pressing space and typing – the answers are checked where they arrive on the bus, as
`gui.interaction`, `mycroft.mic.listen` and `recognizer_loop:utterance`. It runs in CI on every push.

```sh
pip install -r e2e/requirements.txt -e ".[docs]"
e2e/stack.sh
python e2e/run.py
```

![The end-to-end run: rest, listening, thinking, a list while speaking, a text page, a speech bubble, sad when nothing could answer, and a yes/no question](https://raw.githubusercontent.com/emkay-voice/ovos-gui-tui/main/docs/e2e.png)

## Develop

```sh
pip install -e ".[test,docs]"
pytest -q tests           # the protocol, the state, the pages, the face's timing, answers, the client over replays and a WebSocket
python tools/shots.py     # docs/screens.png, pages.png and wide.png, taken from the demos running in a pseudo-terminal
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
