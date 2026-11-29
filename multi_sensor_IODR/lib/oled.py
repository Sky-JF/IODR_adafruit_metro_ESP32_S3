"""
oled.py
-------
Wrapper around the Qwiic Large OLED (128x64) with multi-line text support.

    oled.init()
    oled.write("Line 1\nLine 2")   # clear screen, print text ("\n" = new line)
    oled.println("Line 3")         # print on the current line, then go down one
    oled.append("Temp: ")          # print where the cursor was last left,
    oled.append("23.5 C")          #   continuing on the same line
    oled.next_line()               # skip down one line (leaves a blank line)
    oled.set_line(0)               # move the cursor to the top-left
    oled.clear()

The cursor is tracked as a line (row) and a column (character position).
Text that does not fit on the rest of a line continues on the next line.
When text reaches the bottom of the screen, the next print clears the screen
and starts again at the top.
"""

import qwiic_oled
import sys

userOLED = qwiic_oled.QwiicLargeOled()

# Character cell size in pixels for the default font on the 128x64 display
# (5x8 glyph + 1 px spacing), giving 21 columns x 8 lines. If you change the
# font type, update these two numbers.
CHAR_WIDTH  = 6
CHAR_HEIGHT = 8

_initialized = False
_line = 0          # current line index (0 = top). May equal _max_lines() when
                   # the screen is full; the screen is cleared lazily on the
                   # next print so the last line stays visible.
_col = 0           # current column in characters (0 = left edge)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _line_height():
    return CHAR_HEIGHT


def _max_lines():
    return max(1, userOLED.get_lcd_height() // _line_height())


def _max_cols():
    return max(1, userOLED.get_lcd_width() // CHAR_WIDTH)


def _prepare_line():
    """Wrap to the top if off the bottom, then put the cursor at (_col, _line)."""
    global _line, _col
    if _line >= _max_lines():
        userOLED.clear(userOLED.PAGE)
        _line = 0
        _col = 0
    userOLED.set_cursor(_col * CHAR_WIDTH, _line * _line_height())


def _print_text(message):
    """
    Print text starting at the current cursor, moving down one line for each
    "\\n" and wrapping text that runs past the right edge. Updates _line/_col
    so the next print continues where this one ended. Does not refresh.
    """
    global _line, _col
    cols = _max_cols()
    for i, text in enumerate(str(message).split("\n")):
        if i > 0:
            _line += 1
            _col = 0
        pos = 0
        while True:
            room = cols - _col
            if room <= 0:              # line full: continue on the next one
                _line += 1
                _col = 0
                room = cols
            chunk = text[pos:pos + room]
            _prepare_line()
            userOLED.print(chunk)
            _col += len(chunk)
            pos += len(chunk)
            if pos >= len(text):
                break


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

# Initialize
def init():
    global _initialized, _line, _col

    if not userOLED.connected:
        print("OLED is not connected", file=sys.stderr)
        return False

    userOLED.begin()
    userOLED.clear(userOLED.ALL)
    userOLED.display()

    _line = 0
    _col = 0
    _initialized = True
    return True


# Clear the OLED screen
def clear():
    global _line, _col
    if not _initialized:
        return

    userOLED.clear(userOLED.ALL)
    userOLED.display()
    _line = 0
    _col = 0


# Clear the screen and write a message from the top. "\n" starts a new line.
def write(message):
    global _line, _col
    if not _initialized:
        print("Call init() first", file=sys.stderr)
        return

    userOLED.clear(userOLED.PAGE)
    _line = 0
    _col = 0
    _print_text(message)
    userOLED.display()


# Print a message on the current line, then move to the start of the next line.
# Does not clear the screen, so repeated calls stack lines downward.
def println(message=""):
    global _line, _col
    if not _initialized:
        print("Call init() first", file=sys.stderr)
        return

    _print_text(message)
    _line += 1
    _col = 0
    userOLED.display()


# Print a message exactly where the cursor was last left, without clearing the
# screen or moving to a new line. Repeated calls continue along the same line.
def append(message):
    if not _initialized:
        print("Call init() first", file=sys.stderr)
        return

    _print_text(message)
    userOLED.display()


# Move the cursor to the start of the next line.
def next_line():
    global _line, _col
    if not _initialized:
        return
    _line += 1
    _col = 0


# Move the cursor to the start of a specific line (0 = top).
def set_line(n):
    global _line, _col
    if not _initialized:
        return
    _line = max(0, n)
    _col = 0