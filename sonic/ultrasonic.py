#Module for controlling an ultrasonic sensor HC-SR04
# Requires "sudo pigpiod" to be running before using this module
import time as tm

pigpio=None
pi = None

TRIG_GPIO = 26
ECHO_GPIO = 19

start_tick = 0

cb1 = None
cb2 = None

def initgpio():
    global pi
    if pi == None:
        return
    pi.set_mode(TRIG_GPIO, pigpio.OUTPUT)
    pi.set_mode(ECHO_GPIO, pigpio.INPUT)


def set_callbacks():
    global cb1, cb2
    if pi == None:
        return
    cb1 = pi.callback(ECHO_GPIO, pigpio.RISING_EDGE, callback_start)
    cb2 = pi.callback(ECHO_GPIO, pigpio.FALLING_EDGE, callback_end)


def cancel_callbacks():
    global cb1, cb2
    if cb1 != None:
        cb1.cancel()
        cb1 = None
    if cb2 != None:
        cb2.cancel()
        cb2 = None


def callback_start(gpio, level, tick):
    global start_tick
    start_tick = tick
    #print(gpio, level, tick)


def callback_end(gpio, level, tick):
    global start_tick
    if start_tick == 0:
        return
    duration = tick - start_tick
    start_tick = 0
    distance = duration * 0.0343 / 2
    #distance = duration / 58
    cancel_callbacks()
    if(distance < 2):
        return
    if(distance > 400):
        print("Distance out of range")
        return        
    print("Duration us:", duration, f"Distance cm: {distance:.1f}")


def start_measurement():    
    if pi == None:
        return
    set_callbacks()
    pi.gpio_trigger(TRIG_GPIO, 10)  # Send a 10us pulse to trigger the measurement


def open():
    global pi,pigpio
    try:
        import pigpio
        pigpio=pigpio
        pi=pigpio.pi()
    except Exception as e:
        print("Error importing pigpio: ", e.__str__())
        raise e        


def close():
    global cb1, cb2
    if pi == None:
        return
    if cb1 != None:
        cb1.cancel()
        cb1 = None
    if cb2 != None:
        cb2.cancel()
        cb2 = None
    pi.stop()
    cb1 = None
    cb2 = None


if __name__ == '__main__':
    print("Start Ultrasonic Test")
    open()
    initgpio()
    start_measurement()
    tm.sleep(1)  # Wait for the measurement to complete
    close()
    print("Ultrasonic Test Completed")