# sock_test review

Review of `sock_test/` (a Tkinter TCP client/server pair). Current as of 2026-12-04, branch `develop`, commit 5b93cd2 ("fix "receive_file_info""), plus the untracked `test_server_connection.py`. Replaces the 2026-11-21 review (at c1d7019) and the earlier passes of 2026-12-04.

**Status:** of the 15 bugs counted in the earlier passes (10 new, 5 left from the last review), 5 are fixed and 10 are still open. They are listed below as 9 entries: the accept-thread and close-window items are merged into bug 9. Since then (uncommitted): bug 3 is fixed (u32 packet numbers) and so is the client half of bug 1 (the sent file is closed). Other changes made along the way (received file not shown; Delete now removes the file from disk; the upload progress bar) are in the Fixed table. Plus 9 smaller improvements.

## What it does

Two small Tkinter apps (350x500 windows) that talk over one TCP connection:

- **Server (`server_app.py`):** shows the machine's Ethernet and Wi-Fi IPs (updated every 10 s), takes a port (8000 by default), and **Start** listens on all interfaces, one client at a time. A status line with an LED shows Disabled / Disconnected / Connected and the client IP.
  - **Keys tab:** labels laid out like a remote (Up/Left/Center/Right/Down, Key 1-5). Each key code received lights its label red for 300 ms.
  - **Fotos tab:** **Path** picks a folder (saved to `server.opt`, loaded again at start). **Next** shows the next file, **Delete** asks for confirmation and deletes it from disk. Files the client uploads are saved into this folder and shown when complete.
- **Client (`client_app.py`):** server IP and port, **Connect**.
  - **Keys tab:** buttons that send one key code per click.
  - **Fotos tab:** **Load** opens an image and shows it; **Send** uploads that file to the server; the progress bar under the buttons follows the upload.
- **`win_ipaddr.py`:** IPv4 address, netmask, gateway, MAC and Wi-Fi SSID of the Ethernet/Wi-Fi interfaces that are up, on Windows (ctypes) and Linux (`/sys`, ioctl, `iwgetid`/`iw`/`nmcli`). Despite the name it isn't Windows-only.

## Protocol

| Code | Direction | Layout | Meaning |
|---|---|---|---|
| 0x01-0x0F | client → server | 1 byte | Key: Up, Down, Left, Right, Enter, Key 1-5 (0x01-0x0A). 0x0B-0x0F (Key 6-0) are defined but have no button or label. |
| 0x20 `FILE_INFO` | client → server | cmd, size (u32 BE), name (exactly 80 bytes, NUL-padded) = 85 bytes | Start an upload |
| 0x21 `FILE_DATA_REQ` | server → client | cmd, packet no. (u32 BE), packet size (u16 BE) = 7 bytes | Ask for one block (1024 bytes) |
| 0x22 `FILE_DATA_ACK` | client → server | cmd, packet no. (u32 BE), length (u16 BE), data = 7 + length bytes | One block |
| 0x23 `FILE_END` | client → server | 1 byte | Whole file sent |
| 0x24 `FILE_CANCEL` | — | 1 byte | Defined, never sent or handled |

**Framing:** TCP is a byte stream, so `socketwork.split_messages()` keeps a receive buffer per connection and hands on only complete messages. The length comes from the command byte (and for `DATA_ACK`, from its length field). An unknown byte is dropped so the stream gets back in step.

**Transfer:** stop-and-wait. The server requests block N, the client answers, the server writes it and requests N+1, until the client's offset passes the file size and it sends `FILE_END`. A long name is shortened by the client to 80 bytes on a character boundary, keeping the extension (`FileTransfer._name_field`). The server keeps only the last part of the name (no folders), refuses empty, `.` and `..`, and appends `(1)`, `(2)`… if the name exists.

## Structure

- **`socketwork.py`:** command codes and message sizes, `split_messages()`, `parse_port()`, and the socket wrappers `ServerSock` and `ClientSock`. Each runs a worker thread; callbacks (`on_key_received`, `on_connect`, `on_disconnect`, `on_error`, `on_file_transfer`) run on that thread, and both apps pass them to the Tk main thread with `root.after(0, …)`.
- **`file_transfer.py`:** `FileTransfer(sock, path)` holds the transfer state. Client side: `send_file_info`, `receive_file_data_request`. Server side: `receive_file_info`, `receive_file_data`, `receive_file_end`, which calls `on_file_received(file_info)`; `file_info["path"]` is the path the file was really saved under. It calls `sendall` on the raw socket, not through `ClientSock.send`.
- **`server_app.py`:** creates a `FileTransfer` on connect with the current Fotos path and drops it on disconnect. A second thread (`ipaddr_thread`) refreshes the IP labels.
- **`client_app.py`:** creates a new `FileTransfer` on each **Send**.
- **`test_server_connection.py`** (untracked): one unit test of `server_win.on_connect`.

## Running

```bash
python3 sock_test/server_app.py     # press Start
python3 sock_test/client_app.py     # press Connect
```

Needs Pillow for the Fotos tabs. The test: `cd sock_test && python3 -m unittest test_server_connection` (it currently fails, see bug 5).

## Open bugs

1. **Files left open.**
   - Client: *fixed (uncommitted)* - the file is closed when `FILE_END` is sent. Still open: a transfer abandoned midway (new **Send** or disconnect) leaves its file open until the old `FileTransfer` is garbage-collected.
   - Server: on disconnect (`server_app.py:206`) `file_transf` is dropped with the half-written file still open, and a second `FILE_INFO` during a transfer opens a new file without closing the first. Close the file in both cases (and maybe delete the partial file).

2. **Transfer errors are not handled.**
   - `FileTransfer` calls `sendall` directly on the socket from Tk callbacks. If the connection drops, the exception escapes into Tk (a traceback on the console, no message box), and `ClientSock` doesn't notice the broken connection the way it does in `send()`.
   - The client is never told when the server gives up. If the server can't open the target file (for example the path is still the default "No path"), it prints an error and then still requests and discards every block. If it refuses the name (empty, `.` or `..`), it sends nothing and the client waits forever. This is what `FILE_CANCEL` is for.
   - The client ignores `FILE_END`/`FILE_CANCEL` and never shows that a transfer finished. The server doesn't check the received size before calling the upload complete.
   - An empty (0-byte) file is never saved: the server opens the output file only when the first data block arrives, and a 0-byte upload goes straight to `FILE_END`. Found while testing the progress bar.
   - `_send_file_data` (`file_transfer.py:100`) leaves `data`/`datasize` unset if the file isn't open, and uses `self.file_info.get` without a None check, so an unexpected `DATA_REQ` raises `NameError`/`AttributeError`.

3. ~~**Files over 64 MiB fail.**~~ Fixed (uncommitted), see the Fixed table. The u32 size field still limits files to 4 GiB.

4. **The IP thread updates Tk widgets from a worker thread** (`server_app.py:378-379`). Tkinter isn't thread-safe; on some builds this raises `RuntimeError: main thread is not in main loop`, especially while the window closes. On exit, `ip_thrd.join()` (`server_app.py:394`) waits for the 10 s `sleep`, so the process takes up to 10 s to quit. Keep `get_ipaddress()` in the thread (it can take seconds on Linux) but pass the result with `root.after(0, …)`, and wait on a `threading.Event` with `wait(tmout)` instead of `sleep` so exit is immediate. (Also: the locals `ETH_IP`/`WIFI_IP` hide the class constants of the same name, and an interface without an address shows as an empty "ETH: ".)

5. **The test fails.** `test_server_connection.py` passes a `SimpleNamespace` without `pathStr`, so `on_connect` raises `AttributeError`. It also expects `FileTransfer.role` and `file_transfer.SOCK_SERVER`, which don't exist. Either the test was written for a planned design or it is out of date: it needs `pathStr=Mock(get=Mock(return_value=…))`, and the `role` assertion should be dropped or implemented. The file is also untracked.

6. **The server keeps a stale path.** `FileTransfer` is created on connect with the Fotos path at that moment (`server_app.py:202`). If the path is changed while a client is connected, uploads still go to the old folder, and `on_file_received` (which lists the new folder) shows nothing. Read the path when `FILE_INFO` arrives.

7. **Race in `ClientSock.send()`** (`socketwork.py:239`): `self.sock` is checked, then used; the receive thread can set it to None in between, giving "'NoneType' object has no attribute 'sendall'". Take a local copy. *(open since c1d7019)*

8. **Connect blocks the GUI** (`socketwork.py:221`): `connect()` runs on the Tk thread, so an unreachable host freezes the window for up to ~20 s. *(open since c1d7019)*

9. **Accept thread problems** (`socketwork.py:150`): if `accept()` keeps failing with anything other than a timeout, it calls `on_error` in a tight loop; a timed-out `join` in `stop()` can leave an old accept thread running. Also, neither app sets a `WM_DELETE_WINDOW` handler, so sockets aren't stopped when the window closes. *(open since c1d7019)*

## Fixed

| Bug | Fix | Commit | Checked |
|---|---|---|---|
| Received files corrupted: `recv(1024)` cut each 1029-byte block, leaving 5 zero bytes per KiB and decoding the rest as commands | Larger read size, then message framing (`split_messages`) | 163cd40, 81d16d9 | 300 KB random file arrives byte-identical; the same stream fed 1 byte at a time, in random chunks and all at once gives the same messages |
| Key presses lost when several arrive in one `recv` (only `data[0]` was read) | Message framing | 81d16d9 | 200 of 200 key presses arrive during a 300 KB transfer (was 11-12) |
| A client could write files anywhere on the server (`../x`, absolute paths) | Keep only the last part of the received name; refuse empty, `.`, `..` | 5b93cd2 | `../escape.txt`, an absolute path, `..\..\win.txt` all land inside the folder; `..` is refused |
| Names over 80 bytes or with non-ASCII made `FILE_INFO` too long and could raise `UnicodeDecodeError` | `_name_field()` always sends exactly 80 bytes; server decodes with `errors="replace"` | 81d16d9 | Long ASCII and Greek names give 80-byte fields with the extension kept |
| Received file not shown; the first fix attempt showed file 0, because `os.listdir` order is arbitrary and the saved name can get a `(1)` suffix | `on_file_received` looks the file up by its real saved name (`file_info["path"]`) | d3ab8da | The same file sent twice shows `src.bin`, then `src(1).bin` |
| Delete asked "Are you sure…?" before any image was shown, then did nothing | Check first, then ask | uncommitted | No dialog before an image is shown |
| Delete removed the file only from the list, not from disk | `os.remove` after confirmation (the dialog names the file); an error is shown if it can't be deleted, a file already gone is just dropped from the list. `load_pil_image` now closes the image file, since an open file can't be deleted on Windows | uncommitted | File removed from disk and list, next file shown; "No" keeps it; no file handle left open after loading |
| Progress bar not wired up | `FileTransfer.on_progress(sent, total)` fires on the client after each block and at the end; `client_win.on_progress` sets the bar (0-100) | uncommitted | Over loopback: 5000 bytes gives 20.5, 41.0, 61.4, 81.9, 100; 1-byte and 1024-byte files reach 100; an empty file shows 100 |
| Files over 64 MiB failed: the u16 packet number made `struct.pack('>H')` raise at block 65536 | Packet number is a u32 in `DATA_REQ` and `DATA_ACK` (header 5 → 7 bytes, `FILE_HDR_LEN`); framing reads the length from the header's last 2 bytes | uncommitted | Block 70000 encodes, frames (followed by a key byte), decodes and is written at offset 70000×1024; 300 KB loopback transfer byte-identical |
| Client left the sent file open (locked on Windows until the next Send) | `_close_file()` on `FILE_END`, and before reopening at block 0 | uncommitted | After `FILE_END` `fd` is None and the source file can be deleted |

Also removed: the dead first copy of `load_next_image` in `server_app.py` (d3ab8da).

## Smaller improvements

- `filedialog.askopenfile` (`client_app.py:148`) leaves an open file handle; use `askopenfilename`. In the client `Image.open` is never closed either (fixed in the server).
- The folder list includes subfolders and non-image files (filter commented out in `update_path_info`, `server_app.py:277`). Now that clients can upload any file into this folder, it shows up more often.
- Images are stretched without keeping the aspect ratio; before the tab is drawn `winfo_width()` can be 1.
- `from tkinter import Image` is overwritten by `PIL.Image` in both apps; `global tkimg` would be clearer as `self.tkimg`.
- `on_key_received` (`server_app.py:166`) has ten near-identical branches; a `{code: label}` dict would replace them. Codes 0x0B-0x0F (Key 6-0) pass the range check but have no label. Repeat presses clear the highlight early because the earlier timer still fires.
- `on_file_transfer` in both apps prints `data[0]` before checking `not data`.
- Each block prints three or four console lines and goes through `root.after`; for large files the printing dominates. Gate the prints behind a debug flag.
- `win_ipaddr.py` looks correct (the ctypes layouts of `IP_ADAPTER_ADDRESSES`, `IP_ADAPTER_UNICAST_ADDRESS` and `WLAN_CONNECTION_ATTRIBUTES` match the Windows headers). Only the name is misleading; `ipaddr.py` or `netinfo.py` would fit better.
- There is no `.gitignore` in `sock_test/`, so `server.opt` (a local path) and `__pycache__/` show as untracked. Add `/server.opt` and `__pycache__/`.

## Suggested order

1. Close files and handle transfer errors and cancel (bugs 1, 2), and save empty files.
2. Thread-safe IP updates and a close-window handler (bugs 4, 9).
3. Fix the test (bug 5) and commit it, and add a headless loopback transfer test (as used for this review) that compares the received file with the source.
4. The rest: stale path (6) and the smaller items.
