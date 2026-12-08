#include "net.h"

#include <ArduinoOTA.h>
#include <ESPmDNS.h>
#include <Preferences.h>
#include <WebServer.h>
#include <WiFi.h>

#include "control.h"
#include "events.h"
#include "ina226.h"
#include "settings.h"

namespace net {
namespace {

WebServer server(80);
bool wanted = false, up = false, webStarted = false, otaStarted = false;

const char PAGE[] PROGMEM = R"HTML(<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Wanptek APS3010</title>
<style>body{font:16px system-ui,sans-serif;margin:24px;background:#111613;color:#e4eae5}
h1{font-size:1.3rem}h2{font-size:1rem;color:#98a79d;margin:20px 0 8px}
.g{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;max-width:760px}
.c{background:#192019;border:1px solid #2b352f;border-radius:8px;padding:10px 12px}
.c b{display:block;font:600 1.5rem ui-monospace,Consolas,monospace}.c span{color:#98a79d;font-size:.85rem}
.bad b{color:#f07167}#e{color:#e5b44f}pre{font:13px ui-monospace,Consolas,monospace;color:#c9d3cc;max-width:760px;white-space:pre-wrap}
</style></head><body><h1>Wanptek APS3010</h1>
<h2>Fuente (Modbus)</h2><div class="g">
<div class="c"><span>Salida</span><b id="on">-</b></div><div class="c"><span>Tensión</span><b id="v">-</b></div>
<div class="c"><span>Corriente</span><b id="i">-</b></div><div class="c"><span>Consigna V</span><b id="vs">-</b></div>
<div class="c"><span>Consigna I</span><b id="is">-</b></div><div class="c"><span>Enlace</span><b id="ln">-</b></div></div>
<h2>Puente (INA226 y corte)</h2><div class="g">
<div class="c"><span>Tensión INA</span><b id="iv">-</b></div><div class="c"><span>Corriente INA</span><b id="ii">-</b></div>
<div class="c" id="ac"><span>Corte</span><b id="arm">-</b></div><div class="c"><span>Disparo a</span><b id="tr">-</b></div>
<div class="c"><span>Señal Wi-Fi</span><b id="rs">-</b></div><div class="c"><span>Activo</span><b id="up">-</b></div></div>
<p id="e"></p><h2>Eventos</h2><pre id="ev"></pre><script>
const f=(x,d)=>x.toFixed(d);let seq=0;
async function t(){try{const s=await (await fetch('/status')).json();const p=s.supply;
on.textContent=p.link?(p.on?(p.cc?'ON · CC':'ON · CV'):'off'):'-';v.textContent=f(p.v,2)+' V';i.textContent=f(p.i,3)+' A';
vs.textContent=f(p.vset,2)+' V';is.textContent=f(p.iset,3)+' A';ln.textContent=p.link?'ok':'sin enlace';
iv.textContent=f(s.ina.vbus,3)+' V';ii.textContent=f(s.ina.i,3)+' A';arm.textContent=s.arm;
ac.className='c'+(s.arm=='TRIPPED'?' bad':'');tr.textContent=s.trip>0?f(s.trip,2)+' A':'off';
rs.textContent=s.rssi+' dBm';up.textContent=Math.round(s.uptime)+' s';e.textContent='';
const r=await (await fetch('/events?after='+seq)).json();for(const x of r.events){ev.textContent=
'['+f(x.ms/1000,1)+'] '+x.text+'\n'+ev.textContent}seq=r.last}
catch(x){e.textContent='sin conexión'}}setInterval(t,1000);t();</script></body></html>)HTML";

void webStatus() {
  ctl::Status st = ctl::status();
  ina::Reading r = ina::read();
  char b[420];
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
  server.send(200, "application/json", b);
}

void webEvents() {
  uint32_t after = server.hasArg("after") ? server.arg("after").toInt() : 0;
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
  server.send(200, "application/json", out);
}

void otaSetup() {
  if (otaStarted) return;
  Preferences p;
  p.begin("wifi", true);
  String pw = p.getString("otapass", "");
  p.end();
  if (!pw.length()) { ev("OTA disabled: no password (otapass <pw>)"); return; }
  ArduinoOTA.setHostname("wanptek");
  ArduinoOTA.setMdnsEnabled(false);  // mDNS is handled here
  ArduinoOTA.setPassword(pw.c_str());
  ArduinoOTA.onStart([] { ev("OTA: receiving firmware"); });
  ArduinoOTA.onEnd([] { ev("OTA: done, rebooting"); });
  ArduinoOTA.onError([](ota_error_t e) { ev("OTA error %u", (unsigned)e); });
  ArduinoOTA.begin();
  otaStarted = true;
}

}  // namespace

void start() {
  Preferences p;
  p.begin("wifi", true);
  String ssid = p.getString("ssid", ""), pass = p.getString("pass", "");
  p.end();
  if (!ssid.length()) { ev("no Wi-Fi network stored: ssid <name>, pass <password>"); return; }
  WiFi.mode(WIFI_STA);
  WiFi.setHostname("wanptek");
  WiFi.begin(ssid.c_str(), pass.c_str());
  wanted = true;
}

void stop() {
  wanted = false;
  WiFi.disconnect(true);
  WiFi.mode(WIFI_OFF);
  ev("Wi-Fi off");
}

void begin() {
  Preferences p;
  p.begin("wifi", true);
  bool stored = p.getString("ssid", "").length() > 0;
  p.end();
  if (stored) start();
}

void loop() {
  bool now = WiFi.status() == WL_CONNECTED;
  if (now && !up) {
    if (!webStarted) {
      server.on("/", [] { server.send_P(200, "text/html", PAGE); });
      server.on("/status", webStatus);
      server.on("/events", webEvents);
      server.begin();
      webStarted = true;
    }
    otaSetup();
    MDNS.end();
    MDNS.begin("wanptek");
    MDNS.addService("http", "tcp", 80);
    if (otaStarted) MDNS.enableArduino(3232, true);
    ev("Wi-Fi up: %s, %d dBm, http://wanptek.local/", WiFi.localIP().toString().c_str(), WiFi.RSSI());
  } else if (!now && up) {
    ev("Wi-Fi connection lost");
  }
  up = now;
  if (webStarted) server.handleClient();
  // OTA is only served with the supply output off (rebooting opens the cut-off); "st" shows when it is paused
  if (otaStarted && ctl::otaAllowed()) ArduinoOTA.handle();
}

void printStatus(Print &out) {
  if (WiFi.status() == WL_CONNECTED)
    out.printf("Wi-Fi: \"%s\"  IP %s  %d dBm  channel %d  OTA %s\n", WiFi.SSID().c_str(),
               WiFi.localIP().toString().c_str(), WiFi.RSSI(), WiFi.channel(),
               !otaStarted ? "off" : ctl::otaAllowed() ? "on" : "paused (supply output ON)");
  else
    out.printf("Wi-Fi: not connected (%s)\n", wanted ? "trying" : "off");
}

void scan(Print &out) {
  bool off = WiFi.getMode() == WIFI_OFF;
  if (off) WiFi.mode(WIFI_STA);
  int n = WiFi.scanNetworks();
  for (int k = 0; k < n; k++) out.printf("%4d dBm  ch %2d  %s\n", WiFi.RSSI(k), WiFi.channel(k), WiFi.SSID(k).c_str());
  if (n <= 0) out.println("no networks found: is the antenna connected?");
  WiFi.scanDelete();
  if (off && !wanted) WiFi.mode(WIFI_OFF);
}

bool storeCredential(const char *key, const String &value) {
  Preferences p;
  p.begin("wifi", false);
  bool ok = p.putString(key, value) > 0 || value.length() == 0;
  p.end();
  if (!strcmp(key, "otapass") && !otaStarted && WiFi.status() == WL_CONNECTED) {
    otaSetup();
    if (otaStarted) MDNS.enableArduino(3232, true);
  }
  return ok;
}

}  // namespace net
