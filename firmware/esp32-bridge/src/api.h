// HTTP/JSON API (layer 2). Reading is open on the local network; anything that changes the supply or the
// bridge needs "Authorization: Bearer <token>" (token in NVS, set with the console command "apitoken").
//
//   GET  /status, /api/status          full state (supply, INA226, cut-off, limits, Wi-Fi)
//   GET  /events?after=N, /api/events  event log newer than N
//   POST /api/output   {"on": true}
//   POST /api/set      {"v": 5.0, "i": 1.0}       either or both
//   POST /api/arm | /api/disarm | /api/rearm
//   GET  /api/limits; POST /api/limits {"trip": 3, "tripms": 1.1, "vlimit": 12, "ilimit": 2}   0 = off / supply max
// Bodies are flat JSON objects; the same keys are also accepted as query or form parameters.
// Errors: {"error": "..."} with 400 (bad request), 401 (token), 409 (tripped / refused), 503 (no Modbus link).
#pragma once
#include <WebServer.h>

namespace api {
void routes(WebServer &server);
String statusJson();
String limits();                  // {"trip":..,"tripms":..,"vlimit":..,"ilimit":..,"autoarm":..}
String events(uint32_t after);     // {"events":[{"seq","ms","text"}],"last":N}
bool tokenOk(const String &authHeader);  // "Bearer <token>" matches the stored API token
}  // namespace api
