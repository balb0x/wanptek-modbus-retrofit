# Analysis of the original firmware (volcado_original2.bin)

Tool: `firmware/analysis/dis51.py` (custom 8051 disassembler, recursive traversal).
Listing: `firmware/analysis/firmware.asm` (not published). Built with Keil C51 (?C?CCASE routines at 0x08C8, etc.).

## Memory map
| Range | Contents |
|---|---|
| 0x0000–0x002D | Vectors. Only reset (→0x1BA8) and **Timer2 (0x002B → 0x03C3)** are used; the rest are RETI |
| 0x002E–0x2097 | Code (the main loop starts at 0x002E, on top of the higher vectors: there is no UART1 ISR at 0x007B) |
| 0x20A0–0x37FF | **Free (~6 kB)** |
| 0x3800–0x3BFF | Calibration/settings, 128 B pages written via IAP (IAPAH 0x3A/0x3B…) |
| 0x3C00–0x3C7E | Growing log (FF→00), changes on every power-up |

## UART: there is none
- No instruction touches SCON/SBUF (UART0), SCON_1/SBUF_1 (UART1), T3CON/RL3 (UART1 baud rate) or EIE1.
  Byte search across the whole flash: 0 matches.
- **P1.6 (pin D / TXD_1) is never used**: it stays in quasi-bidirectional mode with P1=0xF5 → weak high
  (that's why it measures high).
- Conclusion: the menu shows ID/baud rate (shared UI code) but **this firmware has no
  Modbus**. The YouTube rumour is confirmed.

## P0.2 (pin S): factory calibration protocol (receive only)
P0.2 = input (P0M1.2=1, P0M2.2=0). Sampled in the Timer2 ISR (200 µs period, 16 MHz,
reload 0xF380) once every 5 interrupts → **1 ms resolution**. Decoder at 0x0500–0x0572:

- Line idles high (pull-up). Each symbol = a LOW pulse measured in ms, ended when the line goes high again.
- Low for **6–9 ms** = sync (starts a frame). ≥10 ms is ignored.
- Low **≤2 ms = bit 0**, **3–5 ms = bit 1**. MSB first. 24 bits = 3 bytes.
- Valid if **byte0 + byte1 + byte2 ≡ 0 (mod 256)**. Then 0x4C=byte0 (command), 0x41=byte1 (step),
  flag 0x4F=1 → handled in the main loop (0x0103).

byte1 (step, signed at 0x53:0x54): 1=+1, 2=−1, 3=+10, 4=−10, 5=+100, 6=−100, 7=+1000, 8=−1000.

byte0 (command, ?C?CCASE table at 0x018B):
| Command | Target | Apparent effect |
|---|---|---|
| 0x01 | 0x01B9 | adjusts [0x60:61] += step; V=0, I=1000 |
| 0x02 | 0x01D4 | adjusts [0x72:73] += step; V=1000, I=0 |
| 0x03 | 0x01EF | V=I=0; step>0x7FFF clears [0x6C..],[0x70..]; otherwise captures readings into [0x70],[0x6C] |
| 0x04/0x05 | 0x023C/0x0240 | adjusts [0x64:65]/[0x62:63]; V=3000, I=500 |
| 0x06 | 0x025C | adjusts [0x68:69]; V=500, I=10000 |
| 0x07 | 0x0278 | adjusts [0x66:67]; V=500, I=10200 |
| 0x62 | 0x0294 | V=3100, I += step |
| 0x63 | 0x02A8 | V += step, I=10200 |
| 0xBE/0xBF | 0x02C2/0x0312 | computes gain with 32-bit arithmetic → [0x62]/[0x66] |
| 0xFD | 0x0372 | toggles flag 0x20.6 (output ON/OFF?) |
| 0xFE | 0x0389 | if step=0: LCALL 0x1E5E (save calibration?) |
| 0xFF | 0x039D | if step=0: LCALL 0x1238 (defaults?) |

0x08:09 and 0x0A:0B look like the internal V and I setpoints (hundredths of a volt, thousandths of an amp).
⚠️ These are **calibration** commands: sending the wrong one can ruin the calibration (there is a backup).

## Pins (initialisation at 0x1FF3)
P0M1=0x1C P0M2=0xC2 P0=0xE1 · P1M1=0x02 P1M2=0x1C P1=0xF5 · P3M1=0x01 P3M2=0xFE.
TM1629C: P0.7 (STB), P0.6 (CLK), P0.5 (DIO). Buzzer probably on P1.3 (toggled in the ISR).

## Variable map (internal RAM, 16-bit values big-endian)
| Address | Meaning | Evidence |
|---|---|---|
| 0x08:09 | **V setpoint** (hundredths of V) | V knob ±1/10/100/1000 (0x1704/0x17CA); 3100 limit at 0x1DBE |
| 0x0A:0B | **I setpoint** (thousandths of A) | I knob (0x1D2B…); 10200 limit at 0x1DBE |
| 0x6A:6B (idata) | **Measured V** (0.01 V) | 0x0AC9: (ADC − offset[0x70]) × gain[0x62] |
| 0x6E:6F (idata) | **Measured I** (0.001 A) | 0x0AC9: (ADC − offset[0x6C]) × gain[0x66] − 2 |
| bit 0x20.6 | **Output ON** | 0x1FD1 toggles it; 0x1372 sets the PWM to 0 when it is 0 |
| bit 0x20.0 | CC indicator? (output ON and P3.0 high) | 0x0BE0 |
| bit 0x20.7 | Output state at power-on (menu 2) | 0x1608 |
| bit 0x20.1 | Brightness (menu 3) | 0x1777 |
| bit 0x20.5 | Beep enabled (menu 4) | 0x17C0 → buzzer 0x49:4A |
| 0x0D | **Modbus ID** 0–31 (menu 1) | 0x1754: decrements, wrapping to 0x1F |
| 0x11 | **Baud rate index** 0–3 (menu 5) | 0x1797: wraps to 3 |
| bit 0x20.4 | Byte order (menu 6) | 0x17AC |
| 0x10 | UI mode: 1 = normal, 4–9 = menu options | 0x14D8 enters the menu (and turns the output off) |
| 0x60/0x64, 0x72/0x68 | V and I PWM offset/gain | 0x1372 |
| 0x62/0x66, 0x70/0x6C | V and I measurement gain/offset | 0x0AC9 |

- PWM0 = V, PWM1 = I (period 0x3FFF, 14 bits). `sub_1372` recalculates both PWMs from 0x08–0x0B.
- `sub_1DBE` clamps the setpoints (V ≤ 3100, I ≤ 10200; negative → 0). After changing a setpoint,
  the firmware calls 0x1DBE and then 0x1372.
- ADC: AIN5 and AIN6 alternately, 1024 samples each, in the Timer2 ISR; flag 0x4D=1 → 0x0AC9.
- Stack: SP=0x83 (idata 0x84–0xFF). Direct RAM 0x00–0x83 in use. **XRAM (768 B) unused** → patch buffers.
- Clock: CKDIV=0 → 16 MHz (HIRC). UART1 and Timer3 unused.

## Patch design (written before the patch was implemented)
- **Timer2 vector (0x002B)**: `LJMP 0x03C3` → `LJMP isr_patch` (in the free area). Every 200 µs:
  reads RI_1/TI_1, moves bytes in and out of the XRAM buffer, detects the end of a frame by silence
  (3.5 characters) and then `LJMP 0x03C3` (original ISR untouched).
- **Main loop (0x0109)**: `LJMP 0x0034` → `LJMP main_patch`. Processes the complete frame: CRC,
  ID, functions 0x03/0x10/0x01/0x05, applies setpoints (writes 0x08–0x0B, calls 0x1DBE and 0x1372;
  the output with the same logic as 0x1FDA) and starts the reply. Then `LJMP 0x0034`.
- **Init (0x002E)**: `LCALL 0x2012` → `LCALL init_patch` (calls 0x2012 and sets up UART1 + Timer3
  according to 0x11; P1.6 push-pull, P0.2 input).
- UART1 baud rate = 16 MHz / 16 / (65536 − RH3:RL3): 2400 → 417, 4800 → 208, 9600 → 104, 19200 → 52.
- ⚠️ While there's a UART on P0.2, the calibration decoder will see garbage; its checksum protects it,
  but it's better to neutralise it (e.g. skip 0x0500 while the UART is active).

## Options for PC control
1. **Patch the original firmware**: add UART1 + Modbus in the free area (0x20A0–0x37FF),
   hooked into the main loop / Timer2 ISR, reading and writing the setpoint variables.
   Keeps the calibration and behaviour. Reversible (there is a dump and the chip is unlocked).
   To do: identify the normal setpoint variables, measurements, output ON/OFF and the menu's ID/baud rate.
2. Use the P0.2 protocol: receive only, meant for calibration. Not recommended.
3. Fully custom firmware: no longer needed unless the patch turns out to be unfeasible.
