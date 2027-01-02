# Module for controlling a stepper motor 28BYJ-48
# Supports low power, high power, and half-step driving modes
# low power, high power steps : 512
# half step steps : 1024
# needs "sudo pigpiod" to be running before using this module
import time as tm

IN1_GPIO = 13
IN2_GPIO = 6
IN3_GPIO = 5
IN4_GPIO = 11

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

pigpio=None
pi = None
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


def initgpio():
    global pi
    if pi == None:
        return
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
    if pi == None:
        return
    pi.stop()

if __name__ == '__main__':
    print("Start Motor Test")
    open()
    initgpio()    
    low_power_motor(8)
    high_power_motor(8)
    half_step_motor(8)
    motor_off()
    close()
    print("Motor Test Completed")