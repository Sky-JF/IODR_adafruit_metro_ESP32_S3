import qwiic_veml6030
import time
import machine
import qwiic_tca9548a
#import led_ctrl

# Initialize the sensor (adjust I2C settings as needed for your board)
# The default I2C address for the VEML6030 is 0x48
i2c = machine.I2C(0, scl=machine.Pin(48), sda=machine.Pin(47), freq=10000)

#led_ctrl.set_single_tube_led(3, True)

# SparkFun driver
mux = qwiic_tca9548a.QwiicTCA9548A()

print("SparkFun MUX detected:", mux.is_connected())

mux.disable_all()
mux.enable_channels(7)
veml = qwiic_veml6030.QwiicVEML6030()



if veml.begin() == False:
  print("Sensor not found. Check wiring.")
else:
  print("Sensor found!")
  # Example loop to read ambient light every second
  while True:
    try:
      lux = veml.read_light()
    except Exception as e:
      print(e)
    else:
      print("Ambient Light Level in Lux: {}".format(lux))
    time.sleep(1)


