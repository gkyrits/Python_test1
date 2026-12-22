# Raspberry Pi setup: xdotool and the infrared remote

The first part is about xdotool. The infrared remote (gpio-ir) has its own section, "Infrared remote".

## Why

The server can run in background mode (`python3 server_app.py -start -back`) next to another app on the same screen, such as `weather_time/raspi_play.py`. While its full screen view is closed, the server passes the TCP keys Up, Down, Left, Right and Enter on to the other app. The other app receives them as if someone pressed them on a keyboard (`key_send.py`).

On Linux the server presses these keys with the **xdotool** program. It also uses xdotool to remember which window had the keyboard focus before full screen opens, and to give the focus back when full screen closes. Without that, raspi_play would only get the keyboard back after a touch on the screen.

Without xdotool the server still runs. Each forwarded key prints `xdotool not found, keys can't be sent to other apps` and is ignored. The full screen view, slide shows and uploads work as before.

On Windows nothing needs to be installed: the server uses Windows' own functions.

## Which desktop does your Pi run?

xdotool works on an **X11** desktop. Check on the Pi's own screen, in a terminal on its desktop (not over SSH, where the answer is `tty`):

```bash
echo $XDG_SESSION_TYPE
```

| Answer | Meaning |
|---|---|
| `x11` | xdotool works |
| `wayland` | xdotool may not reach other apps; switch to X11 (below) |

| Raspberry Pi OS | Usual desktop |
|---|---|
| 11 Bullseye | X11 (LXDE / Openbox) |
| 12 Bookworm and newer | Wayland on most models by default (it changed between releases); X11 is still available |

Always trust what `echo $XDG_SESSION_TYPE` says over this table.

## Bullseye (X11)

```bash
sudo apt update
sudo apt install xdotool
```

Tested: Raspberry Pi 3, Raspbian 11 Bullseye, with raspi_play.

## Bookworm and newer

Install it the same way:

```bash
sudo apt update
sudo apt install xdotool
```

If `echo $XDG_SESSION_TYPE` says `x11`, you are done.

If it says `wayland`, switch the desktop to X11. Under Wayland, xdotool only reaches apps that run through XWayland, and even then the compositor may ignore the keys it sends.

1. Run `sudo raspi-config`.
2. Choose **Advanced Options**, then **Wayland**, then the **X11** (Openbox) option.
3. Reboot, then check that `echo $XDG_SESSION_TYPE` now says `x11`.

Not tested on Bookworm or newer yet.

## Check that it works

With raspi_play running on the Pi's screen, run this over SSH:

```bash
export DISPLAY=:0
xdotool getwindowfocus -f
xdotool key Right
```

- `getwindowfocus -f` prints the number of the window that has the keyboard focus.
- After `key Right`, the selected panel in raspi_play should move. If it doesn't, touch raspi_play's screen once (it then takes the keyboard) and try again.

Then start the server from the same SSH session:

```bash
cd ~/Python_test1/sock_test
python3 server_app.py -start -back
```

Send Right from `client_app.py`. raspi_play should move, and the server prints `Key sent to the focused app: right`.

## The display

xdotool, the server and raspi_play must use the same display:

| Where | Display |
|---|---|
| The Pi's own screen | `:0` |
| An xrdp remote desktop | Its own, usually `:10` (see `echo $DISPLAY` in a terminal inside it) |
| SSH | None: set it with `export DISPLAY=:0` before starting the server |

A server started from SSH without `DISPLAY` can't open its window. A server and raspi_play on different displays can't reach each other.

## Infrared remote

With an infrared receiver on the `gpio-ir` driver, the server reads the remote itself from `/dev/lirc0` (`ir_keys.py`), in the window and in background mode. Each button acts like the TCP key of the same name: with full screen closed in background mode, the arrows and OK are passed on to raspi_play (this needs xdotool), and 1-6 are Key 1-6. A button held down counts once. No Python package is needed.

### 1. Driver and tool

`/boot/config.txt` (Bookworm and newer: `/boot/firmware/config.txt`) needs this line, with the GPIO your receiver is on (18 is the driver's default):

```
dtoverlay=gpio-ir,gpio_pin=18
```

```bash
sudo apt install ir-keytable
```

### 2. Switch on the remote's protocol

At start the driver has only rc-6 on, but this remote uses **NEC**. Until the next reboot:

```bash
sudo ir-keytable -c -p nec
```

`-c` also clears any button-to-keyboard mapping. Without that, a mapped button would arrive twice: from the server and as a keyboard key.

To do it at every start, make a udev rule and reboot:

```bash
echo 'ACTION=="add", SUBSYSTEM=="rc", KERNEL=="rc*", RUN+="/usr/bin/ir-keytable -s %k -c -p nec"' | sudo tee /etc/udev/rules.d/99-ir-nec.rules
```

After the reboot, `ir-keytable` should show `Enabled kernel protocols: lirc nec`. If you made your own mapping earlier (in `/etc/rc_maps.cfg` or a start script), remove it.

### 3. Permission

`/dev/lirc0` belongs to the group `video`. If `groups` doesn't list it, add yourself, then log out and in:

```bash
sudo usermod -aG video $USER
```

### 4. Buttons

`ir_keys.json` says which code is which key: `up`, `down`, `left`, `right`, `enter`, `1` ... `6`. For another remote, press its buttons while the server runs. It prints `IR: unknown button 0x07` for a code that isn't in the file; add it and restart the server. If nothing is printed, find the protocol with `sudo ir-keytable -c -p all -t`.

### What the server prints at start

| Message | Meaning |
|---|---|
| `IR remote on: /dev/lirc0, 11 buttons` | Working |
| `IR remote off: no /dev/lirc0` | No receiver or driver: check `config.txt`. Normal on a Pi without one |
| `IR remote off: /dev/lirc0: [Errno 13] Permission denied` | See "3. Permission" |
| `IR remote off: can't read ir_keys.json` | The file is missing or has a mistake |
| `IR remote on`, but no button does anything | The protocol is not on: see step 2 |

Tested with a simulated receiver only; the button codes come from a real remote on a Raspberry Pi 3.

## Troubleshooting

| What you see | Why, and what to do |
|---|---|
| `xdotool not found, keys can't be sent to other apps` | xdotool isn't installed: `sudo apt install xdotool` |
| `Can't open display` | `DISPLAY` is not set: `export DISPLAY=:0` |
| `XGetInputFocus returned the focused window of 1` | No window has the keyboard focus, so keys go to the window under the mouse pointer. Touch raspi_play once. Also check that you are on the right display (see "The display") |
| The server prints `Key sent…` but raspi_play doesn't react | Another window has the focus, such as a terminal you clicked: touch raspi_play once |
| raspi_play reacts only after a touch, after full screen closes | The focus wasn't given back. Send the server's terminal output and what `xdotool getwindowfocus -f` prints before and after full screen |
