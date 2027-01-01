
import time as tm
import threading

pigpio=None
pi = None

exit_req=False
TRIG_GPIO = 26
ECHO_GPIO = 19

IN1_GPIO = 13
IN2_GPIO = 6
IN3_GPIO = 5
IN4_GPIO = 11

start_tick = 0

cb1 = None
cb2 = None


def initgpio():
    global pi
    if pi == None:
        return
    pi.set_mode(TRIG_GPIO, pigpio.OUTPUT)
    pi.set_mode(ECHO_GPIO, pigpio.INPUT)
    # Set motor control pins as output
    pi.set_mode(IN1_GPIO, pigpio.OUTPUT)
    pi.set_mode(IN2_GPIO, pigpio.OUTPUT)
    pi.set_mode(IN3_GPIO, pigpio.OUTPUT)
    pi.set_mode(IN4_GPIO, pigpio.OUTPUT)
    # Initialize motor control pins to low
    pi.write(IN1_GPIO, 0)
    pi.write(IN2_GPIO, 0)
    pi.write(IN3_GPIO, 0)
    pi.write(IN4_GPIO, 0)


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
    dir = 1
    while not exit_req:
        #print("Looping...")
        set_callbacks()
        pi.gpio_trigger(TRIG_GPIO, 10, 1)
        tm.sleep(0.5)
        low_power_motor(512, dir)
        dir = -dir


LOW_PWR = [(1,0,0,0),
           (0,1,0,0),        
           (0,0,1,0),
           (0,0,0,1)]

HIGH_PWR = [(1,1,0,0),
            (0,1,1,0),
            (0,0,1,1),
            (1,0,0,1)]

HALF_STEP = [(1,0,0,0),
             (1,1,0,0),
             (0,1,0,0),
             (0,1,1,0),
             (0,0,1,0),
             (0,0,1,1),
             (0,0,0,1),
             (1,0,0,1)]

pos = 0

def low_power_motor(steps, dir=1):
    global pi,pos
    if pi == None:
        return
    for s in range(steps):        
        pi.write(IN1_GPIO, LOW_PWR[pos][0])
        pi.write(IN2_GPIO, LOW_PWR[pos][1])
        pi.write(IN3_GPIO, LOW_PWR[pos][2])
        pi.write(IN4_GPIO, LOW_PWR[pos][3])
        tm.sleep(0.005)
        pos = pos + dir
        if pos >= len(LOW_PWR):
            pos = 0
        if pos < 0:
            pos = len(LOW_PWR) - 1

def high_power_motor(steps, dir=1):
    global pi,pos
    if pi == None:
        return
    for s in range(steps):        
        pi.write(IN1_GPIO, HIGH_PWR[pos][0])
        pi.write(IN2_GPIO, HIGH_PWR[pos][1])
        pi.write(IN3_GPIO, HIGH_PWR[pos][2])
        pi.write(IN4_GPIO, HIGH_PWR[pos][3])
        tm.sleep(0.005)
        pos = pos + dir
        if pos >= len(HIGH_PWR):
            pos = 0
        if pos < 0:
            pos = len(HIGH_PWR) - 1

def half_step_motor(steps, dir=1):
    global pi,pos
    if pi == None:
        return
    for s in range(steps):
        pi.write(IN1_GPIO, HALF_STEP[pos][0])
        pi.write(IN2_GPIO, HALF_STEP[pos][1])
        pi.write(IN3_GPIO, HALF_STEP[pos][2])
        pi.write(IN4_GPIO, HALF_STEP[pos][3])
        tm.sleep(0.005)
        pos = pos + dir
        if pos >= len(HALF_STEP):
            pos = 0
        if pos < 0:
            pos = len(HALF_STEP) - 1

def motor_off():
    global pi
    if pi == None:
        return
    pi.write(IN1_GPIO, 0)
    pi.write(IN2_GPIO, 0)
    pi.write(IN3_GPIO, 0)
    pi.write(IN4_GPIO, 0)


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
    motor_off()
    close()
    print("End...")

    