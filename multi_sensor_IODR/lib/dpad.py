"""
dpad.py
-------
Minimal MicroPython driver for the SparkFun Qwiic Directional Pad (PRT-26851).
The pad's five buttons are read through a PCA9554 I2C I/O expander.

Assumes only one button is pressed at a time. If several are pressed at once,
the first one found in PRIORITY order is reported.

Usage:
    from machine import I2C, Pin
    from dpad import QwiicDPad, UP, DOWN, LEFT, RIGHT, CENTER

    i2c = I2C(0, scl=Pin(...), sda=Pin(...), freq=400000)
    pad = QwiicDPad(i2c)

    button = pad.get_button()        # -> UP / DOWN / LEFT / RIGHT / CENTER / None
    if button == UP:
        ...
    print(pad.get_button_name())     # -> "up", "down", ..., or None
    pad.is_pressed(CENTER)           # -> True / False
    pad.wait_for_press()             # blocks until a button is pressed
"""

import time

# Button identifiers (value = pin number on the PCA9554)
UP     = 0
DOWN   = 1
RIGHT  = 2
LEFT   = 3
CENTER = 4

_NAMES = {UP: "up", DOWN: "down", RIGHT: "right", LEFT: "left", CENTER: "center"}

# Order checked when more than one button is down (matches SparkFun's example)
PRIORITY = (UP, DOWN, LEFT, RIGHT, CENTER)

# PCA9554 registers
_REG_INPUT  = 0x00
_REG_OUTPUT = 0x01
_REG_CONFIG = 0x03     # 1 = input, 0 = output

_BUTTON_MASK = 0x1F    # bits 0-4 are the buttons


class QwiicDPad:
    """
    Parameters
    ----------
    i2c     : machine.I2C   an already-created I2C bus object
    address : int           I2C address (default 0x20, set by ADR2/1/0 jumpers)
    """

    def __init__(self, i2c, address=0x20):
        self._i2c = i2c
        self.address = address

    # ------------------------------------------------------------------
    # Setup
    # ------------------------------------------------------------------

    def is_connected(self):
        return self.address in self._i2c.scan()

    def begin(self):
        """Configure the expander. Returns False if the pad is not found."""
        if not self.is_connected():
            return False
        # Bits 5-7 drive the RGB LED (active low): output high = off.
        self._write_reg(_REG_OUTPUT, 0xFF)
        # Bits 0-4 = buttons (inputs), bits 5-7 = LED (outputs).
        self._write_reg(_REG_CONFIG, _BUTTON_MASK)
        return True

    # ------------------------------------------------------------------
    # Reading
    # ------------------------------------------------------------------

    def read_raw(self):
        """Raw input register. Buttons are pulled up, so 0 bit = pressed."""
        return self._read_reg(_REG_INPUT)

    def is_pressed(self, button):
        """True if the given button (UP, DOWN, ...) is currently pressed."""
        return (self.read_raw() & (1 << button)) == 0

    def get_button(self):
        """
        Return the pressed button (UP, DOWN, LEFT, RIGHT or CENTER),
        or None if nothing is pressed. One I2C read per call.
        """
        state = self.read_raw()
        for button in PRIORITY:
            if (state & (1 << button)) == 0:
                return button
        return None

    def get_button_name(self):
        """Same as get_button() but returns "up"/"down"/... or None."""
        button = self.get_button()
        return None if button is None else _NAMES[button]

    def wait_for_press(self, timeout_ms=None, poll_ms=10):
        """
        Block until a button is pressed and return it. Returns None if
        timeout_ms elapses first (None = wait forever).
        """
        start = time.ticks_ms()
        while True:
            button = self.get_button()
            if button is not None:
                return button
            if timeout_ms is not None and time.ticks_diff(time.ticks_ms(), start) >= timeout_ms:
                return None
            time.sleep_ms(poll_ms)

    @staticmethod
    def name_of(button):
        """Convert a button constant to its name string."""
        return _NAMES.get(button)

    # ------------------------------------------------------------------
    # Low-level register access
    # ------------------------------------------------------------------

    def _read_reg(self, reg):
        return self._i2c.readfrom_mem(self.address, reg, 1)[0]

    def _write_reg(self, reg, value):
        self._i2c.writeto_mem(self.address, reg, bytes([value]))