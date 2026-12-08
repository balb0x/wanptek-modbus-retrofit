// Command console, on the USB serial port and on TCP port 23 (one client, the first line must be the
// OTA password). Events are forwarded to the network client as they happen.
// PC client: tools/bridge_console.py (reads the password from firmware/esp32-bridge/.env).
#pragma once
#include <Arduino.h>

namespace console {
void loop();  // call from loop(): serial input, network client, event forwarding
}
