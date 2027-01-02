"""Press keys in the app that has the keyboard focus (server_app.py in background mode).

Windows: user32 through ctypes, nothing to install.
Linux / Raspberry Pi: the xdotool program, "sudo apt install xdotool". It works on an X11
desktop; on Wayland it reaches only the apps that run through XWayland.
"""
import os
import sys
import subprocess

WINDOWS = sys.platform == "win32"
#key name -> (xdotool key, Windows virtual key, Windows "extended key" flag)
KEYS = {"up": ("Up", 0x26, 1), "down": ("Down", 0x28, 1),
        "left": ("Left", 0x25, 1), "right": ("Right", 0x27, 1),
        "enter": ("Return", 0x0D, 0)}
KEYEVENTF_KEYUP = 2

if WINDOWS:
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.WinDLL("user32")
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
    user32.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_size_t]


def _xdotool(*args):
    #its output, or None when it failed (never raises: a lost key must not stop the server)
    try:
        res = subprocess.run(("xdotool",) + args, capture_output=True, text=True, timeout=2)
    except FileNotFoundError:
        print("xdotool not found, keys can't be sent to other apps: sudo apt install xdotool")
        return None
    except (OSError, subprocess.SubprocessError) as e:
        print(f"xdotool error: {e}")
        return None
    if res.returncode != 0:
        print(f"xdotool {' '.join(args)}: {res.stderr.strip()}")
        return None
    return res.stdout.strip()


def send_key(name):
    """Press and release a key of KEYS. True if it was sent."""
    xkey, vk, extended = KEYS[name]
    if WINDOWS:
        scan = user32.MapVirtualKeyW(vk, 0)
        user32.keybd_event(vk, scan, extended, 0)
        user32.keybd_event(vk, scan, extended | KEYEVENTF_KEYUP, 0)
        return True
    return _xdotool("key", xkey) is not None


def _is_own(hwnd):
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value == os.getpid()


def get_focus():
    """The window (of another app) that has the keyboard focus, or None."""
    if WINDOWS:
        hwnd = user32.GetForegroundWindow()
        return hwnd if hwnd and not _is_own(hwnd) else None
    #-f: the very window, not its nearest named parent. 0 and 1 mean "no window" in X11
    out = _xdotool("getwindowfocus", "-f")
    return int(out) if out and out.isdigit() and int(out) > 1 else None


def set_focus(window):
    """Give the focus back to a window from get_focus()."""
    if WINDOWS:
        #only if it is still ours to give: the user may have gone to another app
        hwnd = user32.GetForegroundWindow()
        if not hwnd or _is_own(hwnd):
            user32.SetForegroundWindow(window)
    else:
        _xdotool("windowfocus", str(window))    #fails harmlessly if the window is gone
