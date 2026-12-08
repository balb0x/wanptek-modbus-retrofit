#include "net.h"

#include <ArduinoOTA.h>
#include <ESPmDNS.h>
#include <Preferences.h>
#include <WebServer.h>
#include <WiFi.h>

#include "api.h"
#include "control.h"
#include "events.h"
#include "mcp.h"
#include "ina226.h"
#include "settings.h"
#include "web_page.h"

namespace net {
namespace {

WebServer server(80);
bool wanted = false, up = false, webStarted = false, otaStarted = false;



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
      server.on("/", HTTP_GET, [] {
        server.sendHeader("Content-Encoding", "gzip");
        server.sendHeader("Cache-Control", "no-cache");
        server.send_P(200, "text/html", (const char *)WEB_PAGE_GZ, WEB_PAGE_GZ_LEN);
      });
      api::routes(server);
      mcp::routes(server);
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
