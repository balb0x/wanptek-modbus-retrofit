// Board constants (hardware/design_log.md, GPIO map).
#pragma once
#include <Arduino.h>

namespace pins {
constexpr int GATE_EN = 5;   // MOSFET driver enable, pull-down: cut-off open at boot
constexpr int ALERT = 14;    // INA226 ALERT, open drain with 10k pull-up; low also opens the cut-off (diode AND)
constexpr int SDA = 13;
constexpr int SCL = 12;
constexpr int MS_TX = 17;    // UART1 TX -> S of VSGDR (MS51 RX)
constexpr int MS_RX = 18;    // UART1 RX <- D of VSGDR (MS51 TX)
constexpr int MS_RST = 8;    // R of VSGDR: left high-impedance, never driven
constexpr int LED = 21;
}  // namespace pins

constexpr uint8_t INA_ADDR = 0x40;
constexpr float SHUNT_OHM = 0.002f;
constexpr float TRIP_MAX_A = 40.0f;  // INA226 shunt range: 81.9 mV / 2 mOhm

// Supply output voltage below which closing the cut-off does not dump the output capacitors into the load.
constexpr float ARM_SAFE_V = 1.0f;
