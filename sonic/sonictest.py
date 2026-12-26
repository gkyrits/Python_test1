
import time as tm
import threading

pigpio=None
pi = None

exit_req=False
TRIG_GPIO = 4
ECHO_GPIO = 17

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


def loopgame():
    global exit_req,pi
    if pi == None:
        return
    while not exit_req:
        #print("Looping...")
        set_callbacks()
        pi.gpio_trigger(TRIG_GPIO, 10, 1)
        tm.sleep(1)

def initpi():
    global pi,pigpio
    try:
        import pigpio
        pigpio=pigpio
        pi=pigpio.pi()
    except Exception as e:
        print("Error importing pigpio: ", e.__str__())
        return

def close():
    if pi == None:
        return
    if cb1 != None:
        cb1.cancel()
    if cb2 != None:
        cb2.cancel()
    pi.stop()

if __name__ == '__main__':
    print("Start Tests")
    initpi()
    initgpio()    
    t = threading.Thread(target=loopgame)
    t.start()
    print("press a key for end")
    x=input()
    exit_req=True
    t.join()
    close()
    print("End...")

    