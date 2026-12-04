# sock_test review

Review of `sock_test/` (a Tkinter TCP client/server pair). Written 2026-12-04 on branch `develop` at commit 9c99e4b ("file transfer commands"), plus the uncommitted `test_server_connection.py`. Replaces the 2026-11-21 review (at c1d7019).

**Update (2026-12-04, second pass):** the only code change since the first pass is uncommitted: `socketwork.py` now reads with `recv(RX_BUFF_SIZE)` (1050) instead of `recv(1024)`. With it, transfers over loopback arrive intact (a 300 KB random file came through byte-identical). That fixes the visible symptom of bug 1, but not its cause; see bugs 1 and 2. Everything else below is unchanged.

**Update (2026-12-04, third pass):** the buffer change is now committed as 163cd40 ("fix receive buffer"). On top of it, now committed as d3ab8da ("fix transfer files"):
- `server_app.py`: the dead first copy of `load_next_image` is removed.
- `server_app.py` + `file_transfer.py`: after a completed upload the server reloads the folder list and shows the received file (`on_file_received`). `FileTransfer` stores the real saved path in `file_info["path"]`, so a file saved as `name(1).ext` is found too. Checked headless: the same file sent twice was shown as `src.bin`, then `src(1).bin`.

Rerun at this pass: a 300 KB loopback transfer arrives byte-identical; key presses during a transfer are still lost (11 of 200 arrived); the unit test still fails. `client_app.py`, `socketwork.py` (except a blank line), `win_ipaddr.py` and the test are unchanged. 14 of the 15 bugs are still open; bug 1 is partly fixed and bug 6 slightly reduced.

**Update (2026-12-04, fourth pass): message framing added (uncommitted).** `socketwork.split_messages()` keeps a receive buffer per connection and hands on only complete messages (1 byte for keys, `FILE_END` and `FILE_CANCEL`; 85 for `FILE_INFO`; 5 for `DATA_REQ`; 5 + length for `DATA_ACK`). An unknown byte is dropped so the stream resyncs. `ServerSock` and `ClientSock` both use it. Since the receiver now relies on exact lengths, `FileTransfer._name_field()` always sends the name as exactly 80 bytes: a longer name is shortened on a character boundary, keeping the extension. The server decodes it with `errors="replace"`. Checked: the same message stream split 1 byte at a time, in random chunks and all at once gives the same messages; 200 of 200 key presses arrive during a 300 KB transfer (was 11), and the file is byte-identical. This fixes **bugs 1, 2 and 4**; 11 of the 15 are still open.

**Update (2026-12-04, fifth pass):** the framing change is committed as 81d16d9 ("fix "no message framing" & "Unchecked file names""). No other code changed. Despite the commit message, **bug 3 (unchecked file names) is not fixed**: the commit holds only the framing and `_name_field` changes, and `_open_file_for_writing` (`file_transfer.py:124`) still joins the received name onto the folder. Checked: a `FILE_INFO` with the name `../escape.txt` created `escape.txt` next to the target folder, not in it. The unit test still fails. Bug 3 was then fixed in this pass (uncommitted, see bug 3), so **10 of the 15 bugs are still open**.

## What it does

Two small Tkinter apps (350x500 windows) that talk over one TCP connection:

- **Server (`server_app.py`):** shows the machine's Ethernet and Wi-Fi IPs (updated every 10 s), takes a port (8000 by default), and **Start** listens on all interfaces, one client at a time. A status line with an LED shows Disabled / Disconnected / Connected and the client IP.
  - **Keys tab:** labels laid out like a remote (Up/Left/Center/Right/Down, Key 1-5). Each key code received lights its label red for 300 ms.
  - **Fotos tab:** **Path** picks a folder (saved to `server.opt`, loaded again at start). **Next** shows the next file, **Delete** removes it from the list (not from disk). Files the client sends are written into this folder.
- **Client (`client_app.py`):** server IP and port, **Connect**.
  - **Keys tab:** buttons that send one key code per click.
  - **Fotos tab:** **Load** opens an image and shows it; **Send** uploads that file to the server. The progress bar is not wired up yet.
- **`win_ipaddr.py`:** IPv4 address, netmask, gateway, MAC and Wi-Fi SSID of the Ethernet/Wi-Fi interfaces that are up, on Windows (ctypes) and Linux (`/sys`, ioctl, `iwgetid`/`iw`/`nmcli`). Despite the name it isn't Windows-only.

## Protocol

| Code | Direction | Layout | Meaning |
|---|---|---|---|
| 0x01-0x0A | client → server | 1 byte | Key: Up, Down, Left, Right, Enter, Key 1-5. 0x0B-0x0F (Key 6-0) are defined but have no button or label. |
| 0x20 `FILE_INFO` | client → server | cmd, size (u32 BE), name (80 bytes, NUL-padded) = 85 bytes | Start an upload |
| 0x21 `FILE_DATA_REQ` | server → client | cmd, packet no. (u16), packet size (u16) = 5 bytes | Ask for one block (1024 bytes) |
| 0x22 `FILE_DATA_ACK` | client → server | cmd, packet no. (u16), length (u16), data = 5 + up to 1024 bytes | One block |
| 0x23 `FILE_END` | client → server | 1 byte | Whole file sent |
| 0x24 `FILE_CANCEL` | — | — | Defined, never sent or handled |

The transfer is stop-and-wait: the server requests block N, the client answers, the server writes it and requests N+1, until the client's offset passes the file size and it sends `FILE_END`. On the server the received name is joined to the Fotos path; an existing name gets `(1)`, `(2)`… appended.

Messages are framed by length: `socketwork.split_messages()` buffers what `recv()` returns and hands on only complete messages (added in the fourth pass; before that each `recv()` was treated as exactly one message, which caused bugs 1 and 2).

## Structure

- **`socketwork.py`:** command codes, `parse_port()`, `ServerSock` and `ClientSock` (unchanged design from the last review: worker threads, callbacks marshalled to Tk with `root.after(0, …)`). Both now have an `on_file_transfer(data)` callback for codes 0x20-0x24.
- **`file_transfer.py`:** `FileTransfer(sock, path)` holds the transfer state. Client side: `send_file_info`, `receive_file_data_request`. Server side: `receive_file_info`, `receive_file_data`, `receive_file_end`. It calls `sendall` on the raw socket, not through `ClientSock.send`.
- **`server_app.py`:** creates a `FileTransfer` on connect with the current Fotos path and drops it on disconnect. A second thread (`ipaddr_thread`) refreshes the IP labels.
- **`client_app.py`:** creates a new `FileTransfer` on each **Send**.
- **`test_server_connection.py`** (untracked): one unit test of `server_win.on_connect`.

## Running

```bash
python3 sock_test/server_app.py     # press Start
python3 sock_test/client_app.py     # press Connect
```

Needs Pillow for the Fotos tabs. The test: `cd sock_test && python3 -m unittest test_server_connection` (it currently fails, see below).

## Bugs

### New since c1d7019

1. **Fixed (fourth pass, framing).** **Received files are corrupted (any file over 1019 bytes). Partly fixed: the symptom is gone on loopback, the cause is not.**
   *Now:* `recv(1050)` holds a whole 1029-byte block, so on loopback and on a typical LAN each block arrives in one piece. But TCP does not keep message boundaries. `recv` can still return part of a block (a link with a smaller MTU such as a VPN, or Wi-Fi retransmits), and the server then writes a short block and reads the rest as a new command, as described below. And a key press sent right before a block can arrive in the same `recv`: `data[0]` is then the key, the block is thrown away, and the server waits forever for a block that never comes. The transfer stalls with no error. The fix below is still needed; `RX_BUFF_SIZE` can stay as the read size.
   *Before the change:* `socketwork.py:141` read `recv(1024)`, but a full data block is 5 + 1024 = 1029 bytes. The server gets the first 1024 bytes, writes 1019 data bytes at offset N×1024 and asks for the next block, so the last 5 bytes of every full block are left as zeros in the file. The 5 left-over bytes arrive in the next `recv` and are decoded as a new command: usually ignored, but if the first one is 0x01-0x0B a key lights up, and if it is 0x22 the server runs `receive_file_data` on it and sends a second request, starting a second request chain running alongside the first.
   Reproduced headless with `ServerSock`/`ClientSock`/`FileTransfer` over loopback: a 5000-byte random file arrived as 5000 bytes with bytes 1019-1023, 2043-2047, 3067-3071 and 4091-4095 zeroed.
   **Fix:** read by message, not by `recv`. Keep a receive buffer per connection, and only hand a message on once all of it has arrived: 1 byte for keys and `FILE_END`, 5 for `DATA_REQ`, 85 for `FILE_INFO`, 5 + length for `DATA_ACK`. Or put a length prefix on every message. Lowering the packet size to 1019 would only hide the problem; on a real network TCP can split even short messages.

2. **Fixed (fourth pass, framing).** **Several key presses in one `recv` are lost again.** This was fixed in c1d7019 (bug 3 there), but the new `ServerSock._decode_data` (`socketwork.py:130`) only looks at `data[0]`, although the comment above it still says several codes can arrive together. Fast clicks, or a click during a transfer, drop keys. Not affected by the `RX_BUFF_SIZE` change (a bigger buffer can only merge more). Reproduced over loopback: 200 Up presses sent 2 ms apart during a 300 KB transfer, 12 lit up on the server. The buffer from bug 1 fixes this too.

3. **Fixed (fifth pass, uncommitted): `receive_file_info` keeps only the last part of the name and rejects empty, `.` and `..`. Checked with `../escape.txt`, an absolute path, `..\..\win.txt` and `..`: nothing is written outside the folder.** **The client can write files anywhere on the server's disk.** `file_transfer.py:110` joins the name from the network straight onto the Fotos path. A name such as `../../.bashrc`, or an absolute path (which makes `os.path.join` throw away the folder), creates a file outside it. The server listens on all interfaces with no authentication, so anyone on the LAN can do this. The `(1)` suffix stops it from overwriting files that exist, but not from creating new ones (for example in an autostart folder). **Fix:** `name = os.path.basename(name.replace("\\", "/"))`, and reject an empty name, `.` or `..`.

4. **Fixed (fourth pass, `_name_field`).** **Long or non-ASCII names break the info message.** `send_file_info` pads the name with `ljust(80)` but never shortens it (`file_transfer.py:27`), so a name over 80 UTF-8 bytes makes the message longer than 85 bytes. The server keeps only 80 bytes, which can cut a multi-byte character in half, and then `.decode()` (`file_transfer.py:40`) raises `UnicodeDecodeError` inside a Tk callback, so the transfer silently stalls. Shorten on the client (on a character boundary, keeping the extension) and decode with `errors="replace"` on the server.

5. **Files left open.**
   - Client: `fd` is never closed after `FILE_END`, and each **Send** makes a new `FileTransfer` without closing the old one. On Windows the source file stays locked until the client exits.
   - Server: on disconnect (`server_app.py:205`) `file_transf` is dropped with the half-written file still open, and a second `FILE_INFO` during a transfer opens a new file without closing the first. Close `fd` in both cases (and maybe delete the partial file).

6. **Transfer errors are not handled.**
   - `FileTransfer` calls `sendall` directly on the socket from Tk callbacks. If the connection drops, the exception escapes into Tk (a traceback on the console, no message box), and `ClientSock` doesn't notice the broken connection the way it does in `send()`.
   - If the server can't open the target file (for example the path is still the default "No path"), it prints an error and then still requests and discards every block. The client is never told. This is what `FILE_CANCEL` is for.
   - The client ignores `FILE_END`/`FILE_CANCEL` and never shows that a transfer finished. The server doesn't check the received size before calling the upload complete. (It now does reload the Fotos list and show the new file; but if the folder was changed after the client connected, the file went to the old folder and nothing is shown, see bug 10.)
   - `_send_file_data` (`file_transfer.py:80`) leaves `data`/`datasize` unset if `fd` is None, and uses `self.file_info.get` without a None check, so an unexpected `DATA_REQ` raises `NameError`/`AttributeError`.

7. **Files over 64 MiB fail.** The packet number is a u16 (`file_transfer.py:51`): at block 65536 `struct.pack('>H')` raises `struct.error` on the server and the transfer stops. Use a u32 or send a byte offset instead. The u32 size field also limits files to 4 GiB.

8. **The IP thread updates Tk widgets from a worker thread** (`server_app.py:385-386`). Tkinter isn't thread-safe; on some builds this raises `RuntimeError: main thread is not in main loop`, especially while the window closes. On exit, `ip_thrd.join()` (`server_app.py:401`) waits for the 10 s `sleep`, so the process takes up to 10 s to quit. Keep `get_ipaddress()` in the thread (it can take seconds on Linux) but pass the result with `root.after(0, …)`, and wait on a `threading.Event` with `wait(tmout)` instead of `sleep` so exit is immediate. (Also: the locals `ETH_IP`/`WIFI_IP` hide the class constants of the same name, and an interface without an address shows as an empty "ETH: ".)

9. **The new test fails.** `test_server_connection.py` passes a `SimpleNamespace` without `pathStr`, so `on_connect` raises `AttributeError`. It also expects `FileTransfer.role` and `file_transfer.SOCK_SERVER`, which don't exist. Either the test was written for a planned design, or it is out of date; it needs `pathStr=Mock(get=Mock(return_value=…))`, and the `role` assertion should be dropped or implemented.

10. **The server keeps a stale path.** `FileTransfer` is created on connect with the Fotos path at that moment (`server_app.py:202`). If the path is changed while a client is connected, uploads still go to the old folder. Read the path when `FILE_INFO` arrives.

### Still open from the last review

1. **Race in `ClientSock.send()`**: `self.sock` is checked, then used; the receive thread can set it to None in between. Take a local copy.
2. **Delete asks before checking**: "Are you sure…?" appears before any image is shown, then nothing happens. Move the `file_idx < 0` check above the dialog.
3. **Connect blocks the GUI** for up to ~20 s on an unreachable host.
4. **Tight error loop** if `accept()` keeps failing; a timed-out `join` in `stop()` can leave an old accept thread running.
5. **No close-window handler** (`WM_DELETE_WINDOW`) in either app, so sockets aren't stopped when the window closes.

## Smaller improvements

- ~~`server_app.py` defines `load_next_image` twice; the first (a file dialog) is dead code.~~ Fixed: the dead copy is removed.
- `filedialog.askopenfile` leaves an open file handle; use `askopenfilename`. `Image.open` is never closed either.
- The folder list includes subfolders and non-image files (filter commented out in `update_path_info`). Now that clients can upload any file into this folder, it shows up more often.
- Images are stretched without keeping the aspect ratio; before the tab is drawn `winfo_width()` can be 1.
- `from tkinter import Image` is overwritten by `PIL.Image` in both apps; `import time`/`threading` are now used, but `global tkimg` would still be clearer as `self.tkimg`.
- `on_key_received` has ten near-identical branches; a `{code: label}` dict would replace them. Codes 0x0B-0x0F (Key 6-0) pass the range check but have no label. Repeat presses still clear the highlight early.
- `on_file_transfer` in both apps prints `data[0]` before checking `not data`.
- Each block prints three or four console lines and goes through `root.after`; for large files the printing dominates. Gate the prints behind a debug flag.
- `win_ipaddr.py` looks correct (the ctypes layouts of `IP_ADAPTER_ADDRESSES`, `IP_ADAPTER_UNICAST_ADDRESS` and `WLAN_CONNECTION_ATTRIBUTES` match the Windows headers). Only the name is misleading; `ipaddr.py` or `netinfo.py` would fit better.
- There is no `.gitignore` in `sock_test/` any more, so `server.opt` (a local path) and `__pycache__/` show as untracked. Add `/server.opt` and `__pycache__/`.

## Suggested order

1. ~~Message framing in `socketwork` (fixes bugs 1 and 2) and `basename` on the received name (bug 3)~~ done.
2. Close files and handle errors and cancel (5, 6), then wire up the progress bar from `packet_number × packet_size / size`.
3. Thread-safe IP updates and a close-window handler (8, old 5).
4. Fix the test, and add a headless loopback transfer test (as used for this review) that compares the received file with the source.
