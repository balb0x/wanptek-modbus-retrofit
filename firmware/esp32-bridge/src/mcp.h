// MCP server (layer 3): Streamable HTTP transport at POST /mcp, stateless, plain JSON responses (no SSE).
// Served on its own port (MCP_PORT) by its own task, so a long tool call (measure, run_ramp) does not stall the
// web page on port 80. /mcp is still answered on port 80 too, for older client configurations.
// Same Bearer token as the HTTP API. Claude Code:
//   claude mcp add --transport http wanptek http://wanptek.local:8080/mcp --header "Authorization: Bearer <token>"
// Tools: get_status, get_limits, get_events, measure, set_setpoints, output_on, output_off, rearm, run_ramp.
// Limits (trip, V/I limits) are read-only here: they are changed only locally (console / HTTP API).
// Safety: an output switched on through MCP is switched off again after `auto_off_s` (default 300 s) without
// any MCP request; every request restarts that countdown.
#pragma once
#include <WebServer.h>

namespace mcp {
constexpr uint16_t MCP_PORT = 8080;
void begin();                     // starts the MCP_PORT server task (it waits for Wi-Fi)
void routes(WebServer &server);  // adds /mcp to a server
void loop();  // auto-off watchdog
}  // namespace mcp
