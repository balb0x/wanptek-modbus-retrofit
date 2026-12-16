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

// Fast history for the web charts: one point every 20 ms (average of 20 samples), last 30 s.
struct Point {
  uint32_t seq, ms;
  float v, i;
};
constexpr int HISTORY_N = 1500;
constexpr int POINT_MS = 20;
// Copies up to `max` points newer than `after` (oldest first). Returns how many; `last` gets the newest seq.
int history(uint32_t after, Point *out, int max, uint32_t &last);

bool begin();                // configures the chip; false if it does not answer
void start();                // sampling task (1 ms)
Reading read();
TripInfo lastTrip();

bool setTrip(float amps);    // 0 = disabled; applied immediately

// Trip filter = shunt conversion time. The ADC integrates over it, so a spike much shorter than the
// filter (an output capacitor dumping into a short) is averaged out instead of tripping.
constexpr int FILTER_N = 8;
constexpr float FILTER_MS[FILTER_N] = {0.14f, 0.204f, 0.332f, 0.588f, 1.1f, 2.116f, 4.156f, 8.244f};
int filterCode(float ms);    // nearest code for a time in ms
bool setFilter(int code);    // 0 = 0.14 ms (fastest) .. 7 = 8.2 ms
bool alertActive();          // ALERT pin low (tripped, cut-off forced open)
bool clearLatch();           // reads Mask/Enable: releases ALERT if the over-current is gone

}  // namespace ina
