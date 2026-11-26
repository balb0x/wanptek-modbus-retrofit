---
layout: default
title: Getting the serial port of a Wanptek APS3010 to work
description: I bought this supply for its hidden serial port, and the port turned out to be dead. I dumped the firmware, found out why, patched Modbus support into it, and then kept going.
---

<p class="logo"><img src="assets/img/logo.svg" alt="Wanptek Modbus Retrofit logo" width="360"></p>

# Getting the serial port of a Wanptek APS3010 to work
{: .no_toc }

<p class="subtitle">I bought this bench supply because it was supposed to have a hidden serial port. It does, but the firmware never turns it on. So I pulled the firmware out and had a look.</p>

![Back of the display board, with the V S G D R header](assets/img/display-board-back.jpg)

* TOC
{:toc}

## Short version

I wanted a bench supply I could control from the computer, and I picked the Wanptek APS3010 (30 V, 10 A) for one reason: in several places online I'd read that it has a hidden communication port inside. The setup menu lets you pick a slave ID and a baud rate, and Wanptek even publishes a Modbus protocol for it. It looked like a cheap supply with PC control for free.

It wasn't that easy. The port is there, but mine never replied to anything. It turns out the firmware simply doesn't have any serial code: the menu saves your settings and nothing ever uses them. So I had to find my own way to unlock it. The microcontroller (a Nuvoton MS51, which is an 8051) wasn't read-protected, so I dumped it with an ESP32, figured out how it works, and added a small Modbus implementation in the empty part of the flash. The original code and the factory calibration are left as they were. Now the supply answers and I can control it from the PC.

Once that worked, I kept going. I designed a custom board that goes inside the supply and adds Wi-Fi, a web interface, much faster current measurement and a hardware cut-off. And along the way came one more idea: putting an MCP server on that board, so Claude Code can drive the supply directly.

I've only tested this on my APS3010, but the **WPS3010 units with the same 5-pin port** most likely use the same board and firmware, so the fix should work there too. If you try it on one, I'd love to hear how it went.

One note before going on: this repo doesn't include Wanptek's firmware. There's no dump and no patched image, only the source of the patch and a script that applies it to your own dump (after checking that the bytes it replaces are the ones it expects).

The whole project was AI-assisted: I worked through it with Claude Code, Anthropic's coding agent. There's a section at the end about how that went.

## The menu that promises too much

I didn't stumble on the port by accident. It was the reason I bought this model: I'd seen it mentioned in different places online as a supply with a hidden serial port that you could use to control it from a computer. On paper, everything pointed that way.

The APS3010 is a normal single-channel bench supply. It has two displays, two knobs, an OUTPUT button and a USB charging port on the front. If you hold OUTPUT for 5 seconds you get a setup menu:

| # | Option |
|---|---|
| 1 | Modbus slave ID (0–31) |
| 2 | Output state at power-on |
| 3 | Display brightness |
| 4 | Beep on/off |
| 5 | Baud rate (2400 / 4800 / 9600 / 19200) |
| 6 | Byte order for V/I values |

Options 1, 5 and 6 only make sense if you can talk to the supply from a computer. Wanptek has a document called "PC Console 4.1" that describes the protocol: Modbus-RTU at 8N1, with function `0x03` to read registers, `0x10` to write them, and `0x01`/`0x05` for coils. Registers 0 to 7 give you the status words, the measured voltage and current, the setpoints and the limits. Writes use a separate, smaller register map (control word, voltage and current).

The back panel has no connector, though. So the first question was where the port is.

## Looking inside

There are two boards inside. One is the power stage. The other one holds the display and the control logic, and has three chips worth mentioning:

| Chip | What it does |
|---|---|
| Nuvoton MS51FB9AE | The microcontroller. 8051 core, 16 KB of flash |
| TM1629C | Drives the 7-segment displays and reads the buttons |
| Injoinic IP6525S | Fast charging for the front USB port. It only negotiates charging, there's no data there |

On the back of that board there's a 5-pin header marked `V S G D R` (J3 in the photo). That's the standard Nuvoton programming (ICP) header. Looking at the MS51 datasheet, the clock and data pins of ICP are the same physical pins as UART1:

| Pin | When programming | When running | MCU pin |
|---|---|---|---|
| V | VDD | | 3.3 V |
| S | ICP clock | UART1 RX | P0.2 |
| G | GND | GND | |
| D | ICP data | UART1 TX | P1.6 |
| R | Reset | | P2.0 |

The other UART (UART0) is already used to drive the TM1629C, so if the supply talks Modbus at all, it has to be on S and D. Makes sense: one header for factory programming and for the PC connection.

> **Careful:** G is connected to the negative output terminal. If you plug a USB adapter into a PC, the supply's output ends up grounded through the PC. Keep that in mind if you also have a scope connected. And don't use an RS-232 adapter on this header, ±12 V will kill the MCU.
{: .warning}

## Nothing comes back

I set the supply to ID 0 and 2400 bps (the defaults according to the PDF), connected a 3.3 V USB-TTL adapter to S and D with a 1 kΩ resistor in series on TX, and sent a read request:

```text
00 03 00 00 00 08 45 DD      read 8 registers from slave 0
```

No answer. So I started ruling things out. The adapter worked fine in loopback. S and D go straight to the UART1 pins of the MS51. Both lines sit high at idle and S has a pull-up, which is what you'd expect from an idle UART. In standard Modbus, ID 0 is broadcast and slaves don't reply to it, so I tried other IDs too.

Then I got a bit more systematic. [`wanptek_probe.py`]({{ site.github.repository_url }}/blob/main/tools/wanptek_probe.py) tries the four baud rates, every ID from 0 to 31, and both ways round for TX and RX. [`wanptek_scan2.py`]({{ site.github.repository_url }}/blob/main/tools/wanptek_scan2.py) goes further, from 1200 to 115200 bps, with and without parity, just listening or sending Modbus and ASCII requests. Not a single byte came back.

Next to the header there's also a small part (D2) between S and GND that looks like an LED. It never lit up, whatever I sent.

At some point I came across some comments under a YouTube video saying that the supplies with the 5-pin port come with communication disabled in the firmware, even though the menu still shows the options. That matched what I was seeing, but I wanted to check for myself. And if it was true, I wanted to see whether I could turn it on anyway.

## Dumping the firmware

The ICP protocol uses three lines: clock, data and reset. Those are the S, D and R pins on the header. Nuvoton sells a programmer for it (the Nu-Link), but there's an open-source project, [NuMicro-8051-prog](https://github.com/nikitalita/NuMicro-8051-prog), that does the same with an Arduino plus a Python script on the PC.

I didn't have a Nu-Link, but I had an ESP32 lying around, so I ported the Arduino sketch to it. The changes are in [`firmware/icp-esp32/`]({{ site.github.repository_url }}/tree/main/firmware/icp-esp32). The wiring is:

| ESP32 | Header |
|---|---|
| GPIO25 | D |
| GPIO26 | S |
| GPIO27 | R |
| GND | G |

Both run at 3.3 V, so no level shifter is needed. With the supply unplugged from the mains, I only used the read commands:

```text
python -m nuvoprogpy.nuvoispy -p COMx -u              # chip ID and config
python -m nuvoprogpy.nuvoispy -p COMx -r dump.bin     # read the flash
```

The chip reported ID `0x4B21` (MS51FB9AE) and config bytes `FF FF FF FF FF`, which means the lock bit wasn't set. A lot of products lock the flash so nobody can read it back. This one didn't, and that's what made everything else possible.

I read it twice to be safe. The two dumps were identical except for 8 bytes near the end of the flash, which turned out to be a small area where the firmware logs each power-up.

I want to stress this: the programming tool can also erase, write and lock the chip, and on a chip that holds the only copy of your factory calibration, all of that is irreversible. I didn't touch any of those options until I had two good copies of the dump and the patch had been tested in a simulator.

## Reading the code

### Disassembling

If you disassemble an 8051 image from start to end, you get a lot of garbage, because data tables get decoded as instructions. So I wrote a small disassembler, [`dis51.py`]({{ site.github.repository_url }}/blob/main/firmware/analysis/dis51.py), that starts at the reset and interrupt vectors and follows the jumps and calls, so it only decodes real code.

A few library routines showed up straight away, like `?C?CCASE`, which is what Keil's C compiler uses for `switch` statements. So the firmware was written in C with Keil C51.

![Flash map and patch hooks](assets/img/flash-map.svg)

The flash layout looks like this:

| Range | Contents |
|---|---|
| `0x0000–0x002D` | Interrupt vectors |
| `0x002E–0x2097` | Code, about 8 KB |
| `0x20A0–0x37FF` | Empty, about 6 KB of `0xFF` |
| `0x3800–0x3BFF` | Calibration and settings |
| `0x3C00–0x3C7E` | The power-up log mentioned above |

### There is no serial code

This part was quick. No instruction in the whole firmware touches the UART registers, neither UART0 nor UART1, and neither does anything touch UART1's baud rate timer. I also searched the raw bytes for those register addresses and found nothing.

Pin P1.6 (the D pin, UART1 TX) is never configured or used. It stays in its default state, weakly pulled high, which is why it measured high.

Only two interrupts are used, reset and Timer2. In fact, the main loop starts at `0x002E`, right on top of where the other interrupt vectors would go, including the UART1 one at `0x007B`.

So the comments were right, at least for my unit. The port is there in hardware but the firmware never turns it on. The menu stores the ID and baud rate you choose, and nothing ever reads them. The feature I bought the supply for simply wasn't there, so if I wanted it, I'd have to add it myself.

### What pin S is really for

Pin S (P0.2) is used, just not as a UART. The Timer2 interrupt runs every 200 µs and checks the pin once every five times, so once per millisecond. A routine at `0x0500` measures how long the line stays low:

| Low for | Means |
|---|---|
| 6 to 9 ms | Start of a frame |
| 2 ms or less | Bit 0 |
| 3 to 5 ms | Bit 1 |
| 10 ms or more | Ignored |

Each frame is 3 bytes. It's only accepted if the three bytes add up to zero (mod 256). The first byte is a command and the second one is a step size (±1, ±10, ±100 or ±1000).

The commands adjust the offsets and gains of the outputs, set the output to fixed test points (30 V at 0.5 A, or 5 V at 10 A, for example), take readings from the ADC, calculate new gains and save everything to flash. In short, it's the factory calibration protocol. It only receives, and it's meant to be used by a test rig with a reference meter. Interesting to read, but a good way to ruin your calibration if you mess with it.

### Finding the variables

To add Modbus without rewriting the firmware, the patch needs to change the same variables as the front panel and call the same routines. Here's how I found them.

The front panel won't go above 31.00 V or 10.200 A. If you search the code for `3100` (`0x0C1C`) and `10200` (`0x27D8`), you land in a single routine at `0x1DBE` that limits two 16-bit values. Those two values are the voltage and current setpoints, at `0x08:09` (in 10 mV steps) and `0x0A:0B` (in mA).

The knob handlers at `0x1704` and `0x17CA` add 1, 10, 100 or 1000 to those same addresses, which confirmed it. After changing a setpoint they always call `0x1DBE` and then `0x1372`. That second routine turns the setpoints into the two PWM signals that set the output voltage and current, using values from the calibration area.

The measurements come from the ADC, which is read inside the Timer2 interrupt (1024 samples per channel). A routine at `0x0AC9` applies the calibration and stores the measured voltage at `0x6A:6B` and the measured current at `0x6E:6F`.

The menu was easy to follow because each option has its own little handler. The ID goes in `0x0D`, the baud rate index in `0x11`, the byte order is bit `0x20.4`, and `0x10` says whether you're in the menu or not. The OUTPUT button toggles bit `0x20.6`, through the routine at `0x1FD1`.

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

One last detail that shaped the patch: the internal RAM is basically full, but the chip has 768 bytes of extra RAM (XRAM) that the firmware never uses.

## Adding Modbus

### Patching instead of rewriting

Since the chip isn't locked, I could have written my own firmware from scratch. But then I'd have to redo the display, the buttons, the regulation, and especially the calibration, which is stored in the original firmware's own format. Patching keeps all of that, and 6 KB of free flash is more than enough for a Modbus slave.

### Four small hooks

The patch is written in 8051 assembly ([`modbus_patch.asm`]({{ site.github.repository_url }}/blob/main/firmware/patch/modbus_patch.asm), assembled with SDCC) and takes about 930 bytes starting at `0x2100`. To connect it to the original code, I replaced four instructions of 3 bytes each:

| Address | Before | After | Why |
|---|---|---|---|
| `0x002B` | `LJMP 0x03C3` | `LJMP isr_patch` | Timer2 interrupt: handle the UART, then run the original interrupt code |
| `0x002E` | `LCALL 0x2012` | `LCALL init_patch` | Run the original setup, then configure UART1 |
| `0x0109` | `LJMP 0x0034` | `LJMP main_patch` | End of the main loop: process a complete message, then continue |
| `0x0500` | `JNB P0.2, …` | `LJMP 0x0580` | Skip the calibration decoder, since P0.2 is now the UART input |

The first three new routines finish by doing exactly what the replaced instruction did, so the original code carries on as if nothing happened. The fourth one just skips the calibration decoder.

### How it works

I didn't add a new interrupt. The UART is checked from the Timer2 interrupt that already exists. At 19200 bps a byte takes about 520 µs, so checking every 200 µs is plenty. The same timer measures the gaps between bytes: in Modbus-RTU, a silence of 3.5 characters marks the end of a message.

The receive and transmit buffers go in the unused XRAM, so there's no chance of overwriting the firmware's variables.

Messages are processed in the main loop, not in the interrupt. When you write a new voltage or current, the patch puts it at `0x08–0x0B` and calls the same two routines the knobs use, the limit check (`0x1DBE`) and the PWM update (`0x1372`). Turning the output on or off goes through the same routine as the OUTPUT button. So the limits are enforced by the original code, exactly as if you'd turned the knob.

The menu settings finally do something. The patch uses the ID, baud rate and byte order you set on the front panel. If the menu is open, write requests get rejected with a "busy" error, so the front panel always wins.

It supports reading registers (`0x03`), writing them (`0x10`), reading coils (`0x01`) and writing the output coil (`0x05`). Anything else gets the standard Modbus error reply.

### Before flashing

[`build_image.py`]({{ site.github.repository_url }}/blob/main/firmware/patch/build_image.py) combines your dump with the patch to make the file you flash. It stops with an error if the dump isn't 16 KB, if the space for the patch isn't empty, if the four hook locations don't contain exactly the expected bytes (which would mean a different firmware version), or if anything else would change.

I also ran the patched firmware in s51, the 8051 simulator that comes with SDCC. [`test_sim.py`]({{ site.github.repository_url }}/blob/main/firmware/patch/test_sim.py) feeds it Modbus messages and checks every reply and the resulting memory. It covers reads, writes, the voltage limit, coils, bad CRCs, other IDs, invalid addresses, the "busy" case and both byte orders, 22 tests in total. `isr_test.py` checks the receive and transmit code in the interrupt with 7 more. All of them pass.

## It talks

With two copies of the dump saved and all tests passing, I flashed the patched firmware, connected the same USB adapter and sent the same message as the first day:

```text
→ 00 03 00 00 00 08 45 DD
← 00 03 10  …16 bytes of data…  CRC
```

This time it answered, with status, measured voltage and current, setpoints and limits.

[`wanptek_ctl.py`]({{ site.github.repository_url }}/blob/main/tools/wanptek_ctl.py) is a small command-line tool to control the supply. The commands are in Spanish (`leer` means read, `rampa` means ramp):

```text
python wanptek_ctl.py COM5 leer                   # status, readings, setpoints, limits
python wanptek_ctl.py COM5 set 12.00 1.500 --on   # set V and I, turn the output on
python wanptek_ctl.py COM5 monitor -t 1 --csv log.csv
python wanptek_ctl.py COM5 rampa 0 12 0.5 -t 2 --csv ramp.csv
```

It works out the byte order by itself from the status register. This ramp was done entirely over Modbus at 2400 bps, changing the voltage every 2 seconds and reading it back:

![Voltage ramp driven over Modbus](assets/img/ramp.svg)

Sometimes the reading lags one step behind. I think that's just the firmware averaging its measurements (1024 samples per channel), not a problem with the link.

A small detail about versions: the one I flashed and tested drives the TX pin as a normal push-pull output. The code in the repo is a second version that leaves that pin in the same mode the original firmware uses. That's the only difference. It builds to the exact same bytes every time and passes the tests, but I haven't flashed it yet.

## Does it work on other units?

I've only tried my own APS3010. I'd expect the WPS3010 with the 5-pin `V S G D R` port to work too, since it most likely uses the same board and firmware. The build script is your safety net here: if your firmware is different in any of the places the patch touches, it refuses to build the image instead of producing something broken.

If you try it, please open an issue and tell me the model, the board marking (mine says WT300-PCWU-PC1-NWT V1.1) and whether it worked.

## Going further: a custom board

With the port unlocked I had what I bought the supply for. But a USB cable hanging out of the front isn't great, and the supply's own readings are slow. So the next idea was a small custom board that goes inside the case and talks to the MS51 through the same header.

![The custom board, 3D render](assets/img/board-iso.png)

This is what it adds:

- **Wi-Fi.** An ESP32-S3 speaks Modbus to the supply, so there's no cable to the PC at all.
- **A web interface.** Served by the ESP32 itself, with live graphs, logging to CSV and automatic test profiles.
- **Fast measurement.** An INA226 with a 2 mΩ shunt measures the output much faster than the supply's own readings.
- **A hardware cut-off.** A pair of MOSFETs on the negative output cut it off if the current goes over a limit, driven straight by the INA226's alert pin. It works even if the ESP32 has crashed.
- **Reflashing the MS51.** The board is wired to the programming pins too, so it can update the patch from inside the supply.
- **Clean power.** It runs from the supply's internal 12 V rail instead of the 3.3 V pin on the header, so the Wi-Fi doesn't add noise to the MS51.

The board is 63 × 72.5 mm, two layers, and the parts come to about €30 per board. The KiCad files and the scripts that generate them are in [`hardware/`]({{ site.github.repository_url }}/tree/main/hardware). I haven't had it made yet.

## And then: an MCP server

Since the whole project was done with Claude Code (more on that below), at some point the obvious question came up: why not let Claude Code talk to the supply directly?

MCP (Model Context Protocol) is the standard way to give an AI agent access to tools. The plan is for the ESP32 to run its own MCP server over HTTP on the local network. Claude Code connects straight to it, with nothing to install or run on the PC. Then you can just ask for things like "set 12 V with a 1 A limit, turn it on, log the current for 30 seconds and tell me if it went into CC".

The tools would be simple: read the status, set voltage and current, turn the output on and off, run a ramp, and capture fast readings from the INA226.

Letting an AI drive a 30 V / 10 A supply needs some care, so the safety rules live in the ESP32 firmware, not in the AI's good behaviour. The maximum voltage and current can only be changed from the web interface, and anything above them gets clipped. Turning the output on is marked as a destructive action, so the client asks before doing it. If the connection drops during a session, the output goes off. And the hardware cut-off works no matter what the software does.

This is still a plan. The ESP32 firmware, MCP server included, comes after the board is built.

## Where things stand

| Item | Status |
|---|---|
| Firmware dump and analysis | Done |
| Modbus patch, simulator tests | Done |
| Patch flashed, reading and writing over USB at 2400 bps | Working |
| Second version of the patch | Not flashed yet |
| Testing under load, other baud rates, big-endian mode | To do |
| Custom board | Designed, not built |
| ESP32 firmware and MCP server | Planned |

## What's in the repo

| Folder | Contents |
|---|---|
| `tools/` | PC scripts: port probing, control tool, ramp plot |
| `firmware/analysis/` | The disassembler and my notes on the original firmware |
| `firmware/patch/` | Patch source, build script and tests |
| `firmware/icp-esp32/` | Changes to use an ESP32 as the programmer |
| `hardware/` | KiCad project for the custom board |
| `docs/` | This page |

The code comments are mostly in Spanish, sorry about that. The code and the addresses should still be easy to follow.

## How this was made

I did this project together with Claude Code, an AI coding agent that runs in the terminal and can read files, run commands and write code. It was a real back and forth, not "write me a firmware patch" and done.

The hands-on part was mine: opening the supply, measuring voltages and continuity, wiring the USB adapter and the ESP32, and deciding when to take the irreversible steps, like flashing the chip.

Claude did most of the heavy lifting at the keyboard. It wrote the probing scripts and the disassembler, went through the disassembly with me to work out the variables and the calibration protocol, and wrote the Modbus patch in 8051 assembly along with its simulator tests. It also generated the KiCad schematic and layout of the custom board from Python scripts, and helped me write this page.

What made it work was not trusting anything blindly. Every claim about the firmware was checked against the actual bytes in the dump. The patch had to pass the simulator tests and the build script's checks before it went anywhere near the chip, and the board had to pass KiCad's ERC and DRC after every change. It sped things up a lot, but the "check everything before touching the hardware" part stayed exactly the same.

> **Disclaimer:** you're working inside a mains-powered device and reprogramming a chip that holds your unit's calibration. Do it at your own risk. Always unplug the supply before touching the header, and keep your dump somewhere safe.
{: .warning}
