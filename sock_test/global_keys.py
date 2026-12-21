"""Global keys: F1-F6 reach server_app.py whichever app has the keyboard focus.

Used in background mode (-start -back), where the server has no window of its own
until full screen opens, so the keyboard belongs to another app (e.g. raspi_play).
While these keys are taken, no other app gets them.

Windows: RegisterHotKey through ctypes, nothing to install.
Linux / Raspberry Pi (X11): python-xlib, "sudo apt install python3-xlib"
(or "pip install python-xlib"). Without it the server runs on, without global keys.
"""
import sys
import threading

KEYS = ("F1", "F2", "F3", "F4", "F5", "F6")
WINDOWS = sys.platform == "win32"


class GlobalKeys:
    def __init__(self, on_key):
        #on_key(name): called from the listener thread with "F1" ... "F6"
        self.on_key = on_key
        self.thread = None
        self.running = False
        self.thread_id = None           #Windows: the listener thread (to post it WM_QUIT)
        self.started = threading.Event()
        self.keys = []                  #the keys really taken

    def start(self):
        """Take F1-F6 in a listener thread. Returns the keys taken ([] if none)."""
        if self.thread is not None:
            return self.keys
        self.running = True
        self.thread = threading.Thread(target=self._run_windows if WINDOWS else self._run_x11,
                                       daemon=True, name="global_keys")
        self.thread.start()
        self.started.wait(3)            #until the keys are registered (or it failed)
        return self.keys

    def stop(self):
        self.running = False
        if WINDOWS and self.thread_id is not None:
            import ctypes
            ctypes.windll.user32.PostThreadMessageW(self.thread_id, 0x0012, 0, 0)    #WM_QUIT
        if self.thread is not None:
            self.thread.join(2)
            self.thread = None

    #------------------------------------------------ Windows
    def _run_windows(self):
        import ctypes
        from ctypes import wintypes
        user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
        user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
        user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
        MOD_NOREPEAT, WM_HOTKEY, VK_F1 = 0x4000, 0x0312, 0x70
        self.thread_id = kernel32.GetCurrentThreadId()
        for i, name in enumerate(KEYS):
            #id = index + 1; the hotkey belongs to this thread
            if user32.RegisterHotKey(None, i + 1, MOD_NOREPEAT, VK_F1 + i):
                self.keys.append(name)
            else:
                print(f"Global key {name} not available (another program has it)")
        self.started.set()
        try:
            msg = wintypes.MSG()
            while self.running and user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY and 1 <= msg.wParam <= len(KEYS):
                    self._fire(KEYS[msg.wParam - 1])
        finally:
            for i in range(len(KEYS)):
                user32.UnregisterHotKey(None, i + 1)

    #------------------------------------------------ X11
    def _run_x11(self):
        try:
            from Xlib import X, XK, error
            from Xlib.display import Display
        except ImportError:
            print("Global keys F1-F6 off: python-xlib missing (sudo apt install python3-xlib)")
            self.started.set()
            return
        try:
            disp = Display()            #$DISPLAY
        except Exception as e:
            print(f"Global keys F1-F6 off: can't open the display: {e}")
            self.started.set()
            return
        root = disp.screen().root
        #the keys with Caps Lock and Num Lock (Mod2) on or off - not with Ctrl, Alt or Shift
        mods = (0, X.LockMask, X.Mod2Mask, X.LockMask | X.Mod2Mask)
        codes = {}
        for name in KEYS:
            code = disp.keysym_to_keycode(XK.string_to_keysym(name))
            if not code:
                continue
            catch = error.CatchError(error.BadAccess)
            for m in mods:
                root.grab_key(code, m, True, X.GrabModeAsync, X.GrabModeAsync, onerror=catch)
            disp.sync()
            if catch.get_error():
                #another client (window manager shortcut, another app) has it
                print(f"Global key {name} not available (another program has it)")
                for m in mods:
                    root.ungrab_key(code, m)
            else:
                codes[code] = name
                self.keys.append(name)
        disp.sync()
        self.started.set()
        import select
        last = {}                       #code -> X time of its last press or release
        try:
            while self.running:
                #wait at most 0.5 s, so stop() is seen
                if not disp.pending_events():
                    select.select([disp.fileno()], [], [], 0.5)
                    if not disp.pending_events():
                        continue
                ev = disp.next_event()
                if ev.type not in (X.KeyPress, X.KeyRelease):
                    continue
                name = codes.get(ev.detail)
                if name is None:
                    continue
                #auto-repeat sends release + press at the same moment: only a fresh press counts
                fresh = ev.time - last.get(ev.detail, -10**9) > 30
                last[ev.detail] = ev.time
                if ev.type == X.KeyPress and fresh:
                    self._fire(name)
        finally:
            try:
                for code in codes:
                    for m in mods:
                        root.ungrab_key(code, m)
                disp.close()
            except Exception:
                pass

    def _fire(self, name):
        try:
            self.on_key(name)
        except Exception as e:          #the listener must keep running
            print(f"Global key {name}: {e}")
