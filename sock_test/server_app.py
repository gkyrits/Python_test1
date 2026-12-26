
import os
import sys
import json
import signal
import random
import argparse
import time as tm
import threading as thrd
import tkinter as tk
from tkinter import Image, ttk
from tkinter import filedialog
from tkinter import messagebox
import PIL.Image as Image
import PIL.ImageTk as ImageTk
import socketwork
import win_ipaddr as ipaddr
import file_transfer as ft
import key_send
import ir_keys
import buzzer
#video playback needs the VLC program installed (64-bit on Windows, to match 64-bit
#Python) plus python-vlc: "pip install python-vlc", on Raspberry Pi OS "sudo apt install vlc python3-vlc"
try:
    import vlc
except Exception as e:      #ImportError, or OSError when libvlc itself is missing
    print(f"Video playback disabled: {e}")
    vlc = None


class server_win:
    APP_TITLE = "Test Server"
    PORT = 8000
    ETH_IP = '192.168.1.1'
    WIFI_IP = '192.168.1.2'
    OPT_FILE = "server.opt"
    #file transfer block sizes offered in the Packet drop-down
    #(socketwork.RX_BUFF_SIZE should be at least 7 + the largest for one recv per block)
    PACKET_SIZES = (1024, 2048, 4096, 8192)
    KEY_TIME = 300
    #files shown with VLC instead of PIL (Raspberry Pi 3: H.264 up to 1080p is hardware decoded)
    VIDEO_EXTS = ('.mp4', '.m4v', '.mkv', '.avi', '.mov', '.webm', '.mpg', '.mpeg', '.3gp', '.wmv')
    #keyboard keys that act like the TCP key commands (Tk keysym -> key code)
    KEYBOARD_KEYS = {"Up": socketwork.CMD_KEY_UP, "Down": socketwork.CMD_KEY_DOWN,
                     "Left": socketwork.CMD_KEY_LEFT, "Right": socketwork.CMD_KEY_RIGHT,
                     "Return": socketwork.CMD_KEY_ENTER, "KP_Enter": socketwork.CMD_KEY_ENTER,
                     "F1": socketwork.CMD_KEY_1, "F2": socketwork.CMD_KEY_2, "F3": socketwork.CMD_KEY_3,
                     "F4": socketwork.CMD_KEY_4, "F5": socketwork.CMD_KEY_5, "F6": socketwork.CMD_KEY_6}
    #background mode, full screen closed: these TCP / IR keys are pressed in the app that has the focus
    FORWARD_KEYS = {socketwork.CMD_KEY_UP: "up", socketwork.CMD_KEY_DOWN: "down",
                    socketwork.CMD_KEY_LEFT: "left", socketwork.CMD_KEY_RIGHT: "right",
                    socketwork.CMD_KEY_ENTER: "enter"}
    #infrared remote buttons (names in ir_keys.json) -> the TCP key they act like
    IR_KEYS = {"up": socketwork.CMD_KEY_UP, "down": socketwork.CMD_KEY_DOWN,
               "left": socketwork.CMD_KEY_LEFT, "right": socketwork.CMD_KEY_RIGHT,
               "enter": socketwork.CMD_KEY_ENTER,
               "1": socketwork.CMD_KEY_1, "2": socketwork.CMD_KEY_2, "3": socketwork.CMD_KEY_3,
               "4": socketwork.CMD_KEY_4, "5": socketwork.CMD_KEY_5, "6": socketwork.CMD_KEY_6}
    STATUS_DISABLED = "Disabled"
    STATUS_CONNECTED = "Connected"
    STATUS_DISCONNECTED = "Disconnected"
    exit = False
    #background mode: close the full screen window after this long without a command
    FS_IDLE_MS = 5 * 60 * 1000
    #slide show: how long each picture is shown (a video plays to its end) - default, set in Options
    SLIDE_MS = 10 * 1000
    #periodic slide show (CMD_KEY_3 / F3): wait this long after a show ends, then show again
    #- default, set in Options
    PERIODIC_MS = 5 * 60 * 1000
    #slide show: a video that can't be played shows its error message this long
    SLIDE_ERROR_MS = 3 * 1000
    #full screen pictures: the time (HH:MM) appears after this long - default, set in Options
    CLOCK_MS = 5 * 1000
    CLOCK_FONT = ("Arial", 40, "bold")
    CLOCK_BORDER = 2               #width (px) of the black line around the digits
    #Options: allowed slide time (s), periodic time (min) and wait for the time (s)
    SLIDE_RANGE = (1, 3600)
    PERIODIC_RANGE = (1, 1440)
    CLOCK_RANGE = (1, 3600)
    #full screen: raise the window again this often, over windows other apps open or raise
    FS_RAISE_MS = 1000

    def __init__(self, port=None, background=False):
        #port: TCP port from the command line (else PORT)
        #background: no window - wait for TCP commands and show pictures/videos full screen
        self.background = background
        self.closing = False
        self.fs_timer = None           #closes the full screen window after FS_IDLE_MS (background)
        self.fs_raise = None           #keeps the full screen window on top (FS_RAISE_MS)
        self.focus_win = None          #the other app's window that had the focus (background)
        #Options (saved in OPT_FILE)
        self.slide_ms = self.SLIDE_MS
        self.periodic_ms = self.PERIODIC_MS
        self.video_path = ""           #folder of the videos CMD_KEY_4 plays ("" = none)
        self.clock_on = True           #show the time over full screen pictures
        self.clock_ms = self.CLOCK_MS
        self.options_win = None
        self.clock_timer = None        #draws the time, then updates it every minute
        self.clock_pos = None          #where it is on this picture (None = not drawn yet)
        #CMD_KEY_4: a random video from video_path plays in full screen, then full screen closes
        self.clip = False
        self.clip_resume = None        #(time ms, paused) of the video shown before, for the tab
        #full screen delete confirmation (CMD_KEY_5): the next TCP key answers it
        self.confirm_win = None
        self.confirm_name = None       #the file it asks about
        self.confirm_resume = None     #what to restart on "no": (video paused, slide time left ms or None)
        self.confirm_action = None     #"delete" (KEY_5), "exit" (KEY_6 / F6) or "periodic" (KEY_3 / F3)
        #periodic slide show (CMD_KEY_3): a slide show now, then again PERIODIC_MS after each one ends
        self.periodic = False
        self.periodic_timer = None
        #slide show (background, CMD_KEY_2): every file in turn, then close full screen
        self.slideshow = False
        self.slide_timer = None        #moves to the next file after SLIDE_MS
        self.slide_due = 0             #when slide_timer fires (time.monotonic())
        self.slide_left = None         #ms left of a held slide (Enter or a confirmation box)
        self.slide_paused = False      #held with Enter
        self.slide_is_video = False    #the slide is a playing video: it moves on at the video's end
        self.confirm_key = None        #the key that says "yes" to a Periodic box (KEY_3, or KEY_1 / KEY_2)
        self.file_transf = None
        self.path_files = []
        self.file_idx = -1
        #VLC player, created on the first video
        self.vlc_inst = None
        self.player = None
        self.video_playing = False      #the video frame is shown instead of the canvas
        self.video_gen = 0              #counts play_video calls
        #full screen window (None when closed). Pictures and videos are drawn on the
        #current surface: disp_canvas / disp_video are the Fotos tab's widgets, or the
        #full screen window's while it is open
        self.fs_win = None
        self.disp_canvas = None
        self.disp_video = None
        #initialize Form
        self.root = tk.Tk()        
        self.portStr = tk.StringVar(value=str(port or self.PORT))
        self.pathStr = tk.StringVar(value="No path")
        default_packet = ft.FileTransfer.PACKET_SIZE if ft.FileTransfer.PACKET_SIZE in self.PACKET_SIZES else self.PACKET_SIZES[0]
        self.packetStr = tk.StringVar(value=str(default_packet))
        self.root.title(self.APP_TITLE)
        self.root.geometry("350x500+20+50")
        #menu: Actions
        menubar = tk.Menu(self.root)
        actions = tk.Menu(menubar, tearoff=0)
        actions.add_command(label="Full Screen", accelerator="F1",
                            command=lambda: self.on_key_received(socketwork.CMD_KEY_1, "menu"))
        actions.add_command(label="Slide Show", accelerator="F2",
                            command=lambda: self.on_key_received(socketwork.CMD_KEY_2, "menu"))
        actions.add_command(label="Periodic Slide Show", accelerator="F3",
                            command=lambda: self.on_key_received(socketwork.CMD_KEY_3, "menu"))
        actions.add_command(label="Video Show", accelerator="F4",
                            command=lambda: self.on_key_received(socketwork.CMD_KEY_4, "menu"))
        actions.add_command(label="Options...", command=self.options_dialog)
        actions.add_separator()
        actions.add_command(label="Exit", command=self.on_close)
        menubar.add_cascade(label="Actions", menu=actions)
        self.actions_menu = actions
        self.root.config(menu=menubar)
        #arrows, Enter and F1-F6 act like the TCP keys (in every window of the app)
        self.root.bind_all("<Key>", self.on_keyboard)
        self.root.configure(bg="#fffecb")
        #configure notebook tab style - use alt theme which supports background colors better
        style = ttk.Style()
        style.theme_use('alt')
        style.configure("TNotebook.Tab", background="#ebfdff", foreground="black", padding=[5, 2])
        style.map("TNotebook.Tab", background=[("selected", "#b0f6fc")], foreground=[("selected", "black")])
        #top frame for server IP and port
        topfrm = tk.Frame(self.root, relief=tk.GROOVE, borderwidth=2)
        tk.Label(topfrm, text="Server IP").pack(side=tk.LEFT, padx=5, pady=5)
        ipfrm = tk.Frame(topfrm)
        ipfrm.pack(side=tk.LEFT, padx=5, pady=5)
        self.eth_ipaddr = tk.Label(ipfrm, text="ETH: "+self.ETH_IP, width=15, anchor=tk.W)
        self.eth_ipaddr.pack(side=tk.TOP, padx=5, pady=0)
        self.wifi_ipaddr = tk.Label(ipfrm, text="WIFI: "+self.WIFI_IP, width=15, anchor=tk.W)
        self.wifi_ipaddr.pack(side=tk.TOP, padx=5, pady=0)
        ipfrm.pack(side=tk.LEFT, padx=5, pady=5)
        #port entry with the packet size drop-down under it
        portfrm = tk.Frame(topfrm)
        tk.Label(portfrm, text="Port:").grid(row=0, column=0, sticky=tk.W, padx=(0, 5))
        self.port_entry = tk.Entry(portfrm, textvariable=self.portStr, width=5)
        self.port_entry.grid(row=0, column=1, sticky=tk.W, pady=(0, 2))
        tk.Label(portfrm, text="Packet:").grid(row=1, column=0, sticky=tk.W, padx=(0, 5))
        self.packet_combo = ttk.Combobox(portfrm, textvariable=self.packetStr, width=5, state="readonly",
                                         values=[str(v) for v in self.PACKET_SIZES])
        self.packet_combo.grid(row=1, column=1, sticky=tk.W)
        self.packet_combo.bind("<<ComboboxSelected>>", self.packet_size_changed)
        portfrm.pack(side=tk.LEFT, padx=5, pady=5)
        topfrm.pack(side=tk.TOP, fill=tk.X, padx=5, pady=0)
        #middle frame for Notebook
        midfrm = tk.Frame(self.root, relief=tk.GROOVE, borderwidth=2)
        self.notebook = ttk.Notebook(midfrm)
        self.notebook.add(self.keys_tab(), text="Keys")
        self.notebook.add(self.foto_tab(), text="Fotos")        
        self.notebook.pack(fill=tk.BOTH, expand=True)
        midfrm.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=5)
        #botton frame for connect button
        botfrm = tk.Frame(self.root, relief=tk.GROOVE, borderwidth=2)
        self.connect_btn = tk.Button(botfrm, text="Start", command=self.start_stop_server, height=1, width=10)
        self.connect_btn.pack(side=tk.RIGHT, padx=5, pady=5)
        self.led = tk.Frame(botfrm, width=15, height=15, relief=tk.SOLID, bg="#919191", borderwidth=1)
        self.led.pack(side=tk.LEFT, padx=5, pady=5)
        self.status = tk.Label(botfrm, text=self.STATUS_DISABLED, anchor=tk.W)
        self.status.pack(side=tk.LEFT, padx=5, pady=5)
        #pack before midfrm: the packer shrinks the last-packed widget first,
        #so this keeps botfrm's height fixed and only the notebook resizes
        botfrm.pack(side=tk.BOTTOM, fill=tk.X, padx=5, pady=5, before=midfrm)
        #stop video playback before the window closes
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        #load options from file
        self.load_options()
        #buzzer (Raspberry Pi): a short pulse for each TCP / infrared key
        self.buzzer = buzzer.KeyBuzzer()
        self.buzzer.start()
        #infrared remote (Raspberry Pi): its buttons act like the TCP keys
        self.ir = ir_keys.IRKeys(lambda name: self.root.after(0, self.on_ir_key, name))
        self.ir.start()
        self.sockw = socketwork.ServerSock()
        #socket callback runs on a worker thread - marshal to the Tk main thread
        self.sockw.on_key_received = lambda key_code: self.root.after(0, self.on_key_received, key_code)
        self.sockw.on_connect = lambda client_ip: self.root.after(0, self.on_connect, client_ip)
        self.sockw.on_disconnect = lambda: self.root.after(0, self.on_disconnect)
        self.sockw.on_file_transfer = lambda data: self.root.after(0, self.on_file_transfer, data)
        self.sockw.on_error = lambda e: self.root.after(0, self.on_error, e)
        if self.background:
            #no server window; the full screen window still opens on command
            self.root.withdraw()
            if not os.path.isdir(self.pathStr.get()):
                print("Warning: no valid Fotos folder - received files can't be saved. "
                      f"Choose one with Path in the window once (it is kept in {self.OPT_FILE}).")


    def keys_tab(self):
        #add a sample tab to the notebook
        tab1 = tk.Frame(self.notebook)
        bodyfrm = tk.Frame(tab1)
        arrowKeyFrm = tk.Frame(bodyfrm, relief=tk.SUNKEN, borderwidth=1, bg="#bbefb5")
        self.up_key = tk.Label(arrowKeyFrm, text="Up", relief=tk.SOLID, borderwidth=1)
        self.up_key.grid(row=0, column=1, sticky="nsew", padx=5, pady=5)
        self.left_key = tk.Label(arrowKeyFrm, text="Left", relief=tk.SOLID, borderwidth=1)
        self.left_key.grid(row=1, column=0, sticky="nsew", padx=5, pady=5)
        self.center_key = tk.Label(arrowKeyFrm, text="Center", relief=tk.SOLID, borderwidth=1)
        self.center_key.grid(row=1, column=1, sticky="nsew", padx=5, pady=5)        
        self.right_key = tk.Label(arrowKeyFrm, text="Right", relief=tk.SOLID, borderwidth=1)
        self.right_key.grid(row=1, column=2, sticky="nsew", padx=5, pady=5)
        self.down_key = tk.Label(arrowKeyFrm, text="Down", relief=tk.SOLID, borderwidth=1)
        self.down_key.grid(row=2, column=1, sticky="nsew", padx=5, pady=5)
        for i in range(3):
            arrowKeyFrm.grid_rowconfigure(i, weight=1)
        for i in range(3):
            arrowKeyFrm.grid_columnconfigure(i, weight=1)
        arrowKeyFrm.pack(side=tk.TOP, expand=True, fill=tk.BOTH)
        optKeyFrm = tk.Frame(bodyfrm, relief=tk.SUNKEN, borderwidth=1, bg="#bbefb5")
        self.optkey1 = tk.Label(optKeyFrm, text="Key 1", relief=tk.SOLID, borderwidth=1, pady=4, padx=4)
        self.optkey1.pack(side=tk.LEFT, expand=True, padx=2, pady=4)
        self.optkey2 = tk.Label(optKeyFrm, text="Key 2", relief=tk.SOLID, borderwidth=1, pady=4, padx=4)
        self.optkey2.pack(side=tk.LEFT, expand=True, padx=2, pady=4)
        self.optkey3 = tk.Label(optKeyFrm, text="Key 3", relief=tk.SOLID, borderwidth=1, pady=4, padx=4)
        self.optkey3.pack(side=tk.LEFT, expand=True, padx=2, pady=4)
        self.optkey4 = tk.Label(optKeyFrm, text="Key 4", relief=tk.SOLID, borderwidth=1, pady=4, padx=4)
        self.optkey4.pack(side=tk.LEFT, expand=True, padx=2, pady=4)
        self.optkey5 = tk.Label(optKeyFrm, text="Key 5", relief=tk.SOLID, borderwidth=1, pady=4, padx=4)
        self.optkey5.pack(side=tk.LEFT, expand=True, padx=2, pady=4)
        #pack before arrowKeyFrm so only arrowKeyFrm changes height
        optKeyFrm.pack(side=tk.BOTTOM, fill=tk.X, pady=2, before=arrowKeyFrm)
        bodyfrm.pack(fill=tk.BOTH, expand=True)
        return tab1


    def foto_tab(self):
        #add a second sample tab to the notebook
        tab2 = tk.Frame(self.notebook)        
        frm = tk.Frame(tab2, relief=tk.SUNKEN, borderwidth=1)
        self.canvas = tk.Canvas(frm, bg="#c3c3c3")
        self.canvas.pack(fill=tk.BOTH, expand=True)
        infoFrm = tk.Frame(frm, relief=tk.SOLID, borderwidth=1)
        lblFrm = tk.Frame(infoFrm)
        self.image_label = tk.Label(lblFrm, text="No image")
        self.image_label.pack(side=tk.LEFT, padx=2)        
        lblFrm.pack(side=tk.TOP, fill=tk.X)
        btnFrm = tk.Frame(infoFrm)        
        tk.Button(btnFrm, text="Next", height=1, width=8, command=self.load_next_image).pack(side=tk.LEFT, padx=(0,5), pady=2)
        tk.Button(btnFrm, text="Delete", height=1, width=8, command=self.delete_current_image).pack(side=tk.LEFT, padx=(0,5), pady=2)
        #pause/resume for videos, disabled for pictures
        self.pause_btn = tk.Button(btnFrm, text="Pause", height=1, width=8, command=self.pause_video, state=tk.DISABLED)
        self.pause_btn.pack(side=tk.LEFT, padx=(0,5), pady=2)
        self.files_lbl = tk.Label(btnFrm, text="No file selected")
        self.files_lbl.pack(side=tk.LEFT, padx=2)
        btnFrm.pack(side=tk.TOP, fill=tk.X, padx=2, pady=(0, 2))
        #pack before the canvas so only the canvas changes height
        infoFrm.pack(side=tk.BOTTOM, fill=tk.X, padx=2, pady=2, before=self.canvas)
        pathFrm = tk.Frame(infoFrm)
        tk.Button(pathFrm, text="Path", command=self.path_button_click).pack(side=tk.LEFT, padx=2)
        self.path_entry = tk.Entry(pathFrm, textvariable=self.pathStr, width=50)
        self.path_entry.pack(side=tk.LEFT, padx=2)
        pathFrm.pack(side=tk.TOP, fill=tk.X, padx=2, pady=(0, 2))
        #VLC draws into this frame's window; it takes the canvas's place while a video plays
        self.video_frm = tk.Frame(frm, bg="black")
        frm.pack(fill=tk.BOTH, expand=True)
        self.canvas.bind("<Configure>", self.canvas_resize)
        #double-click on the picture or the video opens the full screen window
        self.canvas.bind('<Double-Button-1>',self.canvas_bouble_click)
        self.video_frm.bind('<Double-Button-1>',self.canvas_bouble_click)
        #draw on the tab until full screen is opened
        self.disp_canvas = self.canvas
        self.disp_video = self.video_frm
        return tab2


    def set_status(self, status, client_ip):
        self.status.config(text=status)
        if status == self.STATUS_CONNECTED:
            self.led.config(bg="green")
            self.status.config(text=status+" "+client_ip)
        elif status == self.STATUS_DISCONNECTED:
            if self.sockw.started():
                self.led.config(bg="red")
                self.status.config(text=status)
        else:
            self.led.config(bg="#919191")
            self.status.config(text=status)


    def on_keyboard(self, event):
        code = self.KEYBOARD_KEYS.get(event.keysym)
        if code is None:
            return
        widget = event.widget
        if isinstance(widget, str):     #a Tk-internal window (e.g. a menu)
            return
        #only in the main and the full screen window (not in dialogs like "Confirm Delete")
        if widget.winfo_toplevel() not in (self.root, self.fs_win):
            return
        #arrows and Enter keep their usual job in the Port, Packet and Path fields
        if isinstance(widget, (tk.Entry, ttk.Entry)) and not event.keysym.startswith("F"):
            return
        self.on_key_received(code, "keyboard")
        return "break"


    def on_ir_key(self, name):
        if not self.closing:
            self.on_key_received(self.IR_KEYS[name], "ir")


    def on_key_received(self, key_code, source="tcp"):
        #source: "tcp", "ir" (infrared remote), "keyboard" or "menu" - all use the same key map
        print(f"Key received ({source}): {key_code}")
        if source in ("tcp", "ir"):
            self.buzzer.pulse()
        if self.confirm_win is not None:
            #a Delete/Exit/Periodic box takes the next key: KEY_5 / KEY_6 / KEY_3 says yes,
            #any other key no
            if self.confirm_action == "periodic":
                self.answer_periodic(key_code == self.confirm_key)
            elif self.confirm_action == "exit":
                if key_code == socketwork.CMD_KEY_6:
                    #close the app (no key flashing on a destroyed window)
                    print("Exit confirmed")
                    self.on_close()
                    return
                self._cancel_confirm("Exit cancelled")
            else:
                self.answer_delete(key_code == socketwork.CMD_KEY_5)
            self.restart_fs_timer()
        elif key_code == socketwork.CMD_KEY_6:
            #exit (TCP KEY_6 or F6, full screen only - window or background mode) - asks first
            self.ask_exit()
        elif key_code == socketwork.CMD_KEY_3:
            #periodic slide show on/off (full screen open or closed) - asks first
            self.ask_periodic(key_code)
        elif key_code in (socketwork.CMD_KEY_1, socketwork.CMD_KEY_2) and self.periodic:
            #full screen / slide show while the periodic slide show is on: ask to end it first
            self.ask_periodic(key_code)
        elif (self.background and self.fs_win is None and source in ("tcp", "ir")
              and key_code in self.FORWARD_KEYS):
            #nothing of ours on screen: the key is for the other app (e.g. raspi_play)
            if key_send.send_key(self.FORWARD_KEYS[key_code]):
                print(f"Key sent to the focused app: {self.FORWARD_KEYS[key_code]}")
        else:
            self.fullscreen_key(key_code)
        if (source in ("tcp", "ir") and key_code in self.FORWARD_KEYS
                and self.fs_win is None and self.periodic_timer is not None):
            #someone is using the other app: the next periodic show waits its full time again
            self._schedule_periodic()
        if key_code == socketwork.CMD_KEY_UP:
            self.up_key.config(bg="red")
            self.root.after(self.KEY_TIME, lambda: self.up_key.config(bg="gray90"))
        elif key_code == socketwork.CMD_KEY_DOWN:
            self.down_key.config(bg="red")
            self.root.after(self.KEY_TIME, lambda: self.down_key.config(bg="gray90"))
        elif key_code == socketwork.CMD_KEY_LEFT:
            self.left_key.config(bg="red")
            self.root.after(self.KEY_TIME, lambda: self.left_key.config(bg="gray90"))
        elif key_code == socketwork.CMD_KEY_RIGHT:
            self.right_key.config(bg="red")
            self.root.after(self.KEY_TIME, lambda: self.right_key.config(bg="gray90"))
        elif key_code == socketwork.CMD_KEY_ENTER:
            self.center_key.config(bg="red")
            self.root.after(self.KEY_TIME, lambda: self.center_key.config(bg="gray90"))   
        elif key_code == socketwork.CMD_KEY_1:
            self.optkey1.config(bg="red")
            self.root.after(self.KEY_TIME, lambda: self.optkey1.config(bg="gray90"))
        elif key_code == socketwork.CMD_KEY_2:
            self.optkey2.config(bg="red")
            self.root.after(self.KEY_TIME, lambda: self.optkey2.config(bg="gray90"))
        elif key_code == socketwork.CMD_KEY_3:
            self.optkey3.config(bg="red")
            self.root.after(self.KEY_TIME, lambda: self.optkey3.config(bg="gray90"))
        elif key_code == socketwork.CMD_KEY_4:
            self.optkey4.config(bg="red")
            self.root.after(self.KEY_TIME, lambda: self.optkey4.config(bg="gray90"))
        elif key_code == socketwork.CMD_KEY_5:
            self.optkey5.config(bg="red")
            self.root.after(self.KEY_TIME, lambda: self.optkey5.config(bg="gray90")) 


    def on_connect(self, client_ip):
        self.set_status(self.STATUS_CONNECTED, client_ip)
        self.file_transf = ft.FileTransfer(self.sockw.get_client_sock(), self.pathStr.get())
        self.file_transf.on_file_received = lambda file_info: self.root.after(0, self.on_file_received, file_info)


    def on_disconnect(self):
        self.set_status(self.STATUS_DISCONNECTED, 0)
        self.file_transf = None


    def on_error(self, e):
        print(f"Server App Error: {e}")


    def on_file_transfer(self, data):
        print(f"File transfer data received. cmd: {data[0]} len: {len(data)}")
        if not data or self.file_transf==None:
            return
        if data[0] == socketwork.CMD_FILE_INFO:                  
            self.file_transf.receive_file_info(data)
        elif data[0] == socketwork.CMD_FILE_DATA_ACK:
            self.file_transf.receive_file_data(data)
        elif data[0] == socketwork.CMD_FILE_END:
            self.file_transf.receive_file_end(data)


    def on_file_received(self, file_info):
        print(f"File received: {file_info}")
        #an upload ends a slide show (and a delete question): the new file stays on screen
        self._close_confirm()
        self.stop_slideshow()
        self.update_path_info()
        #show the received file - look it up by name, os.listdir() order is arbitrary
        name = os.path.basename(file_info.get("path", file_info["name"]))
        if name in self.path_files:
            idx = self.path_files.index(name)
            if self.background and self.fs_win is None:
                #background: open full screen with the new file
                self.file_idx = idx
                self.open_fullscreen()
            else:
                self.show_image(idx)
            if self.background:
                self.restart_fs_timer()
        


    def load_pil_image(self, image_name):
        width, height = self.disp_canvas.winfo_width(), self.disp_canvas.winfo_height()
        try:
            #"with" closes the file - an open file can't be deleted on Windows
            with Image.open(image_name) as img:
                if self.fs_win is not None:
                    #full screen: as large as fits, keeping the shape (black bars around)
                    scale = min(width / img.width, height / img.height)
                    width, height = max(1, round(img.width * scale)), max(1, round(img.height * scale))
                return img.resize((width, height), resample = Image.BILINEAR)
        except Exception as e:
            print(f"Error loading image: {e}")
            return None


    def get_file_info(self, file_name):
        filesize = os.path.getsize(file_name)
        file_info = f"{file_name}   Size:{filesize}"
        print(f"Selected: {file_name}")     
        self.image_label.config(text=file_info)


        
    def delete_current_image(self):
        if not self.path_files or self.file_idx < 0:
            #nothing shown yet
            return
        file_name = self.path_files[self.file_idx]
        #confirm deletion
        if not messagebox.askyesno("Confirm Delete", f"Delete {file_name} from disk?"):
            return
        if not self._delete_file(self.file_idx):
            self.show_image(self.file_idx)      #show (and replay) it again
            return
        self._show_after_delete()


    def _delete_file(self, idx):
        #remove path_files[idx] from disk and from the list; False if it can't be deleted
        file_name = self.path_files[idx]
        #VLC keeps a playing video open, and an open file can't be deleted on Windows
        self.stop_video()
        try:
            os.remove(os.path.join(self.pathStr.get(), file_name))
        except FileNotFoundError:
            pass    #already gone - just drop it from the list
        except OSError as e:
            self.show_error("Delete error", f"Can't delete {file_name}:\n{e}")
            return False
        print(f"Deleted: {file_name}")
        del self.path_files[idx]
        return True


    def _show_after_delete(self):
        #the next file has moved into the deleted one's slot (file_idx)
        if self.file_idx >= len(self.path_files):
            self.file_idx = 0
        if self.path_files:
            self.show_image(self.file_idx)
        else:
            self.file_idx = -1
            self.disp_canvas.delete("all")
            self.files_lbl.config(text="No file selected")
            self.image_label.config(text="No image")


    def update_path_info(self):
        #the list is rebuilt and nothing is shown - stop a playing video
        self.stop_video()
        #count the files in path
        try:
            path = self.pathStr.get()
        except Exception as e:
            print(f"Error accessing path: {e}")
            return
        if os.path.isdir(path):
            self.path_files = os.listdir(path)
            #image_files = [f for f in files if f.lower().endswith(('.png', '.jpg', '.jpeg'))]
        else:
            self.path_files = []
        #-1 = no image shown yet
        self.file_idx = -1
        self.files_lbl.config(text=f"0 of {len(self.path_files)} files")
        

    def path_button_click(self):
        file_path = filedialog.askdirectory(title="Select Directory")
        if file_path:
            self.pathStr.set(file_path)
            self.update_path_info()
            self.save_options()


    def packet_size_changed(self, event=None):
        size = int(self.packetStr.get())
        #new FileTransfer objects use it, and the current one from its next file
        #(not mid-file: the server writes each block at packet_number * packet_size)
        ft.FileTransfer.PACKET_SIZE = size
        print(f"Packet size set to {size}")
        self.save_options()


    def _opt_file_path(self):
        #OPT_FILE lives in the application directory
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), self.OPT_FILE)


    def save_options(self):
        #JSON: {"path": "...", "packet_size": 1024, "video_path": "...", "slide_s": 10, "periodic_min": 5,
        #       "clock_on": true, "clock_s": 5}
        options = {"packet_size": int(self.packetStr.get()),
                   "video_path": self.video_path,
                   "slide_s": self.slide_ms // 1000,
                   "periodic_min": self.periodic_ms // 60000,
                   "clock_on": self.clock_on,
                   "clock_s": self.clock_ms // 1000}
        if os.path.isdir(self.pathStr.get()):
            options["path"] = self.pathStr.get()
        opt_file_path = self._opt_file_path()
        try:
            with open(opt_file_path, "w") as f:
                json.dump(options, f, indent=2)
        except Exception as e:
            print(f"Error saving options to {opt_file_path}: {e}")


    def load_options(self):
        opt_file_path = self._opt_file_path()
        try:
            with open(opt_file_path, "r") as f:
                text = f.read().strip()
        except FileNotFoundError:
            return
        except Exception as e:
            print(f"Error loading options from {opt_file_path}: {e}")
            return
        try:
            options = json.loads(text)
            if not isinstance(options, dict):
                raise ValueError("not a JSON object")
        except ValueError:
            #older versions saved only the path as plain text
            options = {"path": text}
        file_path = options.get("path", "")
        if isinstance(file_path, str) and os.path.isdir(file_path):
            self.pathStr.set(file_path)
            self.update_path_info()
        packet_size = options.get("packet_size")
        if packet_size in self.PACKET_SIZES:
            self.packetStr.set(str(packet_size))
        ft.FileTransfer.PACKET_SIZE = int(self.packetStr.get())
        video_path = options.get("video_path", "")
        if isinstance(video_path, str):
            self.video_path = video_path
        slide_s = options.get("slide_s")
        if isinstance(slide_s, int) and self.SLIDE_RANGE[0] <= slide_s <= self.SLIDE_RANGE[1]:
            self.slide_ms = slide_s * 1000
        periodic_min = options.get("periodic_min")
        if isinstance(periodic_min, int) and self.PERIODIC_RANGE[0] <= periodic_min <= self.PERIODIC_RANGE[1]:
            self.periodic_ms = periodic_min * 60000
        if isinstance(options.get("clock_on"), bool):
            self.clock_on = options["clock_on"]
        clock_s = options.get("clock_s")
        if isinstance(clock_s, int) and self.CLOCK_RANGE[0] <= clock_s <= self.CLOCK_RANGE[1]:
            self.clock_ms = clock_s * 1000


    def load_next_image(self):
        if not self.path_files:
            return
        #file_idx is -1 before the first image is shown, so the first Next shows file 0
        self.show_image((self.file_idx + 1) % len(self.path_files))


    def load_prev_image(self):
        if not self.path_files:
            return
        #before the first image is shown, "previous" is the last file
        if self.file_idx < 0:
            self.show_image(len(self.path_files) - 1)
        else:
            self.show_image((self.file_idx - 1) % len(self.path_files))


    def show_image(self, idx, video_pos=None):
        #video_pos: (time ms, paused) to continue a video where it was (moving to/from full screen)
        self.clip = False                       #Key 4's video is replaced
        self.file_idx = idx
        self.files_lbl.config(text=f"{self.file_idx + 1} of {len(self.path_files)} files")
        self.file_name = os.path.join(self.pathStr.get(), self.path_files[self.file_idx])
        self.get_file_info(self.file_name)
        is_video = self.is_video(self.file_name)
        #from video to video keep the video frame up (no flash of the canvas)
        self.stop_video(show_canvas=not is_video)
        if is_video:
            start_ms, paused = video_pos or (0, False)
            self.play_video(self.file_name, start_ms, paused)
            return
        self.disp_canvas.delete("all")
        img = self.load_pil_image(self.file_name)
        if img is None:
            self._canvas_message("No Supported Image File")
            return
        global tkimg
        tkimg = ImageTk.PhotoImage(img)
        #centred: fills the tab canvas, or sits between black bars in full screen
        self.disp_canvas.create_image(self.disp_canvas.winfo_width() // 2, self.disp_canvas.winfo_height() // 2,
                                      anchor=tk.CENTER, image=tkimg)
        self._start_clock()


    #----------------------------------------------------
    # the time (HH:MM) over a full screen picture
    #----------------------------------------------------
    def _start_clock(self):
        #a new picture is shown: its time comes clock_ms later
        self._cancel_clock()
        if self.clock_on and self.fs_win is not None:
            self.clock_timer = self.root.after(self.clock_ms, self._draw_clock)


    def _draw_clock(self):
        self.clock_timer = None
        canvas = self.disp_canvas
        canvas.delete("clock")
        text = tm.strftime("%H:%M")
        b = self.CLOCK_BORDER
        #the white text, and under it black copies moved to every side: the border line
        item = canvas.create_text(0, 0, anchor=tk.NW, text=text, font=self.CLOCK_FONT, fill="white", tags="clock")
        if self.clock_pos is None:
            #a random place, all of it on the screen
            x1, y1, x2, y2 = canvas.bbox(item)
            self.clock_pos = (random.randint(b, max(b, canvas.winfo_width() - (x2 - x1) - 2 * b)),
                              random.randint(b, max(b, canvas.winfo_height() - (y2 - y1) - 2 * b)))
        x, y = self.clock_pos
        for dx in range(-b, b + 1):
            for dy in range(-b, b + 1):
                if dx or dy:
                    canvas.create_text(x + dx, y + dy, anchor=tk.NW, text=text, font=self.CLOCK_FONT,
                                       fill="black", tags="clock")
        canvas.coords(item, x, y)
        canvas.tag_raise(item)
        #a picture can stay longer: the next minute, in the same place
        self.clock_timer = self.root.after(int((60 - tm.time() % 60) * 1000) + 50, self._draw_clock)


    def _cancel_clock(self):
        if self.clock_timer is not None:
            self.root.after_cancel(self.clock_timer)
            self.clock_timer = None
        self.clock_pos = None
        self.disp_canvas.delete("clock")


    def canvas_resize(self, event):
        print(f"Canvas resized to {event.width}x{event.height}")
        #only the canvas being shown on (the tab's one also resizes while full screen is open)
        if event.widget is not self.disp_canvas:
            return
        #redraw the picture at the new size. Not before a file is shown (file_idx -1 would
        #show the last file), and not for a video (VLC scales it, and redrawing would restart it)
        if self.file_idx < 0 or self.video_playing or self.is_video(self.file_name):
            return
        self.show_image(self.file_idx)


    def canvas_bouble_click(self, event):
        print(f"Canvas double-clicked at {event.x}, {event.y}")
        self.open_fullscreen()


    #----------------------------------------------------
    # Options dialog (Actions > Options): video path, slide and periodic times, time on pictures
    #----------------------------------------------------
    def options_dialog(self):
        if self.options_win is not None:
            self.options_win.lift()
            return
        win = tk.Toplevel(self.root)
        win.title("Options")
        win.minsize(240, 200)
        win.transient(self.root)
        win.geometry(f"280x240+{self.root.winfo_rootx() + 30}+{self.root.winfo_rooty() + 60}")
        self.options_win = win
        video = tk.StringVar(value=self.video_path)
        slide = tk.StringVar(value=str(self.slide_ms // 1000))
        periodic = tk.StringVar(value=str(self.periodic_ms // 60000))
        clock_on = tk.BooleanVar(value=self.clock_on)
        clock = tk.StringVar(value=str(self.clock_ms // 1000))
        frm = tk.Frame(win, padx=10, pady=8)
        frm.pack(fill=tk.BOTH, expand=True)
        tk.Label(frm, text="Video Path:").grid(row=0, column=0, columnspan=2, sticky=tk.W)
        entry = tk.Entry(frm, textvariable=video, width=30)
        entry.grid(row=1, column=0, sticky=tk.EW, pady=(2, 10))
        def browse():
            path = filedialog.askdirectory(parent=win, title="Video Path", initialdir=video.get() or None)
            if path:
                video.set(path)
        tk.Button(frm, text="...", width=3, command=browse).grid(row=1, column=1, padx=(4, 0), pady=(2, 10))
        tk.Label(frm, text="Slide show, picture (s):").grid(row=2, column=0, sticky=tk.W)
        tk.Spinbox(frm, textvariable=slide, from_=self.SLIDE_RANGE[0], to=self.SLIDE_RANGE[1],
                   width=6).grid(row=2, column=1, sticky=tk.E, pady=3)
        tk.Label(frm, text="Periodic slide show (min):").grid(row=3, column=0, sticky=tk.W)
        tk.Spinbox(frm, textvariable=periodic, from_=self.PERIODIC_RANGE[0], to=self.PERIODIC_RANGE[1],
                   width=6).grid(row=3, column=1, sticky=tk.E, pady=3)
        tk.Checkbutton(frm, text="Show time after (s):", variable=clock_on, padx=0,
                       borderwidth=0).grid(row=4, column=0, sticky=tk.W)
        tk.Spinbox(frm, textvariable=clock, from_=self.CLOCK_RANGE[0], to=self.CLOCK_RANGE[1],
                   width=6).grid(row=4, column=1, sticky=tk.E, pady=3)
        frm.columnconfigure(0, weight=1)
        def number(var, low, high, name):
            try:
                value = int(var.get())
            except ValueError:
                value = None
            if value is None or not low <= value <= high:
                messagebox.showerror("Options", f"{name}: a whole number from {low} to {high}", parent=win)
                return None
            return value
        def ok():
            path = video.get().strip()
            if path and not os.path.isdir(path):
                messagebox.showerror("Options", f"Video Path is not a folder:\n{path}", parent=win)
                return
            slide_s = number(slide, *self.SLIDE_RANGE, "Slide show")
            if slide_s is None:
                return
            periodic_min = number(periodic, *self.PERIODIC_RANGE, "Periodic slide show")
            if periodic_min is None:
                return
            clock_s = number(clock, *self.CLOCK_RANGE, "Show time")
            if clock_s is None:
                return
            self.clock_on = clock_on.get()          #both from the next picture on
            self.clock_ms = clock_s * 1000
            self.video_path = path
            self.slide_ms = slide_s * 1000          #from the next picture on
            changed = periodic_min * 60000 != self.periodic_ms
            self.periodic_ms = periodic_min * 60000
            if changed and self.periodic_timer is not None and not self.slideshow:
                self._schedule_periodic()           #the waiting show: the new time, from now
            self.save_options()
            close()
        def close():
            self.options_win = None
            win.grab_release()
            win.destroy()
        btns = tk.Frame(win, pady=8)
        tk.Button(btns, text="OK", width=8, command=ok).pack(side=tk.LEFT, padx=6)
        tk.Button(btns, text="Cancel", width=8, command=close).pack(side=tk.LEFT, padx=6)
        btns.pack(side=tk.BOTTOM)
        win.protocol("WM_DELETE_WINDOW", close)
        win.bind("<Return>", lambda e: ok())
        win.bind("<Escape>", lambda e: close())
        win.wait_visibility()
        win.grab_set()
        entry.focus_set()


    #----------------------------------------------------
    # Key 4: one random video from the Video Path in full screen
    #----------------------------------------------------
    def play_random_video(self):
        if not self.video_path or not os.path.isdir(self.video_path):
            print("Key 4: no Video Path - nothing to play")
            return
        try:
            videos = [f for f in os.listdir(self.video_path)
                      if self.is_video(f) and os.path.isfile(os.path.join(self.video_path, f))]
        except OSError as e:
            print(f"Key 4: can't read {self.video_path}: {e}")
            return
        if not videos:
            print(f"Key 4: no video files in {self.video_path}")
            return
        name = random.choice(videos)
        print(f"Key 4: playing {name}")
        if not self.clip:
            #what was shown before, to show it again on the tab afterwards
            self.clip_resume = self._video_position()
        self._close_confirm()
        if self.fs_win is None:
            self.open_fullscreen(show=False)
        self.file_name = os.path.join(self.video_path, name)
        self.get_file_info(self.file_name)
        self.stop_video(show_canvas=False)
        self.clip = True
        self._cancel_fs_timer()                 #it closes when the video ends
        self.play_video(self.file_name)


    def _clip_error_done(self):
        #the "Can't play this video" message was shown long enough
        if self.clip and not self.video_playing:
            self.close_fullscreen()


    #----------------------------------------------------
    # full screen window
    #----------------------------------------------------
    def open_fullscreen(self, show=True):
        #show: draw the current file at once (not for Key 4's video)
        if self.fs_win is not None:
            return
        self._save_focus()
        video_pos = self._video_position()
        #stop on the tab (shows its canvas again), then draw on the new window
        self.stop_video()
        win = tk.Toplevel(self.root, bg="black")
        #borderless, covering the whole screen and over every other window
        if sys.platform.startswith("linux"):
            #X11 (Raspberry Pi 3): frameless "override-redirect" windows - like the ones other
            #full screen apps use (raspi_play) - are not stacked by the window manager and
            #stay over a WM full screen window. So be one too: then the last raised is on top
            win.overrideredirect(True)
            win.geometry(f"{win.winfo_screenwidth()}x{win.winfo_screenheight()}+0+0")
        else:
            win.attributes("-fullscreen", True)
            win.attributes("-topmost", True)
        fs_canvas = tk.Canvas(win, bg="black", highlightthickness=0, borderwidth=0)
        fs_canvas.pack(fill=tk.BOTH, expand=True)
        fs_video = tk.Frame(win, bg="black")
        for w in (win, fs_canvas, fs_video):
            w.bind('<Double-Button-1>', lambda e: self.close_fullscreen())
        win.bind('<Escape>', lambda e: self.close_fullscreen())
        win.protocol("WM_DELETE_WINDOW", self.close_fullscreen)
        fs_canvas.bind("<Configure>", self.canvas_resize)
        self.fs_win = win
        self.disp_canvas, self.disp_video = fs_canvas, fs_video
        #real size before drawing (the picture is scaled to it)
        win.update()
        win.focus_force()
        self._keep_on_top()
        if self.file_idx >= 0 and show:
            self.show_image(self.file_idx, video_pos)
        self.restart_fs_timer()


    def _save_focus(self):
        #background: remember who has the keyboard before a window of ours takes it
        if self.background and self.focus_win is None:
            self.focus_win = key_send.get_focus()


    def _give_focus_back(self):
        #before our window is destroyed (Windows lets only the focused app pass the focus on).
        #On X11 a frameless app like raspi_play wouldn't get it back by itself
        win, self.focus_win = self.focus_win, None
        if win is not None:
            key_send.set_focus(win)


    def _keep_on_top(self):
        #raise now and every FS_RAISE_MS while full screen is open
        self.fs_raise = None
        if self.fs_win is None:
            return
        self._raise_top(self.fs_win)
        if sys.platform.startswith("linux") and self.fs_win.focus_get() is None:
            #X11: the frameless window gets no keyboard focus from the window manager -
            #take it back (only when another app has it) so the arrow and F keys work
            self.fs_win.focus_force()
        if self.confirm_win is not None:
            self._raise_top(self.confirm_win)       #over the full screen window
        self.fs_raise = self.root.after(self.FS_RAISE_MS, self._keep_on_top)


    def _raise_top(self, win):
        if sys.platform == "win32":
            #Tk's lift() doesn't move a window above another app's topmost window -
            #put it at the top of the topmost windows (no move, size or focus change)
            import ctypes
            from ctypes import wintypes
            HWND_TOPMOST, SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE = -1, 0x1, 0x2, 0x10
            set_pos = ctypes.windll.user32.SetWindowPos
            #handles are 64-bit: without argtypes HWND_TOPMOST (-1) is passed as a bad handle
            set_pos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, ctypes.c_uint]
            set_pos(int(win.wm_frame(), 16), HWND_TOPMOST, 0, 0, 0, 0,
                    SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE)
        else:
            win.lift()


    def _cancel_keep_on_top(self):
        if self.fs_raise is not None:
            self.root.after_cancel(self.fs_raise)
            self.fs_raise = None


    def close_fullscreen(self):
        if self.fs_win is None:
            return
        self._cancel_fs_timer()
        self._cancel_keep_on_top()
        self._close_confirm()
        self.stop_slideshow()
        #after Key 4's video the tab shows its file again, where it was
        video_pos = self.clip_resume if self.clip else self._video_position()
        self.clip, self.clip_resume = False, None
        #stop VLC before its window is destroyed
        self.stop_video()
        win, self.fs_win = self.fs_win, None
        self.disp_canvas, self.disp_video = self.canvas, self.video_frm
        self._give_focus_back()
        win.destroy()
        #back on the tab - unless there is no window (background): then just wait
        if self.file_idx >= 0 and not self.background:
            self.show_image(self.file_idx, video_pos)


    #----------------------------------------------------
    # confirmation box: a small question in the screen centre, answered by the next key.
    # Delete (CMD_KEY_5, full screen): KEY_5 deletes. Exit (CMD_KEY_6 or F6, full screen):
    # KEY_6 exits. Any other key cancels
    #----------------------------------------------------
    CONFIRM_W, CONFIRM_H = 90, 56

    def ask_delete(self):
        if self.fs_win is None or self.confirm_win is not None:
            return
        if self.clip or not self.path_files or not 0 <= self.file_idx < len(self.path_files):
            return              #nothing of the list shown (Key 4's video is not deleted)
        self.confirm_name = self.path_files[self.file_idx]
        self._open_confirm("delete", "Delete?\n5 = yes")
        print(f"Delete {self.confirm_name}? (KEY_5 = yes, any other key = no)")


    def ask_exit(self):
        #full screen only (window or background mode)
        if self.fs_win is None or self.confirm_win is not None:
            return
        self._open_confirm("exit", "Exit?\n6 = yes")
        print("Exit the app? (KEY_6 = yes, any other key = no)")


    def ask_periodic(self, key_code):
        #periodic slide show on or off - full screen open or closed, window or background mode.
        #key_code: KEY_3 (on/off), or KEY_1 / KEY_2 while it is on (off, then full screen /
        #slide show). The same key again says yes
        if self.confirm_win is not None:
            return
        n = {socketwork.CMD_KEY_1: 1, socketwork.CMD_KEY_2: 2, socketwork.CMD_KEY_3: 3}[key_code]
        if self.periodic:
            self._open_confirm("periodic", f"Periodic\noff? {n} = yes")
            print(f"Stop the periodic slide show? (KEY_{n} = yes, any other key = no)")
        else:
            self._open_confirm("periodic", f"Periodic\non? {n} = yes")
            print(f"Start the periodic slide show? (KEY_{n} = yes, any other key = no)")
        self.confirm_key = key_code


    def answer_periodic(self, yes):
        if not yes:
            self._cancel_confirm("Periodic slide show: no change")
            return
        key_code = self.confirm_key
        #first go on with what the box held (a paused video, a slide's time) - turning the
        #mode off without a show running must not leave a video paused
        self._cancel_confirm("Periodic slide show: confirmed")
        if self.periodic:
            self.stop_periodic()
            if key_code != socketwork.CMD_KEY_3:
                #KEY_1 / KEY_2: now do what the key asked for (full screen / slide show)
                self.fullscreen_key(key_code)
        else:
            self.start_periodic()


    def _open_confirm(self, action, text):
        self.confirm_action = action
        #hold everything while asking - a slide show must not move on to another file
        video = self.video_playing and self.player is not None and self.player.get_state() == vlc.State.Playing
        if video:
            self.player.set_pause(1)
            self.pause_btn.config(text="Play")
        self.confirm_resume = (video, self._hold_slide_timer())
        self._save_focus()
        win = tk.Toplevel(self.root, bg="red")
        win.overrideredirect(True)          #no title bar (and over the full screen window on X11)
        if sys.platform == "win32":
            win.attributes("-topmost", True)
        x = (win.winfo_screenwidth() - self.CONFIRM_W) // 2
        y = (win.winfo_screenheight() - self.CONFIRM_H) // 2
        win.geometry(f"{self.CONFIRM_W}x{self.CONFIRM_H}+{x}+{y}")
        tk.Label(win, text=text, bg="red", fg="white",
                 font=("TkDefaultFont", 10, "bold")).pack(fill=tk.BOTH, expand=True)
        self.confirm_win = win
        win.update_idletasks()
        self._raise_top(win)


    def answer_delete(self, yes):
        name = self.confirm_name
        if not (yes and name in self.path_files):
            self._cancel_confirm("Delete cancelled")
            return
        self._close_confirm()
        idx = self.path_files.index(name)
        self.file_idx = idx
        if not self._delete_file(idx):
            #can't delete: show it again
            if self.slideshow:
                self._show_slide(idx)
            else:
                self.show_image(idx)
            return
        if self.slideshow:
            if idx >= len(self.path_files):
                #the last file went: the show ends - keep file_idx valid for the next Key 1
                self.file_idx = 0 if self.path_files else -1
            self._show_slide(idx)       #the next file; after the last one the show ends
        else:
            self._show_after_delete()


    def _cancel_confirm(self, message):
        #"no": close the box and go on as before
        video, slide_left = self.confirm_resume or (False, None)
        self._close_confirm()
        print(message)
        if video and self.video_playing and self.player is not None:
            self.player.set_pause(0)
            self.pause_btn.config(text="Pause")
        if slide_left is not None and self.slideshow:
            self._start_slide_timer(slide_left)


    def _close_confirm(self):
        if self.confirm_win is not None:
            if self.fs_win is None:
                self._give_focus_back()     #a Periodic box over the other app
            self.confirm_win.destroy()
        self.confirm_win = self.confirm_name = self.confirm_resume = self.confirm_action = None
        self.confirm_key = None


    #----------------------------------------------------
    # full screen keys - TCP, keyboard (arrows, Enter, F1-F6) and the Actions menu.
    # In background mode (-start -back) they are the only way to drive the app
    #----------------------------------------------------
    def fullscreen_key(self, key_code):
        if key_code == socketwork.CMD_KEY_4:
            #a random video from the Video Path, then full screen closes (not in a slide show)
            if not self.slideshow:
                self.play_random_video()
            return
        if key_code == socketwork.CMD_KEY_2:
            #slide show of all files, then close full screen
            self.start_slideshow()
            return
        if key_code == socketwork.CMD_KEY_1:
            #open full screen with the current file, or the first one (ends a slide show)
            self.stop_slideshow()
            if self.fs_win is None:
                self.open_fullscreen()
                if self.file_idx < 0:
                    self.load_next_image()
        elif self.fs_win is None:
            return              #the other keys work only in full screen
        elif key_code == socketwork.CMD_KEY_UP:
            #the first file
            if self.slideshow:
                self._show_slide(0)
            elif self.path_files:
                self.show_image(0)
        elif key_code == socketwork.CMD_KEY_5:
            #delete the file shown - asks first, the next key answers
            self.ask_delete()
        elif key_code == socketwork.CMD_KEY_RIGHT:
            if self.slideshow:
                self._show_slide(self.file_idx + 1)     #after the last one: end
            else:
                self.load_next_image()
        elif key_code == socketwork.CMD_KEY_LEFT:
            if self.slideshow:
                self._show_slide(max(0, self.file_idx - 1))
            else:
                self.load_prev_image()
        elif key_code == socketwork.CMD_KEY_ENTER:
            if self.slideshow:
                self.pause_slideshow()
            else:
                self.pause_video()
        elif key_code == socketwork.CMD_KEY_DOWN:
            self.close_fullscreen()
            return
        self.restart_fs_timer()


    def restart_fs_timer(self):
        #background: close full screen FS_IDLE_MS after the last command
        #(not during a slide show - it closes full screen itself at the end)
        self._cancel_fs_timer()
        if self.background and self.fs_win is not None and not self.slideshow and not self.clip:
            self.fs_timer = self.root.after(self.FS_IDLE_MS, self._fs_idle)


    #----------------------------------------------------
    # slide show (CMD_KEY_2 / F2): every file for SLIDE_MS, then close full screen.
    # Periodic slide show (CMD_KEY_3 / F3): one now, then again PERIODIC_MS after each ends
    #----------------------------------------------------
    def start_slideshow(self):
        #(re)start from the first file
        self.stop_slideshow()
        #a periodic show comes PERIODIC_MS after this one ends, not during it
        self._cancel_periodic_timer()
        #read the folder again - files may have been added or removed since
        self.update_path_info()
        if not self.path_files:
            print("Slide show: no files")
            if self.periodic:
                self._schedule_periodic()
            return
        self.slideshow = True
        self._cancel_fs_timer()
        if self.fs_win is None:
            self.open_fullscreen()      #file_idx is -1: opens on nothing
        print(f"Slide show: {len(self.path_files)} files")
        self._show_slide(0)


    def stop_slideshow(self):
        was_on = self.slideshow
        self._cancel_slide_timer()
        self.slideshow = False
        self.slide_paused = False
        self.slide_left = None
        #however it ended (last file, Down, Key 1, an upload...): the next periodic show
        if was_on and self.periodic:
            self._schedule_periodic()


    def _show_slide(self, idx):
        self._cancel_slide_timer()
        self.slide_paused = False
        self.slide_left = None
        if idx >= len(self.path_files):
            #all shown - close full screen and wait for the next command
            print("Slide show finished")
            self.close_fullscreen()
            return
        self.slide_is_video = False
        try:
            self.show_image(idx)
        except OSError as e:
            #removed from the folder since the list was read - go on with the next
            print(f"Slide show: can't show {self.path_files[idx]}: {e}")
            self.slide_timer = self.root.after(0, self._next_slide)
            return
        if self.video_playing:
            #a video plays to its end: video_ended (or video_error) moves on
            self.slide_is_video = True
        else:
            #a picture (or a file that can't be shown): the next one after SLIDE_MS
            self._start_slide_timer(self.slide_ms)


    def _next_slide(self):
        self.slide_timer = None
        if self.slideshow:
            self._show_slide(self.file_idx + 1)


    def pause_slideshow(self):
        #Enter: hold the slide (and its video) / go on with the time it had left
        if self.slide_paused:
            self.slide_paused = False
            if self.video_playing and self.player is not None and self.player.get_state() == vlc.State.Paused:
                self.pause_video()
            if not self.slide_is_video:
                self._start_slide_timer(self.slide_left if self.slide_left is not None else self.slide_ms)
        else:
            self.slide_paused = True
            if self.video_playing and self.player is not None and self.player.get_state() == vlc.State.Playing:
                self.pause_video()
            left = self._hold_slide_timer()
            if not self.slide_is_video:
                self.slide_left = left if left is not None else self.slide_ms


    def _start_slide_timer(self, ms):
        self._cancel_slide_timer()
        self.slide_left = None
        self.slide_due = tm.monotonic() + ms / 1000
        self.slide_timer = self.root.after(int(ms), self._next_slide)


    def _hold_slide_timer(self):
        #stop the slide timer; returns the ms it had left (None if it wasn't running)
        if self.slide_timer is None:
            return None
        left = max(0, int((self.slide_due - tm.monotonic()) * 1000))
        self._cancel_slide_timer()
        return left


    def _cancel_slide_timer(self):
        if self.slide_timer is not None:
            self.root.after_cancel(self.slide_timer)
            self.slide_timer = None


    def start_periodic(self):
        self.periodic = True
        print(f"Periodic slide show on: now, then every {self.periodic_ms // 60000} min after each show")
        self.start_slideshow()


    def stop_periodic(self):
        self.periodic = False
        self._cancel_periodic_timer()
        print("Periodic slide show off")
        if self.slideshow:
            self.close_fullscreen()     #ends the running show


    def _schedule_periodic(self):
        self._cancel_periodic_timer()
        print(f"Next periodic slide show in {self.periodic_ms // 60000} min")
        self.periodic_timer = self.root.after(self.periodic_ms, self._periodic_due)


    def _periodic_due(self):
        self.periodic_timer = None
        if not self.periodic:
            return
        if self.confirm_win is not None or self.slideshow or self.clip:
            #busy (a box is waiting for an answer, a show or Key 4's video runs): try again shortly
            self.periodic_timer = self.root.after(10 * 1000, self._periodic_due)
            return
        self.start_slideshow()


    def _cancel_periodic_timer(self):
        if self.periodic_timer is not None:
            self.root.after_cancel(self.periodic_timer)
            self.periodic_timer = None


    def _cancel_fs_timer(self):
        if self.fs_timer is not None:
            self.root.after_cancel(self.fs_timer)
            self.fs_timer = None


    def _fs_idle(self):
        self.fs_timer = None
        print(f"No command for {self.FS_IDLE_MS // 60000} min - closing full screen")
        self.close_fullscreen()


    def _video_position(self):
        #(time ms, paused) of the video being shown, or None
        if self.player is None or not self.video_playing:
            return None
        state = self.player.get_state()
        if state not in (vlc.State.Playing, vlc.State.Paused):
            return None
        return max(0, self.player.get_time()), state == vlc.State.Paused


    #----------------------------------------------------
    # video playback (python-vlc)
    #----------------------------------------------------
    def is_video(self, file_name):
        return file_name.lower().endswith(self.VIDEO_EXTS)


    def _canvas_message(self, text):
        self.disp_canvas.delete("all")
        #white on the black full screen canvas
        self.disp_canvas.create_text(10, 10, anchor=tk.NW, text=text, fill="white" if self.fs_win else "black")


    def _create_player(self):
        #one VLC instance and player for the app, made on the first video
        if vlc is None:
            return False
        if self.player is None:
            #--no-xlib: on Linux VLC must not use Xlib threads alongside Tk
            args = ["--no-xlib"] if sys.platform.startswith("linux") else []
            self.vlc_inst = vlc.Instance(*args)
            if self.vlc_inst is None:      #libvlc found but failed to start
                return False
            self.player = self.vlc_inst.media_player_new()
            #let mouse and keys go to Tk, not VLC (the double-click opens/closes full screen)
            self.player.video_set_mouse_input(False)
            self.player.video_set_key_input(False)
            #VLC events run on VLC's own threads - pass them to the Tk thread
            ev = self.player.event_manager()
            ev.event_attach(vlc.EventType.MediaPlayerEndReached, lambda e: self.root.after(0, self.video_ended))
            ev.event_attach(vlc.EventType.MediaPlayerEncounteredError, lambda e: self.root.after(0, self.video_error))
        return True


    def play_video(self, path, start_ms=0, paused=False):
        if not self._create_player():
            self._canvas_message("Video playback needs VLC and python-vlc")
            return
        #show the video frame where the canvas was
        self.disp_canvas.pack_forget()
        self.disp_video.pack(fill=tk.BOTH, expand=True)
        self.video_playing = True
        #the frame needs a real window before VLC can draw into it
        self.root.update_idletasks()
        wid = self.disp_video.winfo_id()
        if sys.platform == "win32":
            self.player.set_hwnd(wid)
        else:
            self.player.set_xwindow(wid)       #X11 (Raspberry Pi 3, Ubuntu on Xorg)
        media = self.vlc_inst.media_new(path)
        #continue where it was when moving to/from full screen
        if start_ms > 0 and not paused:
            media.add_option(f":start-time={start_ms / 1000:.3f}")
        self.player.set_media(media)
        self.player.play()
        self.video_gen += 1
        if paused:
            #VLC's ":start-paused" ignores ":start-time", and with ":start-time" get_time()
            #reads 0 while paused - so once it plays, jump with set_time() and pause
            self._pause_when_playing(self.video_gen, start_ms, 60)
        self.pause_btn.config(state=tk.NORMAL, text="Play" if paused else "Pause")


    def _pause_when_playing(self, gen, start_ms, tries):
        #gen: give up if another video was started meanwhile
        if gen != self.video_gen or not self.video_playing:
            return
        state = self.player.get_state()
        if state == vlc.State.Playing:
            #pause first, then seek while paused: a seek made while it starts playing can be
            #lost (get_time() already reports the new time, then pausing drops the seek)
            self.player.set_pause(1)
        elif state == vlc.State.Paused:
            if start_ms > 0:
                self.player.set_time(start_ms)      #shows the frame at start_ms
            return
        if tries > 0:
            self.root.after(50, self._pause_when_playing, gen, start_ms, tries - 1)


    def pause_video(self):
        if self.player is None or not self.video_playing:
            return
        state = self.player.get_state()
        if state in (vlc.State.Ended, vlc.State.Stopped, vlc.State.Error):
            #play again from the start
            self.player.stop()
            self.player.play()
            self.pause_btn.config(text="Pause")
        elif state == vlc.State.Paused:
            self.player.set_pause(0)
            self.pause_btn.config(text="Pause")
        else:
            self.player.set_pause(1)
            self.pause_btn.config(text="Play")


    def stop_video(self, show_canvas=True):
        #stop() also closes the file, so it can then be deleted on Windows.
        #Called whenever what is shown changes, so the time on the picture goes too
        self._cancel_clock()
        if self.player is not None:
            self.player.stop()
        if self.video_playing:
            self.disp_video.pack_forget()
            self.video_playing = False
        if show_canvas and not self.disp_canvas.winfo_manager():
            self.disp_canvas.pack(fill=tk.BOTH, expand=True)
        self.pause_btn.config(state=tk.DISABLED, text="Pause")


    def video_ended(self):
        #keep the video frame; the button plays it again
        if self.video_playing:
            self.pause_btn.config(text="Play")
            if self.slideshow and self.slide_is_video and not self.slide_paused:
                #not via _next_slide(): that is the timer's callback and forgets slide_timer
                #without cancelling it - a stray timer then cut the next pictures short
                self._show_slide(self.file_idx + 1)
            elif self.clip:
                print("Key 4: video ended")
                self.close_fullscreen()


    def video_error(self):
        if self.video_playing:
            self.stop_video()
            self._canvas_message("Can't play this video")
            if self.slideshow:
                self.slide_is_video = False
                self._start_slide_timer(self.SLIDE_ERROR_MS)
            elif self.clip:
                self.root.after(self.SLIDE_ERROR_MS, self._clip_error_done)


    def on_close(self):
        #only once (window close and Ctrl+C/kill can both get here)
        if self.closing:
            return
        self.closing = True
        self.ir.stop()
        self.buzzer.stop()
        self.periodic = False
        self._cancel_periodic_timer()
        #stop VLC before Tk destroys the window it draws into
        self._cancel_fs_timer()
        self._cancel_keep_on_top()
        self.stop_slideshow()
        self.stop_video()
        self._give_focus_back()
        if self.fs_win is not None:
            self.fs_win.destroy()
            self.fs_win = None
        if self.player is not None:
            self.player.release()
            self.vlc_inst.release()
            self.player = self.vlc_inst = None
        self.root.destroy()


    def start_stop_server(self):
        if not self.sockw.started():
            port = socketwork.parse_port(self.portStr.get())
            if port is None:
                self.show_error("Server error", "Port must be a number from 1 to 65535")
                return
            try:
                self.sockw.start(port)
            except OSError as e:
                self.show_error("Server error", str(e))
                return
            self.connect_btn.config(text="Stop")
            self.set_status(self.STATUS_DISCONNECTED, "0")
        else:
            self.sockw.stop()
            self.connect_btn.config(text="Start")
            self.set_status(self.STATUS_DISABLED, "0")



    def show_error(self, title, text):
        #no message boxes without a window
        if self.background:
            print(f"{title}: {text}")
        else:
            messagebox.showerror(title, text)


    def ipaddr_thread(self, tmout):
        while not self.exit:
            # Implement the IP address update logic here
            info = ipaddr.get_ipaddress()
            print(info)
            if 'eth0' in info:
                ETH_IP = info['eth0']['ip']
            else:
                ETH_IP = "N/A"
            if 'wlan0' in info:
                WIFI_IP = info['wlan0']['ip']
            else:
                WIFI_IP = "N/A"
            self.eth_ipaddr.config(text="ETH: "+ETH_IP)
            self.wifi_ipaddr.config(text="WIFI: "+WIFI_IP)
            tm.sleep(tmout)
        
    def run(self):
        #Ctrl+C or "kill" (no window to close in background mode): close cleanly
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda s, f: self.root.after(0, self.on_close))
        #Python runs signal handlers only between its own statements - wake it up regularly
        def tick():
            self.root.after(500, tick)
        tick()
        self.root.mainloop()


def port_arg(text):
    port = socketwork.parse_port(text)
    if port is None:
        raise argparse.ArgumentTypeError("must be a number from 1 to 65535")
    return port


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="sock_test server: keys, picture/video upload and display")
    parser.add_argument("-start", action="store_true", help="start the TCP server at once")
    parser.add_argument("-port", type=port_arg, help=f"TCP port (default {server_win.PORT})")
    parser.add_argument("-back", action="store_true",
                        help="with -start: no window, wait for TCP commands "
                             "(KEY_1 open full screen, UP first file, RIGHT/LEFT next/previous, "
                             "ENTER play/pause, KEY_5 delete, DOWN close, KEY_2 slide show, KEY_3 periodic slide show on/off, "
                             "KEY_4 random video from the Video Path (Options), KEY_6 exit (5, 3, 6 ask first); "
                             "with full screen closed the arrows and ENTER are pressed in the app that has the focus "
                             "(Linux: needs xdotool); "
                             "keyboard: arrows, Enter, F1-F6 = KEY_1-6)")
    return parser.parse_args(argv)


#main function
if __name__ == '__main__':
    args = parse_args()
    #-back only together with -start (without a server there would be no way to control it)
    if args.back and not args.start:
        print("-back ignored: it needs -start")
    background = args.back and args.start
    #open Gui
    mainWin=server_win(port=args.port, background=background)
    if args.start:
        mainWin.start_stop_server()
        if background and not mainWin.sockw.started():
            #nothing to wait for
            mainWin.on_close()
            sys.exit(1)
        if background:
            print(f"Running in background, waiting for TCP commands on port {mainWin.portStr.get()}")
    ip_thrd=thrd.Thread(target=mainWin.ipaddr_thread, args=(10,), daemon=True)
    ip_thrd.start()         
    mainWin.run()
    mainWin.exit = True
    ip_thrd.join()
    print("End")          