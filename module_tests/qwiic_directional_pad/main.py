"""
dpad_test_polling.py - Adafruit Metro ESP32-S3 (MicroPython)
Turns on the builtin LED while any Qwiic Directional Pad button is pressed.
No interrupt: the loop reads the pad's PCA9554 input register each pass.

Wiring: Qwiic cable to the I2C bus. The INT pin is not used.
"""

from machine import Pin, I2C
import time

from manual_config import I2C_BUS_ID, I2C_SCL_PIN, I2C_SDA_PIN, I2C_FREQ_HZ

BUILTIN_LED_PIN = 13
DPAD_ADDR       = 0x20    # default (ADR2/1/0 = 000)

# PCA9554 registers
REG_INPUT  = 0x00
REG_OUTPUT = 0x01
REG_CONFIG = 0x03         # 1 = input, 0 = output

# Expander pin for each button (from SparkFun's example)
BUTTON_BITS = {"up": 0, "down": 1, "right": 2, "left": 3, "center": 4}

# ---------------------------------------------------------------------------
# Hardware setup
# ---------------------------------------------------------------------------
i2c = I2C(I2C_BUS_ID, scl=Pin(I2C_SCL_PIN), sda=Pin(I2C_SDA_PIN),
          freq=I2C_FREQ_HZ)

led = Pin(BUILTIN_LED_PIN, Pin.OUT)

if DPAD_ADDR not in i2c.scan():
    raise RuntimeError("Directional pad not found at 0x{:02X}".format(DPAD_ADDR))


def read_reg(reg):
    return i2c.readfrom_mem(DPAD_ADDR, reg, 1)[0]


def write_reg(reg, value):
    i2c.writeto_mem(DPAD_ADDR, reg, bytes([value]))


# Bits 0-4 = buttons (inputs), bits 5-7 = RGB LED (outputs, active low,
# so drive high = off).
write_reg(REG_OUTPUT, 0xFF)
write_reg(REG_CONFIG, 0x1F)

pressed = {name: False for name in BUTTON_BITS}   # one flag per button

# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------
print("Directional pad test running. Press a button.")

while True:
    state = read_reg(REG_INPUT)       # buttons are pulled up: 0 = pressed

    for name, bit in BUTTON_BITS.items():
        is_down = (state & (1 << bit)) == 0
        if is_down != pressed[name]:
            pressed[name] = is_down
            print(name, "pressed" if is_down else "released")

    led.value(1 if any(pressed.values()) else 0)
    time.sleep_ms(10)