// MCP server (layer 3): Streamable HTTP transport at POST /mcp, stateless, plain JSON responses (no SSE).
// Same Bearer token as the HTTP API. Claude Code:
//   claude mcp add --transport http wanptek http://wanptek.local/mcp --header "Authorization: Bearer <token>"
// Tools: get_status, get_limits, get_events, measure, set_setpoints, output_on, output_off, rearm, run_ramp.
// Limits (trip, V/I limits) are read-only here: they are changed only locally (console / HTTP API).
// Safety: an output switched on through MCP is switched off again after `auto_off_s` (default 300 s) without
// any MCP request; every request restarts that countdown.
#pragma once
#include <WebServer.h>

namespace mcp {
void routes(WebServer &server);
void loop();  // auto-off watchdog
}  // namespace mcp
