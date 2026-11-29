"""
oled.py
-------
Wrapper around the Qwiic Large OLED (128x64) with multi-line text support.

    oled.init()
    oled.write("Line 1\nLine 2")   # clear screen, print text ("\n" = new line)
    oled.println("Line 3")         # add a line below what is already shown
    oled.println("Line 4")
    oled.next_line()               # skip down one line (leaves a blank line)
    oled.set_line(0)               # move the cursor to the top line
    oled.clear()

When text reaches the bottom of the screen, the next line clears the screen
and starts again at the top.
"""

import qwiic_oled
import sys

userOLED = qwiic_oled.QwiicLargeOled()
_initialized = False
_line = 0          # current line index (0 = top). May equal _max_lines() when
                   # the screen is full; the screen is cleared lazily on the
                   # next print so the last line stays visible.


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _line_height():
    return userOLED.get_font_height()


def _max_lines():
    return max(1, userOLED.get_lcd_height() // _line_height())


def _prepare_line():
    """Wrap to the top if off the bottom, then put the cursor on _line."""
    global _line
    if _line >= _max_lines():
        userOLED.clear(userOLED.PAGE)
        _line = 0
    userOLED.set_cursor(0, _line * _line_height())


def _print_text(message):
    """Print text, moving down one line for each "\n". Does not refresh."""
    global _line
    for i, text in enumerate(str(message).split("\n")):
        if i > 0:
            _line += 1
        _prepare_line()
        userOLED.print(text)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

# Initialize
def init():
    global _initialized, _line

    if not userOLED.connected:
        print("OLED is not connected", file=sys.stderr)
        return False

    userOLED.begin()
    userOLED.clear(userOLED.ALL)
    userOLED.display()

    _line = 0
    _initialized = True
    return True


# Clear the OLED screen
def clear():
    global _line
    if not _initialized:
        return

    userOLED.clear(userOLED.ALL)
    userOLED.display()
    _line = 0


# Clear the screen and write a message from the top. "\n" starts a new line.
def write(message):
    global _line
    if not _initialized:
        print("Call init() first", file=sys.stderr)
        return

    userOLED.clear(userOLED.PAGE)
    _line = 0
    _print_text(message)
    userOLED.display()


# Print a message on the current line, then move to the next line.
# Does not clear the screen, so repeated calls stack lines downward.
def println(message=""):
    global _line
    if not _initialized:
        print("Call init() first", file=sys.stderr)
        return

    _print_text(message)
    _line += 1
    userOLED.display()


# Move the cursor down one line (the next print starts there).
def next_line():
    global _line
    if not _initialized:
        return
    _line += 1


# Move the cursor to a specific line (0 = top).
def set_line(n):
    global _line
    if not _initialized:
        return
    _line = max(0, n)