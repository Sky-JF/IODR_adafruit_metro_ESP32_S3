"""
main.py — adafruit metro esp32-s3
"""


import machine
import time
import sys

import oled
import sensors as sens
import config_routine   # Exclude when not using as726x or as7343
import led_ctrl          # NeoPixel / builtin LED setup 
from influxdb_lib import InfluxDBClient
import wifi
import network
from dpad import QwiicDPad, LEFT, RIGHT, CENTER, UP, DOWN
import oled_screens as screens

import qwiic_veml6030
#import qwiic_as726x           # as726x sensor currently not in use
import qwiic_tca9548a          # SparkFun Qwiic MUX driver
from as7343 import AS7343

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
# All hardware/deployment constants (including the InfluxDB token from
# secrets.py) now live in manual_config.py.
from manual_config import (
    DEVICE_ID, UPLOAD_INTERVAL_MS, OD_READ_INTERVAL_MS, POINTS_TO_AVERAGE,
    MUX_CHANNELS, ACTIVE_SENSOR,
    VEML6030_GAIN, VEML6030_INTEG_TIME_MS, AS726X_GAIN_CODE, AS7343_GAIN,
    SEQUENTIAL_LEDS, 
    INFLUXDB_HOST, INFLUXDB_PORT, INFLUXDB_TOKEN, INFLUXDB_ORG, INFLUXDB_BUCKET,
    I2C_BUS_ID, I2C_SCL_PIN, I2C_SDA_PIN, I2C_FREQ_HZ,
    BLANK_BUTTON_PIN,
)

DEBUG_MODE = False

# ---------------------------------------------------------------------------
# Blank value saving helpers
# ---------------------------------------------------------------------------

import json
import os

BLANK_FILE = "blank_values.json"


def _blank_signature():
    """Settings that make a saved blank invalid if they change."""
    if ACTIVE_SENSOR == "veml6030":
        sig = {"sensor": ACTIVE_SENSOR,
               "gain": VEML6030_GAIN, "integ": VEML6030_INTEG_TIME_MS}
    elif ACTIVE_SENSOR == "as7343":
        sig = {"sensor": ACTIVE_SENSOR, "gain": AS7343_GAIN}
    else:
        sig = {"sensor": ACTIVE_SENSOR, "gain": AS726X_GAIN_CODE}
    return {k: str(v) for k, v in sig.items()}   # str() so JSON round-trips equal


def save_blank_values():
    """Write blank_values to flash, keyed by MUX channel (not tube position)."""
    data = {
        "signature": _blank_signature(),
        "blanks": {str(ch): blank_values[i] for i, ch in enumerate(MUX_CHANNELS)},
    }
    try:
        # write to a temp file first so a power loss can't corrupt the good one
        with open(BLANK_FILE + ".tmp", "w") as f:
            json.dump(data, f)
        try:
            os.remove(BLANK_FILE)
        except OSError:
            pass
        os.rename(BLANK_FILE + ".tmp", BLANK_FILE)
        print("Blank values saved to", BLANK_FILE)
    except OSError as e:
        print("Could not save blank values:", e)


def load_blank_values():
    """
    Return a list with one entry per entry in MUX_CHANNELS: the saved blank,
    or None if that channel has no saved value. All None if there is no file,
    it is unreadable, or the sensor/gain settings no longer match.
    """
    n = len(MUX_CHANNELS)
    try:
        with open(BLANK_FILE) as f:
            data = json.load(f)
        if data["signature"] != _blank_signature():
            print("Saved blanks are for different sensor settings; ignoring.")
            return [None] * n
        saved = data["blanks"]
        vals = []
        for ch in MUX_CHANNELS:
            v = saved.get(str(ch))
            vals.append(float(v) if v is not None else None)
        return vals
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return [None] * n

# ---------------------------------------------------------------------------
# Hardware setup
# ---------------------------------------------------------------------------
i2c0 = machine.I2C(I2C_BUS_ID, scl=machine.Pin(I2C_SCL_PIN),
                   sda=machine.Pin(I2C_SDA_PIN), freq=I2C_FREQ_HZ)  

# Qwiic Directional Pad (PCA9554 at 0x20) on the main I2C bus, used to pick
# which OLED screen is shown.
pad = QwiicDPad(i2c0)

# Let SparkFun's qwiic_i2c layer create the wrapped driver — its chip
# drivers expect writeCommand()/readBlock(), not raw machine.I2C methods.
mux = qwiic_tca9548a.QwiicTCA9548A()
if not mux.is_connected():
    print("ERROR: Qwiic MUX not found at 0x70. Check wiring.")
    sys.exit(1)
print("Qwiic MUX detected.")


# ---------------------------------------------------------------------------
# MUX-aware sensor proxy
# ---------------------------------------------------------------------------
# Wraps a sensor object so that every attribute access first enables the
# correct MUX channel. This keeps sensors.py unchanged [4] — the wrapped
# objects behave exactly like the underlying QwiicVEML6030 / QwiicAS726x.
class MuxedSensor:
    def __init__(self, mux, channel, sensor):
        self._mux     = mux
        self._channel = channel
        self._sensor  = sensor

    def _select(self):
        # Disable all channels then enable just this one — guarantees only
        # one device is on the bus at a time.
        self._mux.disable_all()
        self._mux.enable_channels(self._channel)

    def __getattr__(self, name):
        attr = getattr(self._sensor, name)
        if callable(attr):
            def wrapped(*args, **kwargs):
                self._select()
                return attr(*args, **kwargs)
            return wrapped
        # Non-callable attribute — still need the right channel selected
        self._select()
        return attr


# ---------------------------------------------------------------------------
# Build sensor lists — one entry per MUX channel
# ---------------------------------------------------------------------------
def _make_veml_for_channel(ch):
    mux.disable_all()
    mux.enable_channels(ch)
    return MuxedSensor(mux, ch, qwiic_veml6030.QwiicVEML6030())

def _make_as726x_for_channel(ch):
    mux.disable_all()
    mux.enable_channels(ch)
    return MuxedSensor(mux, ch, qwiic_as726x.QwiicAS726x())   # no i2c arg

def _make_as7343_for_channel(ch):                         
    mux.disable_all()
    mux.enable_channels(ch)
    try:
        # The AS7343 driver takes the raw machine.I2C object, not the qwiic wrapper.
        # Its constructor does a soft reset and raises OSError if the chip is absent.
        dev = AS7343(i2c0)
    except OSError:
        print("ERROR: AS7343 not found on MUX ch {}. Check wiring.".format(ch))
        sys.exit(1)
    return MuxedSensor(mux, ch, dev)

VEML_SENSORS    = []                                   
AS726X_SENSORS  = []
AS7343_SENSORS  = []
if ACTIVE_SENSOR == "veml6030":
    VEML_SENSORS   = [_make_veml_for_channel(ch) for ch in MUX_CHANNELS]
elif ACTIVE_SENSOR == "as7343":                            
    AS7343_SENSORS = [_make_as7343_for_channel(ch) for ch in MUX_CHANNELS]
else:
    AS726X_SENSORS = [_make_as726x_for_channel(ch) for ch in MUX_CHANNELS]

# ---------------------------------------------------------------------------
# Shared configs dict (used by sensors.py and config_routine.py) [1][2]
# ---------------------------------------------------------------------------
configs = {
    "sensor":         ACTIVE_SENSOR,
    "blank":          None,
    "blank_set":      False,
    "data":           [],
    "wind_up_time":   0.25,
    "wind_down_time": 0.25,
}

blank_values = [None] * len(MUX_CHANNELS)

# ---------------------------------------------------------------------------
# InfluxDB client [3]
# ---------------------------------------------------------------------------
db = InfluxDBClient(
    host   = INFLUXDB_HOST,
    port   = INFLUXDB_PORT,
    token  = INFLUXDB_TOKEN,
    org    = INFLUXDB_ORG,
    bucket = INFLUXDB_BUCKET,
)

# ---------------------------------------------------------------------------
# Fast multi-sensor read — single LED pulse, multiple reads
# ---------------------------------------------------------------------------
# Because the LEDs are wired in parallel, one LED-on event lights every tube
# simultaneously. We read all channels inside one wind_up / wind_down
# window — the channel switch is microseconds compared to the millisecond-
# scale integration time of the sensors.
def _read_all_channels_one_shot():
    sensor_list = _sensor_list()                           

    # --- ambient (LED off) ---
    led_ctrl.set_tube_leds(led_ctrl.LED_OFF)
    led_ctrl.set_builtin_led(led_ctrl.LED_OFF)
    time.sleep(configs["wind_up_time"])
    ambient = [_read_sensor_value(s) for s in sensor_list] 

    # --- signal (LED on) ---
    led_ctrl.set_tube_leds(led_ctrl.LED_ON)
    led_ctrl.set_builtin_led(led_ctrl.LED_ON)
    time.sleep(configs["wind_up_time"])
    signal = [_read_sensor_value(s) for s in sensor_list]   

    led_ctrl.set_tube_leds(led_ctrl.LED_OFF)
    led_ctrl.set_builtin_led(led_ctrl.LED_OFF)
    time.sleep(configs["wind_down_time"])

    return [signal[i] - ambient[i] + 0.1 for i in range(len(sensor_list))]


def read_light_all_tubes(points_to_average=POINTS_TO_AVERAGE):
    """Average several one-shot reads across all tubes."""
    if SEQUENTIAL_LEDS:
        return sens.read_all_sequential(_sensor_list(), ACTIVE_SENSOR, configs, 
                                        points_to_average)

    n = len(MUX_CHANNELS)
    accum = [0.0] * n
    for _ in range(points_to_average):
        readings = _read_all_channels_one_shot()
        for i in range(n):
            accum[i] += readings[i]
    return [v / points_to_average for v in accum]

def read_light_one_tube(tube_idx, points_to_average=POINTS_TO_AVERAGE):
    """Averaged, ambient-subtracted light for ONE tube (0-indexed). Blocking."""
    if SEQUENTIAL_LEDS:
        return sens.read_one_tube_sequential(
            _sensor_list()[tube_idx], ACTIVE_SENSOR, configs, tube_idx,
            points_to_average)
    # shared pulse: all tubes light together, so read them all and keep one
    return read_light_all_tubes(points_to_average)[tube_idx]

# ---------------------------------------------------------------------------
# Timing / cycle state
# ---------------------------------------------------------------------------
last_od_read_time    = time.ticks_ms()
last_upload_time     = time.ticks_ms()
accumulated_readings = []

# state for the one-sample-per-pass read cycle
od_cycle_active = False   # True while a cycle is in progress
od_tube_idx     = 0       # next tube (0-indexed) to sample this round
od_sample_idx   = 0       # how many full rounds (samples per tube) are done
od_sums         = []      # running sum of samples, one entry per tube

# state for the non-blocking LED warm-up / cool-down of one sample
SAMPLE_IDLE     = 0   # LEDs off and settled, ready to start a sample
SAMPLE_WARMUP   = 1   # LED(s) on, waiting wind_up_time before the signal read
SAMPLE_COOLDOWN = 2   # LED(s) off, waiting wind_down_time before the next sample
sample_state    = SAMPLE_IDLE
sample_t0       = 0   # ticks_ms when the current wait started
sample_ambient  = []  # ambient readings for the tube(s) in the current sample


def reset_od_cycle():
    """Clear the in-progress cycle state and make sure the LEDs are off."""
    global od_tube_idx, od_sample_idx, od_sums, sample_state
    od_tube_idx   = 0
    od_sample_idx = 0
    od_sums       = [0.0] * len(MUX_CHANNELS)
    sample_state  = SAMPLE_IDLE
    led_ctrl.set_tube_leds(led_ctrl.LED_OFF)
    led_ctrl.set_builtin_led(led_ctrl.LED_OFF)


# ---------------------------------------------------------------------------
# OLED / display state
# ---------------------------------------------------------------------------
screen_idx         = 0      # 0 = summary, 1..N = individual tube N (left/right)
vert_idx           = 0      # up/down page: 0 summary, 1 network, 2 hardware, 3 blank values
VERT_PAGES         = 4
last_od_status     = None   # HTTP status of the last OD upload
last_temp_status   = None   # HTTP status of the last temperature upload
display_dirty      = True   # redraw the OLED on the next pass of loop()
show_instructions  = False  # True while the instruction screen is shown
latest_results     = []     # (tube_num, od, blank, delta) from the last finished cycle
latest_temp        = None   # temperature from the last finished cycle (None = no sensor)
dpad_ok            = False  # True once the directional pad was found in setup()
dpad_last          = None   # button seen on the previous pass (edge detection)
num_failed_uploads = 0      # consecutive failed uploads
DPAD_BLANK_HOLD_MS = 1500   # hold CENTER this long to start blanking
center_hold_start  = None   # ticks_ms when CENTER was first seen held
center_fired       = False  # blank already triggered for this hold

# ---------------------------------------------------------------------------
# OD calculation per tube [4]
# ---------------------------------------------------------------------------
def _sensor_list():                                        
    if ACTIVE_SENSOR == "as7343":
        return AS7343_SENSORS
    if ACTIVE_SENSOR == "as726x":
        return AS726X_SENSORS
    return VEML_SENSORS


def _read_sensor_value(sensor):
    """One reading from one (MUX-proxied) sensor."""
    if ACTIVE_SENSOR == "as7343":                         
        return sens.read_as7343_orange(sensor)             # FXL (~600 nm)
    if ACTIVE_SENSOR == "as726x":
        sensor.take_measurements()
        return sensor.get_calibrated_orange()
    return float(sensor.read_light())


def _sample_tubes():
    """Tubes lit and read together in the current sample."""
    if SEQUENTIAL_LEDS:
        return range(od_tube_idx, od_tube_idx + 1)
    return range(len(MUX_CHANNELS))          # shared pulse: all tubes at once


def _set_sample_leds(on):
    state = led_ctrl.LED_ON if on else led_ctrl.LED_OFF
    if SEQUENTIAL_LEDS:
        led_ctrl.set_single_tube_led(od_tube_idx, state)
    else:
        led_ctrl.set_tube_leds(state)
    led_ctrl.set_builtin_led(state)


def read_od_step():
    """
    Advance the read cycle WITHOUT blocking. Call once per pass of loop().
    The LED warm-up and cool-down are timed with ticks_ms instead of sleep.
      SEQUENTIAL_LEDS: one tube per sample.
      Shared pulse:    all tubes per sample (they light together).
    Returns True once every tube has POINTS_TO_AVERAGE samples.
    """
    global sample_state, sample_t0, sample_ambient
    global od_tube_idx, od_sample_idx

    sensors = _sensor_list()

    if sample_state == SAMPLE_IDLE:
        # LEDs are off and settled: ambient reading, then light up
        sample_ambient = [_read_sensor_value(sensors[i]) for i in _sample_tubes()]
        _set_sample_leds(True)
        sample_t0    = time.ticks_ms()
        sample_state = SAMPLE_WARMUP

    elif sample_state == SAMPLE_WARMUP:
        if time.ticks_diff(time.ticks_ms(), sample_t0) >= int(configs["wind_up_time"] * 1000):
            for k, i in enumerate(_sample_tubes()):
                # +0.1 prevents log(0) if signal == ambient
                od_sums[i] += _read_sensor_value(sensors[i]) - sample_ambient[k] + 0.1
            _set_sample_leds(False)
            sample_t0    = time.ticks_ms()
            sample_state = SAMPLE_COOLDOWN

    elif sample_state == SAMPLE_COOLDOWN:
        if time.ticks_diff(time.ticks_ms(), sample_t0) >= int(configs["wind_down_time"] * 1000):
            sample_state = SAMPLE_IDLE
            if SEQUENTIAL_LEDS:
                od_tube_idx += 1
                if od_tube_idx >= len(MUX_CHANNELS):   # finished a round over all tubes
                    od_tube_idx = 0
                    od_sample_idx += 1
            else:
                od_sample_idx += 1

    return od_sample_idx >= POINTS_TO_AVERAGE


def finish_od_cycle():
    """Average the accumulated samples and compute OD per tube."""
    results = []
    for i in range(len(MUX_CHANNELS)):
        val   = od_sums[i] / POINTS_TO_AVERAGE
        blank = blank_values[i] if blank_values[i] is not None else val
        od    = sens.compute_od(val, blank)
        print("Tube {}: OD = {:.4f}  blank = {:.2f}  delta = {:.2f}".format(
            i + 1, od, blank, val))
        results.append((i + 1, od, blank, val))   # tube numbers are 1-indexed
    print()
    return results


# ---------------------------------------------------------------------------
# Blank
# ---------------------------------------------------------------------------
def set_blank(tube_idx=None):
    """Blank every tube, or only tube_idx (0-indexed) if given. Blocking."""
    global blank_values

    if tube_idx is None:
        oled.write("Setting blank values")
        print("Setting blank values for sensor:", ACTIVE_SENSOR)
        blank_values = read_light_all_tubes(POINTS_TO_AVERAGE)
        configs["blank"]     = blank_values
        configs["blank_set"] = True
        print("Blank set:", blank_values)
        save_blank_values()
        oled.write("\n".join(screens.build_blank_lines(blank_values))) 
    else:
        tube_num = tube_idx + 1
        oled.write("Setting blank value\nfor tube {}".format(tube_num))
        print("Setting blank value for tube", tube_num)
        reset_od_cycle()                        # LEDs off, drop any half-finished cycle
        time.sleep(configs["wind_down_time"])   # let the sensor settle with the LEDs off
        blank_values[tube_idx] = read_light_one_tube(tube_idx)
        configs["blank"] = blank_values
        configs["blank_set"] = True
        print("Blank set for tube {}: {}".format(tube_num, blank_values[tube_idx]))
        save_blank_values()
        oled.write("Blank Values:\n\nTube {}: {}".format(
            tube_num, int(blank_values[tube_idx])))

    time.sleep_ms(3000)


def discard_tube_readings(tube_num):
    """
    Mark one tube's already-collected readings invalid (OD = -1.0) so they are
    left out of the next upload average. They were computed with the old blank.
    """
    for cycle in accumulated_readings:
        for i, r in enumerate(cycle):
            if r[0] == tube_num:
                cycle[i] = (tube_num, -1.0, r[2], r[3])


# ---------------------------------------------------------------------------
# OLED screens (21 characters x 8 lines)
# ---------------------------------------------------------------------------
# Gain code to actual gain
AS726X_GAIN_VALUES = {0: 1.0, 1: 3.7, 2: 16.0, 3: 64.0}     


def hardware_lines():                                      
    """Hardware screen with the actual gain and integration time."""
    if ACTIVE_SENSOR == "veml6030":
        gain, integ = VEML6030_GAIN, VEML6030_INTEG_TIME_MS
    elif ACTIVE_SENSOR == "as7343":
        gain, integ = AS7343_GAIN, configs.get("integ_time_ms")
    else:  # as726x
        gain  = AS726X_GAIN_VALUES.get(AS726X_GAIN_CODE)
        integ = configs.get("integ_time_ms")
    return screens.build_hardware_lines(gain, integ)

def refresh_display():
    """Draw whichever screen is currently selected."""
    if show_instructions:                                 
        lines = screens.build_instruction_lines()           
    elif screen_idx != 0:
        lines = screens.build_tube_lines(screen_idx - 1,
                                         latest_results, blank_values)      
    elif vert_idx == 1:
        lines = screens.build_network_lines(last_od_status, last_temp_status,
                                            num_failed_uploads)              
    elif vert_idx == 2:
        lines = hardware_lines()                               
    elif vert_idx == 3:
        lines = screens.build_blank_lines(blank_values)                      
    else:
        lines = screens.build_summary_lines(latest_results, latest_temp)    
    oled.write("\n".join(lines))


def handle_dpad():
    """
    Right: summary -> tube 1 -> ... -> last tube -> summary. Left is the
    opposite. Up/down cycle the info pages. Acts once per press, not while held.
    CENTER: a short press (released before DPAD_BLANK_HOLD_MS) toggles the
    instruction screen; holding it for DPAD_BLANK_HOLD_MS returns True
    (blank request).
    """
    global dpad_last, screen_idx, vert_idx, display_dirty, show_instructions
    global center_hold_start, center_fired
    global show_instructions
    if not dpad_ok:
        return False

    try:
        button = pad.get_button()
    except OSError:
        return False                # I2C hiccup: try again next pass

    # --- CENTER: hold = blank, short press = instruction screen ---
    blank_requested = False
    now = time.ticks_ms()
    if button == CENTER:
        if center_hold_start is None:
            center_hold_start = now
        elif (not center_fired and
              time.ticks_diff(now, center_hold_start) >= DPAD_BLANK_HOLD_MS):
            center_fired    = True      # don't fire again until released
            blank_requested = True
    else:
        # CENTER was just released: was it a short press?
        if center_hold_start is not None and not center_fired:
            show_instructions = not show_instructions
            display_dirty = True
        center_hold_start = None
        center_fired      = False

    # --- navigation: once per press ---
    if button != dpad_last:
        dpad_last = button

        if button in (UP, DOWN, LEFT, RIGHT) and show_instructions:
            show_instructions = False       # any direction leaves the instruction screen
            display_dirty = True

        screens = len(MUX_CHANNELS) + 1   # summary + one screen per tube
        if button == RIGHT and vert_idx == 0:
            screen_idx = (screen_idx + 1) % screens
            display_dirty = True
        elif button == LEFT and vert_idx == 0:
            screen_idx = (screen_idx - 1) % screens
            display_dirty = True
        elif button in (UP, DOWN):
            if screen_idx != 0:
                screen_idx = 0                  # on a tube screen: jump to the summary
            else:
                step = 1 if button == DOWN else -1
                vert_idx = (vert_idx + step) % VERT_PAGES
            display_dirty = True

    return blank_requested


# ---------------------------------------------------------------------------
# InfluxDB upload [3]
# ---------------------------------------------------------------------------
def upload_to_influxdb(tube_results):
    global num_failed_uploads, last_od_status, last_temp_status

    oled.write("Sending data to\nInfluxDB...")
    wifi.reconnect_if_needed()
    print("Uploading to InfluxDB...")
    od_status = db.write_tube_data(DEVICE_ID, tube_results)
    last_od_status = od_status
    oled.write("OD code: {}".format(od_status))

    last_temp_status = None
    temp = sens.read_temperature()
    if temp is not None:
        temp_status = db.write_temperature(DEVICE_ID, temp)
        last_temp_status = temp_status
        print("Temperature uploaded: {:.2f} °C".format(temp))
        oled.next_line()
        oled.append("Temp code: {}".format(temp_status))
    else:
        pass
        #print("No temperature sensor found, skipping temperature upload.")

    time.sleep(3)   # enough time to read the display

    # InfluxDB answers 204 on success
    if 200 <= od_status < 300:
        num_failed_uploads = 0
    else:
        num_failed_uploads += 1
        print("Failed uploads =", num_failed_uploads)
        oled.write("Failed uploads = {}".format(num_failed_uploads))
        time.sleep(3)


def average_od_readings(reading_list):
    if not reading_list:
        return []
    num_tubes = len(reading_list[0])
    result = []
    for t in range(num_tubes):
        tube_num = reading_list[0][t][0]
        valid    = [r[t] for r in reading_list if r[t][1] > -1.0]
        if valid:
            n = len(valid)
            result.append((tube_num,
                           sum(v[1] for v in valid) / n,   # OD
                           sum(v[2] for v in valid) / n,   # blank
                           sum(v[3] for v in valid) / n))  # light delta
        else:
            last = reading_list[-1][t]
            result.append((tube_num, -1.0, last[2], last[3]))
    return result


blank_button = machine.Pin(BLANK_BUTTON_PIN, machine.Pin.IN, machine.Pin.PULL_UP)  


# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------
def setup():
    global display_dirty, dpad_ok
    global blank_values

    setup_time_start = time.ticks_ms()

    if oled.init():
        print("OLED initialized successfully")
    else:
        print("Failed to initialize OLED")

    print("IODR Adafruit Metro ESP32-S3 MicroPython (MUX) — starting up")
    print("Active sensor:", ACTIVE_SENSOR)
    print("Device ID:", DEVICE_ID)

    oled.write("\n".join(hardware_lines()))
    time.sleep(5) # Read for 5 seconds

    dpad_ok = pad.begin()
    if not dpad_ok:
        print("Directional pad not found — screen selection disabled.")

    oled.write("Connecting to wifi...")
    wifi.connect()
    time.sleep(5) # Read for 5 seconds

    if ACTIVE_SENSOR == "veml6030":
        for i, veml in enumerate(VEML_SENSORS):
            if not veml.begin():
                print("VEML6030 tube {} not found.".format(i + 1))
            else:
                veml.set_gain(VEML6030_GAIN)                  
                veml.set_integ_time(VEML6030_INTEG_TIME_MS)   
                print("VEML6030 tube {} on MUX ch {} initialized."
                      .format(i + 1, MUX_CHANNELS[i]))

    elif ACTIVE_SENSOR == "as726x":
        for i, s in enumerate(AS726X_SENSORS):
            if not s.is_connected():
                print("AS726x tube {} not connected.".format(i + 1))
            elif not s.begin():
                print("AS726x tube {} failed to begin.".format(i + 1))
            else:
                s.set_gain(AS726X_GAIN_CODE)   
                print("AS726x tube {} on MUX ch {} initialized."
                      .format(i + 1, MUX_CHANNELS[i]))

    elif ACTIVE_SENSOR == "as7343":                       
        for i, s in enumerate(AS7343_SENSORS):
            s.set_gain(AS7343_GAIN)
            s.set_channels(6)   # only FXL is used; 6-ch mode reads 1 cycle instead of 3
            print("AS7343 tube {} on MUX ch {} initialized."
                  .format(i + 1, MUX_CHANNELS[i]))

        print("\nCalibrating AS7343 integration time across all tubes...")
        config_routine.find_ideal_integration_time_multi(configs, AS7343_SENSORS)
        print("Calibration complete. wind_up={:.4f}s  wind_down={:.4f}s".format(
            configs["wind_up_time"], configs["wind_down_time"]))

        # Run integration-time calibration on all tubes — the AS726x parts
        # are identical, and configs["wind_up_time"] / wind_down_time are
        # global, so calibrating once is sufficient.
        print("\nCalibrating AS726x integration time across all tubes...")
        config_routine.find_ideal_integration_time_multi(
            configs, AS726X_SENSORS
        ) 
        print("Calibration complete. wind_up={:.4f}s  wind_down={:.4f}s".format(
            configs["wind_up_time"], configs["wind_down_time"]))

        print("Calibration complete. wind_up={:.4f}s  wind_down={:.4f}s".format(
            configs["wind_up_time"], configs["wind_down_time"]))

    loaded = load_blank_values()
    if any(v is not None for v in loaded):
        blank_values         = loaded
        configs["blank"]     = blank_values
        configs["blank_set"] = True
        print("Loaded saved blank values:", blank_values)
        oled.write("Loaded saved blanks")
        time.sleep(2)
    else:
        print("\nMismatched saved blanks — ensure tube holders contain blank solution.")
        set_blank()
    print("Blank ready. Starting continuous data collection.\n")

    if sens.init_stts22h():
        print("STTS22H temperature sensor initialized.")
    else:
        print("STTS22H temperature sensor failed to initialize.")

    display_dirty = True    # draw the all-tube summary screen first

    print(f"Duration of setup: {time.ticks_ms() - setup_time_start} ms")


# ---------------------------------------------------------------------------
# Main loop [1]
# ---------------------------------------------------------------------------
def loop():
    global last_od_read_time, last_upload_time, accumulated_readings
    global od_cycle_active, display_dirty, latest_results, latest_temp

    #loop_time_start = time.ticks_ms()

    # --- directional pad: choose which screen to show / hold CENTER to blank ---
    blank_requested = handle_dpad()

    # --- start a new cycle when the interval has elapsed ---
    now = time.ticks_ms()
    if (not od_cycle_active and
            time.ticks_diff(now, last_od_read_time) >= OD_READ_INTERVAL_MS):
        reset_od_cycle()
        od_cycle_active = True

    # --- one sample per pass through loop() ---
    if od_cycle_active:
        if read_od_step():
            # every tube has all its samples: store results, restart timer
            latest_results = finish_od_cycle()
            latest_temp    = sens.read_temperature()
            accumulated_readings.append(latest_results)
            od_cycle_active   = False
            last_od_read_time = time.ticks_ms()
            display_dirty     = True

            # --- upload only here, after all tubes are done ---
            if time.ticks_diff(last_od_read_time, last_upload_time) >= UPLOAD_INTERVAL_MS:
                upload_to_influxdb(average_od_readings(accumulated_readings))
                accumulated_readings = []
                last_upload_time = time.ticks_ms()
                display_dirty = True    # upload messages replaced the screen

    # --- Blank: the physical button blanks all tubes. CENTER held on the dpad
    #     blanks only the tube being viewed, or all tubes on any other screen. ---
    if blank_button.value() == 0 or blank_requested:
        blank_tube = None
        if blank_requested and screen_idx != 0 and not show_instructions:
            blank_tube = screen_idx - 1          # 0-indexed

        if blank_tube is None:
            print("Blank requested — re-calibrating all tubes...")
            set_blank()
            accumulated_readings = []
            latest_results = []                  # old ODs belong to the old blank
        else:
            print("Blank requested — re-calibrating tube {}...".format(blank_tube + 1))
            set_blank(blank_tube)
            discard_tube_readings(blank_tube + 1)    # other tubes' data is kept
            latest_results = [r for r in latest_results if r[0] != blank_tube + 1]

        # discard any half-finished cycle so old and new blanks aren't mixed
        od_cycle_active   = False
        reset_od_cycle()
        last_od_read_time = time.ticks_ms()
        display_dirty     = True
        print("Re-blank complete.")

    # --- redraw the OLED only when something changed ---
    if display_dirty:
        refresh_display()
        display_dirty = False

    #print(f"Duration of loop: {time.ticks_ms() - loop_time_start} ms")
    time.sleep_ms(3)


# ---------------------------------------------------------------------------
# REPL with `import main` followed by `main.run()`.
def run():
    # For debugging, connect with mpremote, then in the REPL type:
    #     import main
    #     main.run()
    # and then type START when prompted.
    if DEBUG_MODE:
        print('Type "START" to run')
        while True:
            try:
                line = input()
                if line.strip() == "START":
                    print("Starting program...")
                    break
            except Exception:
                pass

    try:
        setup()
        while True:
            loop()
    except Exception as e:
        print(f"\nStopping data collection due to exception.")
        sys.print_exception(e)
        led_ctrl.set_tube_leds(led_ctrl.LED_OFF)
        led_ctrl.set_builtin_led(led_ctrl.LED_OFF)
        mux.disable_all()
        machine.soft_reset()

# This is called when booting the MCU
if __name__ == "__main__":
    run()