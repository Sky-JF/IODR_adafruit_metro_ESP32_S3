"""
manual_config.py
----------------
Constants that must be configured by hand to match the physical hardware
and deployment of each IODR unit. Edit this file when building, rewiring,
or relocating a device; no other file should need hardware-specific edits.

Secrets (WiFi credentials, InfluxDB API token) remain in secrets.py.
LED colour intensities remain in led.py (TUBE_LED_COLOR).
"""

from secrets import INFLUX_DB_API_TOKEN

# ---------------------------------------------------------------------------
# Device identity and timing
# ---------------------------------------------------------------------------
DEVICE_ID           = 1
UPLOAD_INTERVAL_MS  = 90_000
OD_READ_INTERVAL_MS = 800
POINTS_TO_AVERAGE   = 5

# ---------------------------------------------------------------------------
# Sensors / MUX
# ---------------------------------------------------------------------------
# Which MUX channels host the sensors (one sensor per channel)
# Also, remember to select the correct NeoPixel LEDs below and that the channel order in this tuple matters!
MUX_CHANNELS = (4, 5, 6, 7) # (3, 2)  #(2, 1) 

# Which sensor corresponds to each MUX channel ("veml6030", "as7343", or "as726x")
ACTIVE_SENSOR = "veml6030" 

# Sensor settings applied to every tube during main.setup()
VEML6030_GAIN          = 0.125   # valid: 2, 1, 0.25, 0.125
VEML6030_INTEG_TIME_MS = 100.0   # valid: 25, 50, 100, 200, 400, 800
AS726X_GAIN_CODE       = 2       # 0 = 1x, 1 = 3.7x, 2 = 16x, 3 = 64x
AS7343_GAIN            = 16      # Valid values from 0.5 to 2048, check sensor documentation

# LED read mode:
#   True  -> only one tube LED lit at a time, cycling through the tubes on
#            every read (no light crosstalk between tubes; slower)
#   False -> all tube LEDs lit together in one shared pulse (original behaviour)
# Tube order: NP_IDX[i] must light the tube read by MUX_CHANNELS[i].
SEQUENTIAL_LEDS = True

# ---------------------------------------------------------------------------
# InfluxDB
# ---------------------------------------------------------------------------
INFLUXDB_HOST   = "olsonlab-iodr.kiewit.dartmouth.edu"
INFLUXDB_PORT   = 8086
INFLUXDB_TOKEN  = INFLUX_DB_API_TOKEN
INFLUXDB_ORG    = "olsonlab"
INFLUXDB_BUCKET = "iodr_test"

# ---------------------------------------------------------------------------
# I2C bus
# ---------------------------------------------------------------------------
# NOTE: the qwiic MUX / sensor drivers are created without an i2c argument
# and use the qwiic_i2c default bus; these values apply to machine.I2C
# objects created directly in main.py and sensors.py.
I2C_BUS_ID  = 0
I2C_SCL_PIN = 48
I2C_SDA_PIN = 47
I2C_FREQ_HZ = 100_000

# ---------------------------------------------------------------------------
# Buttons
# ---------------------------------------------------------------------------
BLANK_BUTTON_PIN = 14   # active-low, internal pull-up

# ---------------------------------------------------------------------------
# LEDs
# ---------------------------------------------------------------------------
#NeoPixel LED Setup
NUM_NP_LEDS = 8 # total number of neopixels
NP_PIN  = 7
# Which NeoPixel LEDs are being used [0-7] (e.g. `(4, 5, 6, 7)`)
# Remember that the NeoPixel order matters in this tuple!
NP_IDX = (4, 5, 6, 7) # (0, 1) #(1, 2) 

BUILTIN_LED_PIN = 13