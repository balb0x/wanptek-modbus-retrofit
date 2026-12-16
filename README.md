<div align="center">

<img src="docs/assets/img/logo.svg" alt="Wanptek Modbus Retrofit logo" height="220" />

# Wanptek Modbus Retrofit

**Unlocking the hidden serial port of a bench power supply**

[![License: MIT](https://img.shields.io/badge/code-MIT-blue.svg)](LICENSE)
[![License: CC BY-SA 4.0](https://img.shields.io/badge/hardware%20%26%20docs-CC%20BY--SA%204.0-lightgrey.svg)](LICENSE-hardware-docs.md)
[![Modbus-RTU](https://img.shields.io/badge/protocol-Modbus--RTU-orange.svg)](firmware/patch)
[![MCU](https://img.shields.io/badge/MCU-Nuvoton%20MS51%20(8051)-informational.svg)](firmware/analysis)
[![KiCad 10](https://img.shields.io/badge/KiCad-10-green.svg)](hardware)
[![AI-assisted](https://img.shields.io/badge/AI--assisted-Claude%20Code-d97757.svg)](https://claude.com/claude-code)

</div>

I bought a **Wanptek APS3010** (30 V / 10 A) bench power supply because it was said to have a hidden serial port for PC control. The port turned out to be dead: the firmware never enables it. This repo is how I unlocked it, by reverse engineering the firmware and patching a Modbus-RTU slave into it. It most likely works on WPS3010 units with the same 5-pin `V S G D R` port too (not tested yet). After that came a custom internal board (Wi-Fi, web UI, fast measurement, hardware cut-off) that also runs an MCP server, so Claude Code can drive the supply directly.

<p align="center"><img src="docs/assets/img/demo-ramp.gif" alt="Claude Code, the web page and the supply during a voltage ramp on an LED head" width="800"><br>
<sub>Claude Code sweeps a 16-LED head from 2.2 V to 3.2 V through the bridge's MCP server, the web page charts it live, and the supply switches from CV to CC at the 0.3 A limit (1.25&times; speed). <a href="https://youtu.be/Oat-NLdK0ds">Full demo on YouTube</a>.</sub></p>

**Full write-up:** see the project page (GitHub Pages, built from [`docs/`](docs/index.md)).

## What's here

| Path | Contents |
|---|---|
| [`tools/`](tools) | PC-side Python: serial probe/scan, `wanptek_ctl.py` control CLI (read, set, monitor, ramps to CSV), ramp plotter, `bridge_console.py` and `bridge_api.py` clients for the Wi-Fi bridge |
| [`firmware/analysis/`](firmware/analysis) | Recursive 8051 disassembler and analysis notes of the original firmware |
| [`firmware/patch/`](firmware/patch) | Modbus-RTU slave in 8051 assembly, image builder with safety checks, simulator tests |
| [`firmware/icp-esp32/`](firmware/icp-esp32) | Patch to use an ESP32 as a Nuvoton ICP programmer (dump and flash the MS51) |
| [`firmware/esp32-bridge/`](firmware/esp32-bridge) | ESP32-S3 firmware of the bridge board: Modbus master, INA226, cut-off, web page, HTTP API, MCP server, OTA |
| [`firmware/esp32-bringup/`](firmware/esp32-bringup) | Minimal firmware used to test the first assembled board |
| [`hardware/`](hardware) | KiCad 10 project of the Wi-Fi bridge board, the Python scripts that generate it, BOMs for DigiKey and TME |
| [`docs/`](docs) | The write-up (GitHub Pages) |

## In short

1. The supply's menu offers a Modbus ID and baud rate, but the serial port never answers.
2. The MCU (Nuvoton MS51FB9AE, 8051) isn't read-protected. Its firmware was dumped over ICP with an ESP32,
   and the disassembly showed **no UART code at all**.
3. A ~930-byte **Modbus-RTU slave** was written in the free flash and hooked in with four 3-byte jumps. It
   was tested in a simulator, flashed, and it works over a USB-serial adapter.
4. Then an internal board: an **ESP32-S3**, a fast **INA226** monitor on a Kelvin shunt, and a
   **hardware-tripped MOSFET cut-off**. It's built and running inside the supply.
5. The ESP32 serves a **web page** with live charts, ramps and recorded sessions, an **HTTP API**, and an
   **MCP server**, so Claude Code can control the supply over Wi-Fi with nothing installed on the PC.

Developed with AI assistance (Claude Code). See the write-up for details.

## No manufacturer firmware

This repository contains **no** dump, patched image or full disassembly of the original firmware. The patch is
applied by `firmware/patch/build_image.py` to **your own** dump, after checking that the bytes it replaces are
the expected ones.

## Safety

This involves mains-powered equipment and irreversible reprogramming of a microcontroller that holds the factory
calibration. The `G` pin of the header is the negative output terminal, so a USB adapter grounds the output
through the PC. Do this on your own hardware, at your own risk.

## License

- Code (`tools/`, `firmware/`, `hardware/tools/`): [MIT](LICENSE)
- Hardware design and documentation: [CC BY-SA 4.0](LICENSE-hardware-docs.md)

Wanptek is a trademark of its owner. This is an independent project, not affiliated with or endorsed by the
manufacturer.
