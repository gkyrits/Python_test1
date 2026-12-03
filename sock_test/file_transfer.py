import os
import struct
import socketwork


SOCK_CLIENT = 1
SOCK_SERVER = 2

class FileTransfer:
    def __init__(self,sockw,role):
        self.sock = sockw
        self.role = role
        self.file_info = None

    def send_file_info(self, file_path):        
        self.file_info = {"name": os.path.basename(file_path), "size": os.path.getsize(file_path)}
        fname = self.file_info.get("name")
        fsize = self.file_info.get("size")
        print(f"Sending file info: {self.file_info}")
        if self.sock:
            #contruct a packed buffer consist of 1byte command + 4byte filesize (big-endian) + 80bytes filename
            buffer = socketwork.CMD_FILE_INFO.to_bytes(1, 'big') + struct.pack('>I', fsize) + fname.encode().ljust(80, b'\0')
            self.sock.sendall(buffer)


    def receive_file_info(self, data):
        if data[0] != socketwork.CMD_FILE_INFO:
            print("Invalid file info command")
            return
        if len(data) < 85:
            print("Invalid file info received")
            return
        fsize = struct.unpack('>I', data[1:5])[0]
        fname = data[5:85].rstrip(b'\0').decode()
        self.file_info = {"name": fname, "size": fsize}
        print(f"Received file info: {self.file_info}")