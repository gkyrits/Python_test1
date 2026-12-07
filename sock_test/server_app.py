
import os
import json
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
    STATUS_DISABLED = "Disabled"
    STATUS_CONNECTED = "Connected"
    STATUS_DISCONNECTED = "Disconnected"
    exit = False

    def __init__(self):
        self.file_transf = None
        self.path_files = []
        self.file_idx = -1
        #initialize Form
        self.root = tk.Tk()        
        self.portStr = tk.StringVar(value=str(self.PORT))
        self.pathStr = tk.StringVar(value="No path")
        default_packet = ft.FileTransfer.PACKET_SIZE if ft.FileTransfer.PACKET_SIZE in self.PACKET_SIZES else self.PACKET_SIZES[0]
        self.packetStr = tk.StringVar(value=str(default_packet))
        self.root.title(self.APP_TITLE)
        self.root.geometry("350x500+20+50")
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
        #load options from file
        self.load_options()
        self.sockw = socketwork.ServerSock()
        #socket callback runs on a worker thread - marshal to the Tk main thread
        self.sockw.on_key_received = lambda key_code: self.root.after(0, self.on_key_received, key_code)
        self.sockw.on_connect = lambda client_ip: self.root.after(0, self.on_connect, client_ip)
        self.sockw.on_disconnect = lambda: self.root.after(0, self.on_disconnect)
        self.sockw.on_file_transfer = lambda data: self.root.after(0, self.on_file_transfer, data)
        self.sockw.on_error = lambda e: self.root.after(0, self.on_error, e)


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
        frm.pack(fill=tk.BOTH, expand=True)
        self.canvas.bind("<Configure>", self.canvas_resize)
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


    def on_key_received(self, key_code):
        print(f"Key received: {key_code}")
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
        self.update_path_info()
        #show the received file - look it up by name, os.listdir() order is arbitrary
        name = os.path.basename(file_info.get("path", file_info["name"]))
        if name in self.path_files:
            self.show_image(self.path_files.index(name))
        


    def load_pil_image(self, image_name):
        try:
            #"with" closes the file - an open file can't be deleted on Windows
            with Image.open(image_name) as img:
                return img.resize((self.canvas.winfo_width(), self.canvas.winfo_height()), resample = Image.BILINEAR)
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
        file_path = os.path.join(self.pathStr.get(), file_name)
        #confirm deletion
        if not messagebox.askyesno("Confirm Delete", f"Delete {file_name} from disk?"):
            return
        try:
            os.remove(file_path)
        except FileNotFoundError:
            pass    #already gone - just drop it from the list
        except OSError as e:
            messagebox.showerror("Delete error", f"Can't delete {file_name}:\n{e}")
            return
        del self.path_files[self.file_idx]
        if self.file_idx >= len(self.path_files):
            self.file_idx = 0
        if self.path_files:
            #the next file has moved into the current slot - show it
            self.show_image(self.file_idx)
        else:
            self.file_idx = -1
            self.canvas.delete("all")
            self.files_lbl.config(text="No file selected")
            self.image_label.config(text="No image")


    def update_path_info(self):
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
        #JSON: {"path": "...", "packet_size": 1024}
        options = {"packet_size": int(self.packetStr.get())}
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


    def load_next_image(self):
        if not self.path_files:
            return
        #file_idx is -1 before the first image is shown, so the first Next shows file 0
        self.show_image((self.file_idx + 1) % len(self.path_files))


    def show_image(self, idx):
        self.file_idx = idx
        self.files_lbl.config(text=f"{self.file_idx + 1} of {len(self.path_files)} files")
        self.file_name = os.path.join(self.pathStr.get(), self.path_files[self.file_idx])
        self.get_file_info(self.file_name)
        self.canvas.delete("all")
        img = self.load_pil_image(self.file_name)
        if img is None:
            self.canvas.create_text(10, 10, anchor=tk.NW, text="No Supported Image File")
            return
        global tkimg
        tkimg = ImageTk.PhotoImage(img)
        self.canvas.create_image(0, 0, anchor=tk.NW, image=tkimg)


    def canvas_resize(self, event):
        print(f"Canvas resized to {event.width}x{event.height}")
        self.show_image(self.file_idx)


    def start_stop_server(self):
        if not self.sockw.started():
            port = socketwork.parse_port(self.portStr.get())
            if port is None:
                messagebox.showerror("Server error", "Port must be a number from 1 to 65535")
                return
            try:
                self.sockw.start(port)
            except OSError as e:
                messagebox.showerror("Server error", str(e))
                return
            self.connect_btn.config(text="Stop")
            self.set_status(self.STATUS_DISCONNECTED, "0")
        else:
            self.sockw.stop()
            self.connect_btn.config(text="Start")
            self.set_status(self.STATUS_DISABLED, "0")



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
        self.root.mainloop()


#main function
if __name__ == '__main__':
    #open Gui
    mainWin=server_win()
    ip_thrd=thrd.Thread(target=mainWin.ipaddr_thread, args=(10,), daemon=True)
    ip_thrd.start()         
    mainWin.run()
    mainWin.exit = True
    ip_thrd.join()
    print("End")          