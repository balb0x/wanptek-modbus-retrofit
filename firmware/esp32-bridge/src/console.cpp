#include "console.h"

#include <Preferences.h>
#include <WiFi.h>

#include "config.h"
#include "control.h"
#include "events.h"
#include "ina226.h"
#include "net.h"
#include "settings.h"

namespace console {
namespace {

WiFiServer tcp(23);
WiFiClient client;
bool tcpStarted = false, authed = false;
int failures = 0;
uint32_t lastInput = 0, evSeen = 0;
String serialLine, netLine;

void help(Print &o) {
  o.println(
      "supply:  st | on | off | v <V> | i <A> | mon [n] | log | mbstat [reset] | poll <ms>\n"
      "cut-off: arm | disarm | rearm | trip <A>|off | tripfilter <ms> (0.14 .. 8.2)\n"
      "limits:  limit v <V>|off | limit i <A>|off | autoarm 0|1 | modbus <baud> <id>\n"
      "Wi-Fi:   wifi [on|off] | wscan | ssid <name> | pass <password> | otapass <pw> | apitoken <token> | reboot | bye");
}

void report(Print &o, const char *err) { o.println(err ? String("error: ") + err : String("ok")); }

void printStatus(Print &o) {
  ctl::Status st = ctl::status();
  ina::Reading r = ina::read();
  const ctl::Supply &s = st.s;
  if (s.link)
    o.printf("supply:  output %s %s%s | V %.2f  I %.3f | set %.2f V  %.3f A | max %.2f V  %.3f A\n",
             s.on ? "ON" : "off", s.cc ? "CC" : "CV", s.alarm ? " ALARM" : "", s.v, s.i, s.vSet, s.iSet, s.vMax,
             s.iMax);
  else
    o.printf("supply:  no Modbus link (%ld bps, ID %d, %lu errors)\n", settings.baud, settings.id,
             (unsigned long)s.errors);
  o.printf("bridge:  %s  gate %d  ALERT %s | INA %.3f V  %.3f A (peak %.3f A)%s\n", ctl::armName(st.arm), st.gate,
           st.alert ? "LOW" : "ok", r.vbus, r.current, r.peak, r.ok ? "" : "  INA226 NOT READING");
  String trip = settings.tripA > 0
                    ? String(settings.tripA, 2) + " A, filter " + String(ina::FILTER_MS[settings.tripFilter], 2) + " ms"
                    : "off";
  String vl = settings.vLimit > 0 ? String(settings.vLimit, 2) + " V" : "supply max";
  String il = settings.iLimit > 0 ? String(settings.iLimit, 3) + " A" : "supply max";
  o.printf("limits:  trip %s | V %s | I %s | autoarm %d | Modbus %ld bps ID %d, %lu errors", trip.c_str(), vl.c_str(),
           il.c_str(), settings.autoArm, settings.baud, settings.id, (unsigned long)s.errors);
  ina::TripInfo t = ina::lastTrip();
  if (t.seen) o.printf(" | last trip %.2f A, %.0f s ago", t.current, (millis() - t.atMs) / 1000.0);
  o.println();
  net::printStatus(o);
  o.printf("uptime %.0f s, free heap %u\n", millis() / 1000.0, (unsigned)ESP.getFreeHeap());
}

void monitor(Print &o, int n) {
  if (n < 1) n = 1;
  if (n > 400) n = 400;
  for (int k = 0; k < n; k++) {
    ctl::Status st = ctl::status();
    ina::Reading r = ina::read();
    o.printf("%3d  supply %s %6.2f V %6.3f A | INA %6.3f V %6.3f A | %s\n", k, st.s.on ? "ON " : "off", st.s.v,
             st.s.i, r.vbus, r.current, ctl::armName(st.arm));
    uint32_t t0 = millis();
    while (millis() - t0 < 250) { net::loop(); delay(5); }
  }
}

float parseLimit(const String &a) { return a == "off" ? 0 : a.toFloat(); }

void handle(String line, Print &o) {
  line.trim();
  if (!line.length()) return;
  int sp = line.indexOf(' ');
  String cmd = sp < 0 ? line : line.substring(0, sp);
  String arg = sp < 0 ? "" : line.substring(sp + 1);
  arg.trim();
  if (cmd == "h" || cmd == "help") help(o);
  else if (cmd == "st") printStatus(o);
  else if (cmd == "on") report(o, ctl::setOutput(true));
  else if (cmd == "off") report(o, ctl::setOutput(false));
  else if (cmd == "v" && arg.length()) report(o, ctl::setVoltage(arg.toFloat()));
  else if (cmd == "i" && arg.length()) report(o, ctl::setCurrent(arg.toFloat()));
  else if (cmd == "mon") monitor(o, arg.length() ? arg.toInt() : 20);
  else if (cmd == "log") evDump(o);
  else if (cmd == "mbstat") {
    if (arg == "reset") { ctl::mbStatsReset(); o.println("ok"); return; }
    ctl::MbStats m = ctl::mbStats();
    o.printf("requests %lu  ok %lu  timeouts %lu  invalid %lu  exceptions %lu  stale bytes %lu\n",
             (unsigned long)m.tx, (unsigned long)m.ok, (unsigned long)m.timeouts, (unsigned long)m.bad,
             (unsigned long)m.exceptions, (unsigned long)m.stale);
    o.printf("reply latency: last %lu ms, max %lu ms | poll every %lu ms\n", (unsigned long)m.lastLatency,
             (unsigned long)m.maxLatency, (unsigned long)ctl::pollInterval());
    if (m.badLen) {
      o.printf("last invalid reply (%u bytes):", m.badLen);
      for (int k = 0; k < m.badLen && k < (int)sizeof m.badBytes; k++) o.printf(" %02X", m.badBytes[k]);
      o.println();
    }
  } else if (cmd == "mbpoke" && arg.length()) {
    o.println(ctl::poke(arg.toFloat()));
  } else if (cmd == "mbscan") {
    o.println("scanning 4 speeds x IDs 0-31, about a minute...");
    const char *r = ctl::scan();
    o.println(r);
  } else if (cmd == "poll" && arg.length()) {
    ctl::setPollInterval(arg.toInt());
    o.printf("poll every %lu ms\n", (unsigned long)ctl::pollInterval());
  }
  else if (cmd == "arm") report(o, ctl::arm());
  else if (cmd == "disarm") report(o, ctl::disarm());
  else if (cmd == "rearm") report(o, ctl::rearm());
  else if (cmd == "trip" && arg.length()) {
    float a = parseLimit(arg);
    if (a < 0 || (a > 0 && a < 0.1f) || a > TRIP_MAX_A) { o.printf("use 0.1 .. %.0f A or off\n", TRIP_MAX_A); return; }
    settings.tripA = a;
    settingsSave();
    report(o, ctl::applySettings());
    ev("trip limit set to %s", a > 0 ? (String(a, 2) + " A").c_str() : "off");
  } else if (cmd == "tripfilter" && arg.length()) {
    float ms = arg.toFloat();
    if (ms <= 0 || ms > 10) { o.println("use: tripfilter <ms>, 0.14 .. 8.2"); return; }
    settings.tripFilter = ina::filterCode(ms);
    settingsSave();
    report(o, ctl::applySettings());
    ev("trip filter set to %.2f ms", ina::FILTER_MS[settings.tripFilter]);
  } else if (cmd == "limit") {
    int sp2 = arg.indexOf(' ');
    String which = sp2 < 0 ? arg : arg.substring(0, sp2);
    float val = sp2 < 0 ? -1 : parseLimit(arg.substring(sp2 + 1));
    if ((which != "v" && which != "i") || val < 0) { o.println("use: limit v <V>|off  or  limit i <A>|off"); return; }
    (which == "v" ? settings.vLimit : settings.iLimit) = val;
    settingsSave();
    ev("%s limit set to %s", which == "v" ? "V" : "I", val > 0 ? String(val, 3).c_str() : "supply max");
  } else if (cmd == "autoarm" && (arg == "0" || arg == "1")) {
    settings.autoArm = arg == "1";
    settingsSave();
    o.printf("autoarm %d (applies at the next boot)\n", settings.autoArm);
  } else if (cmd == "modbus" && arg.length()) {
    int sp2 = arg.indexOf(' ');
    long baud = (sp2 < 0 ? arg : arg.substring(0, sp2)).toInt();
    int id = sp2 < 0 ? settings.id : arg.substring(sp2 + 1).toInt();
    if (baud != 2400 && baud != 4800 && baud != 9600 && baud != 19200) { o.println("baud: 2400, 4800, 9600 or 19200"); return; }
    if (id < 0 || id > 31) { o.println("ID: 0 .. 31"); return; }
    settings.baud = baud;
    settings.id = id;
    settingsSave();
    report(o, ctl::applySettings());
  } else if (cmd == "wifi") {
    if (arg == "on") net::start();
    else if (arg == "off") {
      if (&o != &Serial) { o.println("not from the network console: you would lose the connection"); return; }
      net::stop();
    } else net::printStatus(o);
  } else if (cmd == "wscan") net::scan(o);
  else if (cmd == "ssid" || cmd == "pass") {
    net::storeCredential(cmd.c_str(), arg);
    o.println(cmd == "ssid" ? "network name stored (applies at the next connection)" : "password stored");
  } else if (cmd == "otapass") {
    if (arg.length() < 8) { o.println("use at least 8 characters"); return; }
    net::storeCredential("otapass", arg);
    o.println("OTA/console password stored (reboot if OTA was already running)");
  } else if (cmd == "apitoken") {
    if (arg.length() < 16) { o.println("use at least 16 characters"); return; }
    net::storeCredential("apitoken", arg);
    ev("API token changed");
    o.println("API token stored");
  } else if (cmd == "reboot") {
    if (!ctl::otaAllowed()) { o.println("switch the supply output off first"); return; }
    o.println("rebooting");
    delay(200);
    ESP.restart();
  } else if (cmd == "bye" && &o == &client) {
    client.stop();
  } else o.println("unknown command, type h");
}

String password() {
  Preferences p;
  p.begin("wifi", true);
  String pw = p.getString("otapass", "");
  p.end();
  return pw;
}

void netInput() {
  if (!tcpStarted && WiFi.status() == WL_CONNECTED) {
    tcp.begin();
    tcp.setNoDelay(true);
    tcpStarted = true;
  }
  if (!tcpStarted) return;
  if (tcp.hasClient()) {
    // The newest connection wins: a console left open (or dropped without closing) does not lock others out
    WiFiClient incoming = tcp.available();
    if (client && client.connected()) {
      if (authed) client.println("another console connected: bye");
      client.stop();
    }
    client = incoming;
    authed = false;
    netLine = "";
    lastInput = millis();
    client.println("Wanptek APS3010 bridge. Password:");
  }
  if (!client || !client.connected()) return;
  if (millis() - lastInput > 600000) { client.println("idle, bye"); client.stop(); return; }
  while (client.available()) {
    int c = client.read();
    lastInput = millis();
    if (c == '\n' || c == '\r') {
      String line = netLine;
      netLine = "";
      line.trim();
      if (!authed) {
        if (!line.length()) continue;
        String pw = password();
        if (pw.length() >= 8 && line == pw) {
          authed = true;
          failures = 0;
          evSeen = evEach(UINT32_MAX - 1, [](uint32_t, uint32_t, const char *, void *) {}, nullptr);
          client.println("ok");
          help(client);
        } else {
          client.println("wrong password");
          ev("network console: wrong password from %s", client.remoteIP().toString().c_str());
          if (++failures >= 3) delay(2000);
          client.stop();
          return;
        }
      } else {
        handle(line, client);
        if (!client.connected()) return;
        client.println("> ");
      }
    } else if (c >= 0x20 && c < 0x7F && netLine.length() < 120) {
      netLine += (char)c;  // drops telnet negotiation bytes
    }
  }
}

void forwardEvents() {
  if (!authed || !client || !client.connected()) return;
  evSeen = evEach(evSeen, [](uint32_t, uint32_t ms, const char *text, void *) {
    client.printf("[%8.1f] %s\n", ms / 1000.0, text);
  }, nullptr);
}

}  // namespace

void loop() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') { handle(serialLine, Serial); serialLine = ""; }
    else if (serialLine.length() < 120) serialLine += c;
  }
  netInput();
  forwardEvents();
}

}  // namespace console
