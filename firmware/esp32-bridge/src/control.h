// Control core: one task owns the Modbus link to the MS51 and the cut-off (GATE_EN), and runs the
// safety sequences. Other tasks (console, web) only read snapshots and post blocking requests.
//
// Rules (hardware/design_log.md, bring-up 2026-12-07/08):
//  - The cut-off is closed ("armed") while the bridge is in use, whatever the supply output state, so the
//    supply switches its own output and nothing dumps the output capacitors into the load.
//  - Closing the cut-off onto a charged output trips the INA226 (inrush): before closing it, the supply
//    output is switched off and the firmware waits for V < ARM_SAFE_V, then restores the output.
//  - ALERT low = hardware trip (the cut-off is already open through the diode AND). The firmware then
//    drops GATE_EN, switches the supply output off and stays TRIPPED until a rearm (command, or pressing
//    OUTPUT on the front panel).
//  - The latch survives ESP32 reboots: a trip seen at boot stays TRIPPED.
#pragma once
#include <Arduino.h>

namespace ctl {

enum class Arm : uint8_t { Disarmed, Arming, Armed, Tripped };
const char *armName(Arm a);

struct Supply {
  bool link;          // valid reply in the last 1.5 s
  uint32_t ageMs;     // time since the last valid reply
  uint32_t errors;    // failed transactions since boot
  bool on, cc, alarm;
  float v, i, vSet, iSet, vMax, iMax;
};

struct Status {
  Supply s;
  Arm arm;
  bool gate;          // GATE_EN driven high
  bool alert;         // ALERT pin low
  bool userDisarmed;  // disarmed on purpose: the front panel does not re-arm
};

// Modbus link statistics since boot (diagnostics)
struct MbStats {
  uint32_t tx, ok, timeouts, bad, exceptions, stale;  // stale: bytes of late replies thrown away
  uint32_t lastLatency, maxLatency;                    // ms from the end of the request to the first byte
  uint8_t badLen, badBytes[24];                        // last invalid reply
};
MbStats mbStats();
void mbStatsReset();
void setPollInterval(uint32_t ms);
uint32_t pollInterval();

void begin();
Status status();
bool otaAllowed();    // supply output known to be off (or cut-off open)

// Blocking requests, run by the control task. nullptr = done, otherwise a short error message.
const char *setOutput(bool on);
const char *setVoltage(float v);
const char *setCurrent(float a);
const char *arm();
const char *disarm();
const char *rearm();
const char *applySettings();  // Modbus speed/ID, trip current (after changing `settings`)
const char *poke(float v);    // diagnostics: blind V setpoint write (works without link); returns a message
const char *scan();           // diagnostics: tries every speed and ID 0-31 (~1 min); lists who answered

}  // namespace ctl
