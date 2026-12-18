# ovos-gui-tui as a device's screen

A Raspberry Pi, an old laptop or a mini PC with a screen can show OpenVoiceOS with no desktop and no browser:
the machine starts straight into ovos-gui-tui. That is where it pays off most – a desktop and a browser to show a
face take hundreds of megabytes and a good part of a small CPU; ovos-gui-tui needs Python and a few megabytes.

## What OVOS needs

ovos-gui 1.6 or later with a GUI-1 adapter, such as
[ovos-gui-plugin-visage](https://github.com/OscillateLabsLLC/ovos-gui-plugin-visage), in `mycroft.conf`:

```json
{ "gui": { "adapters": { "ovos-gui-plugin-visage": { "host": "127.0.0.1", "port": 18182, "path": "/gui1" } } } }
```

Then install ovos-gui-tui where OVOS is, or on another machine that reaches it:

```sh
pip install ovos-gui-tui
ovos-gui-tui --demo      # try it first
ovos-gui-tui             # the OVOS on this machine
```

## Two ways to start it with the machine

Both take the console's first screen (tty1) instead of the login prompt there, start again if it stops, and wait
for the network. Change `User=` and the path in `ExecStart=` to where ovos-gui-tui is installed
(`which ovos-gui-tui` says).

### On the plain console

[contrib/ovos-gui-tui.service](https://github.com/emkay-voice/ovos-gui-tui/blob/main/contrib/ovos-gui-tui.service)
runs it straight on the console. Nothing else to install. The Linux console has 16 colours, so the face is
drawn without its soft edges and in fewer shades, and a console font may lack the round corners of the speech
bubbles. It works, and it's the lightest.

```sh
sudo cp contrib/ovos-gui-tui.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now ovos-gui-tui
```

A bigger console font makes the face smoother and the words easier to read from across the room:
`sudo dpkg-reconfigure console-setup` on Debian and Raspberry Pi OS (choose Terminus, a small size gives more
pixels to the face).

### Full screen in colour

[contrib/ovos-gui-tui-kiosk.service](https://github.com/emkay-voice/ovos-gui-tui/blob/main/contrib/ovos-gui-tui-kiosk.service)
runs it in [foot](https://codeberg.org/dnkl/foot), a small terminal, inside [cage](https://github.com/cage-kiosk/cage),
a compositor that shows one program full screen and nothing else. No desktop, but full colours and every
character. It takes some more memory than the plain console, still far less than a browser.

```sh
sudo apt install cage foot          # Debian, Raspberry Pi OS; dnf on Fedora
sudo cp contrib/ovos-gui-tui-kiosk.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now ovos-gui-tui-kiosk
```

`XDG_RUNTIME_DIR` in the file must be `/run/user/<the user's id>` (`id -u` says it). The font size sets how
many cells the screen has: a smaller font gives the face more pixels, a bigger one bigger words.

## Talking to it

With a keyboard plugged in: space starts listening, Enter lets you type to OVOS, and a question on the screen is
answered with the arrow keys and Enter (see the README). Without one it is a screen, and OVOS is talked to as
usual.
