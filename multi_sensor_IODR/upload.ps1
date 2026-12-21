# This script has become deprecated and is only here for reference on how to write an upload script

<#
mpremote.exe fs mkdir ./lib
mpremote.exe fs cp ./main.py :main.py
mpremote.exe fs cp ./lib/sensors.py :/lib/
#mpremote.exe fs cp ./lib/config_routine.py :/lib/
mpremote.exe fs cp ./lib/influxdb_lib.py :/lib/
mpremote.exe fs cp ./lib/wifi.py :/lib/
mpremote.exe fs cp ./lib/secrets.py :/lib/
mpremote.exe fs cp ./lib/led_ctrl.py :/lib/
mpremote.exe fs cp ./lib/manual_config.py :/lib/
mpremote.exe fs cp ./lib/oled.py :/lib/
mpremote.exe fs cp ./lib/dpad.py :/lib/
#mpremote.exe mip install github:sparkfun/qwiic_as726x_py
#mpremote.exe mip install github:sparkfun/qwiic_veml6030_py
#mpremote.exe mip install github:sparkfun/qwiic_tca9548a_py
#mpremote.exe mip install github:sparkfun/qwiic_oled_base_py
#mpremote.exe mip install github:jposada202020/MicroPython_STTS22H
#>