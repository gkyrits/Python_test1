
import time as tm
import threading
import ultrasonic as sonic
import stepmotor as motor


exit_req=False


def loopgame():
    global exit_req
    dir = 1
    while not exit_req:
        #print("Looping...")
        sonic.start_measurement()
        tm.sleep(0.5)
        motor.low_power_motor(512, dir)
        dir = -dir


if __name__ == '__main__':
    print("Start Tests")
    try:
      sonic.open()
      motor.open()
    except Exception as e:
        print("Error opening devices: ", e.__str__())
        exit(1)
    t = threading.Thread(target=loopgame)
    t.start()
    print("press a key for end")
    x=input()
    exit_req=True
    t.join()
    motor.motor_off()
    sonic.close()
    motor.close()
    print("End...")

    