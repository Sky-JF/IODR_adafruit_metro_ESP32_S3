"""
screens.py
----------
Builds the text for each OLED screen (21 characters x 8 lines).
Every function returns a list of lines; main.py joins and draws them.

These are pure functions: all changing state is passed in, so nothing here
goes stale when main.py reassigns its globals.
"""

import network                                       
from manual_config import DEVICE_ID, ACTIVE_SENSOR  


def _fit(text, width=6):
    """First `width` characters of text."""
    return str(text)[:width]


def build_summary_lines(latest_results, latest_temp):  
    """
    All-tube OD screen. Tubes 1-4 on the left, 5-8 on the right, temperature
    on its own line. Tubes that are not included, or have no reading yet,
    are left empty.

        Summary of All Tubes:
        1:  0.42   5:  0.31
        2: -0.38   6:
        3:         7:
        4:         8:

        Temp: 23.57
    """
    od = {t: od_val for t, od_val, _, _ in latest_results}

    def cell(tube_num):
        value = _fit("{: .2f}".format(od[tube_num])) if tube_num in od else ""
        return "{}: {:<6}".format(tube_num, value)

    lines = ["Summary of All Tubes:", ""]
    lines += ["{}  {}".format(cell(row + 1), cell(row + 5)) for row in range(4)]
    temp_s = "{:.2f}".format(latest_temp) if latest_temp is not None else ""
    lines += ["", "Temp: {}".format(temp_s)]
    return lines


def build_tube_lines(tube_idx, latest_results, blank_values): 
    """
    Individual tube screen (tube_idx is 0-indexed):

        Tube: 1

        OD:    0.42
        Blank: 1523
        Raw:   1001.70
    """
    tube_num = tube_idx + 1

    blank = blank_values[tube_idx]
    blank_s = str(int(blank)) if blank is not None else ""

    od_s = raw_s = ""
    for t, od_val, _, delta_val in latest_results:
        if t == tube_num:
            od_s  = "{:.2f}".format(od_val)
            raw_s = "{:.2f}".format(delta_val)   # light in (LED on - LED off)
            break

    return ["Tube {} Info:".format(tube_num),
            "",
            "OD:    {}".format(od_s),
            "Blank: {}".format(blank_s),
            "Raw:   {}".format(raw_s)]


def build_blank_lines(blank_values):  
    """
    Blank values screen. Tubes 1-4 on the left, 5-8 on the right. Tubes that
    are not included are left empty.

        Blank Values:

        1: 1523    5: 1400
        2: 1500    6:
        3:         7:
        4:         8:
    """
    def cell(tube_num):
        idx = tube_num - 1
        value = ""
        if idx < len(blank_values) and blank_values[idx] is not None:
            value = _fit(int(blank_values[idx]))
        return "{}: {:<6}".format(tube_num, value)

    lines = ["Blank Values:", ""]
    lines += ["{}  {}".format(cell(row + 1), cell(row + 5)) for row in range(4)]
    return lines


def build_network_lines(last_od_status, last_temp_status,
                        num_failed_uploads):  
    """
    Network info screen:

        Network info:
        WiFi: connected
        SSID: MyNetwork
        IP: 192.168.1.23
        Last upload codes:
        OD:   204
        Temp:
        Failed Uploads:
    """
    wlan = network.WLAN(network.STA_IF)
    connected = wlan.isconnected()
    ip = wlan.ifconfig()[0] if connected else ""
    try:
        ssid = wlan.config("ssid")
    except Exception:
        ssid = ""
    od_s   = "" if last_od_status   is None else str(last_od_status)
    temp_s = "" if last_temp_status is None else str(last_temp_status)
    return ["Network info: ",
            "WiFi: {}".format("connected" if connected else "NOT connected"),
            "SSID: {}".format(_fit(ssid, 15)),
            "IP: {}".format(ip),
            "Last upload codes:",
            "OD:   {}".format(od_s),
            "Temp: {}".format(temp_s),
            "Failed Uploads: {}".format(num_failed_uploads)]


def build_hardware_lines(gain=None, integ_time_ms=None):  
    gain_s  = "" if gain is None else "{:g}x".format(gain)                  
    integ_s = "" if integ_time_ms is None else "{:.1f} ms".format(integ_time_ms)  
    return ["Hardware Info:",
            "",
            "IODR Metro ESP32-S3",
            "IODR ID: {}".format(DEVICE_ID),
            "Sensor: {}".format(ACTIVE_SENSOR),
            "Gain: {}".format(gain_s),                      
            "Integ: {}".format(integ_s)]                    


def build_instruction_lines():
    """
    Instruction screen (21 characters x 8 lines), shown after a short press
    of CENTER. Fill in the text of each line; leave a line as "" to keep it
    empty.
    """
    return ["Instructions:",
            "",
            "L/R: Single tube view",
            "U/D: Summary & info",
            "C press: instructions",
            "C hold:", "blank all or sel tube",]