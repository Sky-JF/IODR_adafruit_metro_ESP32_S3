"""
main.py — adafruit metro esp32-s3
"""


import machine
import time
import sys

import oled
import sensors as sens
#import config_routine   # Excluded currently since as726x is not in use
import led_ctrl          # NeoPixel / builtin LED setup 
from influxdb_lib import InfluxDBClient
import wifi

import qwiic_veml6030
#import qwiic_as726x           # as726x sensor currently not in use
import qwiic_tca9548a          # SparkFun Qwiic MUX driver

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
# All hardware/deployment constants (including the InfluxDB token from
# secrets.py) now live in manual_config.py.
from manual_config import (
    DEVICE_ID, UPLOAD_INTERVAL_MS, OD_READ_INTERVAL_MS, POINTS_TO_AVERAGE,
    MUX_CHANNELS, ACTIVE_SENSOR,
    VEML6030_GAIN, VEML6030_INTEG_TIME_MS, AS726X_GAIN_CODE,
    SEQUENTIAL_LEDS, 
    INFLUXDB_HOST, INFLUXDB_PORT, INFLUXDB_TOKEN, INFLUXDB_ORG, INFLUXDB_BUCKET,
    I2C_BUS_ID, I2C_SCL_PIN, I2C_SDA_PIN, I2C_FREQ_HZ,
    BLANK_BUTTON_PIN,
)

DEBUG_MODE = True

# ---------------------------------------------------------------------------
# Hardware setup
# ---------------------------------------------------------------------------
i2c0 = machine.I2C(I2C_BUS_ID, scl=machine.Pin(I2C_SCL_PIN),
                   sda=machine.Pin(I2C_SDA_PIN), freq=I2C_FREQ_HZ)  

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

if ACTIVE_SENSOR == "veml6030":
    VEML_SENSORS   = [_make_veml_for_channel(ch) for ch in MUX_CHANNELS]
    AS726X_SENSORS = []
else:
    VEML_SENSORS   = []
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
# Temperature helper (unchanged) [1]
# ---------------------------------------------------------------------------
def get_temperature():
    return None

# ---------------------------------------------------------------------------
# Fast multi-sensor read — single LED pulse, multiple reads
# ---------------------------------------------------------------------------
# Because the LEDs are wired in parallel, one LED-on event lights every tube
# simultaneously. We read all channels inside one wind_up / wind_down
# window — the channel switch is microseconds compared to the millisecond-
# scale integration time of the sensors.
def _read_all_channels_one_shot():
    """
    Performs one ambient + one signal read across all MUX channels using
    a single shared LED pulse. Returns ambient-subtracted readings, one
    per channel, in the same order as MUX_CHANNELS.
    """
    sensor_list = AS726X_SENSORS if ACTIVE_SENSOR == "as726x" else VEML_SENSORS

    # --- ambient (LED off) ---
    led_ctrl.set_tube_leds(led_ctrl.LED_OFF)    
    led_ctrl.set_builtin_led(led_ctrl.LED_OFF)  
    time.sleep(configs["wind_up_time"])
    ambient = []
    for s in sensor_list:
        if ACTIVE_SENSOR == "as726x":
            s.take_measurements()
            ambient.append(s.get_calibrated_orange())
        else:
            ambient.append(float(s.read_light()))

    # --- signal (LED on) ---
    led_ctrl.set_tube_leds(led_ctrl.LED_ON)    
    led_ctrl.set_builtin_led(led_ctrl.LED_ON)  
    time.sleep(configs["wind_up_time"])
    signal = []
    for s in sensor_list:
        if ACTIVE_SENSOR == "as726x":
            s.take_measurements()
            signal.append(s.get_calibrated_orange())
        else:
            signal.append(float(s.read_light()))

    led_ctrl.set_tube_leds(led_ctrl.LED_OFF)    
    led_ctrl.set_builtin_led(led_ctrl.LED_OFF)  
    time.sleep(configs["wind_down_time"])

    # +0.1 to avoid log(0) downstream, matching sensors.py behaviour [4]
    return [signal[i] - ambient[i] + 0.1 for i in range(len(sensor_list))]


def read_light_all_tubes(points_to_average=POINTS_TO_AVERAGE):
    """Average several one-shot reads across all tubes."""
    if SEQUENTIAL_LEDS:
        sensor_list = AS726X_SENSORS if ACTIVE_SENSOR == "as726x" else VEML_SENSORS
        return sens.read_all_sequential(sensor_list, ACTIVE_SENSOR, configs,
                                        points_to_average)

    n = len(MUX_CHANNELS)
    accum = [0.0] * n
    for _ in range(points_to_average):
        readings = _read_all_channels_one_shot()
        for i in range(n):
            accum[i] += readings[i]
    return [v / points_to_average for v in accum]


# ---------------------------------------------------------------------------
# OD calculation per tube [4]
# ---------------------------------------------------------------------------
def read_od_all_tubes():
    light_in = read_light_all_tubes(POINTS_TO_AVERAGE)
    results = []
    for i, val in enumerate(light_in):
        blank = blank_values[i] if blank_values[i] is not None else val
        od    = sens.compute_od(val, blank)
        results.append((i + 1, od))           # tube numbers are 1-indexed
    return results

# read the OD of a single tube (0-indexed), used by the non-blocking loop
def read_od_one_tube(tube_idx):
    if ACTIVE_SENSOR == "as726x":
        sensor_list = AS726X_SENSORS
    elif ACTIVE_SENSOR == "veml6030":
        sensor_list = VEML_SENSORS
    val   = sens.read_one_tube_sequential(sensor_list[tube_idx], ACTIVE_SENSOR, configs, tube_idx, POINTS_TO_AVERAGE)
    blank = blank_values[tube_idx] if blank_values[tube_idx] is not None else val
    od    = sens.compute_od(val, blank)
    return (tube_idx + 1, od)             # tube numbers are 1-indexed

# ---------------------------------------------------------------------------
# Blank
# ---------------------------------------------------------------------------
def set_blank():
    global blank_values
    print("Setting blank values for sensor:", ACTIVE_SENSOR)
    blank_values = read_light_all_tubes(POINTS_TO_AVERAGE)
    configs["blank"]     = blank_values
    configs["blank_set"] = True
    print("Blank set:", blank_values)


# ---------------------------------------------------------------------------
# InfluxDB upload [3]
# ---------------------------------------------------------------------------
def upload_to_influxdb(od_results):
    wifi.reconnect_if_needed()
    print("Uploading to InfluxDB...")
    db.write_od_data(DEVICE_ID, od_results)

    temp = get_temperature()
    if temp is not None:
        db.write_temperature(DEVICE_ID, temp)
        print("Temperature uploaded: {:.2f} °C".format(temp))
    else:
        pass
        #print("No temperature sensor found, skipping temperature upload.")


def average_od_readings(reading_list):
    if not reading_list:
        return []
    num_tubes = len(reading_list[0])
    result = []
    for t in range(num_tubes):
        tube_num = reading_list[0][t][0]
        valid    = [r[t][1] for r in reading_list if r[t][1] >= -1.0]
        avg      = sum(valid) / len(valid) if valid else -1.0
        result.append((tube_num, avg))
    return result


# ---------------------------------------------------------------------------
# Timing state
# ---------------------------------------------------------------------------
last_od_read_time    = time.ticks_ms()
last_upload_time     = time.ticks_ms()
accumulated_readings = []

# state for the one-tube-per-pass read cycle
od_cycle_active  = False   # True while a cycle is partway through the tubes
od_tube_idx      = 0       # next tube (0-indexed) to read in the current cycle
od_cycle_results = []      # (tube_num, od) tuples collected so far this cycle

blank_button = machine.Pin(BLANK_BUTTON_PIN, machine.Pin.IN, machine.Pin.PULL_UP)  


# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------
def setup():
    if oled.init():
        print("OLED initialized successfully")
    else:
        print("Failed to initialize OLED")

    print("IODR Adafruit Metro ESP32-S3 MicroPython (MUX) — starting up")
    print("Active sensor:", ACTIVE_SENSOR)
    print("Device ID:", DEVICE_ID)

    oled.write(
        f"IODR Metro ESP32-S3 ID: {DEVICE_ID}  Sensor: {ACTIVE_SENSOR}"
    )

    wifi.connect()

    if ACTIVE_SENSOR == "veml6030":
        for i, veml in enumerate(VEML_SENSORS):
            if not veml.begin():
                print("VEML6030 tube {} not found.".format(i + 1))
            else:
                veml.set_gain(VEML6030_GAIN)                  
                veml.set_integ_time(VEML6030_INTEG_TIME_MS)   
                print("VEML6030 tube {} on MUX ch {} initialised."
                      .format(i + 1, MUX_CHANNELS[i]))

    elif ACTIVE_SENSOR == "as726x":
        for i, s in enumerate(AS726X_SENSORS):
            if not s.is_connected():
                print("AS726x tube {} not connected.".format(i + 1))
            elif not s.begin():
                print("AS726x tube {} failed to begin.".format(i + 1))
            else:
                s.set_gain(AS726X_GAIN_CODE)   
                print("AS726x tube {} on MUX ch {} initialised."
                      .format(i + 1, MUX_CHANNELS[i]))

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

    print("\nSetting blank values — ensure tube holders contain blank solution.")
    set_blank()
    print("Blank set. Starting continuous data collection.\n")


# ---------------------------------------------------------------------------
# Main loop [1]
# ---------------------------------------------------------------------------
def loop():
    global last_od_read_time, last_upload_time, accumulated_readings
    global od_cycle_active, od_tube_idx, od_cycle_results

    # --- OD read cycle: start a new cycle when the interval has elapsed ---
    now = time.ticks_ms()
    if (not od_cycle_active and time.ticks_diff(now, last_od_read_time) >= OD_READ_INTERVAL_MS):
        od_cycle_active  = True
        od_tube_idx      = 0
        od_cycle_results = []

    # --- OD read cycle: read one tube per pass through loop() ---
    if od_cycle_active:
        if SEQUENTIAL_LEDS:
            tube_num, od_val = read_od_one_tube(od_tube_idx)
            print("Tube {}: OD = {:.4f}".format(tube_num, od_val))
            od_cycle_results.append((tube_num, od_val))
            od_tube_idx += 1
            cycle_done = od_tube_idx >= len(MUX_CHANNELS) # Only enable sending data after all tubes have data to be sent
        else:
            # shared-pulse mode lights all tubes together, so it can't be
            # split per tube; read everything in one pass (blocking, as before)
            od_cycle_results = read_od_all_tubes()
            for tube_num, od_val in od_cycle_results:
                print("Tube {}: OD = {:.4f}".format(tube_num, od_val))
            cycle_done = True

        # cycle finished, so store results and restart the interval timer
        if cycle_done:
            print()
            accumulated_readings.append(od_cycle_results)
            od_cycle_active  = False
            od_cycle_results = []
            last_od_read_time = time.ticks_ms()

    # --- Upload cycle ---
    if cycle_done and time.ticks_diff(time.ticks_ms(), last_upload_time) >= UPLOAD_INTERVAL_MS:
        if accumulated_readings:
            averaged = average_od_readings(accumulated_readings)
            upload_to_influxdb(averaged)
            accumulated_readings = []
        last_upload_time = time.ticks_ms()

    # --- Blank button ---
    if blank_button.value() == 0:
        print("Blank button pressed — re-calibrating...")
        set_blank()
        accumulated_readings = []
        # discard any half-finished cycle so old and new blanks aren't mixed
        od_cycle_active  = False
        od_tube_idx      = 0
        od_cycle_results = []
        last_od_read_time = time.ticks_ms()
        print("Re-blank complete.")

    time.sleep_ms(3)


# ---------------------------------------------------------------------------
if __name__ == "__main__":
    # For debugging, use this infinite loop to connect mpremote before running
    # In REPL mode of mpremote, type `import main` to intialize the program
    # Then, type START to exit the infinite loop below
    if DEBUG_MODE:
        print("Waiting for START command...")

        while True:
            try:
                line = input()
                if line.strip() == "START":
                    print("Starting program...")
                    break
            except Exception:
                pass

    setup()
    try:
        while True:
            loop()
    except (KeyboardInterrupt, SystemExit):
        print("\nStopping data collection.")
        led_ctrl.set_tube_leds(led_ctrl.LED_OFF)    
        led_ctrl.set_builtin_led(led_ctrl.LED_OFF)  
        mux.disable_all()
        sys.exit(0)

# Function for compiled code
# def run():
#     import gc
#     gc.collect()
#     setup()
#     try:
#         while True:
#             loop()
#     except (KeyboardInterrupt, SystemExit):
#         print("\nStopping data collection.")
#         led_ctrl.set_tube_leds(led_ctrl.LED_OFF)
#         led_ctrl.set_builtin_led(led_ctrl.LED_OFF)
#         mux.disable_all()
#         sys.exit(0)