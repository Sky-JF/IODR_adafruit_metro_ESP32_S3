# IODR_adafruit_metro_ESP32_S3

Second iteration of the IODR Device for the Olson Lab. The current project uses a Adafruit Metro ESP32-S3 Development Board and more advanced and higher accuracy sensors, such as the as726x and veml6030 produced by Sparkfun. 

The IODR collects optical density/absorbance data of samples in test tubes and uploads them to a locally run database that can be accessed by the IODR frontend server. The frontend data viewing interface is hosted on Heroku and was developed by another previous undergraduate in the Olson lab, Raif Olson. Find related links in the Additional Projects section.

This project also features other programs that can be used to test the accuracy of the sensors used in the IODR. All of the programs in this repository are mainly coded in micropython. Some powershell scripts are provided for automating certain interactions with the development board.

## Navigation
This repository features three main programs for the development board:
- `./CLI_controller/`

  This program provides a CLI to manually control the IODR. The controller allows for selection and configuration of different sensors (veml6030, temt6000, as726x), measuring of optical density or sensor light values, automatic data collection of all sensor configurations, as well as saving data to download onto a computer. *The pin numbers need to be updated from the Sparkfun IoT redboard to the Adafruit Metro ESP32-S3 to be functional with the new board.*
  This program contains 2 scripts to download data collected while using the CLI:
  - `retreive_data.ps1`
    
    Retreives data collected manually
  - `retreive_full_settings_test.ps1`

    Retreives data collected from the test for all settings for both the veml6030 and the as726x sensors
- `./single_sensor_IODR/`

  This program functions like the Arduino Giga IODR, collecting data and sending it to the database, but with only one sensor. *This program is currently deprecated since it has not been updated to function with the Adafruit Metro ESP32-S3. This program currently only functions with the Sparkfun IoT Redboard. Minor changes can be made to implement it in the new board. However, the `multi_sensor_IODR` program contains more features exclusive to the Adafruit board and compatibility with single-sensor setups (adjust `manual_configs.py` to set up a single-sensor IODR).* 
- `./multi_sensor_IODR/`

  This program implements reading of multiple sensors to calculate the optical density of test tubes. This also implements several additional features such as a OLED screen, directional pad control, and a temperature sensor. 

Note: `./singe_sensor_IODR/` and `./multi_sensor_IODR/` both contain a file `secrets.py` which should be included in the `./lib` folder and which should contain sensitive information that is uploaded to the board. To create one of these files locally, use the `secrets_template.py`, fill in its variables, and rename it to `secrets.py`. 

Additionally, several tests for different modules of each main program is included in `./module_tests`. To run these tests, simply upload the files and observe their serial output. Some of these files use pin numbers from the Sparkfun IoT Redboard that need to be updated to be compatible with the Adafruit Metro ESP32-S3.

The folder `./Physical_parts` contains the files used to 3D print the physical parts used in this project. 

**IMPORTANT NOTE**: some pin definitions in the `./module_tests`, `./CLI_controller/`, and `./singe_sensor_IODR/` have not been modified since they were ported from the Sparkfun IoT Redboard port into the Adafruit Metro ESP32-S3. As such, these programs may not be compatible if their pin numbers are not changed. All pin numbers in `multi_sensor_IODR` are up-to-date, so they should be used as a reference. Also use the `./Physical_parts/adafruit_products_adafruitMetroEsp32S3prettyPins.png` as a reference when finding pin numbers for the Metro ESP32-S3. The SDA and SCL pins for the QWIIC connecter in the Metro ESP32-S3 are pins 47 and 48, respectively. 

## Setup
Before uploading any programs to the Sparkfun development board, make sure the correct micropython firmware is uploaded first.
1. Download the [SparkFun MicroPython Firmware Uploader](https://github.com/sparkfun/SparkFun_MicroPython_Firmware_Uploader) 
2. Press the boot button on the development board
3. Select the serial port connected to the development board
4. Choose the `ESP32_GENERIC-20251209-v1.27.0.bin` firmware file
5. Flash the firmware
6. Reboot the board

## How to use
This repository features two types of powershell scripts for Windows which are used to interact with the development board:
- `upload.ps1`
  This script uploads each python file to the development board in order to program it. There is a specific `upload.ps1` that uploads all necessary files for each of the main programs. 
  - To upload a local file to the development board, use the command `mpremote.exe fs cp <local_file_path> :<microprocessor_file_path>` (e.g. `mpremote.exe fs cp ./lib/wifi.py :/lib/`).
  - To upload a file from github, use the command `mpremote.exe mip install github:<github_user>/<github_repository>` (e.g. `mpremote.exe mip install github:sparkfun/qwiic_veml6030_py`). Before uploading this file, make sure it is installed through pip.
- `connect.ps1`
  This script establishes serial communication with the boards and functions as a serial output/input for the program that is currently running on the development board. By default, this script enters REPL mode, which allows execution of python code inputted through the connection. To run any main file with the Metro ESP32-S3, input `import main` into the REPL command line, then input `main.run()`.
- `compile.ps1`
  This script compiles all the `.py` files into `.mpy`, which optimizes file sizes. This is necessary as the Adafruit Metro ESP32-S3 only has 2 MB of RAM. All python files need to be written to RAM before being executed and the micropython wifi modules requires almost 1 MB of RAM to function. 
- `upload_compile.ps1`
  This script is identical to `upload.ps1`. However, this script uploads the `.mpy` versions of the software used by the IODR. Make sure only either the `.py` or `.mpy` are being uploaded to the microprocessor so space is not being wasted by duplicate files. The command `mpremote.exe fs rm <filename>` can be used to delete files saved in flash in the microprocessor. 

## Dependencies
- `mpremote` This package allows for executing some commands in the microcontroller as if it were a shell. This package is mainly used for uploading files to the development board and to establish serial communication.
- `sparkfun_qwiic-as726x` This package includes the library used to interface with the as726x sensor through I2C.
- `sparkfun_qwiic_i2c` This package includes the dependencies needed to use the I2C interface that is provided by Sparkfun.
- `sparkfun_qwiic_veml6030` This package includes the library used to interface with the veml6030 sensor through I2C.
- `sparkfun_qwiic_tca9548a` This package includes the library used to control the qwiic MUX component. 

### How to install (Windows)
1. Make sure python and pip are installed in your computer
2. Activate python virtual environment
  ```
  py -m venv .venv
  .\.venv\Scripts\activate
  ```
3. Install dependencies
  ```
  pip install -r requirements.txt
  ```

### Other useful dependencies
- esptool 
  Used for uploading firmware to esp32 boards. To update the firmware in a (ESP32) board, download the firmware of the board being used [here](https://micropython.org/download/ESP32_GENERIC_S3/) and use the following commands (in windows):
  ```
    esptool --port <USB port address> erase-flash
    esptool --port <USB port address> write-flash 0x0 <path to binary file>
  ```
  Windows command to find USB port address: `Get-PnpDevice -Class Ports -Status OK | Select-Object FriendlyName`

## Hardware used in this project
- [Adafruit Metro ESP32-S3 ](https://www.adafruit.com/product/5500?srsltid=AYCX9vJkIcT8WzNvKQHmqLE37ul7yZeJrD59aEqsgYIGBsPurlW5kVry)
- SparkFun Ambient Light Sensor - VEML6030 (Qwiic)
- SparkFun Ambient Light Sensor Breakout - TEMT6000
- SparkFun Spectral Sensor Breakout - AS726x Visible (Qwiic)
- SparkFun Spectral Sensor - AS7343 (Qwiic)
- SparkFun QWIIC Directional Pad
- SparkFun QWIIC OLED 1.3" (8 rows by 21 columns)
- SparkFun Temperature Sensor - STTS22H (Qwiic)

## Additional Projects
- [Frontend data viewer](https://iodr-605db139538a.herokuapp.com)
- [GitHub repository for frontend data viewer](https://github.com/danolson1/IODR_project?tab=readme-ov-file#readme)
- [Thingspeak data webpage](https://thingspeak.mathworks.com/channels/469909)
- [Arduino Giga IODR repository](https://github.com/Sky-JF/IODR_Device)

## D-pad controls
- Left and right: Change screen from summary of all tubes (temperature and OD data) to individual tube data (blank values, raw readings, and OD) screens.
- Up and down: Change screen to one of the following: summary of all tubes, network information, hardware information, or blank values of all tubes.
- Center: Hold for 1.5 seconds to blank. If the current screen is the tube summary screen, then all tubes are blanked. If the screen corresponds to a selected tube, then only that tube will be blanked. Press for less than 1.5 seconds to view instructions. 

## **IMPORTANT NOTES**
- Only use SHORT WIRES to connect the qwiic OLED to the closest qwiic connection to the Metro ESP32-S3. Longer wires may cause unpredictable behavior in the I2C bus (such as signals with incorrect timing). 
- Decreasing the I2C frequency can decrease how often the above issue occurs. However, this also slows down the OLED. 100 kHz was the selected middle ground to increase consistency. 
- As specified in `config_routine.py`, the saturation value for the AS7343 sensor still needs to be determined and inputted into the file in order for it to find the optimal integration time. 