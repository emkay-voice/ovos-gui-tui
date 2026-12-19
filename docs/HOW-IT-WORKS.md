# How ovos-gui-tui works – and how to write a GUI-1 client of your own

ovos-gui-tui is kept small so that it can be read. This page walks through it in the order a client of your own
would be built: connect, keep the state, draw a face, draw the pages, answer back. Each step names the file that
does it, so you can read the real code beside the text. Everything here is the same in
[ovos-gui-web](https://github.com/emkay-voice/ovos-gui-web) and
[ovos-gui-visage](https://github.com/OscillateLabsLLC/ovos-gui-visage); where they differ, it says so.

- [1. Where a screen sits](#1-where-a-screen-sits)
- [2. The smallest client](#2-the-smallest-client)
- [3. Connecting: hello and welcome](#3-connecting-hello-and-welcome)
- [4. The frames, and the state they build](#4-the-frames-and-the-state-they-build)
- [5. Status frames: what the face follows](#5-status-frames-what-the-face-follows)
- [6. The face: timing apart from drawing](#6-the-face-timing-apart-from-drawing)
- [7. Pages: one drawing per template](#7-pages-one-drawing-per-template)
- [8. Answering back: interaction and focus](#8-answering-back-interaction-and-focus)
- [9. What is not GUI-1](#9-what-is-not-gui-1)
- [10. Testing without OVOS](#10-testing-without-ovos)
- [11. A checklist](#11-a-checklist)

## 1. Where a screen sits

```
  a skill ──gui.page.show / gui.value.set──▶ ovos-gui ──▶ GUI-1 adapter ══WebSocket══▶ the screen (this)
                                  (OVOS bus)    (1.6+)     (ovos-gui-plugin-visage,      ovos-gui-tui,
                                                            ws://host:18182/gui1)        ovos-gui-web, visage
  the skill ◀──gui.interaction / gui.page.focus──────────── adapter ◀══interaction, focus══ the screen
```

A skill never draws. It says **what** to show, by naming a template from a fixed set (`SYSTEM_list`,
`SYSTEM_confirm` …) and giving its data. Each screen decides **how**: a phone draws a card, a terminal draws text,
a face-only device may draw nothing but the face. That is the
[GUI-1 specification](https://github.com/OpenVoiceOS/architecture/blob/main/gui-1.md) (OVOS-GUI-1): the
templates (§3), the bus messages (§4), the topics a screen follows (§5.3) and what an adapter must do (§6).

ovos-gui hands everything to its adapters. The adapter that screens like this one talk to is
ovos-gui-plugin-visage: it keeps the state of each session and serves it over a WebSocket. The frames on that
WebSocket are the adapter's own transport, the same for every client of it; that is what this page is about. A
client never sees the OVOS bus, only frames.

Two rules from the specification shape every client:

- **Voice comes first** (§2.3). The screen goes with what is said; nothing waits for it. A question on the screen
  is a shortcut, the spoken answer always works too, and a skill must not block waiting for a tap.
- **Degrade, never fail** (§6.5). Every screen gets every template. One it can't draw is shown as near as it can
  (a table as a list, a video as its title), or not at all, but never as an error.

## 2. The smallest client

All of GUI-1 a client needs fits on a page. This one prints what should be shown, and says yes to any question
([websockets](https://pypi.org/project/websockets/) is the only thing it needs):

```python
import asyncio
import json

import websockets

URL = "ws://127.0.0.1:18182/gui1"
SESSION = "default"


async def main():
    async with websockets.connect(URL) as ws:
        await ws.send(json.dumps({"type": "hello", "protocol": "ovos-gui-1", "version": 1,
                                  "session_id": SESSION, "client": "mini/0.1"}))
        welcome = json.loads(await asyncio.wait_for(ws.recv(), 3))
        assert welcome["type"] == "welcome" and welcome["session_id"] == SESSION, welcome
        stack = []                                   # [skill_id, template, data], the active one first
        async for text in ws:
            f = json.loads(text)
            kind = f["type"]
            if kind == "snapshot":
                stack = [[e["skill_id"], e["template"], e["data"]] for e in f["stack"]]
            elif kind == "template":
                stack = [e for e in stack if e[0] != f["skill_id"]]
                stack.insert(0, [f["skill_id"], f["template"], f["data"]])
            elif kind == "session_update":
                for e in stack:
                    if e[0] == f["skill_id"]:
                        e[2] = f["data"]             # whole data: replaced, never merged
            elif kind == "deactivated":
                stack = [e for e in stack if e[0] != f["skill_id"]]
            elif kind == "idle":
                stack = []
            elif kind == "status":
                print("status:", f["event_name"], f["data"])
                continue
            print("showing:", stack[0][:2] if stack else "the face")
            if stack and stack[0][1] == "SYSTEM_confirm":   # answer a question: yes
                await ws.send(json.dumps({"type": "interaction", "namespace": stack[0][0],
                                          "event": "confirm", "data": {"answer": True}}))


asyncio.run(main())
```

Run against the end-to-end test's skill (`e2e/skill.py`), it prints (shortened):

```
showing: the face
status: recognizer_loop:record_begin {}
status: recognizer_loop:utterance {'utterances': ['show me a test']}
status: speak {'utterance': 'Here is your list.'}
status: enclosure.mouth.viseme_list {'visemes': [['0', 0.15], ['3', 0.3], …]}
showing: ['ovos-skill-e2e.andlo', 'SYSTEM_list']
status: recognizer_loop:audio_output_end {}
showing: the face
status: complete_intent_failure {}
showing: ['ovos-skill-e2e.andlo', 'SYSTEM_confirm']
```

Everything else in ovos-gui-tui is this loop done carefully: frames checked, links that drop, a face that moves
with the status frames, and pages drawn from the templates.

## 3. Connecting: hello and welcome

[protocol.py](../ovos_gui_tui/protocol.py), [client.py](../ovos_gui_tui/client.py)

The client speaks first, with the protocol, its version and the **session** it shows:

```json
→ {"type": "hello", "protocol": "ovos-gui-1", "version": 1, "session_id": "default", "client": "ovos-gui-tui/0.1.0"}
← {"type": "welcome", "protocol": "ovos-gui-1", "version": 1, "session_id": "default", "server": "ovos-gui-plugin-visage/1.1.0"}
← {"type": "snapshot", "session_id": "default", "stack": [], "ambient": {}}
```

- **The session is the only routing key** (§5.1). `"default"` is the device's own session, a session like any
  other, not a wildcard. A screen in the kitchen shows `"kitchen"`; a phone app may show the session of the phone.
  A frame for another session is not yours: `client.py` reports it and drops it.
- **Wait for the welcome, not forever.** The adapter answers at once; `WELCOME_TIMEOUT` is 3 seconds. Anything but a
  welcome for the same session ends the link.
- **The snapshot comes right after.** It is the whole screen as it stands, so a client that starts late, or comes
  back after a lost link, draws the right thing at once (§6.7). Treat it as "replace everything".
- **Links drop.** `Gui1Client.run` connects again after `RETRY` (3 s), forever, and says so through `on_status`
  and `on_fault`. Each new link starts with hello, and each snapshot puts the screen right again.
- **Check every frame.** `parse_frame` turns a decoded frame into a typed one or raises `FrameError` with what is
  wrong. A bad frame is reported and skipped; it never stops the client.

`protocol.py` has no network in it at all, and `client.py` takes a `connect` function that returns anything shaped
like a websockets connection (`send`, `recv`, `async for`, `close`). That is what lets the demo and the tests run
the same client against recordings (section 10).

## 4. The frames, and the state they build

[state.py](../ovos_gui_tui/state.py)

| Frame | Fields | What the screen does |
|---|---|---|
| `template` | `skill_id`, `template`, `data`, optional `index` + `page_count` | The namespace shows this template with this data, and comes to the front. |
| `session_update` | `skill_id`, `data` | New data for the template the namespace shows. |
| `activated` | `skill_id` | The namespace comes to the front. |
| `deactivated` | `skill_id` | The namespace is gone. |
| `idle` | – | Nothing is shown: back to the face. |
| `snapshot` | `stack` (active first), `ambient` | The whole screen at once. |
| `status` | `event_name`, `data` | Something happened that a screen follows (section 5). |
| `error` | `reason` | The adapter refused something, such as a wrong hello. |

Every frame but `error` carries the `session_id`.

The state is **a stack of namespaces**, one per skill, the active one first. Each has one template and the data
last sent. Three details are easy to get wrong:

1. **Data is replaced, never merged.** Each `template` and `session_update` carries the namespace's whole data.
   Keep the last one as it is.
2. **`SYSTEM_idle` is not a page.** A namespace whose template is `SYSTEM_idle` shows nothing; the one beneath it
   shows (`GuiState.current` is the first namespace with a template). With none, the face shows.
3. **`index` and `page_count` come together.** A skill may hold several pages (a recipe's steps); the frame says
   which is shown, with `0 <= index < page_count`. `protocol.py` refuses one without the other.

`GuiState.apply(frame)` does all of this and nothing else: it changes the state and draws nothing. Drawing reads
`state.current` when the next frame of the screen is drawn. `gui.ambient.*` status topics and the snapshot's
`ambient` are kept too, for a screen that shows things while resting (§6.9.1).

## 5. Status frames: what the face follows

[status.py](../ovos_gui_tui/status.py)

The adapter forwards the bus messages a screen follows as `status` frames. Their GUI-1 names are in §5.3; older
adapters send the Mycroft names. `status.py` maps both to a **role**, the one thing the face needs:

| Role | GUI-1 topic | Mycroft name | The face |
|---|---|---|---|
| `listen_start` | `ovos.listener.record.started`, `ovos.listener.wakeword` | `recognizer_loop:record_begin` | listens |
| `listen_end` / `think_start` | `ovos.listener.record.ended`, `ovos.utterance.handle` | `recognizer_loop:record_end`, `recognizer_loop:utterance` | thinks |
| `think_end` | `ovos.intent.handler.complete`, `ovos.utterance.handled` | `mycroft.skill.handler.complete` | rests |
| `unmatched` | `ovos.intent.unmatched` | `complete_intent_failure` | is sad for a moment |
| `said` | `ovos.utterance.speak` | `speak` | what is said: `data.utterance`, a question when `data.expect_response` |
| `speak_start` / `speak_end` | `ovos.audio.output.started` / `.ended` | `recognizer_loop:audio_output_start` / `_end` | talks |
| `visemes` | `ovos.audio.output.visemes` | `enclosure.mouth.viseme_list` | the mouth shapes: `[[code, end_seconds], …]` |
| `sleep` / `awoken` | `ovos.listener.sleep` / `.awoken` | `recognizer_loop:sleep`, `mycroft.awoken` | sleeps |
| `stopped` | `ovos.stop` | `mycroft.stop` | what was said and shown goes |

The full table is in `status.py`. A topic not in it is passed by. Two more are not in §5.3 yet:
`ovos.face.cue` (expressions, gestures, gaze: a draft for §5.5 in
[OpenVoiceOS/architecture#303](https://github.com/OpenVoiceOS/architecture/pull/303)) and Emkay's older
`ovos.face.expression`. A screen that knows them reacts; ovos-gui 1.6.0a1 doesn't forward them to adapters yet
([ovos-gui#147](https://github.com/OpenVoiceOS/ovos-gui/pull/147)).

**Visemes.** The `end_seconds` count from when the audio starts. Keep the time of `speak_start` (or of the visemes,
whichever came last) and show, at each moment, the first code whose end hasn't passed. With no visemes, move the
mouth anyway while it talks (`CHATTER` in `face.py`): a face that is silent while it is heard looks broken.

## 6. The face: timing apart from drawing

[face.py](../ovos_gui_tui/face.py), [faces/](../ovos_gui_tui/faces)

The face is two parts that know nothing of each other:

- **`FaceModel`** takes roles in (`handle(role, data, now)`) and gives a **`Pose`** for any moment out
  (`pose(now)`): rest, listening, thinking or speaking; how far the lids are closed; where the eyes look; happy,
  winking, frowning; the viseme; asleep. All the timing lives here: a blink every 2.5–6 s, thinking that becomes
  waiting after 2.5 s (the highlight spins), sad for 2.5 s when nothing could answer, an expression until its time
  is up.
- **A face** draws a pose, and only that (`draw(canvas, pose, place)`). `faces/pack.py` draws a face pack,
  `faces/mark1.py` the Mycroft Mark 1.

So every face listens, thinks and blinks alike, and a new face is only drawing. `Pose` is a frozen dataclass:
equal poses look the same, so the screen redraws the face only when its pose, its size or the face itself changed
(`App.face_lines`).

**Face packs.** A face pack (format `ovos-face/1`, ovos-gui-web's
[docs/FACE_PACKS.md](https://github.com/emkay-voice/ovos-gui-web/blob/main/docs/FACE_PACKS.md)) is JSON: where
the eyes and the mouth go on visage's 480 × 800 frame, the stroke, how much the mouth's corners lift, the
colours. The same pack shows the same face in ovos-gui-web and here. `pack.py` draws the two core styles: `lens`
eyes (a grey ring with a white arc on top) and the `outline` mouth, whose shape for each of Mycroft's seven viseme
codes is in `SHAPES` (from visage's `visemes.dart`). Draw in the frame's units and fit the frame to your pixels
once (`faces.Place`), and a pack drawn on a phone and in a terminal stays the same face.

**Pixels in a terminal.** [canvas.py](../ovos_gui_tui/canvas.py) is a small RGB canvas with soft edges (a distance
to each shape, not jagged pixels); [screen.py](../ovos_gui_tui/screen.py) writes it as half blocks, `▀` with the
top pixel as the foreground colour and the bottom one as the background, so a cell is two pixels. Only lines that
changed are written. That is all a terminal face takes; no curses.

## 7. Pages: one drawing per template

[pages.py](../ovos_gui_tui/pages.py), [markdown.py](../ovos_gui_tui/markdown.py)

`render_page(template, data, width, now)` gives a `Page` (lines of text, and for a question, the answers to choose
from or a field to type in), or `None` when the face is what is shown. `TEMPLATES` is a table from template name to
drawing function, so a template is added in one place. It follows §3.4:

- **State and feedback:** `SYSTEM_text` (markdown, safely: no HTML), `SYSTEM_loading`, `SYSTEM_status`,
  `SYSTEM_error`.
- **Content:** `SYSTEM_list`, `SYSTEM_grid` (as columns of text), `SYSTEM_table`, `SYSTEM_clock` and `SYSTEM_timer`
  in big digits, `SYSTEM_weather`. `SYSTEM_html` becomes its words.
- **Media:** the players as title, artist and a bar; `OVOSSyncPlayer` (OCP's own page) too. Pictures, video and
  maps become a line saying what they are – §6.5's degradation.
- **Questions:** `SYSTEM_confirm`, `SYSTEM_select`, `SYSTEM_input` (section 8).
- **The face:** `SYSTEM_face` and `SYSTEM_idle` show the face itself.

**The skills' own pages.** The skills OVOS ships with mostly show their own QML pages, not GUI-1 templates:
ovos-skill-date-time shows `time` with `time_string` in its data, not `SYSTEM_clock`. A screen that only knows the
templates would show nothing for "what time is it". [skills.py](../ovos_gui_tui/skills.py) draws the common ones
from the same session data their QML pages read, keyed `<skill_id>/<page>` (the clock and date, the weather pages,
ovos-skill-alerts' timers and alarms, OCP's lists), as ovos-gui-web and visage do; their buttons send what the
skills' QML sends. Keying by skill matters: another skill's page called `time` is not the clock.

A `SYSTEM_` template the client doesn't know gives no page, so the face stays. Any other skill's own template name
gets its title and text, if its data has them (`degraded`). Older names
(`SYSTEM_TextFrame`, `SYSTEM_ImageFrame` …) are drawn as the new ones.

What is said goes with the pages. With no page, it comes in a speech bubble from the face, word by word, as fast
as it is spoken (`App.bubble`). Over a page, only a question is shown, and only while the page it was asked on is
up: the page itself already says the rest.

## 8. Answering back: interaction and focus

A client sends two frames, and only these:

```json
{"type": "interaction", "namespace": "ovos-skill-e2e.andlo", "event": "confirm", "data": {"answer": true}}
{"type": "focus", "namespace": "ovos-skill-recipe-helper.emkay-voice", "page_number": 1}
```

The adapter emits an `interaction` on the bus as `gui.interaction` (§7.2) and a `focus` as `gui.page.focus`. The
events each question template expects are the ones every screen sends:

| Template | `event` | `data` |
|---|---|---|
| `SYSTEM_confirm` | `confirm` | `{"answer": true}` or `{"answer": false}` |
| `SYSTEM_select` | `select` | `{"value": <the chosen item's value>}` |
| `SYSTEM_input` | `input` | `{"text": "<what was typed>"}` |
| the players | `ovos.common_play.pause` / `ovos.common_play.resume` | `{}` |

`focus` turns the page, when a namespace holds more than one (`page_number` from 0), and also says the user touched
a page. Send `interaction` and `focus` only after the welcome; `Gui1Client.send` returns False before.

The keys that send them are in `App.key`: ↑ ↓ (← → for yes/no) and Enter to answer, typing and Enter in a field,
← → to turn the page.

## 9. What is not GUI-1

GUI-1 only shows. Two more things make a screen pleasant, and both are kept apart, so the GUI-1 part stays clean:

- **Talking to OVOS** – [core.py](../ovos_gui_tui/core.py). A tap on the face (space here) starts listening, and
  Enter lets you type: both are messages on OVOS' core bus (`mycroft.mic.listen`, `recognizer_loop:utterance`), not
  GUI-1 frames, since the adapter only carries `interaction` and `focus` back. `--no-core` leaves it out.
- **Settings** – [settings.py](../ovos_gui_tui/settings.py), [panel.py](../ovos_gui_tui/panel.py),
  [described.py](../ovos_gui_tui/described.py). The screen's own settings answer the control panel's Screen page
  on the core bus ([SCREEN.md](SCREEN.md)); `s` draws the control panel's pages as text over the panel's HTTP API.

## 10. Testing without OVOS

[replay.py](../ovos_gui_tui/replay.py), [tests/](../tests), [e2e/](../e2e)

- **Recordings.** A recording is GUI-1 frames as JSON lines, one per line, as they came from an adapter; ovos-gui-web
  plays the same files. Two lines are the recording's own: `{"_note": …}` is skipped and
  `{"type": "pause", "ms": 1500}` waits. `ReplayLink` answers hello with the recording's welcome and plays the rest,
  so `--demo` runs the real client, state and face, with no OVOS. Spoken lines get made-up visemes.
  `ovos-gui-tui --demo my.jsonl` plays one of your own.
- **Unit tests** test each part by itself: frames in, state out (`test_state.py`); roles in, poses out
  (`test_face.py`); templates in, text out (`test_pages.py`); the client against replays and a real WebSocket
  server (`test_client.py`).
- **End to end.** `e2e/stack.sh` starts a real OVOS bus, ovos-gui 1.6 and ovos-gui-plugin-visage; `e2e/skill.py`
  plays a skill with OVOS' own `GUIInterface`; `e2e/run.py` runs ovos-gui-tui in a pseudo-terminal and checks the
  screen at each step, including that a confirm answered with Enter reaches the bus. CI runs it on every push.

## 11. A checklist

A GUI-1 client of your own, in the order it is built:

- [ ] Connect to `ws://<host>:18182/gui1`, send `hello` with your session, wait up to 3 s for its `welcome`.
- [ ] Take the `snapshot` as the whole screen; connect again after a lost link.
- [ ] Check frames; report and skip a bad one; ignore frames for another session.
- [ ] Keep a stack of namespaces, the active first, each with one template and its last whole data.
- [ ] Show the face when no namespace has a template; treat `SYSTEM_idle` as no page.
- [ ] Follow the status topics (§5.3, and the Mycroft names): listening, thinking, speaking with visemes, sad,
      asleep. Keep the face's timing apart from its drawing.
- [ ] Draw the templates you can, degrade the rest (§6.5), never fail on one.
- [ ] Send `interaction` for answers (`confirm`, `select`, `input`) and `focus` to turn pages.
- [ ] Never make speech wait for the screen.
- [ ] Play recordings, so it can be tried and tested with no OVOS.
