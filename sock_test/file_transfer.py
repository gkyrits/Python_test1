import os
import struct
import socketwork


class FileTransfer:
    PACKET_SIZE = 8192

    def __init__(self,sockw,path=""):
        self.sock = sockw
        self.path = path
        self.file_info = None
        self.fd = None
        self.packet_number = 0
        self.packet_size = self.PACKET_SIZE
        self.on_file_received = None
        #client side: on_progress(sent_bytes, total_bytes) after each block and at the end
        self.on_progress = None


    #client side: send file info to the server
    def send_file_info(self, file_path):
        self.path = os.path.dirname(file_path)
        self.file_info = {"name": os.path.basename(file_path), "size": os.path.getsize(file_path)}
        fname = self.file_info.get("name")
        fsize = self.file_info.get("size")
        print(f"Sending file info: {self.file_info}")
        if self.sock:
            #contruct a packed buffer consist of 1byte command + 4byte filesize (big-endian) + 80bytes filename
            buffer = socketwork.CMD_FILE_INFO.to_bytes(1, 'big') + struct.pack('>I', fsize) + self._name_field(fname)
            self.sock.sendall(buffer)


    @staticmethod
    def _name_field(fname):
        #the receiver splits messages by length, so the name must be exactly FILE_NAME_LEN bytes:
        #shorten a long name (keeping the extension, never cutting a UTF-8 character) and pad with NULs
        maxlen = socketwork.FILE_NAME_LEN
        base, ext = os.path.splitext(fname)
        if len(ext.encode()) > maxlen // 2:
            base, ext = fname, ""
        while len((base + ext).encode()) > maxlen:
            base = base[:-1]
        return (base + ext).encode().ljust(maxlen, b'\0')


    #server side: receive file info from the client
    def receive_file_info(self, data):
        if data[0] != socketwork.CMD_FILE_INFO:
            print("Invalid file info command")
            return
        if len(data) < socketwork.FILE_INFO_LEN:
            print("Invalid file info received")
            return
        fsize = struct.unpack('>I', data[1:5])[0]
        fname = data[5:socketwork.FILE_INFO_LEN].rstrip(b'\0').decode(errors="replace")
        #the name comes from the network - keep only the last part, so "../x" or "/etc/x"
        #can't write outside self.path (both separators, the client may be on Windows)
        fname = os.path.basename(fname.replace("\\", "/"))
        if fname in ("", ".", ".."):
            print("Invalid file name received")
            return
        self.file_info = {"name": fname, "size": fsize}
        print(f"Received file info: {self.file_info}")
        self.packet_number = 0
        #take the current PACKET_SIZE (it can be changed between files); it stays fixed
        #for the whole file, since each block is written at packet_number * packet_size
        self.packet_size = self.PACKET_SIZE
        self._send_file_data_request()


    #server side: send file data request to the client
    def _send_file_data_request(self):
        if self.sock:
            #construct a packed buffer consist of 1byte command + 4byte packet number (big-endian) + 2byte packet size (big-endian)
            buffer = socketwork.CMD_FILE_DATA_REQ.to_bytes(1, 'big') + struct.pack('>IH', self.packet_number, self.packet_size)
            self.sock.sendall(buffer)
            print(f"Sent file data request: packet_number={self.packet_number}, packet_size={self.packet_size}")


    #client side: receive file data from the server
    def receive_file_data_request(self, data):
        if data[0] != socketwork.CMD_FILE_DATA_REQ:
            print("Invalid file data request command")
            return
        if len(data) < socketwork.FILE_HDR_LEN:
            print("Invalid file data request received")
            return
        self.packet_number, self.packet_size = struct.unpack('>IH', data[1:socketwork.FILE_HDR_LEN])
        print(f"Received file data request: packet_number={self.packet_number}, packet_size={self.packet_size}")        
        if self.packet_number==0:
            #open file
            if self.file_info:
                file_path = os.path.join(self.path, self.file_info.get("name"))
                self._close_file()      #a restarted transfer - don't leak the old handle
                try:
                    self.fd = open(file_path, "rb")
                except Exception as e:
                    print(f"Failed to open file {file_path}: {e}")
                    return
        self._send_file_data()


    #client side: send file data to the server
    def _send_file_data(self):
        if self.packet_number * self.packet_size >= self.file_info.get("size", 0):
            self._send_file_end()
            return
        if self.fd:
            try:
                self.fd.seek(self.packet_number * self.packet_size)
                data = self.fd.read(self.packet_size)
                datasize = len(data)
            except Exception as e:
                print(f"Failed to read file data: {e}")
                return
        if self.sock:
            #construct a packed buffer consist of 1byte command + 4byte packet number (big-endian) + 2byte packet size (big-endian) + file data (padded to datasize)
            buffer = socketwork.CMD_FILE_DATA_ACK.to_bytes(1, 'big') + struct.pack('>IH', self.packet_number, datasize) + data.ljust(datasize, b'\0')
            self.sock.sendall(buffer)
            print(f"Sent file data: packet_number={self.packet_number}, packet_size={datasize}")
            if self.on_progress:
                self.on_progress(self.packet_number * self.packet_size + datasize, self.file_info.get("size", 0))


    def _close_file(self):
        if self.fd:
            try:
                self.fd.close()
            except OSError as e:
                print(f"Failed to close file: {e}")
            self.fd = None


    #client side: send end of file
    def _send_file_end(self):
        #all data sent - close the file so it isn't left locked (Windows) until the next Send
        self._close_file()
        if self.sock:
            buffer = socketwork.CMD_FILE_END.to_bytes(1, 'big')
            self.sock.sendall(buffer)
            print("Sent file end command")
            if self.on_progress and self.file_info:
                size = self.file_info.get("size", 0)
                self.on_progress(size, size)


    #server side: open file for writing
    def _open_file_for_writing(self):
        if self.file_info:
            file_path = os.path.join(self.path, self.file_info.get("name"))
            #check if file exists, if not create it, if exist add a (1), (2), etc. in the filename
            base, ext = os.path.splitext(file_path)
            counter = 1
            while os.path.exists(file_path):
                file_path = f"{base}({counter}){ext}"
                counter += 1
            try:
                print(f"Opening file for writing: {file_path}")
                self.fd = open(file_path, "w+b")
                #the saved name can differ from the sent one - (1), (2).. suffix
                self.file_info["path"] = file_path
            except Exception as e:
                print(f"Failed to open file {file_path}: {e}")
                return


    #server side: receive file data from the client
    def receive_file_data(self, data):
        if data[0] != socketwork.CMD_FILE_DATA_ACK:
            print("Invalid file data command")
            return
        hdr = socketwork.FILE_HDR_LEN
        if len(data) < hdr:
            print("Invalid file data received")
            return
        self.packet_number, datasize = struct.unpack('>IH', data[1:hdr])
        file_data = data[hdr:hdr+datasize]
        print(f"Received file data: packet_number={self.packet_number}, packet_size={datasize}")
        if self.packet_number==0:
            self._open_file_for_writing()
        if self.fd:
            try:
                self.fd.seek(self.packet_number * self.packet_size)
                self.fd.write(file_data)
            except Exception as e:
                print(f"Failed to write file {self.file_info.get('name')}: {e}")
                return
        self.packet_number += 1
        self._send_file_data_request()


    #server side: handle file end command from the client
    def receive_file_end(self, data):
        if data[0] != socketwork.CMD_FILE_END:
            print("Invalid file end command")
            return
        print("Received file end command")
        if self.fd:
            try:
                self.fd.close()
                self.fd = None
                if self.on_file_received:
                    self.on_file_received(self.file_info)
            except Exception as e:
                print(f"Failed to close file {self.file_info.get('name')}: {e}")
        self.file_info = None