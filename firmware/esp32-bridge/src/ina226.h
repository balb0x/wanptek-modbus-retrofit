// INA226 on the output path: continuous sampling task + hardware trip (ALERT, latched).
#pragma once
#include <Arduino.h>

namespace ina {

struct Reading {
  bool ok;          // last I2C read succeeded
  float vbus;       // V, average of the last ~100 ms
  float current;    // A, average of the last ~100 ms
  float peak;       // A, largest |I| of the last ~100 ms
  uint32_t samples; // total samples taken
  float vNow, iNow; // last single sample (1 ms)
};

struct TripInfo {
  bool seen;        // ALERT went low since boot
  float current;    // largest |I| in the ~20 ms before ALERT went low (A)
  uint32_t atMs;    // millis() when it was seen
};

bool begin();                // configures the chip; false if it does not answer
void start();                // sampling task (1 ms)
Reading read();
TripInfo lastTrip();

bool setTrip(float amps);    // 0 = disabled; applied immediately
bool alertActive();          // ALERT pin low (tripped, cut-off forced open)
bool clearLatch();           // reads Mask/Enable: releases ALERT if the over-current is gone

}  // namespace ina
