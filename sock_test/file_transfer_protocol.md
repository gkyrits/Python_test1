# sock_test file transfer protocol - client side

Specification for writing a new client for the `sock_test` server (`server_app.py`) on another platform. It describes what the client sends and receives, byte by byte. Written 2026-12-05 from the code on branch `develop` including the u32 packet-number change (see [Compatibility](#compatibility)).

## 1. Connection

| Item | Value |
|---|---|
| Transport | TCP over IPv4 |
| Server port | 8000 by default (set in the server window) |
| Clients | One at a time. A second client's connect succeeds but is not served until the first disconnects. |
| Handshake | None. After `connect()` the client may send at once. |
| Byte order | Big-endian (network order) for all multi-byte numbers |
| Text | File names in UTF-8 |
| Closing | Close the socket. There is no goodbye message. |

The server never starts a conversation: it only answers a client's file upload.

## 2. Messages

Every message starts with a 1-byte command. Its length is fixed by the command (for `FILE_DATA_ACK`, by its length field). There are no separators or checksums; TCP provides ordering and integrity.

### Client → server

| Cmd | Name | Total size | Layout |
|---|---|---|---|
| 0x01-0x0F | KEY | 1 | `cmd` |
| 0x20 | FILE_INFO | 85 | `cmd` · `size` u32 · `name` 80 bytes |
| 0x22 | FILE_DATA_ACK | 7 + `length` | `cmd` · `packet` u32 · `length` u16 · `data` |
| 0x23 | FILE_END | 1 | `cmd` |
| 0x24 | FILE_CANCEL | 1 | reserved - do not send (the server ignores it) |

### Server → client

| Cmd | Name | Total size | Layout |
|---|---|---|---|
| 0x21 | FILE_DATA_REQ | 7 | `cmd` · `packet` u32 · `packet_size` u16 |

That is the only message the server sends.

### Field details

**KEY (0x01-0x0F)** - one byte per key press:

| Code | Key | Code | Key |
|---|---|---|---|
| 0x01 | Up | 0x06 | Key 1 |
| 0x02 | Down | 0x07 | Key 2 |
| 0x03 | Left | 0x08 | Key 3 |
| 0x04 | Right | 0x09 | Key 4 |
| 0x05 | Center (Enter) | 0x0A | Key 5 |

| 0x0B | Key 6 | | |

0x0C-0x0F (Key 7, 8, 9, 0) are defined but the server ignores them.

The keys control the server's full screen picture/video view. In a server started with `-start -back` (no window) they are the only control; in the windowed server they work the same way:

| Key | Action |
|---|---|
| Key 1 | Open full screen (current file, or the first one); ends a slide show. While the periodic slide show is on, it first asks "Periodic off? 1 = yes" (see Key 3) |
| Up | Show the first file |
| Right / Left | Next / previous file |
| Center (Enter) | Play/Pause a video; in a slide show, also holds a picture |
| Key 5 | Delete the file shown: a small "Delete?" box opens in the screen centre. Key 5 again deletes it from the server's disk and shows the next file; any other key cancels (that key does nothing else). While asking, a video or slide show is held |
| Down | Close full screen (ends a slide show) |
| Key 2 | Slide show: open full screen and show every file in turn (pictures 10 s each by default, videos play to their end), then close full screen. While the periodic slide show is on, it first asks "Periodic off? 2 = yes" (see Key 3) |
| Key 3 | Periodic slide show on/off, after a small "Periodic on?" / "Periodic off?" box (Key 3 again = yes, any other key = no; full screen open or closed). On: a slide show runs now, and again 5 minutes (by default) after each show ends, until it is turned off. Every Up, Down, Left, Right or Enter received while full screen is closed restarts the 5 minutes. Off: a running show ends and full screen closes. Key 1 or Key 2 while it is on also asks "Periodic off?", answered by the same key again; yes turns it off and then does that key's job |
| Key 4 | Play one video from the server's Video Path (set in Options) in full screen, chosen at random when there are several, then close full screen. Ignored during a slide show, and when no Video Path is set or it has no videos. Right / Left / Up during it go to the normal files and full screen stays open; Down closes it; Enter pauses it |
| Key 6 | Exit the server app: a small "Exit?" box opens in the screen centre (only while full screen is open). Key 6 again exits; any other key cancels (that key does nothing else). A video or slide show is held while asking |

Key 5 and Key 6 are ignored while full screen is closed (in background mode, send Key 1 first to exit). Up, Down, Left, Right and Enter do nothing in the windowed server then, but in background mode the server presses them as keyboard keys in the app that has the keyboard focus on its screen (such as raspi_play). The Down that closes full screen, and a key that answers a box, are not passed on. In a slide show, Right after the last file ends it, and Key 2 starts it again from the first file. An uploaded file opens full screen and is shown, and it ends a slide show. Full screen closes after 5 minutes without a command, except during a slide show. While a Delete or Exit box is open, the next key only answers it: Key 6 on the Delete box cancels the delete, and Key 5 on the Exit box cancels the exit. The picture time and the periodic wait are set in the server's Options (Actions > Options). In background mode F1-F6 also work from the keyboard whichever app has the focus (on Linux with python3-xlib, see install.md). In the windowed server the keyboard works like these keys too (arrows, Enter, F1-F6 = Key 1-6), and the Actions menu has Full Screen (Key 1), Slide Show (Key 2), Periodic Slide Show (Key 3) and Video Show (Key 4).

**FILE_INFO (0x20)** - starts an upload.

| Offset | Size | Field | Notes |
|---|---|---|---|
| 0 | 1 | cmd | 0x20 |
| 1 | 4 | size | File size in bytes, u32 (max 4 294 967 295) |
| 5 | 80 | name | File name, UTF-8, padded with 0x00 to exactly 80 bytes |

Name rules:
- Send the file name only, no folders. The server keeps only the part after the last `/` or `\` anyway.
- The field must be exactly 80 bytes. If the UTF-8 name is longer, shorten it so that it fits; the reference client removes characters from the end of the base name (never splitting a UTF-8 character) and keeps the extension.
- An empty name, `.` or `..` is refused (see [Errors](#6-errors-and-limits)).
- If a file of that name exists on the server, it saves the new one as `name(1).ext`, `name(2).ext`, …

**FILE_DATA_REQ (0x21)** - the server asks for one block.

| Offset | Size | Field | Notes |
|---|---|---|---|
| 0 | 1 | cmd | 0x21 |
| 1 | 4 | packet | Block number, u32, starting at 0 |
| 5 | 2 | packet_size | Block size in bytes, u16. Set in the server window (Packet: 1024, 2048, 4096 or 8192); it stays the same for the whole file but can differ between files. The examples below use 1024. |

The block starts at byte `offset = packet × packet_size` of the file. Always use the `packet_size` from the request, not a constant: the server writes each block at `packet × packet_size`.

**FILE_DATA_ACK (0x22)** - the client's answer: one block of data.

| Offset | Size | Field | Notes |
|---|---|---|---|
| 0 | 1 | cmd | 0x22 |
| 1 | 4 | packet | The `packet` from the request, echoed |
| 5 | 2 | length | Number of data bytes that follow, u16 (1 … `packet_size`) |
| 7 | length | data | File bytes from `offset` |

`length` is `packet_size`, except for the last block, which is shorter: `min(packet_size, size − offset)`.

**FILE_END (0x23)** - one byte, sent instead of a `FILE_DATA_ACK` when the request's `offset` is at or past the end of the file (`offset ≥ size`). It tells the server the file is complete; the server closes and saves it. The server does not answer.

## 3. Upload sequence

The server drives the transfer (stop-and-wait): the client sends one block per request and never sends data unasked.

```
Client                                   Server
  |  FILE_INFO(size, name)  ------------->  |
  |  <------------  FILE_DATA_REQ(0, 1024)  |
  |  FILE_DATA_ACK(0, 1024, data)  ------>  |
  |  <------------  FILE_DATA_REQ(1, 1024)  |
  |  FILE_DATA_ACK(1, len, data)  ------->  |
  |              ...                        |
  |  <------------  FILE_DATA_REQ(n, 1024)  |   n × 1024 ≥ size
  |  FILE_END  -------------------------->  |   file saved
```

Client steps:

1. Open the file and read its size. Send `FILE_INFO`.
2. Wait for a `FILE_DATA_REQ`. For each one:
   - `offset = packet × packet_size`
   - if `offset ≥ size`: send `FILE_END`, close the file, the upload is done.
   - else read `min(packet_size, size − offset)` bytes at `offset` and send `FILE_DATA_ACK(packet, length, data)`.
   - Progress: `offset + length` of `size` bytes sent.
3. If no `FILE_DATA_REQ` arrives for a while (10 s is a reasonable limit), treat the upload as failed (see [Errors](#6-errors-and-limits)).

Upload one file at a time: wait until `FILE_END` is sent before the next `FILE_INFO`.

### Example

A 2500-byte file `a.jpg` (2500 = 0x09C4; last block 2500 − 2048 = 452 = 0x01C4 bytes):

```
C→S  20 00 00 09 C4 61 2E 6A 70 67 00 00 … 00        FILE_INFO, 85 bytes (75 padding 00s)
S→C  21 00 00 00 00 04 00                           FILE_DATA_REQ packet 0, size 1024
C→S  22 00 00 00 00 04 00 <1024 bytes, offset 0>    FILE_DATA_ACK
S→C  21 00 00 00 01 04 00                           packet 1
C→S  22 00 00 00 01 04 00 <1024 bytes, offset 1024>
S→C  21 00 00 00 02 04 00                           packet 2
C→S  22 00 00 00 02 01 C4 <452 bytes, offset 2048>  last, shorter block
S→C  21 00 00 00 03 04 00                           packet 3: 3072 ≥ 2500
C→S  23                                             FILE_END
```

## 4. Receiving (framing)

TCP is a byte stream: one read can return part of a message, or several messages. The client must buffer what it reads and handle only complete messages:

```
buffer += bytes read from the socket
while buffer is not empty:
    if buffer[0] == 0x21:
        if len(buffer) < 7: wait for more bytes
        handle FILE_DATA_REQ(buffer[0:7]); remove 7 bytes
    else:
        remove 1 byte (unknown - resync)
```

Sending: write each message whole (a `sendall` / loop until every byte is written). Never let two threads write at the same time, so that messages are not mixed.

## 5. Keys during an upload

Key bytes may be sent at any time, also during an upload, as long as they go **between** messages, never inside one. The server's framing separates them.

## 6. Errors and limits

The server sends no error messages. What the client sees in each case:

| Situation | Server behaviour | What the client sees |
|---|---|---|
| Name empty, `.` or `..` after removing folders | Ignores the `FILE_INFO` | No `FILE_DATA_REQ` - use the timeout |
| Server has no valid save folder | Requests and discards every block | A normal upload, but the file is not saved |
| File size 0 | Requests packet 0, gets `FILE_END`, saves nothing | A normal (instant) upload, but no file is created |
| Client disconnects during an upload | Leaves a partial file under the real name | - |
| `FILE_INFO` during an upload | Starts a new upload; the old file stays partial | - |
| Bytes that are not a known command | Dropped one by one | - |

Limits: file size up to 4 GiB − 1 (u32), block number u32, block data at most `packet_size` (u16).

`FILE_CANCEL` (0x24) is reserved; the server doesn't act on it yet. The client can't abort an upload except by disconnecting.

## 7. Compatibility

There is no version field. The packet number in `FILE_DATA_REQ` and `FILE_DATA_ACK` was changed from 2 to 4 bytes (headers from 5 to 7 bytes) to allow files over 64 MiB. A client built from this spec works only with a server that has that change; check that the server's `socketwork.FILE_HDR_LEN` is 7.

## 8. Reference

Python client in this folder: `file_transfer.py` (`FileTransfer.send_file_info`, `receive_file_data_request`), `socketwork.py` (`ClientSock`, `split_messages`, command codes), `client_app.py` (buttons and progress bar).


======================================================================

1. send CMD_FILE_INFO (0x20), 85 bytes:
   1 byte 'command' + 4 bytes 'filesize' (big-endian) + 80 bytes 'filename'
   'command'  is CMD_FILE_INFO
   'filesize' is the size of the file to send
   'filename' is the file name only (no folders), UTF-8, padded with 0x00 to exactly 80 bytes
              (shorten a longer name without cutting a UTF-8 character)

2. receive CMD_FILE_DATA_REQ (0x21), 7 bytes:
   1 byte 'command' + 4 bytes 'packet_number' (big-endian) + 2 bytes 'packet_size' (big-endian)
   'command'       is CMD_FILE_DATA_REQ
   'packet_number' starts at 0 and increases by 1 with each request
   'packet_size'   is the maximum data size for the response
   The requested data starts at offset = packet_number * packet_size in the file.
   Response must be CMD_FILE_DATA_ACK with the file data, or CMD_FILE_END at the end of the file.

3. send CMD_FILE_DATA_ACK (0x22), 7 + data_length bytes:
   1 byte 'command' + 4 bytes 'packet_number' (big-endian) + 2 bytes 'data_length' (big-endian) + file data
   Send this after receiving CMD_FILE_DATA_REQ, when offset < filesize.
   'command'       is CMD_FILE_DATA_ACK
   'packet_number' must be the same as in CMD_FILE_DATA_REQ
   'data_length'   is the number of data bytes that follow:
                   min(packet_size, filesize - offset), so only the last block is shorter
   file data       exactly 'data_length' bytes read from offset (no padding)

4. send CMD_FILE_END (0x23), 1 byte:
   1 byte 'command'
   Send this after receiving CMD_FILE_DATA_REQ when offset >= filesize (no more data to send),
   then close the file. The server saves the file and sends no reply.
   'command' is CMD_FILE_END




   