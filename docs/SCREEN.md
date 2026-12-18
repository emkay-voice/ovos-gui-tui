# The screen's own settings – a contract shared by OVOS' screens

A screen has settings of its own that no skill owns: which face it shows, whether what is said comes in speech
bubbles, and when it sleeps at night. They belong on the OVOS control panel's **Screen** page, so a screen is set up
the same way whichever screen it is – ovos-gui-tui, ovos-gui-web or another – and a screen with no keyboard (a
Raspberry Pi on the wall) is set up from the panel on a phone.

The page asks on OVOS' core bus, and **the screen answers it itself**: the screen knows which faces it has and keeps
its own settings. Nothing is stored in OVOS.

## The messages

| Message | `data` | Answer |
|---|---|---|
| `ovos.screen.settings.get` | – | `ovos.screen.settings.get.response` with the settings |
| `ovos.screen.settings.set` | the settings that change | `ovos.screen.settings.set.response` with the settings after the change |

The settings:

| Key | Type | Meaning |
|---|---|---|
| `face` | string | The face shown, one of `faces`. |
| `faces` | list of `{"value", "label"}` | The faces this screen has (only in answers). |
| `speech` | boolean | What is said comes in a speech bubble. A spoken question is shown anyway. |
| `savers` | boolean | Screensavers fill the screen. A screen without screensavers keeps the value and ignores it. |
| `sleep` | boolean | The face sleeps at night, once nothing has happened for 10 minutes and nothing is on the screen. |
| `sleep_from`, `sleep_to` | `"HH:MM"` | The night: `"22:00"` to `"06:00"` goes over midnight. |

A screen checks every value, since a bus message may come from anywhere: a key it doesn't know, a value of the wrong
type, a time that isn't one, or a face it doesn't have is left out, and the rest is used. It answers a `set` with all
its settings, so the page shows what was actually kept.

**More than one screen.** Every screen on the bus answers; the panel shows the first answer. A `set` reaches them
all, and each takes what it can – a face only one of them has is kept by that one, and the others keep their own.

## The page

The page is `controlpanel.json` with the id `screen`, in this package beside its translations (`locale/`). Any
screen's package may carry the same file; the panel shows it once. For the panel to find it in ovos-gui-tui, add the
package to the panel's settings in `mycroft.conf`, since its name isn't a skill's or a plugin's:

```json
{ "webui": { "pages": { "packages": ["ovos-gui-tui"] } } }
```

## In ovos-gui-tui

[settings.py](https://github.com/emkay-voice/ovos-gui-tui/blob/main/ovos_gui_tui/settings.py) checks and keeps them
in `~/.config/ovos-gui-tui/screen.json`; [core.py](https://github.com/emkay-voice/ovos-gui-tui/blob/main/ovos_gui_tui/core.py)
answers on the core bus (so it needs the core bus: not with `--no-core`). Changing the face with `f` changes the
setting too, and `--face` shows a face without changing it.

GUI-1 itself has no way for a screen to answer a bus question: a client sends only `interaction` and `focus` frames.
That is why the answers go over the core bus here.
