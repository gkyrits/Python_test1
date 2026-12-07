
import os
import tkinter as tk
from tkinter import Image, ttk
from tkinter import filedialog
from tkinter import messagebox
import PIL.Image as Image
import PIL.ImageTk as ImageTk
import socketwork
import file_transfer as ft


class client_win:
    APP_TITLE = "Test Client"
    PORT = 8000
    IP = '127.0.0.1'

    def __init__(self):
        self.file_name = None
        self.file_transf = None
        self.root = tk.Tk()
        self.ipStr = tk.StringVar(value=self.IP)
        self.portStr = tk.StringVar(value=str(self.PORT))         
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
        tk.Label(topfrm, text="Server IP:").pack(side=tk.LEFT, padx=5, pady=5)
        self.ip_entry = tk.Entry(topfrm, textvariable=self.ipStr, width=15)
        self.ip_entry.pack(side=tk.LEFT, padx=5, pady=5)
        tk.Label(topfrm, text="Port:").pack(side=tk.LEFT, padx=5, pady=5)
        self.port_entry = tk.Entry(topfrm, textvariable=self.portStr, width=5)
        self.port_entry.pack(side=tk.LEFT, padx=5, pady=5)      
        topfrm.pack(side=tk.TOP, fill=tk.X, padx=5, pady=5)
        #middle frame for Notebook
        midfrm = tk.Frame(self.root, relief=tk.GROOVE, borderwidth=2)
        self.notebook = ttk.Notebook(midfrm)
        self.notebook.add(self.keys_tab(), text="Keys")
        self.notebook.add(self.foto_tab(), text="Fotos")        
        self.notebook.pack(fill=tk.BOTH, expand=True)
        midfrm.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=5)
        #botton frame for connect button
        botfrm = tk.Frame(self.root, relief=tk.GROOVE, borderwidth=2)
        self.connect_btn = tk.Button(botfrm, text="Connect", command=self.connect_server_click, height=1, width=10)
        self.connect_btn.pack(side=tk.RIGHT, padx=5, pady=5)
        #pack before midfrm: the packer shrinks the last-packed widget first,
        #so this keeps botfrm's height fixed and only the notebook resizes
        botfrm.pack(side=tk.BOTTOM, fill=tk.X, padx=5, pady=5, before=midfrm)
        #create client socket wrapper instance
        self.sockw = socketwork.ClientSock()
        #socket callbacks may run on the receive thread - marshal to the Tk main thread
        self.sockw.on_disconnect = lambda: self.root.after(0, self.on_disconnect)
        self.sockw.on_error = lambda e: self.root.after(0, self.on_error, e)
        self.sockw.on_file_transfer = lambda data: self.root.after(0, self.on_file_transfer, data)


    def keys_tab(self):
        #add a sample tab to the notebook
        tab1 = tk.Frame(self.notebook)
        bodyfrm = tk.Frame(tab1)
        arrowKeyFrm = tk.Frame(bodyfrm, relief=tk.SUNKEN, borderwidth=1, bg="#bbefb5")
        tk.Button(arrowKeyFrm, text="Up", command=lambda: self.key_press_click(socketwork.CMD_KEY_UP)).grid(row=0, column=1, sticky="nsew", padx=5, pady=5)
        tk.Button(arrowKeyFrm, text="Left", command=lambda: self.key_press_click(socketwork.CMD_KEY_LEFT)).grid(row=1, column=0, sticky="nsew", padx=5, pady=5)
        tk.Button(arrowKeyFrm, text="Center", command=lambda: self.key_press_click(socketwork.CMD_KEY_ENTER)).grid(row=1, column=1, sticky="nsew", padx=5, pady=5)        
        tk.Button(arrowKeyFrm, text="Right", command=lambda: self.key_press_click(socketwork.CMD_KEY_RIGHT)).grid(row=1, column=2, sticky="nsew", padx=5, pady=5)
        tk.Button(arrowKeyFrm, text="Down", command=lambda: self.key_press_click(socketwork.CMD_KEY_DOWN)).grid(row=2, column=1, sticky="nsew", padx=5, pady=5)
        for i in range(3):
            arrowKeyFrm.grid_rowconfigure(i, weight=1)
        for i in range(3):
            arrowKeyFrm.grid_columnconfigure(i, weight=1)
        arrowKeyFrm.pack(side=tk.TOP, expand=True, fill=tk.BOTH)
        optKeyFrm = tk.Frame(bodyfrm, relief=tk.SUNKEN, borderwidth=1, bg="#bbefb5")
        tk.Button(optKeyFrm, text="Key 1", command=lambda: self.key_press_click(socketwork.CMD_KEY_1)).pack(side=tk.LEFT, expand=True, padx=2, pady=4)
        tk.Button(optKeyFrm, text="Key 2", command=lambda: self.key_press_click(socketwork.CMD_KEY_2)).pack(side=tk.LEFT, expand=True, padx=2, pady=4)
        tk.Button(optKeyFrm, text="Key 3", command=lambda: self.key_press_click(socketwork.CMD_KEY_3)).pack(side=tk.LEFT, expand=True, padx=2, pady=4)
        tk.Button(optKeyFrm, text="Key 4", command=lambda: self.key_press_click(socketwork.CMD_KEY_4)).pack(side=tk.LEFT, expand=True, padx=2, pady=4)
        tk.Button(optKeyFrm, text="Key 5", command=lambda: self.key_press_click(socketwork.CMD_KEY_5)).pack(side=tk.LEFT, expand=True, padx=2, pady=4)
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
        tk.Button(btnFrm, text="Load", height=1, width=8, command=self.load_button_click).pack(side=tk.LEFT, padx=(0,5), pady=2)
        tk.Button(btnFrm, text="Send", height=1, width=8, command=self.send_button_click).pack(side=tk.LEFT, padx=(0,5), pady=2)
        btnFrm.pack(side=tk.TOP, fill=tk.X, padx=2, pady=(0, 2))
        #pack before the canvas so only the canvas changes height
        infoFrm.pack(side=tk.BOTTOM, fill=tk.X, padx=2, pady=2, before=self.canvas)
        self.progress = ttk.Progressbar(infoFrm, mode='determinate', maximum=100)
        self.progress.pack(side=tk.BOTTOM, fill=tk.X, padx=2, pady=(0, 2))
        frm.pack(fill=tk.BOTH, expand=True)
        self.canvas.bind("<Configure>", self.canvas_resize)
        return tab2


    def on_disconnect(self):
        print("Disconnected from server")
        self.connect_btn.config(text="Connect")


    def on_error(self, e):
        #show message box for error
        messagebox.showerror("Error", str(e))


    def on_file_transfer(self, data):
        print(f"File transfer data received. cmd: {data[0]}")
        if not data or self.file_transf==None:
            return
        if data[0] == socketwork.CMD_FILE_DATA_REQ:                  
            self.file_transf.receive_file_data_request(data)     


    def on_progress(self, sent, total):
        #an empty file is complete as soon as it starts
        self.progress["value"] = sent * 100 / total if total else 100


    def load_pil_image(self, image_name):
        try:
            img = Image.open(image_name)
            img = img.resize((self.canvas.winfo_width(), self.canvas.winfo_height()), resample = Image.BILINEAR)
            return img
        except Exception as e:
            print(f"Error loading image: {e}")
            return None


    def canvas_resize(self, event):
        if hasattr(self, "file_name") and self.file_name:
            img = self.load_pil_image(self.file_name)
            if img:
                global tkimg
                tkimg = ImageTk.PhotoImage(img)
                self.canvas.delete("all")
                self.canvas.create_image(0, 0, anchor=tk.NW, image=tkimg)


    def get_file_info(self, file_name):
        filesize = os.path.getsize(file_name)
        file_info = f"{file_name}   Size:{filesize}"
        print(f"Selected: {file_name}")     
        self.image_label.config(text=file_info)
        

    def load_button_click(self):
        # Implement the functionality for the Load button here
        file_path = filedialog.askopenfile( title="Open File",
                filetypes=[("Images", "*.png *.jpg *.jpeg"), ("All files", "*.*")] )
        if file_path:
            global tkimg
            #a new file - the bar belongs to the previous upload
            self.progress["value"] = 0
            self.file_name = file_path.name
            self.get_file_info(self.file_name)
            self.canvas.delete("all")
            #self.img = tk.PhotoImage(file=file_path.name)
            img = self.load_pil_image(self.file_name)
            if img is None:                
                self.canvas.create_text(10, 10, anchor=tk.NW, text="No Supported Image File")
                return
            tkimg = ImageTk.PhotoImage(img)
            self.canvas.create_image(0, 0, anchor=tk.NW, image=tkimg)


    def send_button_click(self):
        if self.sockw.started() and self.file_name!=None and os.path.exists(self.file_name):
            self.file_transf = ft.FileTransfer(self.sockw.get_sock())
            #runs on the Tk thread (data requests arrive through root.after), so it can set the bar directly
            self.file_transf.on_progress = self.on_progress
            self.progress["value"] = 0
            self.file_transf.send_file_info(self.file_name)
        else:
            if not self.sockw.started():
                messagebox.showerror("Error", "Not connected to server")
            else:
                messagebox.showerror("Error", "No valid file selected")


    def connect_server_click(self):
        if not self.sockw.started():
            host = self.ipStr.get().strip()
            port = socketwork.parse_port(self.portStr.get())
            if port is None:
                messagebox.showerror("Error", "Port must be a number from 1 to 65535")
                return
            if self.sockw.connect(host, port):
                self.connect_btn.config(text="Disconnect")
        else:
            self.sockw.close()
            self.connect_btn.config(text="Connect")


    def key_press_click(self, key_code):
        if self.sockw.started():
            #on failure send() closes the socket and on_disconnect resets the button
            if not self.sockw.send(bytes([key_code])):
                print("Failed to send key press")


    def run(self):
        self.root.mainloop()

#main function
if __name__ == '__main__':
    #open Gui
    mainWin=client_win()
    #...
    mainWin.run()
    print("End")          