#include "api.h"

#include <Preferences.h>
#include <WiFi.h>

#include "config.h"
#include "control.h"
#include "events.h"
#include "ina226.h"
#include "settings.h"

namespace api {
namespace {

WebServer *srv = nullptr;

// ---------------- small helpers ----------------
void sendJson(int code, const String &body) {
  srv->sendHeader("Cache-Control", "no-store");
  srv->send(code, "application/json", body);
}

void sendError(int code, const char *msg) {
  String b = "{\"error\":\"";
  for (const char *q = msg; *q; q++) {
    if (*q == '"' || *q == '\\') b += '\\';
    b += *q;
  }
  b += "\"}";
  sendJson(code, b);
}

// Constant-time comparison, so the token cannot be guessed byte by byte from response times.
bool sameText(const String &a, const String &b) {
  if (a.length() != b.length()) return false;
  uint8_t d = 0;
  for (size_t k = 0; k < a.length(); k++) d |= a[k] ^ b[k];
  return d == 0;
}

String token() {
  Preferences p;
  p.begin("wifi", true);
  String t = p.getString("apitoken", "");
  p.end();
  return t;
}

}  // namespace

bool tokenOk(const String &authHeader) {
  String t = token();
  return t.length() >= 16 && authHeader.startsWith("Bearer ") && sameText(authHeader.substring(7), t);
}

namespace {

bool authorized() {
  String t = token();
  if (t.length() < 16) { sendError(401, "no API token on the board: set one with the console command apitoken"); return false; }
  String h = srv->header("Authorization");
  if (!h.startsWith("Bearer ") || !sameText(h.substring(7), t)) {
    ev("API: request without a valid token from %s", srv->client().remoteIP().toString().c_str());
    sendError(401, "missing or wrong token");
    return false;
  }
  return true;
}

// Value of `key` in a flat JSON body, or in the query/form parameters. Numbers, true/false/null.
bool param(const char *key, String &out) {
  if (srv->hasArg(key)) { out = srv->arg(key); return true; }
  if (!srv->hasArg("plain")) return false;
  const String &body = srv->arg("plain");
  String pat = String('"') + key + '"';
  int k = body.indexOf(pat);
  if (k < 0) return false;
  k = body.indexOf(':', k + pat.length());
  if (k < 0) return false;
  k++;
  while (k < (int)body.length() && isspace((unsigned char)body[k])) k++;
  int e = k;
  while (e < (int)body.length() && body[e] != ',' && body[e] != '}' && !isspace((unsigned char)body[e])) e++;
  out = body.substring(k, e);
  out.replace("\"", "");
  return out.length() > 0;
}

bool numParam(const char *key, float &v, bool &bad) {
  String s;
  if (!param(key, s)) return false;
  char *end;
  v = strtof(s.c_str(), &end);
  if (end == s.c_str() || *end) { bad = true; return false; }
  return true;
}

bool boolParam(const char *key, bool &v, bool &bad) {
  String s;
  if (!param(key, s)) return false;
  s.toLowerCase();
  if (s == "true" || s == "1" || s == "on") v = true;
  else if (s == "false" || s == "0" || s == "off") v = false;
  else { bad = true; return false; }
  return true;
}

// Maps a control-core error to an HTTP status.
int codeFor(const char *err) {
  if (!strncmp(err, "tripped", 7) || !strncmp(err, "ALERT", 5) || !strncmp(err, "not tripped", 11)) return 409;
  if (!strncmp(err, "no Modbus", 9) || !strncmp(err, "no valid reply", 14) || !strncmp(err, "timeout", 7)) return 503;
  if (!strncmp(err, "supply busy", 11)) return 503;
  if (!strncmp(err, "out of range", 12) || !strncmp(err, "value rejected", 14)) return 400;
  return 409;
}

void reply(const char *err) {
  if (err) sendError(codeFor(err), err);
  else sendJson(200, statusJson());
}

// ---------------- handlers ----------------
void hStatus() { sendJson(200, statusJson()); }

void hEvents() { sendJson(200, events(srv->hasArg("after") ? srv->arg("after").toInt() : 0)); }

// Fast INA226 points for the charts: {"from":seq,"to":seq,"last":seq,"ms":[..],"v":[..],"i":[..]}
// "from" > after+1 means the client fell behind and points were lost (ring of 30 s).
void hSamples() {
  uint32_t after = srv->hasArg("after") ? srv->arg("after").toInt() : 0;
  static ina::Point pts[300];
  uint32_t last;
  int n = ina::history(after, pts, 300, last);
  String ms, v, i;
  ms.reserve(n * 8);
  v.reserve(n * 7);
  i.reserve(n * 8);
  char b[16];
  for (int k = 0; k < n; k++) {
    if (k) { ms += ','; v += ','; i += ','; }
    ms += String(pts[k].ms);
    snprintf(b, sizeof b, "%.4f", pts[k].v);
    v += b;
    snprintf(b, sizeof b, "%.5f", pts[k].i);
    i += b;
  }
  String out = "{\"from\":" + String(n ? pts[0].seq : last + 1) + ",\"to\":" + String(n ? pts[n - 1].seq : last) +
               ",\"last\":" + String(last) + ",\"now\":" + String(millis()) + ",\"ms\":[" + ms + "],\"v\":[" + v +
               "],\"i\":[" + i + "]}";
  sendJson(200, out);
}

void hOutput() {
  if (!authorized()) return;
  bool on, bad = false;
  if (!boolParam("on", on, bad)) { sendError(400, "expected {\"on\": true|false}"); return; }
  reply(ctl::setOutput(on));
}

void hSet() {
  if (!authorized()) return;
  float v, i;
  bool bad = false;
  bool hasV = numParam("v", v, bad), hasI = numParam("i", i, bad);
  if (bad || (!hasV && !hasI)) { sendError(400, "expected {\"v\": volts} and/or {\"i\": amps}"); return; }
  if (hasV) {
    if (const char *e = ctl::setVoltage(v)) { sendError(codeFor(e), e); return; }
  }
  if (hasI) {
    if (const char *e = ctl::setCurrent(i)) { sendError(codeFor(e), e); return; }
  }
  reply(nullptr);
}

void hArm() { if (authorized()) reply(ctl::arm()); }
void hDisarm() { if (authorized()) reply(ctl::disarm()); }
void hRearm() { if (authorized()) reply(ctl::rearm()); }

void hLimitsGet() { sendJson(200, limits()); }

void hLimitsPost() {
  if (!authorized()) return;
  float trip, tripMs, vl, il;
  bool bad = false, autoArm;
  bool hT = numParam("trip", trip, bad), hV = numParam("vlimit", vl, bad), hI = numParam("ilimit", il, bad);
  bool hF = numParam("tripms", tripMs, bad);
  bool hA = boolParam("autoarm", autoArm, bad);
  if (bad || !(hT || hF || hV || hI || hA)) {
    sendError(400, "expected trip, tripms, vlimit, ilimit and/or autoarm");
    return;
  }
  if (hT && (trip < 0 || (trip > 0 && trip < 0.1f) || trip > TRIP_MAX_A)) { sendError(400, "trip: 0 (off) or 0.1 .. 40 A"); return; }
  if (hF && (tripMs <= 0 || tripMs > 10)) { sendError(400, "tripms: 0.14 .. 8.2 ms"); return; }
  if ((hV && vl < 0) || (hI && il < 0)) { sendError(400, "limits must be >= 0 (0 = supply maximum)"); return; }
  if (hT) settings.tripA = trip;
  if (hF) settings.tripFilter = ina::filterCode(tripMs);
  if (hV) settings.vLimit = vl;
  if (hI) settings.iLimit = il;
  if (hA) settings.autoArm = autoArm;
  settingsSave();
  ev("API: limits set to trip %.2f A (filter %.2f ms), V %.2f, I %.3f (0 = off / supply max)", settings.tripA,
     ina::FILTER_MS[settings.tripFilter], settings.vLimit, settings.iLimit);
  if (hT || hF) {
    if (const char *e = ctl::applySettings()) { sendError(500, e); return; }
  }
  sendJson(200, limits());
}

}  // namespace

String statusJson() {
  ctl::Status st = ctl::status();
  ina::Reading r = ina::read();
  char b[520];
  snprintf(b, sizeof b,
           "{\"supply\":{\"link\":%s,\"on\":%s,\"cc\":%s,\"alarm\":%s,\"v\":%.2f,\"i\":%.3f,\"vset\":%.2f,"
           "\"iset\":%.3f,\"vmax\":%.2f,\"imax\":%.3f,\"errors\":%lu},"
           "\"ina\":{\"ok\":%s,\"vbus\":%.4f,\"i\":%.4f,\"peak\":%.3f},"
           "\"arm\":\"%s\",\"gate\":%s,\"alert\":%s,\"trip\":%.2f,\"vlimit\":%.2f,\"ilimit\":%.3f,"
           "\"rssi\":%d,\"uptime\":%.1f}",
           st.s.link ? "true" : "false", st.s.on ? "true" : "false", st.s.cc ? "true" : "false",
           st.s.alarm ? "true" : "false", st.s.v, st.s.i, st.s.vSet, st.s.iSet, st.s.vMax, st.s.iMax,
           (unsigned long)st.s.errors, r.ok ? "true" : "false", r.vbus, r.current, r.peak,
           ctl::armName(st.arm), st.gate ? "true" : "false", st.alert ? "true" : "false", settings.tripA,
           settings.vLimit, settings.iLimit, WiFi.RSSI(), millis() / 1000.0);
  return b;
}

String limits() {
  char b[160];
  snprintf(b, sizeof b, "{\"trip\":%.2f,\"tripms\":%.3f,\"vlimit\":%.2f,\"ilimit\":%.3f,\"autoarm\":%s}",
           settings.tripA, ina::FILTER_MS[settings.tripFilter], settings.vLimit, settings.iLimit,
           settings.autoArm ? "true" : "false");
  return b;
}

String events(uint32_t after) {
  String out = "{\"events\":[";
  bool first = true;
  struct Ctx { String *out; bool *first; } ctx{&out, &first};
  uint32_t last = evEach(after, [](uint32_t seq, uint32_t ms, const char *text, void *p) {
    Ctx &c = *static_cast<Ctx *>(p);
    if (!*c.first) *c.out += ',';
    *c.first = false;
    *c.out += "{\"seq\":" + String(seq) + ",\"ms\":" + String(ms) + ",\"text\":\"";
    for (const char *q = text; *q; q++) {
      if (*q == '"' || *q == '\\') *c.out += '\\';
      if ((uint8_t)*q >= 0x20) *c.out += *q;
    }
    *c.out += "\"}";
  }, &ctx);
  out += "],\"last\":" + String(last) + "}";
  return out;
}

void routes(WebServer &server) {
  srv = &server;
  static const char *hdrs[] = {"Authorization", "Origin"};
  server.collectHeaders(hdrs, 2);
  server.on("/status", HTTP_GET, hStatus);
  server.on("/api/status", HTTP_GET, hStatus);
  server.on("/events", HTTP_GET, hEvents);
  server.on("/api/events", HTTP_GET, hEvents);
  server.on("/api/samples", HTTP_GET, hSamples);
  server.on("/api/output", HTTP_POST, hOutput);
  server.on("/api/set", HTTP_POST, hSet);
  server.on("/api/arm", HTTP_POST, hArm);
  server.on("/api/disarm", HTTP_POST, hDisarm);
  server.on("/api/rearm", HTTP_POST, hRearm);
  server.on("/api/limits", HTTP_GET, hLimitsGet);
  server.on("/api/limits", HTTP_POST, hLimitsPost);
  server.onNotFound([] { sendError(404, "not found"); });
}

}  // namespace api
