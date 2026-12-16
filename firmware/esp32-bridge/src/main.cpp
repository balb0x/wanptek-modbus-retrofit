// Wanptek APS3010 Wi-Fi bridge: main firmware, layers 1-3 (control core, console, status page, HTTP API, MCP server).
// Console on the native USB and on TCP port 23 (tools/bridge_console.py), type "h".
// Design and bring-up notes: hardware/design_log.md.
#include <Arduino.h>

#include "config.h"
#include "console.h"
#include "control.h"
#include "events.h"
#include "ina226.h"
#include "mcp.h"
#include "net.h"
#include "settings.h"

namespace {
void led() {
  // armed: slow blink · disarmed: short flash every 2 s · tripped: fast blink
  ctl::Arm a = ctl::status().arm;
  uint32_t t = millis();
  bool on;
  if (a == ctl::Arm::Tripped) on = (t / 100) % 2;
  else if (a == ctl::Arm::Armed) on = (t / 500) % 2;
  else on = t % 2000 < 60;
  digitalWrite(pins::LED, on);
}
}  // namespace

void setup() {
  pinMode(pins::GATE_EN, OUTPUT);
  digitalWrite(pins::GATE_EN, LOW);  // cut-off open until the control task decides
  pinMode(pins::LED, OUTPUT);
  Serial.begin(115200);
  uint32_t t0 = millis();
  while (!Serial && millis() - t0 < 1500) delay(10);
  Serial.println("\nWanptek APS3010 Wi-Fi bridge (type h)");
  settingsLoad();
  if (!ina::begin()) ev("INA226 not found at 0x40: no current measurement, no hardware trip");
  ina::start();
  ctl::begin();
  net::begin();
  mcp::begin();
  ev("boot");
}

void loop() {
  console::loop();
  net::loop();
  mcp::loop();
  led();
  delay(2);
}
