# sock_test review

Review of `sock_test/` (a Tkinter TCP client/server pair). Current as of 2026-12-23, branch `weather_time`, commit c2d9b26. Replaces the 2026-12-13 update.

**Status:** since the last update the server gained key forwarding to the focused app, Options, Key 4 (Video Show), the infrared remote and the buzzer. The user confirmed key forwarding, the remote and the buzzer on Raspberry Pis. This review found five new bugs (12-16), all reproduced on Windows with real VLC. The most visible: Key 4 can leave a black full screen window open for good (bug 12). Bugs 1-8 and 10 are still open, and bug 9 (no tests in the repo) too. Bug 11 (the Periodic box) is in the Fixed table.

## What it does

Two small Tkinter apps (350x500 windows) that talk over one TCP connection:

- **Server (`server_app.py`):**
  - Shows the machine's Ethernet and Wi-Fi IPs (updated every 10 s).
  - Takes a port (8000 by default) and a block size (**Packet**: 1024/2048/4096/8192, saved in `server.opt`).
  - **Start** listens on all interfaces, one client at a time. A status line with an LED shows Disabled / Disconnected / Connected and the client IP.
  - **Keys tab:** labels laid out like a remote (Up/Left/Center/Right/Down, Key 1-5). Each key code received lights its label red for 300 ms.
  - **Fotos tab:** **Path** picks a folder (saved to `server.opt`). **Next** shows the next file. **Delete** asks for confirmation and deletes it from disk. **Pause/Play** controls a video.
    - Pictures are drawn with Pillow. Videos are played with python-vlc inside the tab (VLC must be installed).
    - Files the client uploads are saved into this folder and shown when complete.
  - **Actions menu:** Full Screen (like Key 1, F1), Slide Show (like Key 2, F2), Periodic Slide Show (like Key 3, F3), Video Show (like Key 4, F4), Options, Exit.
  - **Options** (a resizable dialog, 280x240 at first, saved in `server.opt`): **Video Path** for Key 4 (empty: Key 4 does nothing), the slide show picture time (s, default 10), the periodic wait (min, default 5), and **Show time after** (on/off and s, default on, 5 s). Bad values show an error and the dialog stays open. A new periodic time restarts a waiting periodic show's wait.
  - **Infrared remote (Linux, `gpio-ir`):** `ir_keys.py` reads button codes from `/dev/lirc0` in a thread; `ir_keys.json` maps them to Up/Down/Left/Right/Enter and Key 1-6. They act exactly like the TCP keys, including being passed on to the focused app and restarting the periodic wait. Without a receiver it stays off. Setup in `install.md`. Tested with a simulated device and on a Raspberry Pi 3 (Bullseye) with a NEC remote: it works.
  - **Buzzer (Raspberry Pi, gpiozero):** `buzzer.py` gives a 50 ms pulse for each TCP or infrared key (not for keyboard or menu keys, uploads, unknown or held-down buttons). `GPIO_P5` (31) is for boards with the P5 header (Model A/B rev 2) and `GPIO_40PIN` (`None`: no buzzer) for boards with the 40-pin header. Without gpiozero or a GPIO it stays off. Tested with a simulated gpiozero and on a Raspberry Pi Model B rev 2 (GPIO 31): it works.
  - **Keyboard:** the arrows, Enter and F1-F6 act like the TCP keys Up/Down/Left/Right/Enter and Key 1-6, in the main and full screen windows. In the Port, Packet and Path fields the arrows and Enter keep their usual job.
  - **Full screen:** a double-click on the picture or video opens a borderless black full screen window. Pictures keep their shape, and a video continues from the same position, even when paused. It stays over other apps' windows: on Linux/X11 it is frameless (override-redirect), like raspi_play's window, and on Windows topmost; it is raised again every second (`FS_RAISE_MS`). A double-click or Escape closes it. TCP keys, keyboard keys and the menu all use the key map below (Key 6 / F6 exits the app after asking, in full screen only). Key 5 opens a small (90x56) "Delete?" box in the screen centre; Key 5 again deletes, any other key cancels. On Linux the frameless window takes the keyboard focus back when another app has it.
  - **Time on pictures:** in full screen and in a slide show, the time (HH:MM, Arial 40 bold, white with a 2 px black border) appears at a random place some seconds after a picture is shown, and is updated each minute in the same place. Not on videos or in the tab. With a slide time no longer than this wait, it doesn't appear in a slide show. Tested on Windows only.
  - **Command line:** `-start` starts the server at once. `-port <port>` sets the port; it isn't saved. `-back` (only with `-start`) runs without the window, and TCP keys drive the full screen view and a slide show (see Protocol). Ctrl+C and SIGTERM close the app cleanly.
- **Client (`client_app.py`):** server IP and port, **Connect**.
  - **Keys tab:** buttons that send one key code per click (Up/Down/Left/Right/Center, Key 1-5).
  - **Fotos tab:** **Load** opens an image and shows it. **Send** uploads that file to the server, and the progress bar follows the upload.
- **`win_ipaddr.py`:** `get_ipaddress()` gives the IPv4 address, netmask, gateway, MAC and Wi-Fi SSID of the Ethernet (`eth0`) and Wi-Fi (`wlan0`) interfaces that are up. It works on Windows (ctypes) and Linux (`/sys`, ioctl, `iwgetid`/`iw`/`nmcli`). Despite the name it isn't Windows-only.
- **`file_transfer_protocol.md`:** the wire protocol written for someone building a client on another platform.

## Protocol

| Code | Direction | Layout | Meaning |
|---|---|---|---|
| 0x01-0x0F | client → server | 1 byte | Key: Up, Down, Left, Right, Enter, Key 1-6 (0x01-0x0B). The server drops 0x0C-0x0F (Key 7-0), which are defined but have no button or label. |
| 0x20 `FILE_INFO` | client → server | cmd, size (u32 BE), name (exactly 80 bytes, NUL-padded) = 85 bytes | Start an upload |
| 0x21 `FILE_DATA_REQ` | server → client | cmd, packet no. (u32 BE), packet size (u16 BE) = 7 bytes | Ask for one block (the Packet size chosen on the server, 1024-8192) |
| 0x22 `FILE_DATA_ACK` | client → server | cmd, packet no. (u32 BE), length (u16 BE), data = 7 + length bytes | One block |
| 0x23 `FILE_END` | client → server | 1 byte | Whole file sent |
| 0x24 `FILE_CANCEL` | — | 1 byte | Defined, never sent or handled |

**Full screen keys** (TCP, keyboard in brackets; in background mode `-start -back` the only control):

| Key | Action |
|---|---|
| Key 1 (F1) | Opens full screen (the current file, or the first); ends a slide show. With periodic mode on it asks "Periodic off? 1 = yes" first |
| Up (↑) | Shows the first file |
| Right / Left (→ / ←) | Next / previous |
| Enter (Enter) | Play/Pause; in a slide show it also holds a picture |
| Key 5 (F5) | Deletes the file shown, after a "Delete?" box: Key 5 again deletes and shows the next file, any other key cancels. A video or slide show is held while asking |
| Down (↓) | Closes full screen |
| Key 2 (F2) | Slide show: every file in turn (pictures `slide_ms`, 10 s by default, videos to their end), then closes full screen. Enter holds a slide (a picture keeps the time it had left). With periodic mode on it asks "Periodic off? 2 = yes" first |
| Key 3 (F3) | Periodic slide show on/off, after a "Periodic on?/off?" box (Key 3 again = yes, any other key = no; full screen open or closed). On: a show now, then again `periodic_ms` (5 min by default) after each show ends (however it ended). A TCP or infrared arrow or Enter received while full screen is closed restarts that wait. Off: a running show ends. Key 1 / Key 2 while it is on ask "Periodic off?" too (the same key = yes), then do their own job |
| Key 4 (F4) | Plays one video from the Video Path, at random if there are several, in full screen; full screen closes at its end (or 3 s after an error). Ignored in a slide show or without a Video Path. Key 5 doesn't delete it; Right/Left/Up switch to the normal files; a periodic show due meanwhile waits; no 5 min idle close while it plays. The tab shows its file again afterwards, where it was |
| Key 6 (F6) | Exits the app, after an "Exit?" box: Key 6 again exits, any other key cancels. Only while full screen is open, in the window and in background mode |

Key 5 and Key 6 are ignored while full screen is closed, and in the window so are the arrows and Enter. In background mode the arrows and Enter are then passed on (`FORWARD_KEYS`, `key_send.py`): pressed as keyboard keys in the app that has the focus, e.g. raspi_play. Windows uses `keybd_event`; Linux needs `xdotool` (`sudo apt install xdotool`) and an X11 desktop. The server remembers the focused window before full screen or a box opens and gives the focus back when it closes. Tested on Windows with a separate app, and on a Raspberry Pi 3 (Raspbian 11 Bullseye, X11) with raspi_play: it works. On the Pi, `xdotool` must use raspi_play's display (`:0` for the Pi's screen; an xrdp desktop has its own, e.g. `:10`). Any client that can connect can press these five keys. An upload opens full screen, shows the new file and ends a slide show (and closes a Delete/Exit box, saying no). While a box is open, the next key only answers it. Full screen closes after 5 min without a command (`FS_IDLE_MS`), except during a slide show or Key 4's video.

**Framing:** TCP is a byte stream, so `socketwork.split_messages()` keeps a receive buffer per connection and passes on only complete messages. The length comes from the command byte (and for `DATA_ACK`, from its length field). An unknown byte is dropped so the stream gets back in step. `RX_BUFF_SIZE` (9216) covers the largest block plus its header.

**Transfer:** stop-and-wait. The server requests block N, the client answers, the server writes it at N × packet size and requests N+1. This continues until the client's offset passes the file size and it sends `FILE_END`.
- The packet size is read once per file, so a change in the drop-down takes effect from the next file.
- A long name is shortened by the client to 80 bytes on a character boundary, keeping the extension (`FileTransfer._name_field`).
- The server keeps only the last part of the name (no folders) and refuses empty, `.` and `..`. If the name exists it appends `(1)`, `(2)`…

## Structure

- **`socketwork.py`:** command codes and message sizes, `split_messages()`, `parse_port()`, and the socket wrappers `ServerSock` and `ClientSock`. Each runs a worker thread. Callbacks (`on_key_received`, `on_connect`, `on_disconnect`, `on_error`, `on_file_transfer`) run on that thread, and both apps pass them to the Tk main thread with `root.after(0, …)`.
- **`file_transfer.py`:** `FileTransfer(sock, path)` holds the transfer state.
  - Client side: `send_file_info`, `receive_file_data_request`, `on_progress`.
  - Server side: `receive_file_info`, `receive_file_data`, `receive_file_end`. The last one calls `on_file_received(file_info)`, where `file_info["path"]` is the path the file was really saved under.
  - It calls `sendall` on the raw socket, not through `ClientSock.send`.
- **`server_app.py`:**
  - Creates a `FileTransfer` on connect with the current Fotos path and drops it on disconnect. A second thread (`ipaddr_thread`) refreshes the IP labels.
  - Pictures and videos are drawn on `disp_canvas` / `disp_video`. These are the tab's widgets, or the full screen window's while it is open.
  - One VLC instance and player is created on the first video.
  - `fullscreen_key()` is the key map for every source, and `fs_timer` closes full screen when idle in background mode. The slide show (`start_slideshow`, `_show_slide`) moves on with `slide_timer` for pictures and with VLC's end event for videos. `on_close()` stops VLC before Tk destroys its window.
  - `parse_args()` reads the command line.
- **`client_app.py`:** creates a new `FileTransfer` on each **Send**.

## Running

```bash
python3 sock_test/server_app.py                       # press Start
python3 sock_test/server_app.py -start -port 8000 -back   # no window, TCP-driven full screen
python3 sock_test/client_app.py                       # press Connect
```

Needs Pillow. Video needs VLC plus python-vlc (`pip install python-vlc`; on Raspberry Pi OS, `sudo apt install vlc python3-vlc`). Without them, a video shows a message instead of playing.
- On a Raspberry Pi 3, videos are best converted to 480p/720p H.264, because embedded 1080p is CPU bound.
- Background mode needs a valid Fotos folder in `server.opt`. Pick it once with **Path** in the window, otherwise it prints a warning and uploads aren't saved.

The earlier `test_server_connection.py` is no longer in the folder. Testing for this review used temporary scripts: loopback transfers, real double-clicks and screen captures, and `server_app.py -start -back` driven over TCP.

## Open bugs

1. **Files left open.**
   - Client: a transfer abandoned midway (a new **Send** or a disconnect) leaves its file open until the old `FileTransfer` is garbage-collected. (The file is closed after `FILE_END`.)
   - Server: on disconnect (`server_app.py:424`) `file_transf` is dropped with the half-written file still open. A second `FILE_INFO` during a transfer opens a new file without closing the first. Close the file in both cases, and maybe delete the partial file.

2. **Transfer errors are not handled.**
   - `FileTransfer` calls `sendall` directly on the socket from Tk callbacks. If the connection drops, the exception escapes into Tk: there is a traceback on the console and no message box. `ClientSock` also doesn't notice the broken connection the way it does in `send()`.
   - The client is never told when the server gives up. If the server can't open the target file (for example there is no valid Fotos folder, which background mode only warns about), it prints an error and then still requests and discards every block. If it refuses the name (empty, `.` or `..`), it sends nothing and the client waits forever. This is what `FILE_CANCEL` is for.
   - The client ignores `FILE_END`/`FILE_CANCEL` and never shows that a transfer finished. The server doesn't check the received size before calling the upload complete.
   - An empty (0-byte) file is never saved. The server opens the output file only when the first data block arrives, and a 0-byte upload goes straight to `FILE_END`.
   - `_send_file_data` (`file_transfer.py:105`) leaves `data`/`datasize` unset if the file isn't open. It also uses `self.file_info.get` without a None check, so an unexpected `DATA_REQ` raises `NameError`/`AttributeError`.

3. **The IP thread updates Tk widgets from a worker thread** (`server_app.py:1528-1529`).
   - Tkinter isn't thread-safe. On some builds this raises `RuntimeError: main thread is not in main loop`, especially while the window closes.
   - On exit, `ip_thrd.join()` (`server_app.py:1586`) waits for the 10 s `sleep`. So exiting (window close, Ctrl+C, or Key 6 in background mode) takes up to 10 s; Key 6 measured 6 s.
   - Fix: keep `get_ipaddress()` in the thread (it can take seconds on Linux), but pass the result with `root.after(0, …)`. Wait on a `threading.Event` with `wait(tmout)` instead of `sleep`, so exit is immediate.
   - Also: the locals `ETH_IP`/`WIFI_IP` hide the class constants of the same name. In background mode the thread still prints the whole dict every 10 s.

4. **The server keeps a stale path.** `FileTransfer` is created on connect with the Fotos path at that moment (`server_app.py:418`). If the path is changed while a client is connected, uploads still go to the old folder, and `on_file_received` (which lists the new folder) shows nothing. Read the path when `FILE_INFO` arrives.

5. **Race in `ClientSock.send()`** (`socketwork.py:240`): `self.sock` is checked, then used. The receive thread can set it to None in between, giving "'NoneType' object has no attribute 'sendall'". Take a local copy. *(open since c1d7019)*

6. **Connect blocks the client GUI** (`socketwork.py:222`): `connect()` runs on the Tk thread, so an unreachable host freezes the window for up to ~20 s. *(open since c1d7019)*

7. **Accept thread problems** (`socketwork.py:151`): if `accept()` keeps failing with anything other than a timeout, it calls `on_error` in a tight loop. A timed-out `join` in `stop()` can leave an old accept thread running. *(open since c1d7019)* In background mode, an endless error loop has no window to show it.

8. **Closing doesn't stop the sockets.**
   - The server now has a `WM_DELETE_WINDOW` handler (`on_close`), but it doesn't call `sockw.stop()`. After exit (Key 6, Ctrl+C, window close), the client stays connected until the process ends, up to 10 s later (bug 3).
   - A socket callback in that time calls `root.after` on a destroyed Tk and prints a traceback.
   - The client still has no close handler.
   - Fix: call `self.sockw.stop()` in `on_close` before `root.destroy()`.

9. **The test file is gone.** `test_server_connection.py` (untracked, already failing at the last review) is no longer in the folder. There is no automated test. A headless loopback transfer test that compares the received file with the source would cover the protocol.

10. **New - background mode's file list goes stale.** The list of files is read at start, on **Path**, after an upload, and now when a slide show starts (Key 2, and each periodic show).
    - Outside a slide show, files added to or removed from the folder by other means are not seen.
    - A removed file makes `show_image` raise `FileNotFoundError` in `get_file_info` (a traceback, and the old picture stays). Right/Left then keep hitting it. The slide show skips such a file.
    - Fix: call `update_path_info()` when Key 1/Up opens full screen (keeping the current name), and skip a file that is gone.

12. **New - Key 4 can leave full screen open for good.** Key 4 turns off the idle timer and relies on the video's end to close full screen (`server_app.py:852`). Three cases never reach that end:
    - Key 2 (or Key 3, Key 3) during the video when the Fotos folder is empty or not set: `start_slideshow` stops the video and finds no files.
    - VLC or python-vlc is missing: the "Video playback needs VLC" message stays.
    - An upload during the video while the Fotos path was changed (bug 4) should do the same; found by reading, not run.
    - In background mode this hides raspi_play until someone sends Down, and the periodic show waits behind it too (`_periodic_due` sees `clip`).
    - Fix: when the clip is stopped without a successor, clear `clip` and close full screen; in `play_random_video`, close after `SLIDE_ERROR_MS` if `play_video` didn't start.

13. **New - keys pressed while a video is still opening don't hold it.** `pause_slideshow` and `_open_confirm` pause only in the `Playing` state (`server_app.py:1229`, `1034`). Opening is short on a PC but longer on a busy or slow one, such as a Pi.
    - Enter then marks the slide as held but the video plays on. At its end the show doesn't move on, and the next Enter doesn't restart it: it hangs until Right or Down.
    - A Delete box then stays open over the next file, although "yes" deletes the earlier one, which is no longer on screen.
    - Fix: hold a video in any state before `Ended`, using a retry like `_pause_when_playing`, and move on when Enter releases a video that has ended.

14. **New - an error box opens behind full screen.** In the window mode, a failed Key 5 delete (a read-only file, or a subfolder, which the list includes) calls `messagebox.showerror` (`server_app.py:1512`) while the topmost window covers the screen and is raised again every second. The box takes the input but can't be seen. That it is hidden follows from the code; it wasn't checked on a screen. Fix: in full screen, draw the message on the canvas.

15. **New - the Fotos path is lost when its folder is missing.** If the folder isn't there at start (a USB or network drive not mounted yet), the path stays "No path", and the next save (Options OK or Packet) writes `server.opt` without it (`server_app.py:572`). Fix: keep the loaded path and save it as it is.

16. **New - phone photos can lie on their side.** `load_pil_image` (`server_app.py:464`) ignores the EXIF rotation. Fix: `ImageOps.exif_transpose(img)` after opening.

## Fixed

| Bug | Fix | Commit | Checked |
|---|---|---|---|
| Received files corrupted: `recv(1024)` cut each 1029-byte block, leaving 5 zero bytes per KiB and decoding the rest as commands | Larger read size, then message framing (`split_messages`) | 163cd40, 81d16d9 | A 300 KB random file arrives byte-identical. The same stream fed 1 byte at a time, in random chunks and all at once gives the same messages |
| Key presses lost when several arrive in one `recv` (only `data[0]` was read) | Message framing | 81d16d9 | 200 of 200 key presses arrive during a 300 KB transfer (was 11-12) |
| A client could write files anywhere on the server (`../x`, absolute paths) | Keep only the last part of the received name; refuse empty, `.`, `..` | 5b93cd2 | `../escape.txt`, an absolute path and `..\..\win.txt` all land inside the folder; `..` is refused |
| Names over 80 bytes or with non-ASCII made `FILE_INFO` too long and could raise `UnicodeDecodeError` | `_name_field()` always sends exactly 80 bytes; the server decodes with `errors="replace"` | 81d16d9 | Long ASCII and Greek names give 80-byte fields with the extension kept |
| Received file not shown. The first fix attempt showed file 0, because `os.listdir` order is arbitrary and the saved name can get a `(1)` suffix | `on_file_received` looks the file up by its real saved name (`file_info["path"]`) | d3ab8da | The same file sent twice shows `src.bin`, then `src(1).bin` |
| Delete asked "Are you sure…?" before any image was shown, then did nothing; it removed the file only from the list | Check first, then ask. `os.remove` after confirmation, with an error shown if it fails. The image file (and a playing video) is closed first, since an open file can't be deleted on Windows | 86b7c18 | File removed from disk and list, next file shown; "No" keeps it |
| Progress bar not wired up | `FileTransfer.on_progress(sent, total)` fires after each block; `client_win.on_progress` sets the bar | c34af50 | 5000 bytes gives 20.5, 41.0, 61.4, 81.9, 100; empty file shows 100 |
| Files over 64 MiB failed: the u16 packet number made `struct.pack('>H')` raise at block 65536 | Packet number is a u32 in `DATA_REQ` and `DATA_ACK` (header 7 bytes) | 0176695 | Block 70000 encodes, frames and is written at the right offset; 300 KB loopback transfer byte-identical. The u32 size still limits files to 4 GiB |
| Client left the sent file open (locked on Windows until the next Send) | `_close_file()` on `FILE_END`, and before reopening at block 0 | 0176695 | After `FILE_END`, `fd` is None and the source file can be deleted |
| No close handler on the server: VLC kept drawing into a destroyed window | `on_close()` stops and releases VLC, then destroys the window; also on Ctrl+C/SIGTERM | 2083e6a, 0fe48e2 | Clean exit with a video playing, and on SIGINT (sockets: see bug 8) |
| The picture redraw after a resize showed the last file when none was selected (`file_idx` -1) | `canvas_resize` returns when `file_idx < 0` or a video is showing | 2083e6a | Resize before any file is shown draws nothing |
| "Yes" to the Periodic box (Key 3) left a video it had paused still paused when it turned periodic mode off with no show running | `answer_periodic` resumes what the box held (like "no") before switching the mode | 1f26161 | Video in full screen, Key 3, Key 3 (off): plays again, button "Pause"; periodic and exit tests pass |
| Slide show: pictures after a video were cut short (4-6 s instead of 10 s), more so with every video | `video_ended` called `_next_slide`, the timer's callback, which drops `slide_timer` without cancelling it; the video's timer then fired during the next picture. Now `video_ended` calls `_show_slide`, and a video slide has no timer at all (it plays to its end) | 1f26161 | Real 10 s slides, videos of 4, 9.9 and 19.7 s: every picture 10.0-10.1 s, videos their own length, in a Key 2 show and two periodic rounds |

Earlier review items now done:
- The aspect ratio is kept in full screen; the tab still stretches.
- A `.gitignore` with `/server.opt` was added.

## Smaller improvements

- `filedialog.askopenfile` (`client_app.py:165`) leaves an open file handle; use `askopenfilename`. In the client `Image.open` is never closed either (fixed in the server).
- The folder list includes subfolders and non-image files: the filter is commented out in `update_path_info` (`server_app.py:542`). A subfolder or an unknown file shows "No Supported Image File" in full screen, for a full slide time in a slide show. Filter by picture extensions plus `VIDEO_EXTS`.
- `from tkinter import Image` is overwritten by `PIL.Image`. `global tkimg` would be clearer as `self.tkimg`.
- `on_key_received` (`server_app.py:344`) has ten near-identical flash branches; a `{code: label}` dict would replace them. Repeat presses clear the highlight early because the earlier timer still fires. The server accepts Key 6, but there is no Key 6 label on the server or button on the client, so only another client can send Exit.
- `on_file_transfer` in both apps prints `data[0]` before checking `not data`.
- Each block prints three or four console lines and goes through `root.after`. For large files the printing dominates, and in background mode it fills any log. Gate the prints behind a debug flag (or `-v`).
- Opening full screen draws the picture twice (`canvas_resize` during `win.update()`, then `show_image`), and Key 4 shows the old picture for a moment first. On a Pi that costs time and flickers.
- A confirmation box waits forever. Left open over raspi_play (Key 3 with full screen closed), it stops a running show and swallows the next key. Cancel it by itself after, say, 15 s.
- A slide show or Key 4 video held with Enter also stays forever, and holds back the periodic show. A long limit would be safer in background mode.
- `win_ipaddr.py` looks correct (its ctypes layouts match the Windows headers). Only the name is misleading; `netinfo.py` would fit better.
- A Toplevel of the withdrawn root opens fine on Windows. The frameless full screen window on Linux gets no keyboard focus from the window manager, so Escape may not work there (double-click and the TCP keys do). Staying on top of raspi_play, the keyboard focus taken back every second, and the 90 px confirmation boxes are tested on Windows only.

## Suggested order

1. Bugs 12 and 13: both can leave the Pi's screen stuck. Small changes in `server_app.py`.
2. Stop the sockets in `on_close` and make the IP thread exit at once (bugs 8, 3): Key 6 and Ctrl+C then exit immediately and cleanly.
3. Refresh the file list in background mode (bug 10), and the small fixes 14-16.
4. Close files and handle transfer errors and cancel (bugs 1, 2), and save empty files.
5. Add a loopback transfer test (bug 9) and commit it.
6. The rest: stale path (4), the socketwork races (5-7) and the smaller items.

## Tests for this review (2026-12-23, Windows, real VLC, temporary scripts)

Slide times (pictures 10.0-10.1 s), periodic show, periodic reset, Key 4, exit box, delete, infrared (simulated device) and buzzer (simulated gpiozero) all pass. Key forwarding could not be tested this time (the test's receiver window didn't get the keyboard focus); its code is unchanged since it was confirmed on the Pi 3.
