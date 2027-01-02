"""Infrared remote control for server_app.py (Raspberry Pi, gpio-ir driver).

Reads the decoded buttons (scancodes) from /dev/lirc0, no extra Python package needed.
ir_keys.json says which button is which key; the remote's protocol must be switched on
with ir-keytable (see install.md).
"""
import os
import sys
import json
import struct
import threading

CONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ir_keys.json")
NAMES = ("up", "down", "left", "right", "enter", "1", "2", "3", "4", "5", "6")

#from linux/lirc.h
LIRC_SET_REC_MODE = 0x40046912      #_IOW('i', 0x12, __u32)
LIRC_MODE_SCANCODE = 8
FLAG_REPEAT = 2                     #the button is held down
#struct lirc_scancode: timestamp u64, flags u16, rc_proto u16, keycode u32, scancode u64
SCANCODE = struct.Struct("=QHHIQ")


def load_config(path=CONFIG):
    """(device, {scancode: key name}). A wrong entry is reported and skipped."""
    with open(path, encoding="utf-8") as f:
        config = json.load(f)
    keys = {}
    for code, name in config["keys"].items():
        try:
            if name not in NAMES:
                raise ValueError(f"unknown key {name!r}")
            keys[int(code, 0)] = name
        except ValueError as e:
            print(f"ir_keys.json: {code}: {e}")
    return config.get("device", "/dev/lirc0"), keys


class IRKeys:
    def __init__(self, on_key):
        #on_key(name): called from the reader thread with a name of NAMES
        self.on_key = on_key
        self.keys = {}
        self.fd = None
        self.thread = None
        self.running = False

    def start(self):
        """Read the remote in a thread. False if there is none (never raises)."""
        if not sys.platform.startswith("linux"):
            return False
        try:
            device, self.keys = load_config()
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            print(f"IR remote off: can't read ir_keys.json: {e!r}")
            return False
        if not os.path.exists(device):
            print(f"IR remote off: no {device}")
            return False
        import fcntl
        try:
            self.fd = os.open(device, os.O_RDONLY | os.O_NONBLOCK)
            #decoded buttons instead of raw pulses
            fcntl.ioctl(self.fd, LIRC_SET_REC_MODE, struct.pack("=I", LIRC_MODE_SCANCODE))
        except OSError as e:
            print(f"IR remote off: {device}: {e}")
            self._close()
            return False
        self.running = True
        self.thread = threading.Thread(target=self._run, daemon=True, name="ir_keys")
        self.thread.start()
        print(f"IR remote on: {device}, {len(self.keys)} buttons")
        return True

    def stop(self):
        self.running = False
        if self.thread is not None:
            self.thread.join(2)
            self.thread = None

    def _close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def _run(self):
        import select
        try:
            while self.running:
                #wait at most 0.5 s, so stop() is seen
                if select.select([self.fd], [], [], 0.5)[0]:
                    self._handle(os.read(self.fd, SCANCODE.size * 16))
        except OSError as e:
            print(f"IR remote stopped: {e}")
        finally:
            self._close()

    def _handle(self, data):
        for _, flags, _, _, code in SCANCODE.iter_unpack(data):
            if flags & FLAG_REPEAT:
                continue            #held down: only the first counts
            name = self.keys.get(code)
            if name is None:
                #shown so that it can be added to ir_keys.json
                print(f"IR: unknown button 0x{code:02x}")
                continue
            try:
                self.on_key(name)
            except Exception as e:  #the reader must keep running
                print(f"IR key {name}: {e}")
