// Bring-up firmware for the APS3010 Wi-Fi bridge board.
// Serial console over the native USB. Commands (type "h"):
//   scan           I2C scan
//   ina            one INA226 reading (IDs, bus voltage, shunt voltage, current)
//   mon [n]        n readings every 200 ms (default 20)
//   g 0|1          GATE_EN (cut-off MOSFETs) off / on
//   lim <A>|off    hardware over-current trip (INA226 SOL + latch) at <A> amps, or disabled
//   rearm          clear a latched trip (reads Mask/Enable)
//   st             GATE_EN and ALERT pin (does not clear a latched trip)
//   mb [baud] [id] read the 8 MS51 registers over Modbus-RTU (default 2400, id 0; the values are kept)
//   out 0|1        supply output off / on (coil 0)
//   setv <V>       supply voltage setpoint; seti <A> current setpoint (checked against the max registers)
//   wscan          list the Wi-Fi networks in range with their signal (antenna check)
//   ssid <name>    store the network name (spaces allowed); pass <password> stores the password
//   wifi [on|off]  connect / disconnect, or show the connection; it connects by itself at boot
//   rssi [n]       n signal readings, one per second
//   otapass <pw>   store the OTA password (OTA stays disabled until one is stored)
// OTA (ArduinoOTA, port 3232): pio run -e ota -t upload, with the password in WANPTEK_OTA_PASS.
// OTA requests are ignored while GATE_EN is high: rebooting would open the cut-off under load.
// Read-only web page at http://wanptek.local/ (or the IP): signal, VBUS, current, ALERT, GATE_EN.
// GPIO map (hardware/design_log.md): GATE_EN IO5, INA_ALERT IO14, SDA IO13, SCL IO12,
// MS_TX IO17, MS_RX IO18, MS_RST IO8 (left high-impedance), status LED IO21.
#include <Arduino.h>
#include <ArduinoOTA.h>
#include <ESPmDNS.h>
#include <Preferences.h>
#include <WebServer.h>
#include <WiFi.h>
#include <Wire.h>

static const int PIN_GATE_EN = 5;
static const int PIN_ALERT = 14;
static const int PIN_SDA = 13;
static const int PIN_SCL = 12;
static const int PIN_MS_TX = 17;
static const int PIN_MS_RX = 18;
static const int PIN_MS_RST = 8;
static const int PIN_LED = 21;

static const uint8_t INA = 0x40;
static const float SHUNT_OHM = 0.002f;
static const float DEFAULT_LIMIT_A = 2.0f;  // safe default for bench tests

static bool inaWrite(uint8_t reg, uint16_t v) {
  Wire.beginTransmission(INA);
  Wire.write(reg);
  Wire.write(v >> 8);
  Wire.write(v & 0xFF);
  return Wire.endTransmission() == 0;
}

static bool inaRead(uint8_t reg, uint16_t &v) {
  Wire.beginTransmission(INA);
  Wire.write(reg);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(INA, (uint8_t)2) != 2) return false;
  v = (uint16_t)Wire.read() << 8;
  v |= Wire.read();
  return true;
}

static void inaSetup() {
  // AVG = 1, VBUSCT = VSHCT = 140 us, continuous shunt + bus: fastest trip
  if (!inaWrite(0x00, 0x4007)) Serial.println("INA226: no answer at 0x40");
}

static void setLimit(float amps) {
  if (amps <= 0) {
    inaWrite(0x06, 0x0000);
    Serial.println("trip disabled");
    return;
  }
  long lsb = lroundf(amps * SHUNT_OHM / 2.5e-6f);
  if (lsb > 32767) lsb = 32767;
  inaWrite(0x07, (uint16_t)lsb);
  inaWrite(0x06, 0x8001);  // SOL + LEN (latched), ALERT active low
  Serial.printf("trip at %.2f A (Alert Limit = %ld)\n", amps, lsb);
}

static bool inaMeasure(float &vbus, float &ishunt, float &vsh_uV) {
  uint16_t rs, rb;
  if (!inaRead(0x01, rs) || !inaRead(0x02, rb)) return false;
  vsh_uV = (int16_t)rs * 2.5f;
  ishunt = vsh_uV * 1e-6f / SHUNT_OHM;
  vbus = rb * 1.25e-3f;
  return true;
}

static void printStatus() {
  // Only the pin: reading Mask/Enable would clear the latched alert (that is what "rearm" does)
  Serial.printf("GATE_EN=%d  ALERT pin=%s\n", digitalRead(PIN_GATE_EN),
                digitalRead(PIN_ALERT) ? "high (ok)" : "LOW (tripped)");
}

static void cmdIna() {
  uint16_t man = 0, die = 0, cfg = 0;
  inaRead(0xFE, man);
  inaRead(0xFF, die);
  inaRead(0x00, cfg);
  Serial.printf("Manufacturer 0x%04X (0x5449)  Die 0x%04X (0x2260)  Config 0x%04X\n", man, die, cfg);
  float vb, i, vs;
  if (inaMeasure(vb, i, vs))
    Serial.printf("VBUS %.3f V  shunt %.1f uV  I %.3f A\n", vb, vs, i);
  else
    Serial.println("INA226 read failed");
}

static void cmdMon(int n) {
  for (int k = 0; k < n; k++) {
    float vb, i, vs;
    if (!inaMeasure(vb, i, vs)) { Serial.println("INA226 read failed"); return; }
    Serial.printf("%3d  VBUS %7.3f V  I %7.3f A  ALERT %s\n", k, vb, i, digitalRead(PIN_ALERT) ? "-" : "TRIP");
    delay(200);
  }
}

static void cmdScan() {
  int found = 0;
  for (uint8_t a = 1; a < 127; a++) {
    Wire.beginTransmission(a);
    if (Wire.endTransmission() == 0) { Serial.printf("I2C device at 0x%02X\n", a); found++; }
  }
  if (!found) Serial.println("no I2C devices");
}

static uint16_t crc16(const uint8_t *d, size_t n) {
  uint16_t c = 0xFFFF;
  for (size_t i = 0; i < n; i++) {
    c ^= d[i];
    for (int b = 0; b < 8; b++) c = (c & 1) ? (c >> 1) ^ 0xA001 : c >> 1;
  }
  return c;
}

// Modbus link to the MS51: speed and ID set by "mb [baud] [id]", kept for the write commands.
static long mbBaud = 2400;
static int mbId = 0;
static long mbOpenBaud = 0;

struct MbState {
  bool on, cc, alarm, big;
  float vdiv, idiv;
  float v, i, vSet, iSet, vMax, iMax;
};

// Sends a request (CRC appended here) and waits for a reply of `want` bytes.
// Returns the bytes received; prints them when `dump` is set. Exception replies are reported.
static size_t mbXfer(uint8_t *req, size_t len, uint8_t *r, size_t want, bool dump) {
  if (mbOpenBaud != mbBaud) { Serial1.begin(mbBaud, SERIAL_8N1, PIN_MS_RX, PIN_MS_TX); mbOpenBaud = mbBaud; }
  uint16_t c = crc16(req, len);
  req[len] = c & 0xFF;
  req[len + 1] = c >> 8;
  size_t n = 0;
  for (int attempt = 0; attempt < 3; attempt++) {
    while (Serial1.available()) Serial1.read();
    Serial1.write(req, len + 2);
    Serial1.flush();
    n = 0;
    unsigned long t0 = millis(), last = millis();
    while (millis() - t0 < 1000 && n < want) {
      if (Serial1.available()) { r[n++] = Serial1.read(); last = millis(); }
      else if (n && millis() - last > 50) break;
    }
    if (n == 5 && (r[1] & 0x80) && crc16(r, 3) == (uint16_t)(r[3] | r[4] << 8)) {
      Serial.printf("Modbus exception 0x%02X on function 0x%02X%s\n", r[2], r[1] & 0x7F,
                    r[2] == 6 ? " (is the supply in its settings menu?)" : "");
      return 0;
    }
    if (n == want && r[0] == req[0] && crc16(r, n - 2) == (uint16_t)(r[n - 2] | r[n - 1] << 8)) break;
    delay(50);
  }
  if (dump) {
    Serial.printf("Modbus %ld bps id %d -> %u bytes:", mbBaud, mbId, (unsigned)n);
    for (size_t i = 0; i < n; i++) Serial.printf(" %02X", r[i]);
    Serial.println();
  }
  if (n != want || crc16(r, n - 2) != (uint16_t)(r[n - 2] | r[n - 1] << 8)) {
    Serial.println(n ? "invalid reply (length or CRC)" : "no reply: check J4 on the VSGDR pins, baud and ID");
    return 0;
  }
  return n;
}

static bool mbRead(MbState &s, bool dump) {
  uint8_t req[8] = {(uint8_t)mbId, 0x03, 0x00, 0x00, 0x00, 0x08};
  uint8_t r[32];
  if (!mbXfer(req, 6, r, 21, dump)) return false;
  const uint8_t *d = r + 3;
  uint16_t st0 = d[0] << 8 | d[1];
  s.big = st0 & 0x0800;
  auto g = [&](int k) -> uint16_t { const uint8_t *p = d + 4 + 2 * k; return s.big ? (p[0] << 8 | p[1]) : (p[1] << 8 | p[0]); };
  s.vdiv = (st0 & 0x10) ? 10 : 100;
  s.idiv = (d[3] & 0x10) ? 100 : 1000;
  s.on = st0 & 0x100; s.cc = st0 & 0x1000; s.alarm = st0 & 0x2000;
  s.v = g(0) / s.vdiv; s.i = g(1) / s.idiv; s.vSet = g(2) / s.vdiv; s.iSet = g(3) / s.idiv;
  s.vMax = g(4) / s.vdiv; s.iMax = g(5) / s.idiv;
  return true;
}

static void printMb(const MbState &s) {
  Serial.printf("output %s, %s%s | V %.2f  I %.3f | set V %.2f  I %.3f | max V %.2f  I %.3f\n",
                s.on ? "ON" : "off", s.cc ? "CC" : "CV", s.alarm ? ", ALARM" : "",
                s.v, s.i, s.vSet, s.iSet, s.vMax, s.iMax);
}

static void cmdModbus() {
  MbState s;
  if (mbRead(s, true)) printMb(s);
}

// Output on/off: write coil 0 (function 0x05); the reply echoes the request.
static void cmdOut(bool on) {
  uint8_t req[8] = {(uint8_t)mbId, 0x05, 0x00, 0x00, (uint8_t)(on ? 0xFF : 0x00), 0x00};
  uint8_t r[8];
  if (!mbXfer(req, 6, r, 8, false)) return;
  delay(100);
  MbState s;
  if (mbRead(s, false)) printMb(s);
}

// Set V (write register 1) or I (write register 2) with function 0x10, in the supply's byte order.
static void cmdSet(bool volts, float value) {
  MbState s;
  if (!mbRead(s, false)) return;
  float maxv = volts ? s.vMax : s.iMax;
  if (!(value >= 0) || value > maxv) { Serial.printf("out of range: 0 .. %.3f\n", maxv); return; }
  uint16_t raw = (uint16_t)lroundf(value * (volts ? s.vdiv : s.idiv));
  uint8_t hi = raw >> 8, lo = raw & 0xFF;
  uint8_t req[11] = {(uint8_t)mbId, 0x10, 0x00, (uint8_t)(volts ? 1 : 2), 0x00, 0x01, 0x02,
                     s.big ? hi : lo, s.big ? lo : hi};
  uint8_t r[8];
  if (!mbXfer(req, 9, r, 8, false)) return;
  delay(100);
  if (mbRead(s, false)) printMb(s);
}

static void help() {
  Serial.println("commands: scan | ina | mon [n] | g 0|1 | lim <A>|off | rearm | st | h");
  Serial.println("supply:   mb [baud] [id] | out 0|1 | setv <V> | seti <A>");
  Serial.println("Wi-Fi:    wscan | ssid <name> | pass <password> | wifi [on|off] | rssi [n] | otapass <pw>");
}

// ---------------- Wi-Fi ----------------
static Preferences prefs;
static WebServer server(80);
static bool wifiWanted = false, wifiUp = false, webStarted = false, otaStarted = false;

static const char PAGE[] PROGMEM = R"HTML(<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Wanptek bring-up</title>
<style>body{font:16px system-ui,sans-serif;margin:24px;background:#111613;color:#e4eae5}
h1{font-size:1.3rem}.g{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;max-width:700px}
.c{background:#192019;border:1px solid #2b352f;border-radius:8px;padding:10px 12px}
.c b{display:block;font:600 1.6rem ui-monospace,Consolas,monospace}.c span{color:#98a79d;font-size:.85rem}
#e{color:#e5b44f}</style></head><body><h1>Wanptek Wi-Fi bridge: bring-up</h1>
<div class="g"><div class="c"><span>Señal</span><b id="rssi">-</b></div><div class="c"><span>VBUS</span><b id="v">-</b></div>
<div class="c"><span>Corriente</span><b id="i">-</b></div><div class="c"><span>ALERT</span><b id="a">-</b></div>
<div class="c"><span>GATE_EN</span><b id="g">-</b></div><div class="c"><span>Activo</span><b id="up">-</b></div></div>
<p id="e"></p><script>
async function t(){try{const r=await fetch('/status');const s=await r.json();
rssi.textContent=s.rssi+' dBm';v.textContent=s.vbus.toFixed(3)+' V';i.textContent=s.i.toFixed(3)+' A';
a.textContent=s.alert?'TRIP':'ok';g.textContent=s.gate;up.textContent=Math.round(s.uptime)+' s';e.textContent=''}
catch(x){e.textContent='sin conexión'}}setInterval(t,1000);t();</script></body></html>)HTML";

static void webStatus() {
  float vb = 0, i = 0, vs = 0;
  inaMeasure(vb, i, vs);
  char b[160];
  snprintf(b, sizeof b, "{\"rssi\":%d,\"vbus\":%.4f,\"i\":%.4f,\"alert\":%s,\"gate\":%d,\"uptime\":%.1f}",
           WiFi.RSSI(), vb, i, digitalRead(PIN_ALERT) ? "false" : "true", digitalRead(PIN_GATE_EN), millis() / 1000.0);
  server.send(200, "application/json", b);
}

static void otaSetup() {
  if (otaStarted) return;
  prefs.begin("wifi", true);
  String pw = prefs.getString("otapass", "");
  prefs.end();
  if (!pw.length()) { Serial.println("OTA disabled: no password (otapass <pw>)"); return; }
  ArduinoOTA.setHostname("wanptek");
  ArduinoOTA.setMdnsEnabled(false);  // mDNS is handled in wifiLoop()
  ArduinoOTA.setPassword(pw.c_str());
  ArduinoOTA.onStart([] { digitalWrite(PIN_GATE_EN, LOW); Serial.println("OTA: receiving firmware..."); });
  ArduinoOTA.onEnd([] { Serial.println("OTA: done, rebooting"); });
  ArduinoOTA.onError([](ota_error_t e) { Serial.printf("OTA error %u\n", e); });
  ArduinoOTA.begin();
  otaStarted = true;
  Serial.println("OTA ready on port 3232");
}

static void wifiStart() {
  prefs.begin("wifi", true);
  String ssid = prefs.getString("ssid", ""), pass = prefs.getString("pass", "");
  prefs.end();
  if (!ssid.length()) { Serial.println("no network stored: use ssid <name> and pass <password>"); return; }
  WiFi.mode(WIFI_STA);
  WiFi.setHostname("wanptek");
  WiFi.begin(ssid.c_str(), pass.c_str());
  wifiWanted = true;
  Serial.printf("connecting to \"%s\"...\n", ssid.c_str());
}

static void wifiStop() {
  wifiWanted = false;
  WiFi.disconnect(true);
  WiFi.mode(WIFI_OFF);
  Serial.println("Wi-Fi off");
}

static void wifiStatus() {
  if (WiFi.status() == WL_CONNECTED)
    Serial.printf("connected to \"%s\"  IP %s  signal %d dBm  channel %d  http://wanptek.local/\n",
                  WiFi.SSID().c_str(), WiFi.localIP().toString().c_str(), WiFi.RSSI(), WiFi.channel());
  else
    Serial.printf("not connected (%s)\n", wifiWanted ? "trying" : "off");
}

static void wifiLoop() {
  bool up = WiFi.status() == WL_CONNECTED;
  if (up && !wifiUp) {
    if (!webStarted) {
      server.on("/", [] { server.send_P(200, "text/html", PAGE); });
      server.on("/status", webStatus);
      server.begin();
      webStarted = true;
    }
    otaSetup();
    MDNS.end();
    MDNS.begin("wanptek");
    MDNS.addService("http", "tcp", 80);
    if (otaStarted) MDNS.enableArduino(3232, true);
    wifiStatus();
  } else if (!up && wifiUp) {
    Serial.println("Wi-Fi connection lost");
  }
  wifiUp = up;
  if (webStarted) server.handleClient();
}

static void cmdWscan() {
  bool off = WiFi.getMode() == WIFI_OFF;
  if (off) WiFi.mode(WIFI_STA);
  Serial.println("scanning...");
  int n = WiFi.scanNetworks();
  for (int k = 0; k < n; k++)
    Serial.printf("%4d dBm  ch %2d  %s\n", WiFi.RSSI(k), WiFi.channel(k), WiFi.SSID(k).c_str());
  if (n <= 0) Serial.println("no networks found: is the antenna connected to the u.FL?");
  WiFi.scanDelete();
  if (off && !wifiWanted) WiFi.mode(WIFI_OFF);
}

static void cmdRssi(int n) {
  if (WiFi.status() != WL_CONNECTED) { Serial.println("not connected"); return; }
  for (int k = 0; k < n; k++) {
    Serial.printf("%3d  %d dBm\n", k, WiFi.RSSI());
    unsigned long t0 = millis();
    while (millis() - t0 < 1000) { server.handleClient(); delay(5); }
  }
}

static void handle(String line) {
  line.trim();
  if (!line.length()) return;
  int sp = line.indexOf(' ');
  String cmd = sp < 0 ? line : line.substring(0, sp);
  String arg = sp < 0 ? "" : line.substring(sp + 1);
  arg.trim();
  if (cmd == "h" || cmd == "help") help();
  else if (cmd == "scan") cmdScan();
  else if (cmd == "ina") cmdIna();
  else if (cmd == "mon") cmdMon(arg.length() ? arg.toInt() : 20);
  else if (cmd == "g") {
    digitalWrite(PIN_GATE_EN, arg.toInt() ? HIGH : LOW);
    Serial.printf("GATE_EN = %d%s\n", digitalRead(PIN_GATE_EN),
                  (arg.toInt() && !digitalRead(PIN_ALERT)) ? "  (but ALERT is latched: type rearm)" : "");
  } else if (cmd == "lim") setLimit(arg == "off" ? 0 : arg.toFloat());
  else if (cmd == "rearm") { uint16_t me; inaRead(0x06, me); Serial.printf("rearmed, ALERT pin %s\n", digitalRead(PIN_ALERT) ? "high" : "still LOW"); }
  else if (cmd == "st") printStatus();
  else if (cmd == "mb") {
    int sp2 = arg.indexOf(' ');
    if (arg.length()) mbBaud = (sp2 < 0 ? arg : arg.substring(0, sp2)).toInt();
    if (sp2 >= 0) mbId = arg.substring(sp2 + 1).toInt();
    cmdModbus();
  } else if (cmd == "out") {
    if (arg != "0" && arg != "1") { Serial.println("use: out 0|1"); return; }
    cmdOut(arg == "1");
  } else if (cmd == "setv" || cmd == "seti") {
    if (!arg.length()) { Serial.printf("use: %s <value>\n", cmd.c_str()); return; }
    cmdSet(cmd == "setv", arg.toFloat());
  } else if (cmd == "wscan") cmdWscan();
  else if (cmd == "ssid" || cmd == "pass") {
    prefs.begin("wifi", false);
    prefs.putString(cmd.c_str(), arg);
    prefs.end();
    Serial.println(cmd == "ssid" ? "network name stored" : "password stored");
  } else if (cmd == "wifi") {
    if (arg == "on") wifiStart();
    else if (arg == "off") wifiStop();
    else wifiStatus();
  } else if (cmd == "rssi") cmdRssi(arg.length() ? arg.toInt() : 10);
  else if (cmd == "otapass") {
    if (arg.length() < 8) { Serial.println("use at least 8 characters"); return; }
    prefs.begin("wifi", false);
    prefs.putString("otapass", arg);
    prefs.end();
    Serial.println(otaStarted ? "OTA password stored: reboot to apply" : "OTA password stored");
    if (!otaStarted && WiFi.status() == WL_CONNECTED) { otaSetup(); MDNS.enableArduino(3232, true); }
  }
  else Serial.println("unknown command, type h");
}

void setup() {
  pinMode(PIN_GATE_EN, OUTPUT);
  digitalWrite(PIN_GATE_EN, LOW);  // cut-off open at boot
  pinMode(PIN_ALERT, INPUT);       // external 10k pull-up
  pinMode(PIN_MS_RST, INPUT);      // never drive the MS51 reset here
  pinMode(PIN_LED, OUTPUT);
  Serial.begin(115200);
  Wire.begin(PIN_SDA, PIN_SCL, 400000);
  unsigned long t0 = millis();
  while (!Serial && millis() - t0 < 3000) delay(10);
  Serial.println("\nWanptek Wi-Fi bridge: bring-up firmware");
  inaSetup();
  setLimit(DEFAULT_LIMIT_A);
  help();
  prefs.begin("wifi", true);
  bool stored = prefs.getString("ssid", "").length() > 0;
  prefs.end();
  if (stored) wifiStart();
}

void loop() {
  static String line;
  static unsigned long blink = 0;
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') { handle(line); line = ""; }
    else line += c;
  }
  if (millis() - blink > 500) { blink = millis(); digitalWrite(PIN_LED, !digitalRead(PIN_LED)); }
  wifiLoop();
  if (otaStarted) {
    static bool warned = false;
    if (!digitalRead(PIN_GATE_EN)) { ArduinoOTA.handle(); warned = false; }
    else if (!warned) { Serial.println("OTA paused while GATE_EN = 1 (type g 0)"); warned = true; }
  }
}
