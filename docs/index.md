---
layout: default
title: Getting the serial port of a Wanptek APS3010 to work
description: I bought this supply for its hidden serial port, and the port turned out to be dead. I dumped the firmware, found out why, patched Modbus support into it, and then kept going.
---

<p class="logo"><img src="assets/img/logo.svg" alt="Wanptek Modbus Retrofit logo" width="360"></p>

# Getting the serial port of a Wanptek APS3010 to work
{: .no_toc }

<p class="subtitle">I bought this bench supply because it was supposed to have a hidden serial port. It does, but the firmware never turns it on. So I pulled the firmware out and had a look.</p>

<figure>
<img src="assets/img/demo-ramp.gif" alt="Claude Code, the web page and the supply during a voltage ramp on an LED head" width="800">
<figcaption>Claude Code sweeps a 16-LED head from 2.2 V to 3.2 V through the bridge's MCP server, the web page charts it live, and the supply switches from CV to CC at the 0.3 A limit (1.25&times; speed). <a href="https://youtu.be/Oat-NLdK0ds">Full demo on YouTube</a>.</figcaption>
</figure>

* TOC
{:toc}

## Short version

I wanted a bench supply I could control from the computer. I went for the Wanptek APS3010 (30 V, 10 A) because I'd read in a few places that it has a hidden communication port inside. The setup menu asks for a slave ID and a baud rate, and Wanptek even publishes a Modbus protocol for it, so it looked like PC control for free on a cheap supply.

Mine never answered. After a lot of probing I dumped the firmware and found out why: there's no serial code in it at all. The menu saves your ID and baud rate and then nothing reads them.

The microcontroller is a Nuvoton MS51 (an 8051) and it wasn't read-protected. I read it out with an ESP32, worked out how the firmware does things, and added a small Modbus slave in the empty part of the flash. The original code and the factory calibration are untouched. The supply now answers over the serial port and I can drive it from the PC.

After that I got a bit carried away. There's now a custom board inside the supply that adds Wi-Fi, a web page, much faster current measurement and a hardware cut-off. It also runs an MCP server, so Claude Code can drive the supply directly.

I've only tested my APS3010. The **WPS3010 with the same 5-pin port** is very likely the same board and firmware, so it should work there too. If you try it, let me know.

Two notes before I start. This repo doesn't contain Wanptek's firmware: no dump, no patched image. You get the patch source and a script that applies it to your own dump, after checking that the bytes it replaces are the ones it expects. And I did the whole project with Claude Code, Anthropic's coding agent; there's a section about that at the end.

## The menu that promises too much

The port wasn't a lucky find, it's the reason I bought this model. On paper it all added up.

The APS3010 is an ordinary single-channel supply: two displays, two knobs, an OUTPUT button and a USB charging port on the front. Hold OUTPUT for 5 seconds and you get a setup menu:

| # | Option |
|---|---|
| 1 | Modbus slave ID (0–31) |
| 2 | Output state at power-on |
| 3 | Display brightness |
| 4 | Beep on/off |
| 5 | Baud rate (2400 / 4800 / 9600 / 19200) |
| 6 | Byte order for V/I values |

Options 1, 5 and 6 are pointless unless something talks to the supply. Wanptek's "PC Console 4.1" document describes the protocol: Modbus-RTU, 8N1, function `0x03` to read registers, `0x10` to write them, `0x01`/`0x05` for coils. Registers 0 to 7 hold two status words, measured voltage and current, the setpoints and the limits. Writes go to a different, smaller map (control word, voltage, current).

But there's no connector on the back panel. So, where's the port?

## Looking inside

<img src="assets/img/supply-open.jpg" alt="The APS3010 with the cover off: power stage at the back, display board behind the front panel">

There are two boards, the power stage and a display/control board. On the second one you find a Nuvoton MS51FB9AE (8051 core, 16 KB of flash), a TM1629C that drives the 7-segment displays and reads the buttons, and an Injoinic IP6525S for fast charging on the front USB port. That USB port only negotiates charging; there's no data on it.

![Back of the display board, with the V S G D R header](assets/img/display-board-back.jpg)

On the back of the board there's a 5-pin header marked `V S G D R` (J3 in the photo above). It's the usual Nuvoton ICP programming header, and on the MS51 the ICP clock and data pins are the same physical pins as UART1:

| Pin | When programming | When running | MCU pin |
|---|---|---|---|
| V | VDD | | 3.3 V |
| S | ICP clock | UART1 RX | P0.2 |
| G | GND | GND | |
| D | ICP data | UART1 TX | P1.6 |
| R | Reset | | P2.0 |

UART0 is already taken by the TM1629C, so if the supply speaks Modbus anywhere, it's on S and D. One header for factory programming and for the PC link. Sensible.

> **Careful:** G is connected to the negative output terminal. If you plug a USB adapter into a PC, the supply's output ends up grounded through the PC. Keep that in mind if you also have a scope connected. And don't use an RS-232 adapter on this header, ±12 V will kill the MCU.
{: .warning}

## Nothing comes back

I set ID 0 and 2400 bps (the defaults according to the PDF), hooked a 3.3 V USB-TTL adapter to S and D with 1 kΩ in series on TX, and sent a read:

```text
00 03 00 00 00 08 45 DD      read 8 registers from slave 0
```

Nothing. The adapter passed a loopback test. S and D go straight to the UART1 pins on the MS51. Both lines idle high and S has a pull-up, as you'd expect. ID 0 is broadcast in standard Modbus and slaves don't reply to it, so I tried other IDs. Still nothing.

So I wrote scripts. [`wanptek_probe.py`]({{ site.github.repository_url }}/blob/main/tools/wanptek_probe.py) goes through the four baud rates, IDs 0 to 31, with TX and RX both ways round. [`wanptek_scan2.py`]({{ site.github.repository_url }}/blob/main/tools/wanptek_scan2.py) sweeps 1200 to 115200 bps, with and without parity, either listening or sending Modbus and ASCII requests. Not one byte back.

There's also a small part next to the header (D2), between S and GND, that looks like an LED. It never lit up either.

Then I found some YouTube comments saying the 5-pin units ship with communication disabled in the firmware, even though the menu still shows the options. That fit, but I wanted to see it for myself, and if it was true, whether I could switch it on.

## Dumping the firmware

ICP needs three lines, clock, data and reset, which are S, D and R on the header. Nuvoton's programmer is the Nu-Link. I didn't have one, but there's an open-source project, [NuMicro-8051-prog](https://github.com/nikitalita/NuMicro-8051-prog), that does the job with an Arduino and a Python script, and I had an ESP32 in a drawer, so I ported the sketch to it. My changes are in [`firmware/icp-esp32/`]({{ site.github.repository_url }}/tree/main/firmware/icp-esp32). Wiring: GPIO25 to D, GPIO26 to S, GPIO27 to R, and GND to G. Both sides are 3.3 V, so no level shifter.

With the supply unplugged from the mains, I only ran the read commands:

```text
python -m nuvoprogpy.nuvoispy -p COMx -u              # chip ID and config
python -m nuvoprogpy.nuvoispy -p COMx -r dump.bin     # read the flash
```

Chip ID `0x4B21` (MS51FB9AE), config bytes `FF FF FF FF FF`: the lock bit wasn't set. Lots of products lock the flash so it can't be read back. This one didn't, and none of the rest would have been possible otherwise.

I read it twice. The dumps matched except for 8 bytes near the end of flash, which turned out to be a small area where the firmware logs each power-up.

The same tool can also erase, write and lock the chip. On a chip that holds the only copy of your factory calibration, every one of those is a one-way trip. I kept away from them until I had two good dumps and a patch that had passed in a simulator.

## Reading the code

### Disassembling

A straight disassembly of an 8051 image from start to end is full of garbage, because data tables get decoded as instructions. I ended up with a small disassembler, [`dis51.py`]({{ site.github.repository_url }}/blob/main/firmware/analysis/dis51.py), that starts at the reset and interrupt vectors and follows jumps and calls, so it only decodes code that actually runs.

Some library routines turned up right away, like `?C?CCASE`, which Keil's C compiler uses for `switch`. So: C, compiled with Keil C51.

![Flash map and patch hooks](assets/img/flash-map.svg)

The flash layout:

| Range | Contents |
|---|---|
| `0x0000–0x002D` | Interrupt vectors |
| `0x002E–0x2097` | Code, about 8 KB |
| `0x20A0–0x37FF` | Empty, about 6 KB of `0xFF` |
| `0x3800–0x3BFF` | Calibration and settings |
| `0x3C00–0x3C7E` | The power-up log mentioned above |

### There is no serial code

Not a single instruction touches the UART registers, for either UART, or the timer UART1 uses for its baud rate. I also searched the raw bytes for those register addresses. Nothing.

P1.6 (pin D, UART1 TX) is never configured. It stays in its reset state, weakly pulled high, which explains why I measured it high.

Only two interrupts are used, reset and Timer2. The main loop actually starts at `0x002E`, right where the other vectors would live, UART1's at `0x007B` included.

So the YouTube comments were right, at least for my unit. The hardware is there, the firmware never uses it, and the ID and baud rate you pick in the menu are stored and never read.

### What pin S is really for

P0.2 (pin S) is used, just not as a UART. The Timer2 interrupt fires every 200 µs and samples the pin on every fifth run, so once a millisecond. A routine at `0x0500` times how long the line stays low. 6 to 9 ms is the start of a frame, 2 ms or less is a 0 bit, 3 to 5 ms is a 1 bit, and 10 ms or more is ignored.

A frame is 3 bytes and is only accepted if they add up to zero mod 256. The first byte is a command, the second a step (±1, ±10, ±100 or ±1000).

The commands nudge the output offsets and gains, jump to fixed test points (30 V at 0.5 A, 5 V at 10 A and so on), take ADC readings, compute new gains and write it all to flash. It's the factory calibration protocol, receive-only, meant for a test rig with a reference meter. Fun to read, and an easy way to wreck your calibration if you play with it.

### Finding the variables

The patch shouldn't rewrite anything; it should poke the same variables the front panel does and call the same routines. That meant finding them.

The front panel stops at 31.00 V and 10.200 A. Searching the code for `3100` (`0x0C1C`) and `10200` (`0x27D8`) lands in one routine, at `0x1DBE`, that clamps two 16-bit values. Those are the voltage setpoint at `0x08:09` (10 mV steps) and the current setpoint at `0x0A:0B` (mA).

The knob handlers at `0x1704` and `0x17CA` add 1, 10, 100 or 1000 to those same addresses, so that checked out. After each change they call `0x1DBE` and then `0x1372`, which turns the setpoints into the two PWM signals for voltage and current, using values from the calibration area.

Measurements come from the ADC, read inside the Timer2 interrupt (1024 samples per channel). A routine at `0x0AC9` applies calibration and stores voltage at `0x6A:6B` and current at `0x6E:6F`.

The menu was easy because every option has its own little handler: ID in `0x0D`, baud rate index in `0x11`, byte order in bit `0x20.4`, and `0x10` tells you whether the menu is open. The OUTPUT button flips bit `0x20.6` via the routine at `0x1FD1`.

| Address | What it is |
|---|---|
| `0x08:09` | Voltage setpoint (10 mV) |
| `0x0A:0B` | Current setpoint (1 mA) |
| `0x6A:6B` | Measured voltage (10 mV) |
| `0x6E:6F` | Measured current (1 mA) |
| bit `0x20.6` | Output on |
| bit `0x20.0` | CC mode |
| bit `0x20.4` | Byte order (menu option 6) |
| `0x0D` | Modbus ID (menu option 1) |
| `0x11` | Baud rate index (menu option 5) |
| `0x10` | Menu open if 4 or more |

Internal RAM is practically full. The chip also has 768 bytes of XRAM, though, and the firmware never touches it, which turned out to matter for the patch.

## Adding Modbus

### Patching instead of rewriting

With the chip unlocked I could have written a whole new firmware. Then I'd also have had to redo the display, the buttons, the regulation and above all the calibration, which is stored in the original firmware's own format. Patching keeps all that for free, and 6 KB of free flash is plenty for a Modbus slave.

### Four small hooks

The patch is 8051 assembly ([`modbus_patch.asm`]({{ site.github.repository_url }}/blob/main/firmware/patch/modbus_patch.asm), assembled with SDCC), about 930 bytes starting at `0x2100`. It hooks into the original code by replacing four 3-byte instructions:

| Address | Before | After | Why |
|---|---|---|---|
| `0x002B` | `LJMP 0x03C3` | `LJMP isr_patch` | Timer2 interrupt: handle the UART, then run the original interrupt code |
| `0x002E` | `LCALL 0x2012` | `LCALL init_patch` | Run the original setup, then configure UART1 |
| `0x0109` | `LJMP 0x0034` | `LJMP main_patch` | End of the main loop: process a complete message, then continue |
| `0x0500` | `JNB P0.2, …` | `LJMP 0x0580` | Skip the calibration decoder, since P0.2 is now the UART input |

The first three end by doing whatever the instruction they replaced used to do, so the original code doesn't notice. The fourth just jumps over the calibration decoder.

### How it works

There's no new interrupt. The UART gets checked from the existing Timer2 interrupt. At 19200 bps a byte takes about 520 µs, so polling every 200 µs is enough, and the same timer measures the gaps between bytes (in Modbus-RTU, 3.5 characters of silence ends a message).

Receive and transmit buffers live in the unused XRAM, well away from the firmware's own variables.

Messages are handled in the main loop, not in the interrupt. A new voltage or current goes into `0x08–0x0B`, followed by the same two calls the knobs make: the clamp at `0x1DBE` and the PWM update at `0x1372`. Output on/off goes through the OUTPUT button's routine. That way the original code enforces its own limits, as if you'd turned the knob yourself.

And the menu settings finally do something: the patch uses the ID, baud rate and byte order from the front panel. While the menu is open, writes are rejected with a "busy" error, so the front panel has priority.

Supported functions are read registers (`0x03`), write registers (`0x10`), read coils (`0x01`) and write the output coil (`0x05`). Anything else gets a standard Modbus exception.

### Before flashing

[`build_image.py`]({{ site.github.repository_url }}/blob/main/firmware/patch/build_image.py) merges your dump and the patch into the image you flash. It refuses to build if the dump isn't 16 KB, if the patch area isn't empty, if the four hook locations don't hold exactly the expected bytes (meaning a different firmware version), or if anything else would change.

I also ran the patched image in s51, the 8051 simulator that ships with SDCC. [`test_sim.py`]({{ site.github.repository_url }}/blob/main/firmware/patch/test_sim.py) sends it Modbus messages and checks each reply and the memory afterwards: reads, writes, the voltage limit, coils, bad CRCs, other IDs, invalid addresses, the "busy" case and both byte orders, 22 tests. `isr_test.py` adds 7 more for the receive and transmit code in the interrupt. All pass.

## It talks

Two dumps saved, all tests green. I flashed the patched firmware, plugged in the same adapter and sent the same message as on day one:

```text
→ 00 03 00 00 00 08 45 DD
← 00 03 10  …16 bytes of data…  CRC
```

Status, measured voltage and current, setpoints, limits. It finally answered.

To use it I wrote [`wanptek_ctl.py`]({{ site.github.repository_url }}/blob/main/tools/wanptek_ctl.py), a small command-line tool. The commands are in Spanish (`leer` is read, `rampa` is ramp):

```text
python wanptek_ctl.py COM5 leer                   # status, readings, setpoints, limits
python wanptek_ctl.py COM5 set 12.00 1.500 --on   # set V and I, turn the output on
python wanptek_ctl.py COM5 monitor -t 1 --csv log.csv
python wanptek_ctl.py COM5 rampa 0 12 0.5 -t 2 --csv ramp.csv
```

It figures out the byte order from the status register. Here's a ramp done entirely over Modbus at 2400 bps, stepping the voltage every 2 seconds and reading it back:

![Voltage ramp driven over Modbus](assets/img/ramp.svg)

Now and then the reading lags a step behind. My guess is that's the firmware's averaging (1024 samples per channel) and not the link.

About versions: the one I flashed drives the TX pin push-pull. The code in the repo is a second version that leaves the pin in the mode the original firmware uses. That's the only change. It builds reproducibly and passes the tests, but I haven't flashed it yet.

## Does it work on other units?

I've only tried my own APS3010. The WPS3010 with the 5-pin `V S G D R` port is most likely the same board and firmware. If yours differs anywhere the patch touches, the build script won't produce an image, so you can't flash something broken by accident.

If you try it, open an issue with the model, the board marking (mine says WT300-PCWU-PC1-NWT V1.1) and whether it worked.

## Going further: a custom board

At this point I had what I'd paid for. But a USB cable hanging out of the case isn't great, and the supply's own readings are slow. So I designed a small board that goes inside the case and talks to the MS51 through the same header.

![The custom board, 3D render](assets/img/board-iso.png)

An ESP32-S3 speaks Modbus to the supply and Wi-Fi to everything else, so there's no cable to the PC. It serves a web page with live graphs, voltage ramps and CSV export. An INA226 with a 2 mΩ shunt measures the output a lot faster than the supply does. Its alert pin directly drives a pair of MOSFETs on the negative output, so if the current goes over a limit the output is cut in hardware, even if the ESP32 has crashed.

The board is also wired to the programming pins, so that it could reflash the MS51 from inside the supply (that one didn't survive bring-up, see below). It's powered from the supply's internal 12 V rail and not from the 3.3 V pin on the header; Wi-Fi current spikes on that pin would put noise on the MS51's supply, which is also its ADC reference.

It's 63 × 72.5 mm, two layers, about €25 of parts per board. KiCad files and the scripts that generate them are in [`hardware/`]({{ site.github.repository_url }}/tree/main/hardware).

## Building it

<div class="gallery">
<img src="assets/img/bridge-board-top.jpg" alt="The assembled bridge board, top view">
<img src="assets/img/bridge-board-angle.jpg" alt="The assembled bridge board with its Wi-Fi antenna">
</div>

I assembled the first board by hand and tested it on the bench with a small bring-up firmware before it went anywhere near the supply: 3.3 V rail, the INA226 against the supply's own readings from 0.5 A to 10 A, the cut-off, and the hardware trip with the ESP32 doing nothing. I also ran 10 A through it for 5 minutes. The MOSFETs and the shunt stayed tepid, with 60 mV across the cut-off.

Bring-up found a few things worth knowing if you build one:

- **The supply wouldn't start with the board plugged in.** R on the header is the MS51's reset, and my board connects it to an ESP32 pin through a 1 kΩ resistor (R10), so the ESP32 could reflash the MS51. With the board unpowered, the ESP32's protection diode holds that line low and the MS51 stays in reset forever. I removed R10. Reflashing from inside the supply isn't something I need day to day, and the next revision will drive R through a transistor.
- **A few mA that weren't there.** With the board connected, the supply showed 4 to 13 mA with nothing on the output, and the number moved when Wi-Fi was busy. Part of the board's return current was flowing back through the G pin and the display board, shifting the supply's own current measurement. The output wasn't affected. A short extension cable between the board and the header was enough to make it disappear; the proper fix, for the next revision, is about 100 Ω in series with G.
- **The MOSFET driver needs the 12 V input.** On the bench with only USB connected, the cut-off simply wouldn't close. Obvious in hindsight.

Installing it was simple. I soldered pins onto the `V S G D R` header of the display board and connected the board to them (through the short extension cable mentioned above). The ESP32-S3 module takes an external antenna, which I stuck to the inside of the plastic front frame, above the displays, so the signal goes out through plastic rather than through the metal case.

<div class="gallery">
<img src="assets/img/header-soldered.jpg" alt="Pins soldered onto the V S G D R header on the back of the display board">
<img src="assets/img/antenna-placement.jpg" alt="The Wi-Fi antenna stuck to the inside of the front frame, above the displays">
</div>

Power comes from the 12 V rail that feeds the front USB charger, and the output goes through the board's cut-off on the negative side. Here it is in place:

<img src="assets/img/bridge-installed.jpg" alt="The bridge board installed behind the front panel of the supply" width="560">

<img src="assets/img/supply-finished.jpg" alt="The APS3010 on the shelf, with the Wi-Fi board inside" width="460">

## The firmware on the board

The ESP32 firmware ([`firmware/esp32-bridge/`]({{ site.github.repository_url }}/tree/main/firmware/esp32-bridge)) is built with PlatformIO and updates over Wi-Fi. I wrote it in four layers and tested each one on the real supply before starting the next: the control core, an HTTP API, the MCP server and the web page.

The control core is the part that matters for safety. One task owns the Modbus link and the cut-off, and everything else (console, API, MCP, web page) sends it requests, so two clients can never talk over each other on the serial line. It reads the supply five times a second, and a second task samples the INA226 a thousand times a second.

The rules it enforces:

- **The cut-off stays closed** in normal use; the supply switches its own output. To close it, the firmware first switches the supply off and waits until the terminals are below 1 V, so it never dumps the output capacitors into the load.
- **A trip is handled in hardware first.** The INA226's alert pin opens the MOSFETs directly. The firmware then switches the supply output off and refuses to turn it back on until someone rearms it: from the web page, the API, Claude, or simply pressing OUTPUT on the front panel.
- **Optional voltage and current limits.** Requests above them are refused, and if you turn the knob past them the setpoint is pulled back.
- **No updates with the output on.** OTA and reboots are refused while the supply output is on.

I tested the trip with a shorting cable and a 0.3 A limit. It also caught a real short later on, a wire I'd left touching the terminals, faster than the 1 ms software sampling could even see the peak.

## A web page

Open `http://wanptek.local/` and you get this:

![The bridge's web page](assets/img/web-ui.png)

The live charts come from the INA226 at 50 points per second. Current and voltage get their own charts with a shared time axis, and hovering shows both values at the same instant. Below that are the setpoints and output switch, voltage ramps with a result table, the safety limits and the event log. You can record sessions in the browser, overlay two of them to compare, and export them to CSV.

Reading needs nothing. Changing anything needs an API token, which you paste into the page once.

The page is a single HTML file, about 36 KB, that the build gzips to 12 KB and embeds in the firmware. No external libraries and no internet connection needed.

## An MCP server

I'd been using Claude Code for the whole project, so at some point I wondered: why not let it talk to the supply directly?

MCP (Model Context Protocol) is how you give an AI agent tools. The ESP32 runs its own MCP server over HTTP on the local network, so Claude Code connects straight to it with nothing to install on the PC:

```text
claude mcp add --transport http wanptek http://wanptek.local:8080/mcp --header "Authorization: Bearer <token>"
```

The tools are simple: read the status, the limits and the event log, take a fast measurement with the INA226, set voltage and current, switch the output on and off, rearm after a trip, and run a voltage ramp.

Here it is on the LED head of a V16 road beacon: the status, a sweep from 2.2 V until the supply hits its current limit, a measurement and a change of the limit, all asked in plain English.

<div class="video"><iframe src="https://www.youtube-nocookie.com/embed/Oat-NLdK0ds" title="Claude Code controlling a bench power supply over MCP" allow="encrypted-media; picture-in-picture; fullscreen" allowfullscreen loading="lazy"></iframe></div>

I don't want an AI's good manners to be the only thing between it and 30 V at 10 A, so the safety rules live in the firmware. The limits can't be changed over MCP. Anything above them is refused. Turning the output on, changing setpoints and running ramps are marked as destructive, so the client asks first. An output switched on over MCP turns itself off if the client goes quiet for a while (5 minutes by default). And the hardware trip doesn't care what the software does.

The first real test taught me something about power supplies rather than software. I asked Claude to switch on at 12 V with nothing connected and run a ramp from 2 to 10 V. The steps going up read back within 30 mV, but the first one read 9.6 V instead of 2 V. A supply can push the voltage up, but with no load nothing pulls it down except the slow leakage of its own output capacitors. The ramp now waits for its first step and flags any step that didn't settle.

## Where things stand

| Item | Status |
|---|---|
| Firmware dump and analysis | Done |
| Modbus patch, simulator tests | Done |
| Patch flashed, reading and writing at 2400 bps | Working |
| Second version of the patch | Not flashed yet |
| Other baud rates, big-endian mode | To do |
| Custom board | Built, installed in the supply |
| ESP32 firmware: web page, API, MCP server | Working |
| Next board revision (R10, G resistor) | To do |

## What's in the repo

- `tools/`: PC scripts (port probing, the control tool, the ramp plot, clients for the board's console and API)
- `firmware/analysis/`: the disassembler and my notes on the original firmware
- `firmware/patch/`: patch source, build script and tests
- `firmware/icp-esp32/`: changes to use an ESP32 as the programmer
- `firmware/esp32-bridge/`: firmware of the custom board (web page, API, MCP server)
- `firmware/esp32-bringup/`: the small firmware used to test the first board
- `hardware/`: KiCad project for the custom board
- `docs/`: this page

Most code comments are in Spanish, sorry. The code and addresses should still be easy to follow.

## How this was made

I did this with Claude Code, an AI agent that runs in the terminal and can read files, run commands and write code. We went back and forth a lot; it wasn't a single "write me a firmware patch".

The physical side was mine: opening the supply, measuring voltages and continuity, wiring the adapter and the ESP32, soldering the board, and deciding when to do the irreversible things like flashing the chip.

Claude did most of the typing. It wrote the probing scripts and the disassembler, went through the disassembly with me to find the variables and the calibration protocol, and wrote the Modbus patch and its simulator tests. It also generated the KiCad schematic and layout from Python scripts, wrote the ESP32 firmware and its web page, and helped with this page. Once the MCP server was running, it could also test the supply itself.

I didn't take anything it said on faith. Claims about the firmware were checked against the bytes in the dump, the patch had to pass the simulator tests and the build script before going near the chip, the board had to pass ERC and DRC after every change, and each firmware layer was tested on the real supply before the next one started. Same rule as always before touching hardware, just faster.

> **Disclaimer:** you're working inside a mains-powered device and reprogramming a chip that holds your unit's calibration. Do it at your own risk. Always unplug the supply before touching the header, and keep your dump somewhere safe.
{: .warning}
