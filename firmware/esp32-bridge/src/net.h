// Wi-Fi (station), mDNS (wanptek.local), OTA and the read-only status page.
// Network name, password and OTA password live in NVS namespace "wifi" (same keys as the bring-up firmware).
#pragma once
#include <Arduino.h>

namespace net {
void begin();          // connects if a network is stored
void loop();           // call from loop()
void start();          // connect now
void stop();
void printStatus(Print &out);
void scan(Print &out);
bool storeCredential(const char *key, const String &value);  // "ssid", "pass", "otapass"
}  // namespace net
