python -m mpy_cross -o build/main.mpy main.py

python -m mpy_cross -o build/lib/config_routine.mpy lib/config_routine.py
python -m mpy_cross -o build/lib/influxdb_lib.mpy lib/influxdb_lib.py
python -m mpy_cross -o build/lib/led_ctrl.mpy lib/led_ctrl.py
python -m mpy_cross -o build/lib/oled.mpy lib/oled.py
python -m mpy_cross -o build/lib/sensors.mpy lib/sensors.py
python -m mpy_cross -o build/lib/wifi.mpy lib/wifi.py
python -m mpy_cross -o build/lib/manual_config.mpy lib/manual_config.py
python -m mpy_cross -o build/lib/secrets.mpy lib/secrets.py
python -m mpy_cross -o build/lib/dpad.mpy lib/dpad.py
python -m mpy_cross -o build/lib/as7343.mpy lib/as7343.py
python -m mpy_cross -o build/lib/oled_screens.mpy lib/oled_screens.py


# This might need to be adjusted depending on the OS and folder structure being used
python -m mpy_cross -o build/lib/qwiic_veml6030.mpy ../.venv/Lib/site-packages/qwiic_veml6030.py
python -m mpy_cross -o build/lib/qwiic_tca9548a.mpy ../.venv/Lib/site-packages/qwiic_tca9548a.py
python -m mpy_cross -o build/lib/qwiic_as726x.mpy ../.venv/Lib/site-packages/qwiic_as726x.py
