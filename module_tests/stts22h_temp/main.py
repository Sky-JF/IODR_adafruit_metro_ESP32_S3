from micropython_stts22h import stts22h
import time
import machine
import sensors as sens

# Initialize the sensor (adjust I2C settings as needed for your board)
# The default I2C address for the VEML6030 is 0x48
i2c = machine.I2C(0, scl=machine.Pin(48), sda=machine.Pin(47), freq=10000)

#stts = stts22h.STTS22H(i2c)
#stts.output_data_rate = stts22h.ODR_25_HZ

sens.init_stts22h()

while True:
  """
  for output_data_rate in stts22h.output_data_rate_values:
    print("Current Output data rate setting: ", stts.output_data_rate)
    for _ in range(10):
      print(f"Temperature: {stts.temperature:.1f}°C")
      time.sleep(0.5)
    stts.output_data_rate = output_data_rate
  """
  print(f"{sens.read_temperature}")
  time.sleep(1)




