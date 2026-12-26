# Raspberry Pi setup: xdotool, the infrared remote and the buzzer

The first part is about xdotool. The infrared remote (gpio-ir) has its own section, "Infrared remote", and so has the buzzer, "Buzzer".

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

### First-time setup

Do these steps once on a new installation, in this order.

| Step | What | Needed |
|---|---|---|
| 1 | Connect the receiver | always |
| 2 | Switch on the driver, reboot | always |
| 3 | Install `ir-keytable` | always |
| 4 | Permission for `/dev/lirc0` | if you are not in the group `video` |
| 5 | Find the remote's protocol and codes | for a remote other than ours |
| 6 | Set the protocol at every start | always |
| 7 | Start the server and test | always |

#### Step 1. Connect the receiver

A 3-pin receiver (such as VS1838B or TSOP38238) has power, ground and a signal output. The pin order differs between types, so check yours. Connect with the Pi switched off:

- Power to **3.3 V** (not 5 V: the signal goes straight to a GPIO, which takes 3.3 V at most)
- Ground to GND
- Signal to **GPIO 25** (pin 22 on the header)

GPIO 25 is what our Pi uses. Another one works too, if nothing else uses it: **raspi_play uses GPIO 18, 23 and 24 for its keys** and GPIO 2 and 3 (I2C) for its sensors. A screen that sits on the GPIO header takes several more; see its manual.

#### Step 2. Switch on the driver

Open the boot settings (Bookworm and newer: `/boot/firmware/config.txt`):

```bash
sudo nano /boot/config.txt
```

Add this line at the end (`gpio_pin` is the GPIO number, not the pin's position on the header):

```
dtoverlay=gpio-ir,gpio_pin=25
```

Always write `gpio_pin`: without it the driver takes GPIO 18, which is a raspi_play key. Then reboot, and check that the device is there:

```bash
sudo reboot
```

```bash
ls -l /dev/lirc*
```

It should list `/dev/lirc0`. If there is another number, put it in `"device"` in `ir_keys.json`.

#### Step 3. Install ir-keytable

```bash
sudo apt update
sudo apt install ir-keytable
```

Then run it without options:

```bash
ir-keytable
```

It should find `/sys/class/rc/rc0/` with `Driver: gpio_ir_recv`. If the receiver has another name than `rc0`, use that name in the steps below.

#### Step 4. Permission

`/dev/lirc0` belongs to the group `video`. If `groups` doesn't list `video`, add yourself, then log out and in again:

```bash
sudo usermod -aG video $USER
```

#### Step 5. Find the protocol and the codes

Our remote uses **NEC**, and its codes are already in `ir_keys.json`. For the same remote, only check that the codes arrive. Press some buttons, and stop with Ctrl+C:

```bash
sudo ir-keytable -c -p all -t
```

Each press prints a line like this, with the protocol and the button's code:

```
lirc protocol(nec): scancode = 0x18
```

For another remote, note the protocol and write the codes in `ir_keys.json`:

```json
{
  "device": "/dev/lirc0",
  "keys": {
    "0x18": "up",
    "0x52": "down"
  }
}
```

The names are `up`, `down`, `left`, `right`, `enter` and `1` to `6`. Several codes may have the same name. If nothing is printed at all, check the wiring and the GPIO number.

#### Step 6. Set the protocol at every start

The driver starts with only rc-6 on, and `ir-keytable -p` lasts only until the next reboot. This rule sets NEC at every start (for another remote, write its protocol in place of `nec`):

```bash
echo 'ACTION=="add", SUBSYSTEM=="input", SUBSYSTEMS=="rc", KERNEL=="event*", RUN+="/usr/bin/ir-keytable -s rc0 -c -p nec"' | sudo tee /etc/udev/rules.d/99-ir-nec.rules
```

`-c` clears any button-to-keyboard mapping. Without that, a mapped button would arrive twice: from the server and as a keyboard key. If you made your own mapping earlier (in `/etc/rc_maps.cfg` or a start script), remove it.

Reboot, then check:

```bash
ir-keytable 2>&1 | grep Enabled
```

It should show `Enabled kernel protocols: lirc nec`.

To try the rule without a reboot:

```bash
sudo udevadm control --reload
sudo udevadm trigger -c add /sys/class/rc/rc0/input*/event*
sleep 2; ir-keytable 2>&1 | grep Enabled
```

#### Step 7. Start the server and test

The folder needs both `ir_keys.py` and `ir_keys.json`. Install xdotool too, if the arrows and OK should reach raspi_play (first part of this file).

```bash
cd ~/Python_test1/sock_test
python3 server_app.py -start -back
```

It should print `IR remote on: /dev/lirc0, 11 buttons`, and `Key received (ir): ...` for each press. Button 1 opens full screen, and Down closes it. With full screen closed, the arrows and OK move raspi_play.

### Changing buttons later

A button that isn't in `ir_keys.json` makes the server print its code, such as `IR: unknown button 0x07`. Add it to the file and restart the server.

### If it doesn't work

| What you see | Why, and what to do |
|---|---|
| `IR remote on`, but no button does anything | The protocol is off. `ir-keytable 2>&1 \| grep Enabled` must show `nec`: step 6. To switch it on until the next reboot: `sudo ir-keytable -c -p nec` |
| `IR remote off: no /dev/lirc0` | The driver isn't loaded: step 2. Normal on a Pi without a receiver |
| `IR remote off: /dev/lirc0: [Errno 13] Permission denied` | Step 4 |
| `IR remote off: can't read ir_keys.json` | The file is missing or has a mistake, such as a missing comma |
| `Key received (ir)` appears, but raspi_play doesn't react | The remote works; it's xdotool or the focus. See "Troubleshooting" below |
| A button acts twice | A button-to-keyboard mapping is still on: step 6 |

Tested on a Raspberry Pi 3 (Raspbian 11 Bullseye) with a NEC remote. Bookworm and newer are not tested.

## Buzzer

The server can give a short pulse (50 ms) on a buzzer for each key it receives over TCP or from the infrared remote. It needs the `gpiozero` package, which Raspberry Pi OS with desktop already has. Otherwise:

```bash
sudo apt install python3-gpiozero
```

The GPIO is set at the top of `buzzer.py` (GPIO numbers, not pin positions):

| Setting | Boards | Value |
|---|---|---|
| `GPIO_P5` | 26-pin boards with the P5 header (Model A and Model B rev 2) | `31` |
| `GPIO_40PIN` | Boards with the 40-pin header (A+, B+, Zero, 2, 3, 4, 5) | `None` (no buzzer) |

The server finds out the board type by itself. On a 40-pin board, choose a GPIO that nothing else uses (see the list in "Infrared remote").

Use an active buzzer, which sounds by itself when it gets power. A passive one only clicks. A GPIO gives only a few mA, so drive a buzzer that needs more through a transistor.

At start the server prints `Buzzer on: GPIO 31`, or `Buzzer off: ...` with the reason.

## Font for the time on pictures

The server draws the time over full screen pictures in Arial. Raspberry Pi OS doesn't have Arial itself, but uses Liberation Sans in its place, which looks nearly the same. Check with:

```bash
fc-match "Arial:bold"
```

If it doesn't name Liberation Sans (or Arial), install it and restart the server:

```bash
sudo apt install fonts-liberation
```

## Troubleshooting

| What you see | Why, and what to do |
|---|---|
| `xdotool not found, keys can't be sent to other apps` | xdotool isn't installed: `sudo apt install xdotool` |
| `Can't open display` | `DISPLAY` is not set: `export DISPLAY=:0` |
| `XGetInputFocus returned the focused window of 1` | No window has the keyboard focus, so keys go to the window under the mouse pointer. Touch raspi_play once. Also check that you are on the right display (see "The display") |
| The server prints `Key sent…` but raspi_play doesn't react | Another window has the focus, such as a terminal you clicked: touch raspi_play once |
| raspi_play reacts only after a touch, after full screen closes | The focus wasn't given back. Send the server's terminal output and what `xdotool getwindowfocus -f` prints before and after full screen |
