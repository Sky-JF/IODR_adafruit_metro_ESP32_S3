from machine import I2C, Pin

i2c = I2C(0, scl=Pin(48), sda=Pin(47), freq=400000)

devices = i2c.scan()
print("I2C devices found:", devices)
