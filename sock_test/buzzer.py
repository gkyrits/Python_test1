"""Short buzzer pulse for each TCP / infrared key in server_app.py (Raspberry Pi, gpiozero).

Set the buzzer's GPIO (BCM number) for each kind of board; None = no buzzer there.
"""
import sys
import time

GPIO_P5 = 31            #26-pin boards with the P5 header (Model A / B rev 2): GPIO 28-31 are on P5
GPIO_40PIN = None       #boards with the 40-pin header (A+, B+, Zero, 2, 3, 4, 5)
PULSE = 0.05            #seconds


def _board_gpio(headers):
    """The buzzer's GPIO for a board with these headers (names as in gpiozero), or None."""
    if "J8" in headers:
        return GPIO_40PIN
    if "P5" in headers:
        return GPIO_P5
    return None


class KeyBuzzer:
    def __init__(self):
        self.buzzer = None
        self.pulse_end = 0

    def start(self):
        """Take the buzzer's GPIO. False if there is no buzzer (never raises)."""
        if not sys.platform.startswith("linux") or (GPIO_P5 is None and GPIO_40PIN is None):
            return False
        try:
            import gpiozero
            gpio = _board_gpio(gpiozero.pi_info().headers)
            if gpio is None:
                print("Buzzer off: no GPIO set for this board")
                return False
            self.buzzer = gpiozero.Buzzer(gpio)
        except Exception as e:      #no gpiozero, not a Raspberry Pi, GPIO in use...
            print(f"Buzzer off: {e!r}")
            return False
        print(f"Buzzer on: GPIO {gpio}")
        return True

    def pulse(self):
        """One short pulse, without waiting for its end."""
        if self.buzzer is None:
            return
        try:
            self.buzzer.beep(on_time=PULSE, off_time=0, n=1, background=True)
            self.pulse_end = time.monotonic() + PULSE
        except Exception as e:      #a key must work without its sound
            print(f"Buzzer: {e!r}")

    def stop(self):
        if self.buzzer is None:
            return
        #let the last pulse (e.g. the Key 6 that closes the app) end
        time.sleep(max(0, self.pulse_end - time.monotonic()))
        self.buzzer.close()         #also switches it off
        self.buzzer = None
