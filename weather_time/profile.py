## profile: colors and fonts of the main panels of raspi_play, kept in profile.json
## edit profile.json and restart raspi_play; delete it to get the default look back
##
## color: a Tk color name ("light steel blue") or "#rrggbb"
## font : "family size [bold] [italic]", a family with spaces in braces: "{DejaVu Sans} 10 bold"
## the panels have a fixed size (320x240 LCD), much bigger fonts are cut

import json
import os
import tkinter as tk
import tkinter.font as tkfont

PROFILE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'profile.json')

# names ending in 'font' are fonts, all the others are colors
# used for everything that is missing or wrong in profile.json
DEFAULTS = {
    # panel selected with the keyboard
    'select': {
        'bg': 'light pink',
    },
    # top: clock and date
    'clock': {
        'border':       'light yellow',
        'bg':           'light steel blue',
        'time_fg':      'purple',
        'time_font':    'Arial 60 bold',
        'seconds_font': 'Arial 30 bold',
        'date_fg':      'blue',
        'day_font':     'Arial 40 bold',
        'weekday_font': 'Arial 10 bold',
        'month_font':   'Arial 16 bold',
        'year_font':    'Arial 30 bold',
    },
    # bottom left: room sensors
    'sensor': {
        'border':        'light yellow',  # also around the ipinfo view
        'bg':            'light steel blue',
        'title_fg':      'blue',
        'title_font':    'Arial 7',
        'label_fg':      'SlateBlue4',
        'label_font':    'Arial 8 bold',
        'temper_fg':     'purple',
        'temper_font':   'Arial 20 bold',
        'unit_font':     'Arial 12 bold',
        'humid_fg':      'dark green',
        'humid_font':    'Arial 14 bold',
        'pressure_fg':   'dark green',
        'pressure_font': 'Arial 10 bold',
        'altitude_fg':   'blue1',
        'altitude_font': 'Arial 10 bold',
    },
    # bottom left: IP addresses, cpu and battery
    'ipinfo': {
        'bg':            'light steel blue',
        'lan_fg':        'SlateBlue4',
        'wan_fg':        'green',
        'wifi_name_fg':  'dark green',
        'ip_label_font': 'Arial 8 bold italic',
        'ip_font':       'Arial 10 bold',
        'label_fg':      'black',
        'label_font':    'Arial 8',
        'value_fg':      'Blue4',
        'value_font':    'Arial 8 bold',
    },
    # bottom right: current weather
    'weather': {
        'border':       'light yellow',  # also around the forecast view
        'bg':           'light steel blue',
        'descript_fg':  'blue',
        'descript_font': 'Arial 10 bold',
        'temper_fg':    'red',
        'temper_font':  'Arial 20 bold',
        'unit_font':    'Arial 12 bold',
        'place_fg':     'dark green',
        'place_font':   'Arial 9 bold',
        'label_fg':     'black',
        'label_font':   'Arial 8',
        'value_fg':     'blue',
        'value_font':   'Arial 8 bold',
        'humid_fg':     'red4',
        'humid_font':   'Arial 9 bold',
        'count_font':   'Arial 8 bold',
        'id_font':      'Arial 6 bold',
    },
    # bottom, full width: forecast table
    'forecast': {
        'bg':            'light steel blue',
        'title_fg':      'blue',
        'title_font':    'Arial 8 bold',
        'label_fg':      'black',
        'label_font':    'Arial 8',
        'temper_fg':     'purple',
        'temper_font':   'Arial 8 bold',
        'humid_fg':      'dark green',
        'humid_font':    'Arial 8 bold',
        'pressure_fg':   'blue',
        'pressure_font': 'Arial 8',
        'wind_fg':       'green',
        'wind_font':     'Arial 8',
    },
}

profile = {name: dict(items) for name, items in DEFAULTS.items()}


# colors and fonts of a panel: {name: value}
def panel(name):
    return profile[name]


def __valid(root, name, value):
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        if name.endswith('font'):
            tkfont.Font(root=root, font=value)
        else:
            root.winfo_rgb(value)
    except tk.TclError:
        return False
    return True


# write the default profile, to have a file to edit
def save_defaults():
    try:
        with open(PROFILE_FILE, 'w', encoding='utf-8') as f:
            json.dump(DEFAULTS, f, indent=2)
            f.write('\n')
    except OSError as e:
        print('Fail to save profile:', e)


# load profile.json, call it once at startup before the panels are built
# root: the Tk window, needed to check the colors and fonts
def load(root):
    for name, items in DEFAULTS.items():
        profile[name] = dict(items)
    try:
        with open(PROFILE_FILE, 'r', encoding='utf-8-sig') as f:  # -sig: Notepad may add a BOM
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError('not a list of panels')
    except FileNotFoundError:
        save_defaults()
        return
    except (OSError, ValueError) as e:
        print('Fail to load profile, use the default one:', e)
        return
    for name, items in data.items():
        if name not in DEFAULTS or not isinstance(items, dict):
            print('Bad profile panel:', name)
            continue
        for key, value in items.items():
            if key not in DEFAULTS[name]:
                print('Unknown profile item %s.%s' % (name, key))
            elif not __valid(root, key, value):
                print('Bad profile value %s.%s: %s' % (name, key, value))
            else:
                profile[name][key] = value
