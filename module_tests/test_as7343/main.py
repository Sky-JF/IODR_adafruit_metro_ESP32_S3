from as7343 import AS7343
import sys
import time
import machine

import config_routine

configs = {
    "sensor":         None,
    "blank":          None,
    "blank_set":      False,
    "data":           [],
    "wind_up_time":   0.25,
    "wind_down_time": 0.25,
}

def runExample():
	print("\nAS7343 Example 1 - Basic + Config Routine\n")

	i2c = machine.I2C(0, scl=machine.Pin(48), sda=machine.Pin(47), freq=400000)

	if 0x39 not in i2c.scan():
		print("The device isn't connected to the system. Please check your connection", \
			file=sys.stderr)
		return

	as7343 = AS7343(i2c)
	as7343.set_gain(16)

	configs = {"sensor": "as7343"}
	config_routine.find_ideal_integration_time_multi(configs, [as7343])

	while True:
		as7343.stop_measurement()
		data = as7343.read()
		print("Reading: " + " ".join(
			"{}[{}]".format(k, data[k]) for k in AS7343.CHANNEL_MAP if k in data))
		time.sleep(3)

if __name__ == '__main__':
	try:
		runExample()
	except (KeyboardInterrupt, SystemExit) as exErr:
		print("\nEnding Example")
		sys.exit(0)