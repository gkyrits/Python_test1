import tkinter as tk
import os
import sys
import json


LCD_SIZE = '320x240'
FULL_SCREEN = 0 if sys.platform.startswith('win') else 1  # normal window for testing on Windows

EN=0
GR=1
LANG=GR

# weather locations {id: {name, lat, lon}}, LOCATION is the id of the selected one
locations = {
    1: {"name": "Nea Smyrni", "lat": 37.93820, "lon": 23.70925}
}
LOCATION = 1
SHOW_PLACE = 1  # show the place name in the weather panel of raspi_play
WINDOW_FRAME = 0  # 1: windows with frame (title bar) on a Linux screen bigger than LCD_SIZE, after restart

# selected location (lat, lon), the first one if LOCATION is not in locations
def get_location():
    loc = locations.get(LOCATION) or next(iter(locations.values()))
    return loc['lat'], loc['lon']

# enable(1)/disable(0) room sensors: not read, not shown, not saved/read in repository
SENSE1_EN = 1   # sensor 1: Sense HAT or AHT10 temperature/humidity
SENSE2_EN = 1   # sensor 2: SI7021 temperature/humidity
SENSE3_EN = 1   # sensor 3: Sense HAT or MPL3115 pressure/altitude

# sensor calibration offsets, added to every reading (web values have none)
AHT10_TEMP_OFFSET  = 0.0   # °C
AHT10_HUMID_OFFSET = 0.0   # %
SI7021_TEMP_OFFSET  = 0.0  # °C
SI7021_HUMID_OFFSET = 0.0  # %
MPL3115_TEMP_OFFSET  = 0.0   # °C
MPL3115_PRESS_OFFSET = 0.0   # hPa
MPL3115_ALTIT_OFFSET = 0.0   # m
SENSEHAT_TEMP_OFFSET       = 0.0  # °C (humidity sensor temperature)
SENSEHAT_HUMID_OFFSET      = 0.0  # %
SENSEHAT_PRESS_TEMP_OFFSET = 0.0  # °C (pressure sensor temperature)
SENSEHAT_PRESS_OFFSET      = 0.0  # hPa, altitude is calculated from the corrected pressure

# values above are defaults, the ones edited in the options form are saved in
# options.json (next to this file) and loaded on start
SETTINGS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'options.json')
SAVED_NAMES = ('LANG', 'LOCATION', 'locations', 'SHOW_PLACE', 'WINDOW_FRAME',
               'SENSE1_EN', 'SENSE2_EN', 'SENSE3_EN',
               'AHT10_TEMP_OFFSET', 'AHT10_HUMID_OFFSET',
               'SI7021_TEMP_OFFSET', 'SI7021_HUMID_OFFSET',
               'MPL3115_TEMP_OFFSET', 'MPL3115_PRESS_OFFSET', 'MPL3115_ALTIT_OFFSET',
               'SENSEHAT_TEMP_OFFSET', 'SENSEHAT_HUMID_OFFSET',
               'SENSEHAT_PRESS_TEMP_OFFSET', 'SENSEHAT_PRESS_OFFSET')
settings_mtime = 0  # modification time of the loaded settings file


def save():
    global settings_mtime
    data = {name: globals()[name] for name in SAVED_NAMES}
    tmp_file = SETTINGS_FILE + '.tmp'
    try:
        with open(tmp_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)
        os.replace(tmp_file, SETTINGS_FILE)  # never leave a half written file
        settings_mtime = os.path.getmtime(SETTINGS_FILE)  # no reload of our own save
    except Exception as e:
        print('Fail to save options:', e)


def load():
    global settings_mtime
    try:
        settings_mtime = os.path.getmtime(SETTINGS_FILE)
        with open(SETTINGS_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except FileNotFoundError:
        return  # no saved settings, keep defaults
    except Exception as e:
        print('Fail to load options:', e)
        return
    for name in SAVED_NAMES:
        if name in data:
            try:
                if name == 'locations':
                    globals()[name] = __load_locations(data[name])
                else:
                    globals()[name] = type(globals()[name])(data[name])  # keep int/float type
            except (TypeError, ValueError, KeyError, AttributeError):
                print('Bad option value %s: %s' % (name, data[name]))


# json keeps dict keys as strings, back to int ids; error if a location is wrong or none
def __load_locations(data):
    locs = {int(key): {'name': str(loc['name']), 'lat': float(loc['lat']), 'lon': float(loc['lon'])}
            for key, loc in data.items()}
    if not locs:
        raise ValueError('no locations')
    return locs


# load again if the file changed (saved by an other program, or edited by hand)
def reload_if_changed():
    try:
        mtime = os.path.getmtime(SETTINGS_FILE)
    except OSError:
        return
    if mtime != settings_mtime:
        load()

# WINDOW_FRAME as it was at start, a change in the options form applies after restart
window_frame_start = None

# frame (title bar) for the windows: options WINDOW_FRAME, on Linux, screen bigger than the LCD
def use_window_frame(win):
    if not (window_frame_start and sys.platform.startswith('linux')):
        return False
    lcd_width, lcd_height = map(int, LCD_SIZE.split('x', 1))
    return win.winfo_screenwidth() > lcd_width or win.winfo_screenheight() > lcd_height

# LCD size window without frame (when FULL_SCREEN and no WINDOW_FRAME)
def full_screen(win):
    if FULL_SCREEN and not use_window_frame(win):
        win.overrideredirect(1)


# a frameless (overrideredirect) window gets no key events from the window
# manager on Linux (Pi), so grab the keyboard while a form that needs keys is
# open; the grab ends when the window is closed
def grab_keyboard(win):
    if not (FULL_SCREEN and sys.platform.startswith('linux')) or use_window_frame(win):
        return  #a window with frame gets the keys from the window manager
    def grab(tries):
        try:
            win.grab_set_global()
        except tk.TclError as e:
            if tries > 0 and win.winfo_exists():
                win.after(100, grab, tries-1)  # not viewable yet, try again
            else:
                print('Fail grab keyboard:', e)
    win.after(100, grab, 20)


# the window that gets the keys of the main window (raspi_play keyboard control)
# a frameless window never gets the keyboard focus on Linux (Pi), so a tiny window
# of the window manager takes it; Tk gives its keys to the bind_all() of the app
def keyboard_window(root):
    if not (FULL_SCREEN and sys.platform.startswith('linux')) or use_window_frame(root):
        return root
    win = tk.Toplevel(root)
    win.title(root.title())
    try:
        win.attributes('-type', 'splash')  # no title bar
    except tk.TclError:
        pass
    win.geometry('1x1+0+0')
    return win


# position of the main (root) window, every other window opens over it
# frame=True: of its frame (as in geometry(), for a window with the same frame)
# frame=False: of its content (for a frameless popup), on Linux below the title bar
def main_pos(win, frame=True):
    root = win._root()
    if frame:
        x_pos, y_pos = root.geometry().split('+')[1:3]  #'WxH+X+Y'
        return int(x_pos), int(y_pos)
    return root.winfo_rootx(), root.winfo_rooty()

# LCD size window at the position of the main window
def place_on_main(win):
    x_pos, y_pos = main_pos(win)
    win.geometry(f'{LCD_SIZE}+{x_pos}+{y_pos}')


# frameless popup centered on the content of the main window
def center_form(win, width, height):
    display_width, display_height = map(int, LCD_SIZE.split('x', 1))
    main_x, main_y = main_pos(win, frame=False)
    x_pos = main_x + (display_width - width) // 2
    y_pos = main_y + (display_height - height) // 2
    win.geometry(f'{width}x{height}+{x_pos}+{y_pos}')


def wait_msg(info):        
    waitWin=tk.Toplevel(bg="green")
    center_form(waitWin, 220, 80)
    waitWin.overrideredirect(1)
    bg_col="yellow green"
    frm=tk.Frame(waitWin, bg=bg_col, relief=tk.GROOVE, borderwidth=2)
    tk.Label(frm,text=info, bg=bg_col, font='bold').pack(side=tk.TOP)
    frm.pack(padx=5, pady=5, fill=tk.BOTH, expand=tk.YES)
    waitWin.lift()
    waitWin.update() #force paint now, update_idletasks() alone won't draw it on Windows
    return waitWin


load()
window_frame_start = WINDOW_FRAME
