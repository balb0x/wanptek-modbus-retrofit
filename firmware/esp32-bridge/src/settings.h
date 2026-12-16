// User settings kept in NVS (namespace "bridge").
#pragma once
#include <Arduino.h>

struct Settings {
  long baud = 2400;     // Modbus speed (supply menu option 5)
  int id = 0;           // Modbus slave ID (supply menu option 1)
  float vLimit = 0;     // maximum V setpoint accepted and enforced; 0 = supply maximum
  float iLimit = 0;     // maximum I setpoint accepted and enforced; 0 = supply maximum
  float tripA = 10.5f;  // INA226 hardware trip; 0 = disabled
  int tripFilter = 0;   // INA226 shunt conversion time code (ina::FILTER_MS): 0 = 0.14 ms, fastest trip
  bool autoArm = true;  // close the cut-off at boot, so the front panel works as usual
};

extern Settings settings;

void settingsLoad();
void settingsSave();
