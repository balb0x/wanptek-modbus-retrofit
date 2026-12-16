#include "control.h"

#include "config.h"
#include "events.h"
#include "ina226.h"
#include "settings.h"

namespace ctl {
namespace {

// ---------------- shared state ----------------
portMUX_TYPE stLock = portMUX_INITIALIZER_UNLOCKED;
Supply sup{};
uint32_t lastOkMs = 0;
Arm armState = Arm::Disarmed;
bool gateOn = false;
bool userDisarmed = false;

void setArm(Arm a) {
  portENTER_CRITICAL(&stLock);
  armState = a;
  portEXIT_CRITICAL(&stLock);
}

void gate(bool on) {
  digitalWrite(pins::GATE_EN, on ? HIGH : LOW);
  portENTER_CRITICAL(&stLock);
  gateOn = on;
  portEXIT_CRITICAL(&stLock);
}

// ---------------- requests from other tasks ----------------
enum class Op : uint8_t { None, Out, SetV, SetI, Arm, Disarm, Rearm, Apply, Scan, Poke };
struct Request {
  Op op;
  float val;
  uint32_t id;
};
Request pending{Op::None, 0, 0};
const char *result = nullptr;
uint32_t doneId = 0;
uint32_t nextId = 0;
SemaphoreHandle_t callerLock, doneSem;
TaskHandle_t task_ = nullptr;

const char *request(Op op, float val, uint32_t timeoutMs = 15000) {
  xSemaphoreTake(callerLock, portMAX_DELAY);
  portENTER_CRITICAL(&stLock);
  uint32_t id = ++nextId;
  pending = {op, val, id};
  portEXIT_CRITICAL(&stLock);
  xTaskNotifyGive(task_);
  const char *res = "timeout";
  uint32_t t0 = millis();
  while (millis() - t0 < timeoutMs) {
    if (xSemaphoreTake(doneSem, pdMS_TO_TICKS(250)) != pdTRUE) continue;
    portENTER_CRITICAL(&stLock);
    bool mine = doneId == id;
    const char *r = result;
    portEXIT_CRITICAL(&stLock);
    if (mine) { res = r; break; }
  }
  xSemaphoreGive(callerLock);
  return res;
}

// ---------------- Modbus (control task only) ----------------
uint16_t crc16(const uint8_t *d, size_t n) {
  uint16_t c = 0xFFFF;
  for (size_t i = 0; i < n; i++) {
    c ^= d[i];
    for (int b = 0; b < 8; b++) c = (c & 1) ? (c >> 1) ^ 0xA001 : c >> 1;
  }
  return c;
}

void uartOpen() {
  Serial1.end();
  Serial1.begin(settings.baud, SERIAL_8N1, pins::MS_RX, pins::MS_TX);
}

uint32_t mbTimeoutMs = 1000;  // the MS51 answers within ~10 ms; generous margin. Shortened during a scan
MbStats stats_{};
uint32_t pollMs = 200;

// Sends req (len bytes + room for the CRC) and waits for `want` bytes. Returns true on a valid reply.
// `exc` gets the Modbus exception code (0 if none).
bool xfer(uint8_t *req, size_t len, uint8_t *r, size_t want, uint8_t &exc) {
  exc = 0;
  req[0] = (uint8_t)settings.id;
  uint16_t c = crc16(req, len);
  req[len] = c & 0xFF;
  req[len + 1] = c >> 8;
  // Character time at the current speed, for the end-of-frame gap
  uint32_t gap = max<uint32_t>(10, 40000UL / settings.baud);
  for (int attempt = 0; attempt < 2; attempt++) {
    // A late reply to an earlier request must not be taken for this one: wait for a silent line
    uint32_t q0 = millis(), qlast = q0;
    while (millis() - qlast < gap * 2 && millis() - q0 < 1500) {
      if (Serial1.available()) { Serial1.read(); qlast = millis(); stats_.stale++; }
      else vTaskDelay(1);
    }
    Serial1.write(req, len + 2);
    Serial1.flush();
    size_t n = 0;
    uint32_t t0 = millis(), last = t0, first = 0;
    while (n < want && millis() - t0 < mbTimeoutMs) {
      if (Serial1.available()) {
        if (!n) first = millis() - t0;
        r[n++] = Serial1.read();
        last = millis();
      } else if (n && millis() - last > gap) break;
      else vTaskDelay(1);
    }
    stats_.tx++;
    if (n == 5 && (r[1] & 0x80) && crc16(r, 3) == (uint16_t)(r[3] | r[4] << 8)) {
      exc = r[2];
      stats_.exceptions++;
      return false;
    }
    if (n == want && r[0] == req[0] && r[1] == req[1] && crc16(r, n - 2) == (uint16_t)(r[n - 2] | r[n - 1] << 8)) {
      stats_.ok++;
      stats_.lastLatency = first;
      if (first > stats_.maxLatency) stats_.maxLatency = first;
      return true;
    }
    if (!n) stats_.timeouts++;
    else {
      stats_.bad++;
      stats_.badLen = n;
      memcpy(stats_.badBytes, r, min<size_t>(n, sizeof stats_.badBytes));
    }
  }
  portENTER_CRITICAL(&stLock);
  sup.errors++;
  portEXIT_CRITICAL(&stLock);
  return false;
}

const char *excText(uint8_t exc) {
  switch (exc) {
    case 0: return "no valid reply from the supply";
    case 6: return "supply busy (settings menu open)";
    case 3: return "value rejected by the supply";
    default: return "Modbus exception";
  }
}

bool bigEndian = false;  // byte order of the last valid read, used for writes

bool poll() {
  uint8_t req[8] = {0, 0x03, 0x00, 0x00, 0x00, 0x08};
  uint8_t r[21];
  uint8_t exc;
  if (!xfer(req, 6, r, 21, exc)) return false;
  const uint8_t *d = r + 3;
  uint16_t st0 = d[0] << 8 | d[1];
  bool big = st0 & 0x0800;
  auto g = [&](int k) -> uint16_t {
    const uint8_t *p = d + 4 + 2 * k;
    return big ? (p[0] << 8 | p[1]) : (p[1] << 8 | p[0]);
  };
  float vdiv = (st0 & 0x10) ? 10 : 100, idiv = (d[3] & 0x10) ? 100 : 1000;
  portENTER_CRITICAL(&stLock);
  sup.on = st0 & 0x100;
  sup.cc = st0 & 0x1000;
  sup.alarm = st0 & 0x2000;
  sup.v = g(0) / vdiv;
  sup.i = g(1) / idiv;
  sup.vSet = g(2) / vdiv;
  sup.iSet = g(3) / idiv;
  sup.vMax = g(4) / vdiv;
  sup.iMax = g(5) / idiv;
  lastOkMs = millis();
  sup.link = true;
  portEXIT_CRITICAL(&stLock);
  bigEndian = big;
  return true;
}

const char *writeCoil(bool on) {
  uint8_t req[8] = {0, 0x05, 0x00, 0x00, (uint8_t)(on ? 0xFF : 0x00), 0x00};
  uint8_t r[8], exc;
  return xfer(req, 6, r, 8, exc) ? nullptr : excText(exc);
}

// Write register 1 (V, 10 mV) or 2 (I, 1 mA), in the supply's byte order (patch protocol, fixed units).
const char *writeReg(int reg, uint16_t raw) {
  uint8_t hi = raw >> 8, lo = raw & 0xFF;
  uint8_t req[11] = {0, 0x10, 0x00, (uint8_t)reg, 0x00, 0x01, 0x02,
                     bigEndian ? hi : lo, bigEndian ? lo : hi};
  uint8_t r[8], exc;
  return xfer(req, 9, r, 8, exc) ? nullptr : excText(exc);
}

Supply snap() {
  portENTER_CRITICAL(&stLock);
  Supply s = sup;
  portEXIT_CRITICAL(&stLock);
  return s;
}

bool linkUp() {
  portENTER_CRITICAL(&stLock);
  bool up = sup.link && millis() - lastOkMs < 1500;
  portEXIT_CRITICAL(&stLock);
  return up;
}

// ---------------- safety sequences (control task only) ----------------
Arm armNow() {
  portENTER_CRITICAL(&stLock);
  Arm a = armState;
  portEXIT_CRITICAL(&stLock);
  return a;
}

void checkTrip() {
  if (!ina::alertActive()) return;
  Arm a = armNow();
  if (a == Arm::Tripped) return;
  gate(false);
  setArm(Arm::Tripped);
  ina::TripInfo t = ina::lastTrip();
  if (t.current >= settings.tripA * 0.8f)
    ev("TRIP: %.2f A peak (limit %.2f A), cut-off open", t.current, settings.tripA);
  else
    ev("TRIP: spike shorter than the 1 ms sampling (limit %.2f A, filter %.2f ms), cut-off open", settings.tripA,
       ina::FILTER_MS[settings.tripFilter]);
  if (linkUp() && snap().on) {
    const char *e = writeCoil(false);
    ev(e ? "could not switch the supply output off: %s" : "supply output switched off%s", e ? e : "");
  }
}

// Waits until the supply reports V < ARM_SAFE_V with its output off. False on timeout or lost link.
bool waitDischarged(uint32_t timeoutMs) {
  uint32_t t0 = millis();
  while (millis() - t0 < timeoutMs) {
    if (poll() && !snap().on && snap().v < ARM_SAFE_V) return true;
    vTaskDelay(pdMS_TO_TICKS(100));
  }
  return false;
}

const char *doArm(const char *why) {
  if (ina::alertActive()) { checkTrip(); return "tripped: rearm first"; }
  if (armNow() == Arm::Armed) return nullptr;
  setArm(Arm::Arming);
  bool restoreOn = false, discharged = false;
  if (poll()) {
    if (snap().on) {
      restoreOn = true;
      if (const char *e = writeCoil(false)) { setArm(Arm::Disarmed); return e; }
    }
    if (!waitDischarged(5000)) {
      setArm(Arm::Disarmed);
      if (restoreOn) writeCoil(true);
      return "supply output did not discharge below 1 V";
    }
    discharged = true;
  } else {
    ev("no Modbus link: closing the cut-off without checking the supply output");
  }
  // The output is off and below ARM_SAFE_V, but what is left in the output capacitors still makes a
  // sub-millisecond spike into a low-impedance load, enough to trip a low limit (seen at 0.5 A into a
  // shorting cable). The trip is blanked while the cut-off closes and restored right after.
  bool blank = discharged;
  if (blank) ina::setTrip(0);
  gate(true);
  vTaskDelay(pdMS_TO_TICKS(30));
  if (blank && !ina::setTrip(settings.tripA)) {
    gate(false);
    setArm(Arm::Disarmed);
    return "INA226 did not accept the trip limit: cut-off left open";
  }
  vTaskDelay(pdMS_TO_TICKS(5));
  if (ina::alertActive()) { checkTrip(); return "tripped while closing the cut-off"; }
  setArm(Arm::Armed);
  portENTER_CRITICAL(&stLock);
  userDisarmed = false;
  portEXIT_CRITICAL(&stLock);
  ev("armed (%s)", why);
  if (restoreOn) {
    if (const char *e = writeCoil(true)) return e;
    ev("supply output back on");
  }
  return nullptr;
}

const char *doDisarm() {
  portENTER_CRITICAL(&stLock);
  userDisarmed = true;
  portEXIT_CRITICAL(&stLock);
  if (armNow() == Arm::Tripped) { gate(false); return nullptr; }
  if (poll() && snap().on) {
    if (const char *e = writeCoil(false)) return e;
    uint32_t t0 = millis();
    while (millis() - t0 < 500 && fabsf(ina::read().current) > 0.05f) vTaskDelay(pdMS_TO_TICKS(10));
  }
  gate(false);
  setArm(Arm::Disarmed);
  ev("disarmed: cut-off open");
  return nullptr;
}

const char *doRearm(const char *why) {
  if (armNow() != Arm::Tripped && !ina::alertActive()) return "not tripped";
  gate(false);
  if (poll() && snap().on) writeCoil(false);
  ina::clearLatch();
  vTaskDelay(pdMS_TO_TICKS(5));
  if (ina::alertActive()) return "ALERT still active";
  setArm(Arm::Disarmed);
  ev("trip cleared (%s)", why);
  return doArm(why);
}

const char *doSet(bool volts, float value) {
  if (!poll()) return "no Modbus link";
  Supply s = snap();
  float lim = volts ? s.vMax : s.iMax;
  float user = volts ? settings.vLimit : settings.iLimit;
  if (user > 0 && user < lim) lim = user;
  if (!(value >= 0) || value > lim + 1e-4f) {
    static char msg[48];
    snprintf(msg, sizeof msg, "out of range: 0 .. %.3f", lim);
    return msg;
  }
  uint16_t raw = (uint16_t)lroundf(value * (volts ? 100 : 1000));
  if (const char *e = writeReg(volts ? 1 : 2, raw)) return e;
  poll();
  return nullptr;
}

// Diagnostics for a dropout: write the voltage setpoint without asking for the link first. If the supply's display
// follows, the MS51 receives and runs the patch, so its TX (D, P1.6) is what fails; if not, look at S or the patch.
const char *doPoke(float value) {
  float lim = settings.vLimit > 0 && settings.vLimit < 30.0f ? settings.vLimit : 30.0f;
  if (!(value >= 0) || value > lim + 1e-4f) return "out of range (0 .. V limit)";
  const char *e = writeReg(1, (uint16_t)lroundf(value * 100));
  static char msg[96];
  snprintf(msg, sizeof msg, "frame sent (%s); check whether the supply now shows %.2f V", e ? e : "and answered", value);
  return msg;
}

const char *doOutput(bool on) {
  if (!on) {
    const char *e = writeCoil(false);
    poll();
    return e;
  }
  if (armNow() == Arm::Tripped) return "tripped: rearm first";
  if (armNow() != Arm::Armed) {
    if (const char *e = doArm("output on")) return e;
  }
  const char *e = writeCoil(true);
  poll();
  return e;
}

// Setpoints changed with the knobs above the user limits are written back to the limit.
// One event per burst of knob turns, not one per correction.
void enforceLimits(const Supply &s) {
  static uint32_t lastEv = 0;
  bool quiet = millis() - lastEv < 3000;
  if (settings.vLimit > 0 && s.vSet > settings.vLimit + 0.005f) {
    if (!writeReg(1, (uint16_t)lroundf(settings.vLimit * 100))) {
      if (!quiet) ev("V setpoint %.2f above the limit: set back to %.2f V", s.vSet, settings.vLimit);
      lastEv = millis();
    }
  }
  if (settings.iLimit > 0 && s.iSet > settings.iLimit + 0.0005f) {
    if (!writeReg(2, (uint16_t)lroundf(settings.iLimit * 1000))) {
      if (!quiet) ev("I setpoint %.3f above the limit: set back to %.3f A", s.iSet, settings.iLimit);
      lastEv = millis();
    }
  }
}

// Link recovery seen to work once (2026-12-08): the link had been silent for minutes, through a power cycle,
// and came back right after a scan sent frames at other speeds and reopened the UART. Repeat that.
void recoverLink() {
  const long others[] = {4800, 9600, 19200};
  long keep = settings.baud;
  mbTimeoutMs = 150;
  for (long b : others) {
    if (b == keep) continue;
    settings.baud = b;
    uartOpen();
    uint8_t req[8] = {0, 0x03, 0x00, 0x00, 0x00, 0x08};
    uint8_t r[21], exc;
    xfer(req, 6, r, 21, exc);
  }
  settings.baud = keep;
  mbTimeoutMs = 1000;
  uartOpen();
}

// Tries every speed of the supply menu with IDs 0..31 (one read each) and reports who answers.
const char *doScan() {
  static char out[160];
  const long bauds[] = {2400, 4800, 9600, 19200};
  mbTimeoutMs = 150;
  long keepBaud = settings.baud;
  int keepId = settings.id;
  out[0] = 0;
  for (long b : bauds) {
    settings.baud = b;
    uartOpen();
    for (int id = 0; id <= 31; id++) {
      settings.id = id;
      uint8_t req[8] = {0, 0x03, 0x00, 0x00, 0x00, 0x08};
      uint8_t r[21], exc;
      bool ok = xfer(req, 6, r, 21, exc);
      if (ok || exc) {
        size_t n = strlen(out);
        snprintf(out + n, sizeof out - n, "%s%ld bps ID %d%s", n ? ", " : "", b, id, exc ? " (exception)" : "");
      }
      if (!ok) checkTrip();
    }
  }
  settings.baud = keepBaud;
  settings.id = keepId;
  mbTimeoutMs = 1000;
  uartOpen();
  if (!out[0]) return "nobody answered at 2400/4800/9600/19200 bps, IDs 0-31";
  return out;
}

void handleRequest() {
  portENTER_CRITICAL(&stLock);
  Request rq = pending;
  pending.op = Op::None;
  portEXIT_CRITICAL(&stLock);
  if (rq.op == Op::None) return;
  const char *res = nullptr;
  switch (rq.op) {
    case Op::Out: res = doOutput(rq.val != 0); break;
    case Op::SetV: res = doSet(true, rq.val); break;
    case Op::SetI: res = doSet(false, rq.val); break;
    case Op::Arm: res = doArm("request"); break;
    case Op::Disarm: res = doDisarm(); break;
    case Op::Rearm: res = doRearm("request"); break;
    case Op::Scan: res = doScan(); break;
    case Op::Poke: res = doPoke(rq.val); break;
    case Op::Apply:
      uartOpen();
      res = ina::setFilter(settings.tripFilter) && ina::setTrip(settings.tripA)
                ? nullptr
                : "INA226 did not accept the trip settings";
      break;
    default: break;
  }
  portENTER_CRITICAL(&stLock);
  result = res;
  doneId = rq.id;
  portEXIT_CRITICAL(&stLock);
  xSemaphoreGive(doneSem);
}

void task(void *) {
  uartOpen();
  if (ina::alertActive()) {
    setArm(Arm::Tripped);
    ev("ALERT latched from before this boot: cut-off kept open, rearm to close it");
  }
  bool bootDone = !settings.autoArm;
  bool prevOn = false, linkWas = false;
  uint32_t lastPoll = 0;
  for (;;) {
    ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(20));
    checkTrip();
    handleRequest();
    if (millis() - lastPoll < pollMs) continue;
    lastPoll = millis();
    bool ok = poll();
    bool up = linkUp();
    if (!up) {
      portENTER_CRITICAL(&stLock);
      sup.link = false;
      portEXIT_CRITICAL(&stLock);
    }
    static uint32_t downSince = 0, lastRecovery = 0, recoveries = 0;
    if (up != linkWas) {
      if (up && recoveries)
        ev("Modbus link up (%ld bps, ID %d) after %lu recovery attempt(s), down %lu s", settings.baud, settings.id,
           (unsigned long)recoveries, (unsigned long)((millis() - downSince) / 1000));
      else
        ev(up ? "Modbus link up (%ld bps, ID %d)" : "Modbus link lost (%ld bps, ID %d)", settings.baud, settings.id);
      if (!up) downSince = millis();
      recoveries = 0;
    }
    linkWas = up;
    if (!up && millis() - downSince > 10000 && millis() - lastRecovery > 30000) {
      lastRecovery = millis();
      recoveries++;
      ev("Modbus link down for %lu s: recovery attempt %lu (frames at other speeds, UART reopened)",
         (unsigned long)((millis() - downSince) / 1000), (unsigned long)recoveries);
      recoverLink();
    }
    if (!bootDone && (up || millis() > 4000)) {
      bootDone = true;
      if (armNow() == Arm::Disarmed)
        if (const char *e = doArm("boot")) ev("could not arm at boot: %s", e);
    }
    if (!ok) continue;
    Supply s = snap();
    enforceLimits(s);
    bool pressedOn = s.on && !prevOn;
    prevOn = s.on;
    if (!pressedOn) continue;
    Arm a = armNow();
    if (a == Arm::Tripped) {
      ev("OUTPUT pressed while tripped: rearming");
      if (!doRearm("front panel")) writeCoil(true);
      prevOn = true;
    } else if (a == Arm::Disarmed && !status().userDisarmed && bootDone) {
      ev("OUTPUT pressed with the cut-off open: arming");
      doArm("front panel");  // switches the output off, waits, closes, switches it back on
      prevOn = true;
    }
  }
}

}  // namespace

const char *armName(Arm a) {
  switch (a) {
    case Arm::Disarmed: return "disarmed";
    case Arm::Arming: return "arming";
    case Arm::Armed: return "armed";
    case Arm::Tripped: return "TRIPPED";
  }
  return "?";
}

void begin() {
  pinMode(pins::GATE_EN, OUTPUT);
  gate(false);
  pinMode(pins::ALERT, INPUT);    // external 10k pull-up
  pinMode(pins::MS_RST, INPUT);   // never drive the MS51 reset
  callerLock = xSemaphoreCreateMutex();
  doneSem = xSemaphoreCreateBinary();
  if (!ina::setFilter(settings.tripFilter) || !ina::setTrip(settings.tripA))
    ev("INA226 did not accept the trip settings");
  xTaskCreatePinnedToCore(task, "ctl", 6144, nullptr, 2, &task_, 1);
}

Status status() {
  Status st;
  portENTER_CRITICAL(&stLock);
  st.s = sup;
  st.s.ageMs = lastOkMs ? millis() - lastOkMs : UINT32_MAX;
  st.arm = armState;
  st.gate = gateOn;
  st.userDisarmed = userDisarmed;
  portEXIT_CRITICAL(&stLock);
  st.alert = ina::alertActive();
  return st;
}

MbStats mbStats() { return stats_; }  // diagnostics: a torn read now and then is harmless
void mbStatsReset() { stats_ = {}; }
void setPollInterval(uint32_t ms) { pollMs = ms < 100 ? 100 : ms; }
uint32_t pollInterval() { return pollMs; }

bool otaAllowed() {
  Status st = status();
  if (st.s.link) return !st.s.on;
  return !st.gate;
}

const char *setOutput(bool on) { return request(Op::Out, on ? 1 : 0); }
const char *setVoltage(float v) { return request(Op::SetV, v); }
const char *setCurrent(float a) { return request(Op::SetI, a); }
const char *arm() { return request(Op::Arm, 0); }
const char *disarm() { return request(Op::Disarm, 0); }
const char *rearm() { return request(Op::Rearm, 0); }
const char *applySettings() { return request(Op::Apply, 0); }
const char *scan() { return request(Op::Scan, 0, 180000); }
const char *poke(float v) { return request(Op::Poke, v); }

}  // namespace ctl
