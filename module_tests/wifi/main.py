import network
import time

wlan = network.WLAN(network.STA_IF)

print("Interface active:", wlan.active())
wlan.active(True)

print("Interface after activation:", wlan.active())
print("Scanning networks...")

networks = wlan.scan()

for net in networks:
    print(net[0], net[3])  # SSID, RSSI