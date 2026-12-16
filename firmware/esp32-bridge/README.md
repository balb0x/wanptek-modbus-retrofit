# Bridge firmware (ESP32-S3)

Firmware for the Wi-Fi bridge board that sits inside the APS3010 ([`hardware/`](../../hardware)). The ESP32-S3
is the Modbus master of the patched MS51 through the `V S G D R` header, reads the output with an INA226 on a
2 mΩ shunt, and drives the MOSFET cut-off in the negative rail. On top of that it serves:

- a **web page** at `http://wanptek.local/` with live charts, controls, ramps and recorded sessions;
- an **HTTP/JSON API** for scripts;
- an **MCP server** at `http://wanptek.local:8080/mcp`, so Claude Code (or any MCP client) can drive the supply;
- a **text console** over USB and over the network (TCP port 23);
- **OTA updates** over Wi-Fi.

It's built with PlatformIO (Arduino framework, `espressif32@6.12.0`) for the ESP32-S3-WROOM-1U-N8.

## Layers

| Layer | Files | What it does |
|---|---|---|
| 1. Control core | `control.*`, `ina226.*`, `settings.*`, `events.*`, `console.*` | Modbus link, INA226 sampling, cut-off and trip handling, limits, event log, console |
| 2. HTTP API | `api.*` | JSON status and control, Bearer token for anything that changes state |
| 3. MCP server | `mcp.*` | Streamable HTTP MCP server with the supply's tools |
| 4. Web page | `web/index.html`, `embed_web.py` | Single page, gzipped into the firmware at build time |

`net.*` handles Wi-Fi, mDNS (`wanptek.local`), OTA and the web server; `main.cpp` just starts everything.

## How the control core works

A single FreeRTOS task owns the Modbus link and the cut-off. Everything else (console, API, MCP, web page)
sends it requests and waits for the answer, so two clients can never interleave Modbus frames.

- **Polling:** the 8 status registers are read every 200 ms (2400 bps, ID 0 by default; both follow the
  supply's own menu and can be changed with `modbus <baud> <id>`). Byte order is detected from the status word.
- **INA226:** a second task samples it at 1 kHz. Readings are averaged over 100 ms with the peak kept, and a
  50 Hz history (30 s) feeds the web charts.
- **Cut-off:** it stays closed ("armed") whatever the supply output is doing; the supply switches its own output.
  Arming switches the supply output off, waits until the terminals are below 1 V and closes the cut-off with
  the trip blanked for 30 ms, so the residual charge doesn't trip it.
- **Trip:** the INA226 alert opens the cut-off **in hardware**, without the ESP32. The firmware then switches the
  supply output off and stays TRIPPED until a rearm (command, API, MCP, web page, or pressing OUTPUT on the
  front panel). The default trip is 10.5 A; the INA226 range allows up to 40 A.
- The trip filter is the INA226 shunt conversion time, 0.14 ms (default, fastest) to 8.2 ms. The ADC
  integrates over it, so a spike much shorter than the filter is averaged out. Shorting the output dumps the
  supply's output capacitor through the shunt at well over 40 A for a few microseconds, whatever the
  current setpoint: with 0.14 ms that trips any limit; a
  filter of a millisecond or more spreads it below a limit of a few tens of amps.
- **Limits:** optional maximum voltage and current. Requests above them are refused, and if someone turns the
  knob past them the setpoint is pulled back.
- **OTA and reboot** are only accepted while the supply output is off.

## First-time setup

1. **Secrets.** Create `firmware/esp32-bridge/.env` (it's in `.gitignore`):

   ```text
   WANPTEK_OTA_PASS=<password for OTA and the network console, 8+ characters>
   WANPTEK_API_TOKEN=<token for the API, the MCP server and the web page, 16+ characters>
   ```

   For example, `python -c "import secrets; print(secrets.token_urlsafe(30))"` makes a good token.

2. **Flash over USB** (native USB port of the board):

   ```sh
   cd firmware/esp32-bridge
   pio run -t upload
   ```

3. **Wi-Fi.** Open the USB console (`pio device monitor`, 115200 bps) and type:

   ```text
   ssid <your network>
   pass <its password>
   otapass <the WANPTEK_OTA_PASS value>
   apitoken <the WANPTEK_API_TOKEN value>
   reboot
   ```

   Settings are kept in NVS and survive reflashing. Once the board is on the network, the token can also be
   installed with `python tools/bridge_api.py install-token`.

4. **Updates over Wi-Fi** (the supply output must be off):

   ```sh
   pio run -e ota -t upload
   ```

   The OTA password is read from `WANPTEK_OTA_PASS` in the environment or in `.env`.

## Web page

Open `http://wanptek.local/`. Reading needs nothing; to control the supply, click **Token** and paste the API
token once (it's kept in that browser's local storage). The page is in Spanish.

- Status tiles (output, voltage, current, power, cut-off) and a banner with a **Rearm** button after a trip.
- Live current and voltage charts from the INA226 (50 points/s; 30 s, 2 min or 10 min windows), with a shared
  crosshair and a table view.
- Setpoints and output on/off.
- Voltage ramps run by the page step by step, with a result table (voltage, current, CV/CC per step).
- Sessions: record voltage and current in the browser, overlay two sessions to compare them, export to CSV.
- Safety limits and the event log.

The page is a single file, `web/index.html`. `embed_web.py` gzips it into `src/web_page.h` before every build
(that header is generated and not committed).

## Console

The same commands work over USB and over the network. The network console asks for the OTA password:

```sh
python tools/bridge_console.py                  # interactive
python tools/bridge_console.py st "v 5" "i 1"   # run commands and exit
```

| Group | Commands |
|---|---|
| Supply | `st` status · `on` / `off` · `v <V>` · `i <A>` · `mon [n]` live readings · `log` events · `mbstat [reset]` link statistics · `poll <ms>` |
| Cut-off | `arm` · `disarm` · `rearm` · `trip <A>` / `trip off` · `tripfilter <ms>` |
| Limits | `limit v <V>` / `limit v off` · `limit i <A>` / `limit i off` · `autoarm 0/1` · `modbus <baud> <id>` |
| Wi-Fi | `wifi [on/off]` · `wscan` · `ssid` · `pass` · `otapass` · `apitoken` · `reboot` · `bye` |

## HTTP API

Reading is open on the local network. Anything that changes the supply or the bridge needs
`Authorization: Bearer <token>`.

| Method | Path | Body / query |
|---|---|---|
| GET | `/api/status` | Full state: supply, INA226, cut-off, limits, Wi-Fi |
| GET | `/api/events?after=N` | Event log newer than N |
| GET | `/api/samples?after=N` | INA226 history (up to 300 points of 20 ms) |
| POST | `/api/output` | `{"on": true}` |
| POST | `/api/set` | `{"v": 5.0, "i": 1.0}` (either or both) |
| POST | `/api/arm`, `/api/disarm`, `/api/rearm` | |
| GET / POST | `/api/limits` | `{"trip": 3, "tripms": 1.1, "vlimit": 12, "ilimit": 2}` (0 = off / supply maximum; `tripms` 0.14 .. 8.2) |

Errors come back as `{"error": "..."}` with 400 (bad request or out of range), 401 (token), 409 (tripped or
refused) or 503 (no link with the supply).

`tools/bridge_api.py` wraps it:

```sh
python tools/bridge_api.py status
python tools/bridge_api.py set --v 5 --i 1
python tools/bridge_api.py on
```

## MCP server

`POST /mcp` on port **8080**, MCP Streamable HTTP, stateless, plain JSON responses, same Bearer token as the
API. Requests from a browser page on another origin are refused (protection against DNS rebinding).

Port 8080 is served by its own task, so a long tool call (`measure`, `run_ramp`) does not stall the web page
and its charts. `/mcp` is still answered on port 80 for older configurations, but there it holds up the web
page while a tool runs.

Adding it to Claude Code:

```sh
claude mcp add --transport http wanptek http://wanptek.local:8080/mcp --header "Authorization: Bearer <token>"
```

| Tool | What it does |
|---|---|
| `get_status` | Output, CV/CC, measured and set values, INA226 readings, cut-off state, limits |
| `get_limits` | Trip current and maximum voltage and current (read-only over MCP) |
| `get_events` | Event log |
| `measure` | Samples the INA226 every ~2 ms for up to 10 s: average, minimum, maximum |
| `set_setpoints` | Voltage and/or current setpoint |
| `output_on` | Switches the output on, with an automatic switch-off after `auto_off_s` seconds without requests (default 300) |
| `output_off` | Switches the output off |
| `rearm` | Clears a trip; the output stays off |
| `run_ramp` | Steps the voltage and records current, voltage and CV/CC at each step (up to 60 steps, 30 s) |

The safety rules live in the firmware, not in the client: the limits can't be changed over MCP, anything
above them is refused, `set_setpoints`, `output_on` and `run_ramp` are marked as destructive so the client asks before
running them, an output switched on over MCP goes off by itself if the client goes quiet, and the hardware
trip works whatever the software does.

A ramp only measures what the output can actually do: the supply can push the voltage up quickly, but with no
load it can't pull it down, because only the output capacitors' own leakage discharges them. `run_ramp` waits
up to 5 s for the first step and flags steps that didn't settle, so ramp upwards when there's no load.

## Pins

| Signal | GPIO | Notes |
|---|---|---|
| GATE_EN | 5 | MOSFET driver enable; pulled down, so the cut-off is open while the ESP32 boots |
| ALERT | 14 | INA226 alert (open drain, 10 kΩ pull-up); low also opens the cut-off in hardware |
| SDA / SCL | 13 / 12 | INA226 (address 0x40) |
| MS_TX | 17 | To S on the header (MS51 RX) |
| MS_RX | 18 | From D on the header (MS51 TX) |
| MS_RST | 8 | To R on the header; never driven (see the hardware notes about R10) |
| LED | 21 | Status LED |

The board needs 12 V on J1 for the MOSFET driver. With USB alone the ESP32 runs but the cut-off can't close.
