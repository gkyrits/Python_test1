import socketwork
import struct

class FileTransfer:
    def __init__(self,sockw):
        self.sock = sockw
        self.file_info = None

    def send_file_info(self, file_path):
        import os
        self.file_info = {"name": os.path.basename(file_path), "size": os.path.getsize(file_path)}
        fname = self.file_info.get("name")
        fsize = self.file_info.get("size")
        print(f"Sending file info: {self.file_info}")
        if self.sock:
            #contruct a packed buffer consist of 1byte command + 4byte filesize (big-endian) + 80bytes filename
            buffer = socketwork.CMD_FILE_INFO.to_bytes(1, 'big') + struct.pack('>I', fsize) + fname.encode().ljust(80, b'\0')
            self.sock.sendall(buffer)
