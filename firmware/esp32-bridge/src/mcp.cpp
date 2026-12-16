#include "mcp.h"

#include <WiFi.h>

#include "api.h"
#include "control.h"
#include "events.h"
#include "ina226.h"
#include "settings.h"

namespace mcp {
namespace {

// Requests may arrive on port 80 (main loop) and on MCP_PORT (own task), so handlers get their server as
// an argument. This state is shared with loop(): plain 32-bit words, written before `watching` is set.
volatile uint32_t lastRequest = 0;
volatile bool watching = false;     // output switched on through MCP: auto-off armed
volatile uint32_t autoOffMs = 0;
WebServer mcpServer(MCP_PORT);

constexpr const char *SERVER_VERSION = "0.3.0";
constexpr const char *LATEST = "2025-06-18";
const char *const KNOWN[] = {"2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"};

// ---------------- minimal JSON reading (requests are small) ----------------
namespace js {
int ws(const String &s, int i) {
  while (i < (int)s.length() && isspace((unsigned char)s[i])) i++;
  return i;
}
int skipString(const String &s, int i) {
  for (i++; i < (int)s.length(); i++) {
    if (s[i] == '\\') i++;
    else if (s[i] == '"') return i + 1;
  }
  return -1;
}
int skipValue(const String &s, int i) {
  i = ws(s, i);
  if (i >= (int)s.length()) return -1;
  char c = s[i];
  if (c == '"') return skipString(s, i);
  if (c == '{' || c == '[') {
    int depth = 0;
    while (i < (int)s.length()) {
      char d = s[i];
      if (d == '"') {
        i = skipString(s, i);
        if (i < 0) return -1;
        continue;
      }
      if (d == '{' || d == '[') depth++;
      else if (d == '}' || d == ']') {
        if (--depth == 0) return i + 1;
      }
      i++;
    }
    return -1;
  }
  while (i < (int)s.length() && s[i] != ',' && s[i] != '}' && s[i] != ']' && !isspace((unsigned char)s[i])) i++;
  return i;
}
// Start of the value of `key` in the object that starts at i, or -1.
int member(const String &s, int i, const char *key) {
  i = ws(s, i);
  if (i >= (int)s.length() || s[i] != '{') return -1;
  i++;
  size_t klen = strlen(key);
  for (;;) {
    i = ws(s, i);
    if (i >= (int)s.length() || s[i] != '"') return -1;
    int ke = skipString(s, i);
    if (ke < 0) return -1;
    bool match = (size_t)(ke - i - 2) == klen && !strncmp(s.c_str() + i + 1, key, klen);
    i = ws(s, ke);
    if (i >= (int)s.length() || s[i] != ':') return -1;
    i = ws(s, i + 1);
    if (match) return i;
    i = skipValue(s, i);
    if (i < 0) return -1;
    i = ws(s, i);
    if (i < (int)s.length() && s[i] == ',') i++;
  }
}
// Raw text of the value at a dotted path ("params.arguments.v").
bool get(const String &s, const char *path, String &raw) {
  int i = 0;
  const char *p = path;
  while (*p) {
    const char *dot = strchr(p, '.');
    size_t n = dot ? (size_t)(dot - p) : strlen(p);
    char part[32];
    if (n >= sizeof part) return false;
    memcpy(part, p, n);
    part[n] = 0;
    i = member(s, i, part);
    if (i < 0) return false;
    p = dot ? dot + 1 : p + n;
  }
  int e = skipValue(s, i);
  if (e < 0) return false;
  raw = s.substring(i, e);
  return true;
}
String unquote(const String &raw) {
  if (raw.length() < 2 || raw[0] != '"') return raw;
  String out;
  for (int i = 1; i < (int)raw.length() - 1; i++) {
    char c = raw[i];
    if (c != '\\') { out += c; continue; }
    char n = raw[++i];
    if (n == 'n') out += '\n';
    else if (n == 't') out += '\t';
    else if (n == 'u') { out += '?'; i += 4; }
    else out += n;
  }
  return out;
}
String esc(const String &t) {
  String o = "\"";
  for (size_t i = 0; i < t.length(); i++) {
    char c = t[i];
    if (c == '"' || c == '\\') { o += '\\'; o += c; }
    else if (c == '\n') o += "\\n";
    else if ((uint8_t)c >= 0x20) o += c;
  }
  return o + "\"";
}
}  // namespace js

// Tool arguments
struct Args {
  explicit Args(const String &b) : body(b) {}
  const String &body;
  bool bad = false;
  String badKey;
  bool num(const char *key, double &v) {
    String raw;
    if (!js::get(body, (String("params.arguments.") + key).c_str(), raw) || raw == "null") return false;
    char *end;
    v = strtod(raw.c_str(), &end);
    if (end == raw.c_str() || *end) { bad = true; badKey = key; return false; }
    return true;
  }
  bool flag(const char *key, bool &v) {
    String raw;
    if (!js::get(body, (String("params.arguments.") + key).c_str(), raw) || raw == "null") return false;
    if (raw == "true") v = true;
    else if (raw == "false") v = false;
    else { bad = true; badKey = key; return false; }
    return true;
  }
};

struct Result {
  bool error;
  String text;
  String data;  // JSON object for structuredContent, may be empty
};

Result ok(const String &json, const String &note = "") {
  return {false, note.length() ? note + "\n" + json : json, json};
}
Result fail(const String &msg) { return {true, msg, ""}; }
Result failWithStatus(const char *err) {
  return {true, String(err) + "\nCurrent state: " + api::statusJson(), ""};
}

// ---------------- tools ----------------
const char TOOLS[] PROGMEM = R"JSON([
{"name":"get_status","title":"Supply status",
 "description":"Current state of the APS3010 lab supply and the bridge: output on/off, CV/CC mode, measured and set voltage/current (from the supply over Modbus, ~0.2 s old), fast current/voltage measured by the bridge's INA226 (100 ms average and peak), state of the bridge cut-off (armed / disarmed / TRIPPED) and the active limits.",
 "inputSchema":{"type":"object","properties":{},"additionalProperties":false},
 "annotations":{"readOnlyHint":true,"openWorldHint":false}},
{"name":"get_limits","title":"Safety limits",
 "description":"Safety limits set on the bridge: hardware over-current trip (A, 0 = off) and its filter time (tripms: spikes much shorter than this are averaged out), maximum voltage and current setpoints accepted (0 = supply maximum). They can only be changed locally, not through this server.",
 "inputSchema":{"type":"object","properties":{},"additionalProperties":false},
 "annotations":{"readOnlyHint":true,"openWorldHint":false}},
{"name":"get_events","title":"Event log",
 "description":"Recent events of the bridge (trips, arming, link changes, limit changes...), oldest first. Pass `after` (the `last` value of a previous call) to get only newer ones.",
 "inputSchema":{"type":"object","properties":{"after":{"type":"integer","minimum":0,"description":"Only events with a sequence number above this"}},"additionalProperties":false},
 "annotations":{"readOnlyHint":true,"openWorldHint":false}},
{"name":"measure","title":"Measure output",
 "description":"Samples the output with the bridge's INA226 every ~2 ms for `duration_s` seconds and returns average, minimum and maximum current and voltage, plus the supply's own reading. Use it to measure a load's consumption more precisely than get_status.",
 "inputSchema":{"type":"object","properties":{"duration_s":{"type":"number","minimum":0.05,"maximum":10,"default":1}},"additionalProperties":false},
 "annotations":{"readOnlyHint":true,"openWorldHint":false}},
{"name":"set_setpoints","title":"Set voltage / current",
 "description":"Changes the voltage and/or current setpoint of the supply. If the output is ON, the change reaches the connected load immediately. Values above the bridge limits or the supply maximum are refused.",
 "inputSchema":{"type":"object","properties":{"voltage":{"type":"number","minimum":0,"description":"Volts (10 mV resolution)"},"current":{"type":"number","minimum":0,"description":"Amps, current limit (1 mA resolution)"}},"additionalProperties":false},
 "annotations":{"readOnlyHint":false,"destructiveHint":true,"idempotentHint":true,"openWorldHint":false}},
{"name":"output_on","title":"Switch output ON",
 "description":"Switches the supply output ON with the current setpoints (check them first with get_status). Safety: unless `auto_off_s` is 0, the output is switched off again if this server receives no request for `auto_off_s` seconds (default 300); any request restarts the countdown. Refused while the bridge is TRIPPED (use rearm after fixing the cause).",
 "inputSchema":{"type":"object","properties":{"auto_off_s":{"type":"integer","minimum":0,"maximum":86400,"default":300,"description":"Seconds without requests before switching off; 0 = never"}},"additionalProperties":false},
 "annotations":{"readOnlyHint":false,"destructiveHint":true,"idempotentHint":true,"openWorldHint":false}},
{"name":"output_off","title":"Switch output OFF",
 "description":"Switches the supply output OFF.",
 "inputSchema":{"type":"object","properties":{},"additionalProperties":false},
 "annotations":{"readOnlyHint":false,"destructiveHint":false,"idempotentHint":true,"openWorldHint":false}},
{"name":"rearm","title":"Rearm after a trip",
 "description":"Clears a hardware over-current trip and closes the bridge cut-off again. The supply output stays OFF; switch it on afterwards with output_on. If the cause of the trip is still there, it will trip again.",
 "inputSchema":{"type":"object","properties":{},"additionalProperties":false},
 "annotations":{"readOnlyHint":false,"destructiveHint":false,"idempotentHint":false,"openWorldHint":false}},
{"name":"run_ramp","title":"Voltage ramp (I-V sweep)",
 "description":"With the output already ON, steps the voltage setpoint from start_v to stop_v in step_v increments, waits dwell_ms at each step (the first step also waits up to 5 s for the output to get there) and records the INA226 current/voltage and the supply's CV/CC mode. Returns one row per step (at most 60 steps, 30 s in total) with a `settled` flag: with no load the output falls slowly, so ramp upwards. Stops early if the bridge trips. By default the original voltage setpoint is restored at the end.",
 "inputSchema":{"type":"object","properties":{"start_v":{"type":"number","minimum":0},"stop_v":{"type":"number","minimum":0},"step_v":{"type":"number","exclusiveMinimum":0},"dwell_ms":{"type":"integer","minimum":100,"maximum":5000,"default":500},"restore":{"type":"boolean","default":true}},"required":["start_v","stop_v","step_v"],"additionalProperties":false},
 "annotations":{"readOnlyHint":false,"destructiveHint":true,"idempotentHint":false,"openWorldHint":false}}
])JSON";

Result toolMeasure(Args &a) {
  double dur = 1;
  a.num("duration_s", dur);
  if (a.bad) return fail("duration_s must be a number");
  if (dur < 0.05 || dur > 10) return fail("duration_s must be between 0.05 and 10");
  uint32_t t0 = millis(), lastSample = 0, n = 0;
  double si = 0, sv = 0;
  float imin = 1e9, imax = -1e9, vmin = 1e9, vmax = -1e9;
  while (millis() - t0 < dur * 1000) {
    ina::Reading r = ina::read();
    if (r.ok && r.samples != lastSample) {
      lastSample = r.samples;
      n++;
      si += r.iNow;
      sv += r.vNow;
      imin = min(imin, r.iNow);
      imax = max(imax, r.iNow);
      vmin = min(vmin, r.vNow);
      vmax = max(vmax, r.vNow);
    }
    delay(2);
  }
  if (!n) return fail("INA226 not reading");
  ctl::Status st = ctl::status();
  char b[360];
  snprintf(b, sizeof b,
           "{\"duration_s\":%.2f,\"samples\":%lu,\"current\":{\"avg\":%.4f,\"min\":%.4f,\"max\":%.4f},"
           "\"voltage\":{\"avg\":%.3f,\"min\":%.3f,\"max\":%.3f},\"supply\":{\"on\":%s,\"cc\":%s,\"v\":%.2f,\"i\":%.3f},"
           "\"arm\":\"%s\"}",
           dur, (unsigned long)n, si / n, imin, imax, sv / n, vmin, vmax, st.s.on ? "true" : "false",
           st.s.cc ? "true" : "false", st.s.v, st.s.i, ctl::armName(st.arm));
  return ok(b);
}

Result toolSet(Args &a) {
  double v, i;
  bool hv = a.num("voltage", v), hi = a.num("current", i);
  if (a.bad) return fail(a.badKey + " must be a number");
  if (!hv && !hi) return fail("give voltage and/or current");
  if (hv) {
    if (const char *e = ctl::setVoltage(v)) return failWithStatus(e);
  }
  if (hi) {
    if (const char *e = ctl::setCurrent(i)) return failWithStatus(e);
  }
  return ok(api::statusJson());
}

Result toolOn(Args &a) {
  double s = 300;
  a.num("auto_off_s", s);
  if (a.bad || s < 0 || s > 86400) return fail("auto_off_s must be 0 .. 86400");
  if (const char *e = ctl::setOutput(true)) return failWithStatus(e);
  autoOffMs = (uint32_t)(s * 1000);
  watching = s > 0;
  ev("MCP: output on%s", watching ? (String(", auto-off after ") + String((uint32_t)s) + " s idle").c_str() : "");
  String note = watching ? "Output ON. It will be switched off after " + String((uint32_t)s) +
                               " s without requests to this server."
                         : "Output ON (no auto-off).";
  return ok(api::statusJson(), note);
}

Result toolOff() {
  watching = false;
  if (const char *e = ctl::setOutput(false)) return failWithStatus(e);
  return ok(api::statusJson());
}

Result toolRearm() {
  if (const char *e = ctl::rearm()) return failWithStatus(e);
  return ok(api::statusJson(), "Trip cleared and cut-off closed; the output is OFF.");
}

// The supply drives the output up but not down: with no load the output capacitor discharges slowly, so a step
// below the present voltage takes seconds to show at the terminals. A step counts as settled when the INA226
// voltage is within 2 % (at least 0.1 V) of the setpoint, or the supply is in CC (a load holds it lower).
bool settled(double v) {
  ina::Reading r = ina::read();
  ctl::Status s = ctl::status();
  return s.s.cc || fabs(r.vbus - v) <= fmax(0.1, 0.02 * v);
}

Result toolRamp(Args &a) {
  double v0, v1, step, dwell = 500;
  bool restore = true;
  bool h0 = a.num("start_v", v0), h1 = a.num("stop_v", v1), hs = a.num("step_v", step);
  a.num("dwell_ms", dwell);
  a.flag("restore", restore);
  if (a.bad) return fail("invalid " + a.badKey);
  if (!h0 || !h1 || !hs) return fail("start_v, stop_v and step_v are required");
  if (step <= 0 || v0 < 0 || v1 < 0) return fail("voltages must be >= 0 and step_v > 0");
  if (dwell < 100 || dwell > 5000) return fail("dwell_ms must be 100 .. 5000");
  int steps = (int)floor(fabs(v1 - v0) / step + 1e-6) + 1;
  if (steps > 60) return fail("too many steps (max 60)");
  if (steps * (dwell + 250) > 30000) return fail("the ramp would take more than 30 s: fewer steps or a shorter dwell");
  ctl::Status st = ctl::status();
  if (!st.s.link) return fail("no Modbus link with the supply");
  if (!st.s.on) return fail("switch the output on first (output_on)");
  float original = st.s.vSet;
  double dir = v1 >= v0 ? 1 : -1;
  String rows = "[";
  String table = "v_set   v_ina    i_ina   mode\n";
  const char *stop = nullptr;
  int done = 0, unsettled = 0;
  for (int k = 0; k < steps; k++) {
    double v = v0 + dir * step * k;
    if (const char *e = ctl::setVoltage(v)) { stop = e; break; }
    if (k == 0) {  // the first step may be far below the present voltage: wait for it (up to 5 s)
      uint32_t t0 = millis();
      while (!settled(v) && millis() - t0 < 5000 && ctl::status().arm != ctl::Arm::Tripped) delay(100);
    }
    delay((uint32_t)dwell);
    bool ok = settled(v);
    ctl::Status s = ctl::status();
    ina::Reading r = ina::read();
    if (s.arm == ctl::Arm::Tripped) { stop = "the bridge tripped"; break; }
    char row[140];
    snprintf(row, sizeof row, "%s{\"v_set\":%.2f,\"v_ina\":%.3f,\"i_ina\":%.4f,\"v_supply\":%.2f,\"i_supply\":%.3f,\"cc\":%s,\"settled\":%s}",
             k ? "," : "", v, r.vbus, r.current, s.s.v, s.s.i, s.s.cc ? "true" : "false", ok ? "true" : "false");
    if (!ok) unsettled++;
    rows += row;
    snprintf(row, sizeof row, "%5.2f  %6.3f  %7.4f   %s%s\n", v, r.vbus, r.current, s.s.cc ? "CC" : "CV",
             ok ? "" : "  (not settled)");
    table += row;
    done++;
  }
  rows += "]";
  if (restore && ctl::status().arm != ctl::Arm::Tripped) ctl::setVoltage(original);
  String data = "{\"steps\":" + rows + ",\"completed\":" + String(done) + ",\"of\":" + String(steps) +
                (stop ? ",\"stopped\":" + js::esc(stop) : String("")) + ",\"restored_v\":" +
                (restore ? String(original, 2) : String("null")) + "}";
  String head = stop ? String("Ramp stopped after ") + done + " of " + steps + " steps: " + stop + "\n"
                     : String("Ramp completed, ") + steps + " steps.\n";
  if (unsettled)
    head += String(unsettled) + " step(s) had not settled: the output only falls as fast as the load discharges it "
            "(with no load, stepping down is slow). Ramp upwards or use a longer dwell.\n";
  return {stop != nullptr, head + table, data};
}

Result callTool(const String &name, Args &a) {
  if (name == "get_status") return ok(api::statusJson());
  if (name == "get_limits") return ok(api::limits());
  if (name == "get_events") {
    double after = 0;
    a.num("after", after);
    return ok(api::events((uint32_t)max(0.0, after)));
  }
  if (name == "measure") return toolMeasure(a);
  if (name == "set_setpoints") return toolSet(a);
  if (name == "output_on") return toolOn(a);
  if (name == "output_off") return toolOff();
  if (name == "rearm") return toolRearm();
  if (name == "run_ramp") return toolRamp(a);
  return {true, "", "unknown"};
}

// ---------------- JSON-RPC over HTTP ----------------
void sendRpc(WebServer &srv, const String &id, const String &resultJson) {
  srv.sendHeader("Cache-Control", "no-store");
  srv.send(200, "application/json", "{\"jsonrpc\":\"2.0\",\"id\":" + id + ",\"result\":" + resultJson + "}");
}

void sendRpcError(WebServer &srv, int http, const String &id, int code, const String &msg) {
  srv.send(http, "application/json",
            "{\"jsonrpc\":\"2.0\",\"id\":" + (id.length() ? id : String("null")) + ",\"error\":{\"code\":" +
                String(code) + ",\"message\":" + js::esc(msg) + "}}");
}

bool originOk(const String &origin) {
  // Browsers send Origin: only pages served by the board itself may call /mcp (DNS-rebinding protection)
  return origin.indexOf("://wanptek.local") >= 0 || origin.indexOf("://" + WiFi.localIP().toString()) >= 0;
}

void hPost(WebServer &srv) {
  String origin = srv.header("Origin");
  if (origin.length() && !originOk(origin)) { srv.send(403, "application/json", "{\"error\":\"origin not allowed\"}"); return; }
  if (!api::tokenOk(srv.header("Authorization"))) {
    ev("MCP: request without a valid token from %s", srv.client().remoteIP().toString().c_str());
    srv.sendHeader("WWW-Authenticate", "Bearer");
    srv.send(401, "application/json", "{\"error\":\"missing or wrong token\"}");
    return;
  }
  lastRequest = millis();
  const String &body = srv.arg("plain");
  int i = js::ws(body, 0);
  if (i >= (int)body.length() || body[i] != '{') { sendRpcError(srv, 400, "", -32700, "expected one JSON-RPC object"); return; }
  String id, methodRaw;
  bool hasId = js::get(body, "id", id);
  if (!js::get(body, "method", methodRaw)) {
    if (hasId) { srv.send(202); return; }  // a response from the client: nothing to do
    sendRpcError(srv, 400, "", -32600, "invalid request");
    return;
  }
  String method = js::unquote(methodRaw);
  if (!hasId) { srv.send(202); return; }  // notification (notifications/initialized, cancelled...)

  if (method == "initialize") {
    String ver = LATEST, raw;
    if (js::get(body, "params.protocolVersion", raw)) {
      String asked = js::unquote(raw);
      for (const char *k : KNOWN)
        if (asked == k) ver = asked;
    }
    sendRpc(srv, id, "{\"protocolVersion\":\"" + ver +
                    "\",\"capabilities\":{\"tools\":{\"listChanged\":false}},\"serverInfo\":{\"name\":\"wanptek-aps3010\","
                    "\"title\":\"Wanptek APS3010 lab supply\",\"version\":\"" + SERVER_VERSION +
                    "\"},\"instructions\":" +
                    js::esc("Controls a Wanptek APS3010 lab power supply (0-31 V, 0-10.2 A) through a Wi-Fi bridge. "
                            "Check get_status before switching the output on, and tell the user the voltage and current "
                            "setpoints. Voltage/current limits and the over-current trip are set locally by the user and "
                            "cannot be changed here. An output switched on through this server is switched off after "
                            "auto_off_s seconds without requests.") +
                    "}");
  } else if (method == "ping") {
    sendRpc(srv, id, "{}");
  } else if (method == "tools/list") {
    sendRpc(srv, id, String("{\"tools\":") + FPSTR(TOOLS) + "}");
  } else if (method == "tools/call") {
    String nameRaw;
    if (!js::get(body, "params.name", nameRaw)) { sendRpcError(srv, 200, id, -32602, "missing params.name"); return; }
    String name = js::unquote(nameRaw);
    Args a{body};
    Result r = callTool(name, a);
    if (r.error && r.data == "unknown") { sendRpcError(srv, 200, id, -32602, "unknown tool: " + name); return; }
    String res = "{\"content\":[{\"type\":\"text\",\"text\":" + js::esc(r.text) + "}]";
    if (!r.error && r.data.length() && r.data[0] == '{') res += ",\"structuredContent\":" + r.data;
    res += String(",\"isError\":") + (r.error ? "true" : "false") + "}";
    sendRpc(srv, id, res);
  } else {
    sendRpcError(srv, 200, id, -32601, "method not found: " + method);
  }
}

}  // namespace

void routes(WebServer &server) {
  WebServer *s = &server;
  server.on("/mcp", HTTP_POST, [s] { hPost(*s); });
  // No server-initiated stream and no sessions: GET and DELETE are not offered
  server.on("/mcp", HTTP_GET, [s] { s->send(405, "application/json", "{\"error\":\"use POST\"}"); });
  server.on("/mcp", HTTP_DELETE, [s] { s->send(405, "application/json", "{\"error\":\"stateless server\"}"); });
}

namespace {
// Own server and task: a long tool call (measure, run_ramp) no longer holds up the web page on port 80
void serverTask(void *) {
  bool started = false;
  for (;;) {
    if (!started && WiFi.status() == WL_CONNECTED) {
      static const char *hdrs[] = {"Authorization", "Origin"};
      mcpServer.collectHeaders(hdrs, 2);
      routes(mcpServer);
      mcpServer.begin();
      started = true;
      ev("MCP server on port %d", MCP_PORT);
    }
    if (started) {
      mcpServer.handleClient();
      vTaskDelay(1);  // handleClient only yields while a client is connected: let lower priorities run
    } else {
      vTaskDelay(pdMS_TO_TICKS(200));
    }
  }
}
}  // namespace

void begin() { xTaskCreatePinnedToCore(serverTask, "mcp", 8192, nullptr, 1, nullptr, 1); }

void loop() {
  if (!watching) return;
  ctl::Status st = ctl::status();
  if (st.s.link && !st.s.on) { watching = false; return; }  // switched off by other means
  if (millis() - lastRequest > autoOffMs) {
    watching = false;
    ev("MCP: no requests for %lu s, switching the output off", (unsigned long)(autoOffMs / 1000));
    if (const char *e = ctl::setOutput(false)) ev("MCP auto-off failed: %s", e);
  }
}

}  // namespace mcp
