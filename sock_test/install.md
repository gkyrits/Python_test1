# Installing xdotool and python3-xlib on the Raspberry Pi

Both are needed only for background mode (`-start -back`) on Linux. Windows needs neither.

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

## python3-xlib: F1-F6 from the keyboard in background mode

In background mode the server has no window of its own until full screen opens, so the keyboard belongs to the other app (raspi_play). To make F1-F6 work anyway, the server takes these six keys for the whole desktop while it runs (`global_keys.py`). They then reach the server whichever app has the focus, and no other app gets them. raspi_play uses 1, 2, 3, the arrows and Enter, so it loses nothing.

On Linux this needs the python-xlib library:

```bash
sudo apt install python3-xlib
```

The same package name works on Bullseye and on Bookworm and newer. In a virtual environment, use `pip install python-xlib` instead. Like xdotool, it needs an X11 desktop (see "Which desktop does your Pi run?").

When the server starts in background mode, it prints the keys it took:

```
Global keys: F1, F2, F3, F4, F5, F6
```

| What it prints | Meaning |
|---|---|
| `Global keys F1-F6 off: python-xlib missing` | Not installed. The server runs on, and F1-F6 work only while full screen is open |
| `Global keys F1-F6 off: can't open the display` | `DISPLAY` is not set (see "The display") |
| `Global key F3 not available (another program has it)` | A window manager shortcut or another app already took that key; the others still work |

Check: with raspi_play in front, press F1 on the Pi's keyboard. The server's full screen should open.

## Troubleshooting

| What you see | Why, and what to do |
|---|---|
| `xdotool not found, keys can't be sent to other apps` | xdotool isn't installed: `sudo apt install xdotool` |
| `Can't open display` | `DISPLAY` is not set: `export DISPLAY=:0` |
| `XGetInputFocus returned the focused window of 1` | No window has the keyboard focus, so keys go to the window under the mouse pointer. Touch raspi_play once. Also check that you are on the right display (see "The display") |
| The server prints `Key sent…` but raspi_play doesn't react | Another window has the focus, such as a terminal you clicked: touch raspi_play once |
| raspi_play reacts only after a touch, after full screen closes | The focus wasn't given back. Send the server's terminal output and what `xdotool getwindowfocus -f` prints before and after full screen |
