import machine
import qwiic_tca9548a

# Your manually configured bus
i2c = machine.I2C(
    0,
    scl=machine.Pin(48),
    sda=machine.Pin(47),
    freq=100000
)

print("MicroPython I2C:", [hex(x) for x in i2c.scan()])

# SparkFun driver
mux = qwiic_tca9548a.QwiicTCA9548A()

print("SparkFun MUX detected:", mux.is_connected())

# Check the original bus again
print("MicroPython I2C after driver initialization:",
      [hex(x) for x in i2c.scan()])