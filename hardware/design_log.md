# Wi-Fi bridge board for the APS3010: design log

Status: **being defined**. Tool: KiCad. Assembly: by hand by the user (possible partial PCBA at JLCPCB).

## Function
Board inside the power supply that:
1. Acts as **Modbus master** of the MS51 (patched firmware) through the VSGDR connector → control of V, I and output.
2. **Measures** output voltage and current **fast** (INA228/INA229 + Kelvin shunt).
3. **Physically disconnects the output** (SAFE) in hardware and from firmware.
4. Serves an **embedded web UI over Wi-Fi** (charts, sessions, compare, CSV, automatic profiles).
5. (Optional) Reprograms the MS51 over ICP (S, D, R).

## Already measured on the power supply
| Item | Value |
|---|---|
| Ground | G of the VSGDR connector = output negative = USB rail ground |
| Available supply | `+ +` rail of the USB charger (IP6525S): **12 V** (output OFF; still to be measured with output ON and load) |
| MS51 UART | S = RX (P0.2, with pull-up), D = TX (P1.6), 3.3 V |
| Output maximums | 31.00 V / 10.200 A (firmware limits) |
| Current output cut-off of the supply | **None**: OFF only sets the setpoints to 0 (sub_1372) |

## Decisions made
- Supply: 12 V USB rail → buck → 3.3 V. Do **not** use the V pin (3.3 V of the MS51).
- Shunt and cut-off on the **positive** (ground stays continuous).
- Physical output cut-off: **yes**. Proposal: hybrid MOSFET + relay (see below).
- Hand assembly → prefer solderable packages (SOIC/SOT/VSSOP; avoid QFN unless needed).

## Blocks (proposal, to be validated component by component)
| Block | Proposal |
|---|---|
| MCU | ESP32-S3-WROOM-1 (dual core, native USB) |
| Measurement | INA228 (I²C) or INA229 (SPI), 2 mΩ 4-terminal shunt (20 mV at 10 A) |
| Cut-off | Back-to-back N MOSFETs on the positive + high-side driver with charge pump + series relay |
| Hardware protection | Overcurrent via comparator/ALERT → turns off the driver without going through the firmware |
| Supply | Fixed-output 12 V → 3.3 V buck + capacitors for the Wi-Fi current peaks |
| MS51 link | Connector to VSGDR, 1 kΩ in series on TX, TVS |

## Cut-off sequence (hybrid)
- Turn off: MOSFET opens (µs) → relay opens with no current (no arcing).
- Turn on: relay closes with no current → MOSFET conducts (possible soft start).

## Decisions of 2026-11-13
- Hybrid cut-off **approved**: N MOSFETs in anti-series + relay, on the positive, with hardware trip.
- **No sense wires**: each terminal has a single wire (red/black) straight to the power board →
  the supply regulates on its own board. The board is **inserted in the red wire**. Estimated added drop
  50–80 mV at 10 A (measurable with the INA and compensable by raising the setpoint over Modbus).
- Hand assembly with hot air, hot plate and microscope → **0603, QFN, VSSOP** are acceptable.

## Critical design point: floating gate driver
The switched output goes from **0 to 31 V** (e.g. 0.8 V to test a chip): the MOSFET driver cannot
be powered from the output itself. A **floating gate supply** referenced to the
common source is needed (photovoltaic driver, or isolated driver + small isolated supply from the 12 V).

## Architecture (closed except for components)
```
+ power board ─[relay]─[shunt 2 mΩ Kelvin]─[Q1⟷Q2 anti-series]─► + terminal
                              │   │                  ▲ floating gate
                         INA229   fast comparator ───┤ (latch, µs, no firmware)
                           │SPI        │              │
                         ESP32-S3 ─────┴── enable / re-arm
                           │UART (1 kΩ)        12 V USB ─► buck ─► 3.3 V
                         VSGDR (MS51)
```
- Supply-side voltage with the cut-off open: provided by the MS51 over Modbus (actual V).

## To measure or decide
- [x] Red/black wire: outer Ø ~3 mm including insulation → probably 16 AWG (~1.3 mm²), fine for 10 A.
  Connection to the board: 6.3 mm PCB Faston tabs or M3 ring terminal with screw
  (no small terminal blocks). 2 oz copper, power on planes on both sides with stitching vias.
- [ ] 12 V rail with output ON, with load and with a phone charging.
- [x] Component selection verified against datasheets (see table below).

## Component selection (2026-11-13, verified against datasheets; NV = not verified)
| Block | Chosen | Alternative | Notes |
|---|---|---|---|
| V/I monitor | **INA229** (SPI 10 MHz, 20 bits, 0–85 V, conv. ≥ 50 µs, VSSOP-10) LCSC C2846803 | INA228 (I²C) | Its ALERT takes tens of µs: not usable as hardware trip |
| Hardware trip | **INA301** (0–36 V, alert < 1 µs, latch, VSSOP-8) LCSC C471062 | INA302/303 | Threshold on LIMIT: fixed or adjustable by the ESP32 (PWM+RC/DAC) |
| Gate driver | ~~UCC5304 (isolated)~~ → **UCC27511A** (non-isolated, separate OUTH/OUTL outputs, SOT-23-6; pinout verified with TI SLUSD95A) | - | Change of 2026-11-13: cut-off on the negative, isolation no longer needed |
| Gate supply | ~~REMOVED (2026-11-13)~~ Murata MEJ1S1212SC (12→12 V/83 mA isolated, 1 W, **SIP-7**: pins 1 +Vin, 2 −Vin, 5 −Vout, 7 +Vout) | SN6505B + transformer | **Unregulated**: minimum load 10 % (8.3 mA); below 5 % the output can reach **double (~24 V)** → minimum load + zener/LDO mandatory (UCC5304: VDD abs. max. 20 V, recommended 6–18 V) |
| MOSFET ×2 | **BSC014N06NS** (60 V, 1.45 mΩ max. @10 V, Qg 89 nC, VGS ±20 V, PG-TDSON-8; pinout 1-3 S, 4 G, 5-8 D verified) LCSC C113391 | CSD18510Q5B (40 V: rejected for margin) | ~0.15 W each at 10 A. Change of 2026-11-13: 40 V left little margin against turn-off spikes |
| Shunt | **Bourns CSS4J-4026K-2L00** (2 mΩ, 4 terminals, 6 W, ±50 ppm) | Vishay WSK2512 (±250 ppm) | 0.21 W at 10.2 A |
| Relay | **Song Chuan 832A-1A-12V** (coil ~0.93 W, DC NV) | Hongfa HF115F (~0.4 W) | Must be able to break under load if a MOSFET fails short |
| Buck | **AP63203WU** (3.8–32 V → 3.3 V fixed, 2 A, TSOT26) C780769 | TPS62933 | - |
| MCU | **ESP32-S3-WROOM-1-N8 or N16** (no PSRAM: up to 85 °C) | - | The R8 versions only reach 65 °C; TX peak 355 mA |

Open risks: MOSFET SOA, relay DC rating, maximum VGS and no-load voltage of the MEJ1.

## Agreed design ideas
- Cut-off sequence: turn off = MOSFET opens (µs) → relay opens with no current. Turn on = relay closes →
  MOSFET conducts (possible soft start).
- INA301 threshold (LIMIT pin) generated by the ESP32 (PWM+RC or DAC) → the current limit set in the web UI
  is enforced in hardware. Latched alert → straight to the UCC5304 input; the ESP32 does the re-arm.
- MEJ1 unregulated → zener or LDO on its output (UCC5304 VDD ≤ 18 V; MOSFET VGS within its maximum).
- The ESP32 must have access to S, D and R of the VSGDR connector (UART to the MS51 + ICP to reprogram it in the future).

## KiCad work plan (agreed 2026-11-13)
- Project: `hardware/WanptekWifiBridge/` (created by the user). KiCad **10.0.7**, CLI at
  `C:\Program Files\KiCad\10.0\bin\kicad-cli.exe`.
- **Claude edits** `.kicad_sch` / `.kicad_pcb` **directly** and verifies every step with `kicad-cli`
  (ERC, DRC, netlist export). The user reviews visually in KiCad.
- Libraries: **own symbols** (INA301, UCC5304, MEJ1S1212SC) in a project library, with pins
  grouped by function and correct electrical types. INA229, INA228, ESP32-S3-WROOM-1 and AP63203 already exist in the
  standard libraries. **Footprints**: KiCad standard ones where they exist; unusual ones (4026 shunt, MEJ1, relay) from
  EasyEDA/LCSC with `easyeda2kicad`, **always verified against the datasheet**.
- Sheets: 1 Power supply · 2 ESP32-S3 · 3 Measurement (INA229 + shunt) · 4 Cut-off (INA301, UCC5304, MEJ1,
  MOSFET, relay) · 5 VSGDR connector (UART + ICP).
- Order: own library and symbols → sheet 1 → the rest. Layout: critical traces by hand (10 A, Kelvin,
  antenna), no autorouter.
- KiCAD-MCP-Server (mixelpixx): ruled out for now (open installation issue on Windows 11,
  experimental IPC mode). Plan B for the layout.
- Development caution: with the ESP32 connected to the PC over USB, the output negative is tied to earth.

## Schematic progress (2026-11-13)
- **Own library** `WanptekWifiBridge/WanptekWifiBridge.kicad_sym` (+ `sym-lib-table`): INA301, UCC5304,
  MEJ1S1212SC. Pinouts verified with the datasheets (TI SBOS713A, TI SLUSDV5B, Murata KDC_MEJ1_F01).
  KiCad standard footprints: `Package_SO:VSSOP-8_3x3mm_P0.65mm` (INA301), `Package_SO:SOIC-8_7.5x5.85mm_P1.27mm`
  (UCC5304 DWV), `Converter_DCDC:Converter_DCDC_muRata_MEJ1SxxxxSC_THT` (MEJ1, pads 1/2/5/7).
- INA301: chosen the **A3 (100 V/V)** variant → 2 mΩ × 10 A × 100 = 2.0 V on OUT (fits in VS = 3.3 V up to ~16 A).
  LIMIT/RESET/ALERT to be defined on sheet 4.
- **Sheet 1 Power supply** (`alimentacion.kicad_sch`): J1 (JST-XH 2 p) → PTC **0.75 A hold** → TVS SMAJ15A →
  ferrite FB1 (0805, 600 Ω@100 MHz) → SS34 → **+12V** (47 µF electrolytic 105 °C long life + 10 µF). Buck AP63203WU fed through a diode OR (B5819W) of +12V and **VBUS** (ESP32
  USB, development only) → **+3V3** (L 3.9 µH, 2×22 µF + 100 µF tantalum polymer). 3V3 LED and TPs for 12V,
  VIN_BUCK, 3V3 and GND. ERC 0/0, netlist verified.
- Review of 2026-11-13: PTC from 0.5 → 0.75 A (max. consumption ~0.35 A on +12V and a PTC loses ~25 % at 60 °C);
  ferrite so the buck noise is not fed back into the rail shared with the IP6525S; C1 rated 105 °C/long life.
- Risk: the MEJ1 accepts 10.8–13.2 V; after D2 about 11.5 V remain → if the rail drops below ~11.3 V while charging a phone,
  it is out of range. Decide based on the rail measurement (output ON + load + phone).
- Pending on this sheet: MPN of L1 (3.9 µH, Isat ≥ 3 A, 4×4 mm), of the PTC (1812, 0.75 A, Vmax ≥ 24 V) and of FB1
  (≥ 1 A, DCR < 0.15 Ω).
- Generators in `hardware/tools/`: `gen_lib.py` (library) and `gen_sheets.py` (sheets + netlist verification
  with kicad-cli + ERC). **Regenerating overwrites the .kicad_sch files**: if they are edited by hand in KiCad, warn first.
- **Sheet 2 ESP32-S3** (`esp32.kicad_sch`): ESP32-S3-WROOM-1-N8, EN with 10k/1µ RC + RESET button, IO0 with
  10k + BOOT button, 22µ + 100n on 3V3, status LED, J3 UART0 for debugging (optional, no 3V3).
  USB-C HRO TYPE-C-31-M-12 (CC 5k1, device only), ESD USBLC6-2SC6, shield to GND through 1M || 4n7.
  Netlist verified (141 pins). ERC: 0 errors; 13 warnings for unpaired global labels until sheets 3–5 are done.

### GPIO map (ESP32-S3)
| GPIO | Net (global label) | Sheet | Notes |
|---|---|---|---|
| IO5 | GATE_EN | 4 | Enables the MOSFET driver. **Pull-down on sheet 4** (cut-off open at boot) |
| IO4 | RELE_ON | 4 | Relay driver. **Pull-down on sheet 4** |
| IO10–13 | INA_CS / INA_MOSI / INA_SCK / INA_MISO | 3 | INA229 SPI via IOMUX (FSPI) |
| IO14 | INA_ALERT | 3 | INA229 ALERT (open-drain → pull-up). **Also opens the cut-off** (diode AND, sheet 4) |
| IO17 | MS_TX | 5 | UART1 TX → S (MS51 RX / ICP_CLK), 1 kΩ in series on sheet 5 |
| IO18 | MS_RX | 5 | UART1 RX ← D (MS51 TX / ICP_DAT) |
| IO8 | MS_RST | 5 | R of VSGDR (MS51 nRESET, for ICP) |
| IO19/20 | USB_DN / USB_DP | 2 | Native USB |
| IO21 | LED_EST | 2 | Status LED |
| IO43/44 | TXD0 / RXD0 | 2 | J3 debugging |
| IO0 | BOOT | 2 | Strapping; IO3, IO45, IO46 not connected |
| Free | IO1, IO2, IO6, IO7, IO9, IO15, IO16, IO35–42, IO47, IO48 | - | For expansions (IO6/7/9/15 became free when the INA301 was removed, 2026-11-17) |
- **Sheet 3 Measurement** (`medida.kicad_sch`): shunt RS1 2 mΩ 4 terminals (**provisional** BVR4026 footprint: verify
  against the Bourns CSS4J-4026 pad drawing before layout; copies of the datasheet differ, 4.70/4.90 mm),
  INA229 over SPI (VBUS = VOUT, on the + terminal; ADCRANGE = 1 → 78.125 nV/LSB ≈ 39 µA/LSB), pull-ups on ALERT and CS.
  Kelvin taps SENSE_P/SENSE_N as global labels (shared with the INA301). No RC filter on IN±.
- **Sheet 5 VSGDR connector** (`vsgdr.kicad_sch`): J4 1×5 (connector type to be confirmed), 1 kΩ in series on S, D and R,
  V unused, TPs on S and D for the logic analyser. No TVS (internal link, same ground; the 1 kΩ resistors limit to ~3 mA).
- Power nets between sheets: RELE_OUT (relay → shunt), MOS_IN (shunt → MOSFET), VOUT (+ terminal).
  Current ERC: 1 error (INA229 VBUS without driver) + 8 label warnings, all waiting for sheet 4.

- **Sheet 4 Cut-off** (`corte.kicad_sch`, A3). Decisions of 2026-11-13: 60 V MOSFETs, soft start, INA301 OUT
  to the ADC (IO9, previously IO1), power connectors **6.3 mm PCB Faston**.
  - Power: J5 Faston → K1 (TE T9AS1D12-12, previously Song Chuan 832A-1A-C 12VDC: same drilling; 20 A 28 VDC resistive) → shunt (sheet 3) →
    Q1/Q2 BSC014N06NS in anti-series (sources joined = MOS_S) → J6 Faston. TVS SMBJ33A on MOS_IN and on VOUT.
  - Relay: AO3400A + 100 Ω, 100k to ground on the gate, B5819W freewheeling diode.
  - Floating gate: MEJ1 → VDD_ISO/MOS_S with 1k2 minimum load (1206), BZT52C15 zener, 4µ7 + 100n (≤ 10 µF).
  - UCC5304 driver: R_on 470 Ω (soft start), R_off 22 Ω + B5819W, 10k gate-source.
  - Hardware trip: INA301A3 (shared Kelvin) → ALERT (10k pull-up) → 74LVC1G08 (AND with GATE_EN, 100k to ground)
    → UCC5304 IN. RESET with pull-up (latched from boot). LIMIT: 10k to GND + PWM (IO6) through 1k + 10 µF:
    V_LIMIT = (V_PWM + 80 µA·1k)·10/11 → 0.07–3.07 V (0.35–15 A); ESP32 not booted → 0.8 V = 4 A.
    The LIMIT pin always sources 80 µA (INA301 datasheet): that is why a high-impedance RC will not do.
  - ERC of the full project: 0 errors; 2 intentional warnings (UCC5304 VSS on the floating ground MOS_S).
  - Netlist verified pin by pin: 266 pins.

### Pending before layout
- ~~Own Faston and relay footprints~~ **Done** (library `WanptekWifiBridge.pretty`, generator `tools/gen_fp.py`):
  - `Faston_6.3mm_Xucheng_EST026` (J5, J6; LCSC C52878, drawing WI05-1-028 A3): 2 legs 1.25×0.8 mm at 5.05 mm,
    Ø1.7 drill, Ø3.5 pad. The TE 726386-2 (C305817) and similar were rejected: they require a 2.36–3.18 mm PCB.
  - `Relay_SPST-NO_SongChuan_832A-1A` (K1): "PC Board Layout 832A" drilling mirrored to top view;
    contacts Ø2.1 (4 mm pad), coil Ø1.1. **Relay height: 20.4 mm** → check clearance inside the supply.
- Verify the **shunt** footprint (provisional BVR4026) and the **PG-TDSON-8** of Q1/Q2 (provisional TDSON-8-1).
- Part numbers chosen at LCSC (2026-11-13, datasheet and stock checked):
  | Ref | Part | LCSC | Notes |
  |---|---|---|---|
  | L1 | DDY SFE4030A-3R9M-F-HF | C22464072 | 3.9 µH, Isat 3 A, 2.1 A, 74 mΩ. Own footprint `L_DDY_SFE4030A` (pads 1.4×3.5 at ±1.4 mm, = EasyEDA) |
  | F1 | RUILON SMD1812P075TF/33 | C20997 | 0.75 A hold, 33 V. Rejected C20996 (13.2 V) |
  | FB1 | TDK MPZ2012S601AT000 | C21519 | 600 Ω @100 MHz, 2 A, 100 mΩ |
  | J1 | JST B2B-XH-A | C158012 | 12 V from the USB rail |
  | J5, J6 | Xucheng EST026 | C52878 | 6.3 mm Faston |
- J4 (VSGDR): **1×5 2.54 mm female header** soldered on our board, plugged directly onto the display pins
  (boards in parallel, decided 2026-11-13). Electrical connection only: the board is held with 2× M3 + standoffs
  (chassis or display screws) and the power wires with a cable tie. Check the pin order in the layout according to
  the mounting side (if reversed: G stays in the centre and the 1 kΩ resistors protect the S/D swap). Tall components
  (relay 20.4 mm, MEJ1) on the side opposite the display.
- **Metal enclosure → ESP32-S3-WROOM-1U-N8** (u.FL / IPEX MHF I) with external antenna: u.FL→SMA panel pigtail
  (hole drilled in the enclosure) or adhesive antenna on a plastic area (front panel?). Footprint `RF_Module:ESP32-S3-WROOM-1U`,
  same pinout as the WROOM-1 (41 pads compared by relative position: identical). Decided 2026-11-13.
- **Mounting:** screwing onto the display board is not feasible → 3 holes of 3.2 mm (H1–H3) for adhesive or
  snap-in nylon supports (against the back of the front panel/display or the chassis). J4 only makes the electrical
  connection. Cable tie for the power wires. Available space: measure with the components already placed.
- `easyeda2kicad` installed in `hardware/.venv` (usage: `.venv/Scripts/python -m easyeda2kicad --lcsc_id Cxxxx --footprint
  --output <carpeta temporal>`), only to cross-check footprints; the project ones are drawn from the drawings.
- Check the SOA of the BSC028N06NS (previously BSC014N06NS) during the slow turn-on with a capacitive load (R13 adjustable).
- Measure the 12 V rail with output ON, load and a phone charging (MEJ1: input 10.8–13.2 V).

## Layout (started 2026-11-13)
- `tools/gen_pcb.py` (run with KiCad's Python: `"C:\Program Files\KiCad\10.0\bin\python.exe" gen_pcb.py`)
  creates/updates `WanptekWifiBridge.kicad_pcb` from the netlist: footprints linked to their symbols (parity with the
  schematic: 0 differences), nets, MPN/LCSC/Note fields. **Without `--nuevo` it keeps the positions** moved by
  hand in KiCad and only places new footprints; with `--nuevo` it redoes the initial placement.
- PROVISIONAL outline **62×95 mm**, 2 layers (2 oz copper to be set in the stack-up when ordering the board), aligned with
  the top-left corner of the display board (photo `hardware/IMG_4932.jpeg`). Display **79×103.5 mm (measured)**;
  photo scale ~15.7 px/mm. Its white JSTs (with wires) start at x ≈ 70.7 mm → do not exceed ~68 mm in width.
  There is room to grow up to ~68×103 mm if space is needed.
  Our board sits ~11 mm above the display board (female header + plastic of the male header): the pins of the encoders,
  front USB and displays (1–2 mm) do not get in the way.
- **J4 on the bottom side** with pin V at (18.5; 36) and V-S-G-D-R from left to right as seen from inside the
  supply (computed by `place_j4()` and checked pin by pin).
- Antenna: plastic front panel; 10–12 mm gap between LEDs and buttons → narrow FPC antenna with u.FL pigtail.
  Note: it sits a few mm from the ground plane of the display board (it may detune): test the range.
- Rules (in the .kicad_pro): clearance 0.15 mm, min. track 0.15, min. drill 0.2 (ESP32 thermal vias), edge 0.3.
  Net classes: **Potencia** (PWR_IN, RELE_OUT, MOS_IN, VOUT, MOS_S: 3 mm track, clearance 0.5), **Alimentacion**
  (+12V, +3V3, VBUS, VIN_BUCK, SW, VDD_ISO: 0.6 mm / 0.15), **Kelvin** (SENSE_P/N: 0.25 mm).
- `kicad-cli` (10.0.7) **does not apply the .kicad_dru**: the custom rule was avoided with R25 (10 Ω between VOUT and the
  INA229 VBUS), which leaves the pin on a default-class net.
- Block placement (2026-11-13): top USB-C (top edge), ESP32-1U and buttons; middle power supply (left),
  J4 (bottom side) and MEJ1 (right); bottom power path J5 → K1 (bottom-left corner) → RS1 → Q1/Q2 → J6 (bottom
  edge, towards the terminals); INA229/INA301 under the shunt (sense pads facing down); UCC5304 above Q1/Q2.
  Holes H1 (40;7), H2 (3.5;50), H3 (35;92): check that they land on smooth areas of the display board.
- **All components placed** (2026-11-13): decoupling next to their pins, 12 V chain in order
  (J1 → F1 → D1 → FB1 → D2) top left, buck + 3V3 below, USBLC6 and CC between the USB-C and the module
  (module moved down 3 mm), gate network between UCC5304 and Q1/Q2, MEJ1 with minimum load/zener/decoupling under it,
  INA229/INA301 and their threshold network under the shunt, relay driver to the right of the narrow part of the relay,
  TVS with the cathode towards its drain. DRC: 0 courtyard overlaps, 0 differences with the schematic.
  Pending: clean up silkscreen, measure the real available space (heights: relay 20.4 mm, MEJ1 12.5 mm, C1 5.4 mm) and route.
- **3D models** (2026-11-13), all in `WanptekWifiBridge/3d/` with `${KIPRJMOD}` paths (self-contained project):
  - From EasyEDA (`easyeda2kicad --3d`), aligned with `tools/align3d.py` by comparing pads (rotation + translation;
    residual ≤ 0.02 mm except the fuse, 0.29 mm due to pad size, symmetric): USB-C (C165948), MEJ1 (C185051,
    it is the MEJ1D: shows an extra pin 6), 1812 fuse (C20997), PG-TDSON-8 MOSFET (C113391, aligned only with
    pins 1-4), ESP32-S3-WROOM-1U (C2980297, 41 pads), Faston EST026 (C52878). Result in `tools/models3d.json`.
  - Own VRML blocks (`tools/gen_wrl.py`) with datasheet dimensions: 832A relay (T shape of 27.5×32.2×20.4), coil
    SFE4030A (4×4×3), 4026 shunt (10.2×6.6×1). **The VRML models do not appear in the STEP export.**
  - No model (normal): mounting holes and test points.
- USB-C moved to y = 3.65 mm: the opening is flush with the top edge (the 3D view showed it was 1.7 mm inside and the
  cable housing would hit the board).

## Decision of 2026-11-13 (afternoon): cut-off on the NEGATIVE
- Reason: the MEJ1 (1 W, 5.2 kV, 8–10 €, 12.5 mm tall) was only there for the floating gate supply,
  needed because of cutting on the positive. Measured: **no continuity between the black terminal and the enclosure/earth** (floating
  supply) and the board is only connected over USB for programming → there is no loop that bypasses a cut-off on the negative.
  MOSFETs on the negative, **in anti-series** (they block in both directions) and with **hardware trip** (without waiting
  for the firmware).
- New architecture: positive J5 → relay K1 → shunt RS1 → VOUT → J6 (+ terminal); negative J7 (PGND) → Q1 ⟷ Q2
  (sources joined MOS_S, < 0.7 V above PGND) → OUT_N → J8 (− terminal). Gate referenced to GND, UCC27511A driver
  powered from +12V through RC (10 Ω + 1 µF + 100 nF); R_on 470 Ω on OUTH, R_off 22 Ω on OUTL (no diode).
  TVS SMBJ33A on VOUT and on OUT_N (the latter also clamps OUT_N to −0.7 V so MOS_S does not drop and turn the MOSFETs on).
  PGND (10 A) and GND (signal) joined only at NT1 (NetTie next to J7).
- Removed: MEJ1 (PS1), UCC5304, zener, 1k2 minimum load, D9 and associated capacitors. The UCC5304 and
  MEJ1S1212SC symbols remain in the own library, unused. Board with 4 Fastons (J5, J6, J7, J8): it is inserted in the
  red wire **and in the black one**.
- Limitations: when programming over USB, GND is tied to earth through the PC → do not test loads tied to
  earth (oscilloscope) at that time. VOUT is measured relative to GND: with the output active the − terminal is ~29 mV above at 10 A
  (compensate in firmware).
- PCB: right column J7 → NT1 → Q1/Q2 (stacked, sources facing each other) → J8; J6 and J8 together on the bottom
  edge. `gen_pcb.py --recolocar REF,...` re-places only the given parts. ERC 0/0, parity 0, no overlaps.
- **Reorganisation (2026-11-13):** relay on the RIGHT (area with more free height inside the supply), rotated 180°
  (NO on the left towards the shunt, coil at the top with its driver above, wide part at the bottom right). Left
  column: J7 → NT1 → Q1/Q2 → D8 → J8, with J6 alongside; shunt under the INAs; UCC27511A driver and AND between the
  MOSFETs and the INAs; J5 (+ input) top right. Power block moved up into the central gap.
  **Board 62×90 mm** (previously 62×95): the height is set by J4 (36 mm from the display edge) + the relay (32.2 mm); the width by
  the relay (27.5) + the left column. Supports: H1 (40;7), H2 (30;46), H3 (4;86.5): check against the display.
- **Silkscreen:** `gen_pcb.py --serigrafia` places the references (0.8 mm, horizontal) in the first free position
  around each part (without covering pads, courtyards or other references); exceptions in `REF_OVERRIDE`.
  Holes and NetTie without reference. DRC: 0 silkscreen overlaps; only 2 warnings from the USB-C lines at the edge
  (flush connector, KiCad clips them).
- Script: the outline is always redrawn with W×H; deleting it before processing the footprints broke the SWIG types
  (it is done just before saving).

## Routing (started 2026-11-13)
- `tools/route_pcb.py` (KiCad's Python) redoes ONLY its own items: `auto:*` zones and **locked** tracks/vias; anything not
  locked (routed by hand in KiCad or by autorouter) is kept. Fills zones and saves. Idempotent.
  `tools/_dump.py REF,REF` lists pads (position relative to the board, size, net) for planning.
- Placement changes to make routing possible (in `PLACE`): **D7 rotated 180°** (PGND next to the PGND of D8, VOUT above J6);
  **R13 (OUTH, 470 Ω) at the top and R14 (OUTL, 22 Ω) at the bottom**, to the left of U6 with the GATE side at x 11.17;
  **R15** horizontal (GATE right, MOS_S left); **U4 and U5 rotated 180°** (sense at the bottom left) and U5 at x 29.5.
- Done (DRC 0 copper errors, parity 0):
  1. Power as **per-net zones on both sides** (Faston and relay with 1 mm thermal spokes, SMD solid
     connection, clearance 0.5): PWR_IN (right strip J5→K1), RELE_OUT (K1 NO→RS1), VOUT (RS1→J6/D7), PGND (J7→NT1→Q1),
     MOS_S (top side only, Q1↔Q2 + tab to R15), OUT_N (Q2→D8→J8). Stitching vias 0.8/0.4.
  2. PGND: island of the TVSs (D7/D8) joined on the bottom side with an arm (x 10.4–13) to J7/Q1. Signal GND
     on both sides **only outside the power area** (no fingers between 30 V nets and no copper under the shunt);
     PGND–GND joined only at NT1.
  3. Kelvin: SENSE_N/SENSE_P from pads 3/2 of RS1 as a pair (0.7 mm) to U4 (pins 9/10) and U5 (7/8);
     SENSE_N jumps over SENSE_P on the bottom side with 2 vias (26.2; 75.6–77).
  4. Gate: OUTH/OUTL→R13/R14→GATE node (x 11.17)→Q1; Q2 through a via and bottom track under the sources.
  5. Buck: C4 under U1 (minimum VIN–GND loop), SW 1.2 mm to L1, BST above, FB at the L1 output, output 1 mm
     to C6/C7/C8, GND vias next to each capacitor.
- Autorouter ruled out by the user (prefers block-by-block routing; he finishes the difficult areas).
- Blocks added (2026-11-13, afternoon), all in `route_pcb.py`:
  6. **USB:** U3 rotated 90° (D+ pin 6→1, D− pin 4→3 in line, as ST recommends); R5/R6 swapped (CC1 on the
     right, CC2 on the left). D+ A6/B6 joined under the pads, D− A7/B7 above (under the connector body).
     The pair goes down on the bottom side under the module and comes up with tented vias next to pins 13/14 (the layer
     change undoes the crossing). VBUS through vias and bottom side to C13 and D4. Shield → R7/C12, shells joined underneath.
  7. **12 V:** J1→F1→(D1)→FB1→D2; +12V to C2/C1/TP1 along the left edge, to R26 and to the relay (D11, coil A1). The
     east section (y 43.6) runs on the **bottom side** to leave the north-south signal path free on the top side.
     Relay driver (Q3/R23/R24/D11) routed. TP2 (VIN_BUCK) and TP3 (+3V3) routed.
  8. **Module, left side:** 3V3 spine at x 35.5 (C9/C10/R2 → buck rail); EN → R2/C11 → SW1 (underneath);
     BOOT → R3 → SW2 (under the module). Pins 4–12 with a via next to the pad (x 39.75) → bottom side.
     MS_TX/RX/RST: bottom bus (lanes x 30.0/30.4/30.8) → R8–R10. **R8–R10 rotated** (VSG at the top towards J4) and
     **TP5/TP6 re-placed** (TP5 to the left of R8, TP6 between R9 and R10). RELE_ON underneath to R23.
  9. **UART0 → J3** on the bottom side along the right edge. **Status LED** (R4/D6, D6 rotated) and 3V3 LED.
  10. VDD_DRV (U6/C15/C16/R26) and DRV_IN (U7→U6, underneath).
  11. **Measurement/driver area (2026-11-15, SPI option A = IOMUX FSPI kept):**
     - Placement: **U4 at 270° at (22.5; 72.6)** (SPI at the top, sense/VBUS/GND/3V3 at the bottom; Kelvin straight to pins
       9/10); C14 (19.6; 73.6), R25 (20.35; 77.2); R11/R12 to the west (17.0; 66.6 / 68.4); east pocket under the SPI:
       R21 (33.4; 67.6), R22 (35.0; 67.6), C21 (36.6; 68.6), R20 (28.7; 70.0), C22 (30.6; 70.0); around U7:
       C20 (29.2; 57.55), R17 above (25.3; 55.9), R18/R19 below (26.6 / 29.7; 61.6). **R4/D6 between the module and
       J3** (55.5 / 58.6; 37.0) and **J3 moved down to y 41.0**. **R3 (BOOT pull-up) at (40.6; 13.3)**: on the right
       edge 3V3 could not reach it.
     - Module pins 4–8: via next to the pad → lanes under the module → step up to the **upper
       corridor x 32.2–37.2** (W→E: OCP_ALERT, OCP_RESET, PWM, GATE_EN, OCP_IOUT, SCK, MISO, INA_ALERT, MOSI, CS).
       RELE_ON turns east underneath to R23.
     - SPI: **CS and MOSI jump on the bottom side** right under the module (4 vias) to arrive in U4's order;
       horizontal section at y 63.9–65.7 and fan-out at 1 mm pitch to the pads. INA_ALERT and INA_CS drop through a via to
       R11/R12. OCP_ALERT, OCP_RESET, PWM and OCP_IOUT cross under the horizontal section (2-via jumps).
     - 3V3 of the area: from the TP3 track on the bottom side (x 15.5) → R11/R12/C14/U4 and branch to U7/C20/R18/
       R19; under U4/U5 to U5 and C21.
     - **Automatic GND stitching** (`stitch_gnd()` in `route_pcb.py`): 0.6/0.3 vias on a 4 mm grid only
       where they fit entirely in the GND fill on both sides (outside the module); plus fixed vias in the islands of
       NT1, C10, C8 and the right side of the module. C11 with solid connection to the plane.
- **Schematic changes (all logically equivalent; the firmware must use the new map):**
  - OCP_IOUT: IO1 (pin 39) → **IO9 (pin 17, ADC1_CH8)**, next to the SPI. Still on ADC1 (valid with Wi-Fi).
  - **GATE_EN ↔ RELE_ON: GATE_EN = IO5 (pin 5), RELE_ON = IO4 (pin 4)** (order of the lanes under the module).
  - **U7 (AND): pin 1 = GATE_EN, pin 2 = OCP_ALERT** (inputs swapped: ALERT goes down the outside and continues to U5).

- **Adjustments after the user's review (2026-11-15):**
  - **No 90° corners:** `chamfer()` in `route_pcb.py` replaces every 90° or acute corner (two segments of the
    same net and layer, away from pads/vias) with a 45° chamfer (setback 0.5 mm + track width). T junctions
    are left as they are. Check: `tools/_corners.py` (must report 0 corners <= 134°).
  - **Board 63 × 91 mm with R 3 mm corners** (`W`, `H`, `R_ESQ` in `gen_pcb.py`); grows 1 mm to the right and at the bottom,
    so J4 and the holes do not move relative to the display and the relay body stays inside the rounded corner.
  - **Silkscreen labels** (`LABELS` in `gen_pcb.py`, always redrawn): +IN (J5), -IN (J7), +OUT (J6),
    -OUT (J8); J1 GND/+12V; J3 TX/RX/G; V S G D R next to J4 on both sides (+ "VSGDR" underneath); test points
    +12V, VIN, 3V3, GND, S, D; RESET and BOOT. Minimum text 0.8 mm (board rule).

## BOM / LCSC (2026-11-15)
- Codes in the `LCSC` table of `tools/gen_sheets.py` (added as a field to each symbol). Live query of the
  JLCPCB search: `python tools/jlc_search.py [--basic] "búsqueda" | Cxxxx` (Basic/Extended, stock, package).
- BOM: `"C:\Program Files\KiCad\10.0\bin\python.exe" tools/gen_bom.py` → `WanptekWifiBridge/fabricacion/BOM_JLCPCB.csv`
  (JLCPCB format) and `BOM_detalle.csv` (with type and stock). 43 lines: **23 Basic, 20 Extended**. Outside the BOM:
  holes, NetTie, test points and J3 (do not fit).
- Basic: all R and ceramic C (values matched to the part: C2/C3 10u/50V, C6/C7/C9 22u/25V, C11/C13/C15 1u/50V,
  C22 10u/25V), tantalum C8, SS34, B5819W, AO3400A, LEDs and buttons.
  - **LEDs:** Basic only exists in 0603 red/white → **D5 red (C2286), D6 white (C2290); R4 1k → 100 Ω** (the white one
    has Vf ~2.9 V and with 1k it would barely light up).
  - **Buttons: XKB TS-1187A-B-A-B (C318884, Basic)** on the TL3342 footprint: datasheet checked (A-B and C-D joined,
    same as the rows of the footprint; its recommended footprint falls within our pads).
- Extended with no Basic alternative: TVS (SMAJ15A, SMBJ33A), electrolytic C1, fuse, ferrite, inductor, ICs, module,
  MOSFET, shunt, relay and connectors.
- Corrections: **U5 was C471062 = INA301A1 (20 V/V)**, not the A3 → now **INA301A3QDGKRQ1 (C2155855)**, Q1 version with
  the same pinout (the regular A3 has no stock). **Shunt CSS4J-4026K-2L00F (C2076167) is 4 W** (not 6 W) and its footprint
  BVR4026 is now verified against the Bourns drawing.
- **Stock problems at JLCPCB (2026-11-15):** **INA229 (C2846803) 0 units** in all its variants (pin-to-pin
  alternative: INA239, 16 bits, no energy/charge accumulators, C2876522, 10 pcs); relay 832A-1A-F-C (C28334409) 0 and not sold at
  LCSC → **K1 = TE T9AS1D12-12 (C1524541, 691 pcs)**, same drilling (checked with the TE datasheet, p. 3); low stock on RS1 (65), L1 (709).

## Simplification (2026-11-17)
Dispensable parts are removed:
- **INA301 trip removed**: U5 (INA301A3), U7 (74LVC1G08), C20, C21, C22, R19–R22. The fast cut-off is now done
  by the **INA239 ALERT** with a **diode AND**: GATE_EN → R18 10k → DRV_IN (IN of the UCC27511A) and D9 (B5819W)
  from DRV_IN (anode) to INA_ALERT (cathode). ALERT low → DRV_IN ≈ 0.3 V (< VIL ≈ 1 V) → MOSFETs open without firmware.
  Time ≈ 1 conversion (50–100 µs), ~100× faster than a firmware cut-off with relay (~10 ms).
  **Firmware:** threshold in SOVL, ALATCH = 1, do **not** enable CNVR on the ALERT pin (each conversion-ready flag would open the
  cut-off); re-arm by reading DIAG_ALRT. IO6, IO7, IO9 and IO15 become free.
- **D2 (SS34) removed**: reverse-polarity protection is provided by D1 (TVS, conducts in reverse) + F1 (PTC); the JST XH is also keyed.
- **FB1 → Sunlord GZ2012D601TF (C1017, Basic)**: 600 Ω, 500 mA (the buck input draws ~0.25 A).
- **U4 → INA239AIDGSR (C2876522)**: the INA229 has no stock. Same pinout and SPI; 16 bits (0.625 mA/LSB with
  ADCRANGE = 1), no energy/charge accumulators (integrated in firmware). The INA229 symbol is kept.
- Kept: the relay (redundancy against a shorted MOSFET), U3, C1 and the development aids.
- PCB: R18 (25.2; 57.55) and D9 (27.8; 61.1, vertical) where U7 was; the cathode of D9 drops through a via (29.2; 62.75) and runs
  on the bottom side to the INA_ALERT via (22.5; 67.0). Result: **68 components, 39 BOM lines
  (22 Basic, 17 Extended)**; previously 77 and 43 (20 Extended). DRC 0, parity 0, ERC 0.

## Purchase from the LCSC store and hand assembly (2026-11-17)
Decided: **PCB + stencil at JLCPCB, components from the LCSC store, own soldering** (no JLCPCB assembly, so
Basic/Extended does not matter, only the LCSC store stock, which is NOT the same as JLCPCB's). Changes due to LCSC stock:
- C9 22 µF/25 V 0805: C45783 (0 pcs) → **TDK C2012X5R1E226M (C338078)**.
- C11/C13/C15 1 µF/50 V 0603: C15849 (0 pcs) → **Yageo CC0603KRX5R9BB105 (C128624)**.
- FB1: the Sunlord C1017 is not sold at LCSC → back to the **TDK MPZ2012S601AT000 (C21519)**, 2 A.
- **U4 goes back to the INA229AIDGSR** (20 bits, on-chip energy/charge accumulators): neither the INA229 nor the INA239 is in stock
  at LCSC, so it is bought from **Mouser/DigiKey** and JLCPCB stock is no longer the deciding factor. The INA239 remains a
  pin-to-pin alternative (same SOVL/ALATCH/DIAG_ALRT registers for the trip). With the INA229: ADCRANGE = 1 →
  78.125 nV/LSB ≈ 39 µA/LSB.
- C4/C5/C10/C14/C16 100 nF/50 V 0603: C14663 (0 pcs on 2026-11-18) → **Samsung CL10B104KB8NNNC (C1591)**.
- **U1 AP63203WU-7**: 0 pcs at LCSC (backorder) → **Mouser/DigiKey**. U1 and U4 carry the `Compra` field in the schematic.
- For the order: `fabricacion/BOM_LCSC.csv` (`gen_bom.py [--placas N]`): one line per LCSC code, unique text,
  without U1/U4. Do not import the KiCad BOM: it groups by value and repeats codes (J5–J8, "22u/25V" 0805/1206).
- Estimated cost at LCSC with its minimum quantities: ~40 $ for 1–2 boards (without shipping or U1/U4).

## Purchasing in the EU: TME + DigiKey (2026-11-18)
Since 1-7-2026 the EU charges 3 € per tariff classification on parcels under 150 € (LCSC order
≈ 12-15 classifications ≈ 40 €). Switching to **TME** (Poland, no customs) and **DigiKey** (duties included, free
shipping from ~50 €). `tools/bom_ue.py [--placas N]` (after `gen_bom.py`) writes `BOM_TME.csv`, `BOM_DigiKey.csv` and
`BOM_UE_detalle.csv`, replacing the Chinese brands with equivalents (Yageo, Samsung, Littelfuse, Lite-On, E-Switch…).
Mouser blocks automated queries; TME and DigiKey throttle them after a few: the final stock comes from each store's
BOM importer (DigiKey requires the full ordering code: BSC014N06NSATMA1, SMAJ15A-13-F…).
- L1 → **Coilcraft XGL4030-472MEC (4.7 µH)**: the Würth 7443844030039 is not at DigiKey and Coilcraft has no 3.9 µH.
  With 12 → 3.3 V at 1.1 MHz the ripple drops to ~0.46 A (with 3.9 µH, ~0.55 A); Isat 2.1 A against a ~0.5 A load.
  Terminals 0.82×3.25 mm between ±1.18 and ±2.0: within the pads of the SFE4030A footprint. The schematic still
  has 3.9 µH (LCSC C22464072). The Würth had been chosen before:
  Würth WE-MXGI 7443844030039 (3.9 µH, Isat 3.2 A, 26 mΩ, 4.1×4.1×3.1): 1.25 mm terminals spaced
  1.6 mm apart, within the 1.4×3.5 pads at ±1.4 mm of the SFE4030A footprint. Usable without touching the board.
- J2 → **GCT USB4105-GF-A** (the HRO is not at DigiKey). KiCad footprints compared: same pins, pitch, pegs
  (±2.89) and legs (±4.32); GCT signal pads 0.36 mm further towards the body; rear slots 0.6×1.2 (HRO) versus
  0.6×1.4 (GCT). **Own footprint `USB_C_Receptacle_HRO_TYPE-C-31-M-12_GCT_USB4105`** (gen_fp.py, from KiCad's
  HRO): signal pads from -4.77 to -3.2 (not up to -3.105, to leave 0.25 mm to the peg holes) and
  rear slots 0.6×1.4. The USB_DN bridge moves up to y = 6.3. Works for both connectors. DRC 0, parity 0.
  `gen_pcb.py --recargar REF` reloads a footprint changed in the library without losing its position.
- J5–J8 → **TE 63824-1** (TME). Drawing C-63824 rev. S2: legs 1.14–1.27 × 0.77–0.83 mm at 5.08 mm, 3.81 mm below
  a 1.57 mm board (TE recommends a round Ø1.40 drill): they fit in the 2.0×1.2 slots at 5.05 mm of the
  EST026 footprint unchanged.

## Everything at DigiKey: changes due to lack of stock (2026-11-18, afternoon)
`tools/stock_dk.py` queries the **official DigiKey API** (Product Information v4; credentials in the user
environment variables `DIGIKEY_CLIENT_ID` / `DIGIKEY_CLIENT_SECRET`): `--bom` checks `BOM_DigiKey_todo.csv`, `--buscar` searches with
stock. At the user's request (a single order), everything on backorder was replaced with parts in stock:
- **U1 → AP63301WU-7** (the fixed AP63203 has no stock at DigiKey or TME until 2027). Same pinout (1 FB,
  2 EN, 3 VIN, 4 GND, 5 SW, 6 BST), adjustable, 500 kHz and forced PWM. Divider per table 1 of its datasheet:
  **R27 93.1k (3V3→FB), R28 30.1k (FB→GND), C17 56 pF C0G** in parallel with R27 → VOUT = 0.8 × (1 + 93.1/30.1) = 3.27 V.
  On the board: column of 0603s above L1 (x 25, y 18.2/19.7/21.2), FB along the old sense trace.
  DRC 0, parity 0. DigiKey only had 3 units.
- **L1 → 4.7 µH** (table 1 at 500 kHz): DigiKey **Bourns SRN4026-4R7M** (Isat 1.4 A at −30 %, 48 mΩ; peak ≈ 0.6 +
  0.5 = 1.1 A), LCSC DDY SFE4030A-4R7M-F-HF (C5159670). SRN4026 terminals 1.35 × 3.6 mm: they fit in the SFE4030A footprint.
- **C9 → 22 µF 16 V 0805** (CL21A226KOQNNNE): it is on 3V3; there is no 22 µF 25 V 0805 in stock.
- Same value and package, different brand: UMK316BBJ106ML-T (C2/C3), CC0603KRX7R9BB104 (100 nF), TMK316BBJ226ML-T
  (C6/C7), SMAJ15A-E3/61, SMBJ33A-E3/52, MPZ2012S601ATD25, Stackpole RMCF0603 (10k, 100R, 22R, 100k, 10R),
  UCC27511ADBVT.
- **U4 stays as INA229** (user's decision: not changed to the 16-bit INA239). No stock at DigiKey, TME or
  LCSC: bought separately (Mouser) and `bom_ue.py` removes it from the DigiKey order.
- **Q1/Q2 → Infineon BSC028N06NS** (LCSC C148250, DigiKey 2.06 € versus 3.05 €): same PG-TDSON-8 and same threshold
  VGS(th) 2.1–3.3 V (the slow turn-on with R13 does not change), Qg 49 nC, 175 °C. 2.8 mΩ max.: ~0.28 W each at 10 A
  (previously ~0.15 W). Rejected the BSC027N06LS5 (1.62 €): it is logic level (threshold from 1.1 V), more sensitive to noise.
- **Relay K1: the TE T9AS1D12-12 stays** (6.16 € at DigiKey). Cheap alternatives reviewed and rejected as
  direct replacements: CIT J115F2E (2 €) has the same pin positions (NO/COM and coil at 12.8 mm), but the
  body is rectangular, 27×32 mm, and it has Faston tabs on top (20 + 8.5 = 28.5 mm tall in the low version).
  Same Sky PR23 (2.48 €, 20 mm tall) matches on NO/COM/coil, but has a second COM leg with no hole in
  the footprint and its body is also rectangular. Under the corners left free by the T shape of the T9A there are only vias and tracks.

## Cost reduction (2026-11-18, night): from ~85 € + Mouser to ~50 € for 2 boards, EVERYTHING at DigiKey
Decided by the user (single supplier **DigiKey**; ESP32-C3 and JLCPCB assembly ruled out). Previous backup
in `hardware/_respaldo_antes_abaratar/`. ERC 0/0, netlist 226 pins, DRC 0 errors (2 known USB-C warnings), parity 0.
- **Relay K1 removed** (together with Q3, D11, R23, R24 and the RELE_ON net; IO4 becomes free). J5 goes to the shunt through the
  **PWR_IN** zone (global net), which takes up the right strip and the relay's space. There is no longer redundancy against a shorted MOSFET:
  the supply's OFF over Modbus remains.
- **U4 INA229 → INA226AIDGSR** (I²C, 16 bits, same VSSOP-10 and same pins 3 and 6-10). A0/A1 to GND → **0x40**.
  **IO12 = SCL, IO13 = SDA** (previously SCK/MISO, same tracks), IO10/IO11 free. Pull-ups R12 (SDA) and R19 (SCL) 4k7.
  Firmware: shunt 2.5 µV/LSB = 1.25 mA/LSB; trip with **SOL + LEN (latch)** in Mask/Enable, threshold in Alert
  Limit, AVG = 1 and CT = 140 µs; re-arm by reading Mask/Enable. VBUS max. 36 V (the supply gives 31 V).
- **UCC27511A driver → discrete**: Q4 BSS138 (DRV_IN → DRV_N, pull-up R16 10k to VDD_DRV), Q5 BSS138 (DRV_N → discharges
  the gate through R14 22 Ω), **R13 4k7** from VDD_DRV to the gate (soft turn-on ~100 µs, 2.5 mA quiescent when off),
  **R15 100k** (VGS ≈ 11.5 V). C16 removed. With no ESP32 or with ALERT, Q5 conducts → cut-off open.
- **Q1/Q2 → BSC034N06NS** (3.4 mΩ, same PG-TDSON-8 and threshold; ~0.35 W each at 10 A).
- **RS1 → Bourns CRE2512-FZ-R002E-3** (2512, 3 W, ±50 ppm). Own footprint `R_Shunt_2512_Kelvin_Bourns_CRE2512`
  (gen_fp.py): 3.1×4.0 pads at ±2.2 mm from the datasheet and 0.5 mm Kelvin taps under the inner corner of each pad,
  joined with footprint copper (net tie "1, 2" / "3, 4"), 0.65 mm from the pad to meet the 0.5 mm clearance.
  RS1 at (27.2; 83.0).
- **C8** tantalum 100 µF → 22 µF 1206 ceramic. **D6** white → red and **R4** 100 Ω → 1k.
- **Not fitted** (footprint kept, Note "No montar"): SW1/SW2 (native USB enters programming mode by itself),
  U3 USBLC6 (internal USB), D1 SMAJ15A (F1 remains).
- **U1 → AP63300WU-7** (same chip and divider as the AP63301, PFM at light load): the AP63301 had 0 stock at DigiKey.
- `bom_ue.py`: all lines go to DigiKey (34). 1 µF → TDK C1608X5R1H105M080AB, J1 → B2B-XH-A.

## Board compacted: 63 × 91 → 63 × 72.5 mm (2026-11-18, night)
Previous backup in `hardware/_respaldo_antes_encoger/` (gen_pcb.py, route_pcb.py and .kicad_pcb). DRC 0 errors (2 known
USB-C warnings), parity 0, 0 corners of 90°.
- Kept: the J7 → NT1 → Q1/Q2 column (with R15 and the gate) and the driver. New **bottom row** (left to right):
  **J8** (14.2; 67.0) · **D8** (19.2; 67.4) · **D7** (24.8; 67.4) · **J6** (32.5; 67.4) · **RS1** (42.0; 69.6) ·
  **J5** (49.0; 67.4). The four Fastons sit on the bottom edge; J7 stays on the left (y 48).
- D8/D7 vertical with the anode (PGND) at the top: 4 vias of 0.8 drop to a **PGND strip on the bottom side**
  (y 60.8-64.1) that leaves the PGND block of J7/Q1 underneath the driver.
- **U4** (37.3; 59.2) with C14, R25 (vertical, VBUS → top pad of J6) and the Kelvin taps with the same relative geometry
  as before. **I2C** with a new corridor at 1.3 mm (x 35.0 / 36.3 / 37.6) and horizontals at 1 mm (y 40.6 / 41.6 / 42.6).
  **Pull-ups** R11/R12/R19 east of the corridor (40.5; 46.0-49.2); SDA and SCL jump on the bottom side.
- **GATE_EN** no longer goes down on the bottom side: it runs on top (x 34 → y 54.9 → R17/R18). The **ALERT** branch to D9
  runs on the bottom side (via at (37.6; 53.5) → y 53.5 → x 30.4 → via (29.4; 62.4)).
- +3V3 of U4: bottom side from x 15.5 (y 57.3) → via (29.6; 57.3) → C14. North branch (y 43.6) to the pull-ups.
- Different GND planes per side (`GND_POLY_F` / `GND_POLY_B`). **H3 moved to (58.5; 66.5)**: check that it lands
  on a smooth area of the display (same as H1 and H2).

## Status for resuming (2026-11-18)
**Purchase:** single order at DigiKey with `WanptekWifiBridge/fabricacion/BOM_DigiKey_todo.csv`
(`tools/bom_ue.py --placas 2`, after `gen_bom.py --sin-red`). Stock checked with `tools/stock_dk.py --bom`: all 34
lines in stock, ~50 € (first price break). DigiKey charges duties at checkout (check it at the last step).
Pending: user review in KiCad of the discrete driver area (Q4/Q5/R16), the 2512 shunt and the PWR_IN zone.
Board already compacted to 63 × 72.5 mm (see the previous section): review the bottom row in KiCad and measure H1-H3 against the display.

### Design status (2026-11-17)
**Routing COMPLETE** (board 63 × 91 mm until 2026-11-18, now 63 × 72.5 mm, rounded corners, 45° tracks only, labels). DRC: 0 errors,
0 unrouted connections, parity 0; only the 2 known USB-C silkscreen warnings at the edge. Schematic regenerated (ERC 0/0).
Pending measurement by the user: available height (relay 20.4 mm) and that H1–H3 land on smooth areas of the display.

**Workflow (all by script; Claude edits and verifies, the user reviews in KiCad):**
- `hardware/tools/gen_lib.py` → own symbols · `gen_fp.py` → own footprints · `gen_wrl.py` → VRML models.
- `hardware/tools/gen_sheets.py` → regenerates the sheets (**overwrites the .kicad_sch files**) and verifies netlist + ERC.
- `"C:\Program Files\KiCad\10.0\bin\python.exe" hardware/tools/gen_pcb.py [--recolocar REF,...] [--serigrafia]`
  → syncs the PCB with the schematic (respects positions and tracks; `--nuevo` redoes everything and WOULD DELETE the
  routing). **With tracks present, do not use `--nuevo`.** After re-placing parts, run `route_pcb.py` again.
- `"C:\Program Files\KiCad\10.0\bin\python.exe" hardware/tools/route_pcb.py` → manual routing by script.
- Verify: `kicad-cli pcb drc --schematic-parity --severity-all`; to view the copper: `kicad-cli pcb export pdf
  -l F.Cu,Edge.Cuts,F.Fab --sp --mode-single --scale 0` and rasterise with PyMuPDF (the 3D render hides the copper).
- Known pitfalls: bash heredocs turn `\n` in Python literals into real newlines (edit with
  the edit tool); `kicad-cli` does not apply the `.kicad_dru`; in pcbnew **collect lists before deleting**
  (deleting while iterating `Tracks()`/`Zones()`/drawings breaks SWIG).

**Next:**
1. User review in KiCad (especially the signal corridor, the SPI fan-out and the GND stitching).
2. Check heights and clearances in 3D; measure the real space inside the supply.
3. Before manufacturing: DRC with the manufacturer's rules (2 oz in the stack-up), Gerber + drill files + BOM/CPL (LCSC).
4. Firmware: updated GPIO map (IO4 RELE_ON, IO5 GATE_EN, IO14 INA_ALERT = cut-off trip, INA229 SPI
   via IOMUX on IO10–13). See "Simplification (2026-11-17)" for the mandatory ALERT configuration.

## ESP32 firmware: native MCP server (decided 2026-11-26)

The ESP32 exposes its **own MCP server** (Streamable HTTP transport, stateless, JSON responses without SSE),
to control the supply from an AI client **without installing or running anything on the PC**. The
Python MCP server on the PC is ruled out.
- Endpoint `http://wanptek.local/mcp` (mDNS), methods `initialize`, `tools/list`, `tools/call`.
- Authentication: Bearer token configured from the web UI. Local network only.
- Tools: `get_status`, `get_limits`, `set_output(v, i)`, `output_on` / `output_off`,
  `run_ramp`, `capture` (INA226).
- Safety: the maximum V and I limits are set only from the web UI and the firmware clamps any request
  above them. `output_on` is annotated as destructive so the client asks for confirmation. If no
  request arrives within N s during a session, the output is turned off. The hardware cut-off via the INA226 ALERT
  is independent of all this.
- Compatibility: Claude Code connects directly (`--transport http`). Other clients need checking, because
  some require public HTTPS or a local bridge.

## Bring-up of the first assembled board (2026-12-07)

Bench results (firmware `firmware/esp32-bringup`): 3V3 rail 3.27 V; native USB flashing OK; INA226 IDs
0x5449/0x2260; current matches the supply at 0.5 A and 10 A; `g 0/g 1` cut-off OK; hardware ALERT trip opens the
cut-off without firmware; 10 A for 5 min: tepid, J8–J7 drop 60 mV; Wi-Fi RSSI −42/−43 dBm outside the case; OTA
(espota, password in the gitignored `.env`) OK.

Findings:
- **D9 badly soldered** on the first board: ALERT never reached the driver. Found via `st`/`mon` + DRV_N at 0 V.
- **The MOSFET driver needs 12 V on J1** (VDD_DRV comes from +12V through R26). With USB only, `g 1` does nothing.
- **Inrush trip:** closing the cut-off onto a supply output that is already ON trips the INA alert (latched).
  Firmware requirement: close the gate first, then enable the supply output (or raise the limit during the edge).
- The INA226 alert latch survives ESP32 reboots (INA powered from 3V3). Reading Mask/Enable clears it.
- **Unpowered board holds the MS51 in reset:** R of VSGDR goes through R10 (1 kΩ) to IO8 with no pull on our side;
  with the ESP32 unpowered, its protection diode clamps R to the dead 3V3 rail and the supply never boots.
  Confirmed: with our board powered, the supply boots. **Fix on the assembled boards: remove R10** (ICP from the
  ESP32 is not needed now; resolder it if it is). Next revision: isolate R (e.g. open-drain transistor/MOSFET
  driven by IO8, or DNP R10 by default) so the supply never depends on the ESP32 being powered. S and D also
  back-feed the dead 3V3 rail through R8/R9 (~mA, not a boot blocker), worth isolating too.
- **Installed in the supply, Modbus over J4 OK (2026-12-07):** `mb` (2400 bps, ID 0) reads the 8 registers through
  R8/R9: set V follows the encoder (2.00 → 4.00 V), output bit follows the OUTPUT button, real V 4.00 V with the output
  ON. Notes: the supply reads I ≈ 0.004 A with no load (its own ADC offset); right after switching OFF the real V decays
  (1.45 V read), output capacitors discharging.
- **Write commands OK (2026-12-08):** `out 0|1`, `setv`, `seti` (bring-up firmware) work; load test with the cut-off
  closed first (`g 1`) and then the supply output (`out 1`) OK, INA226 matches the supply.
- **Ground loop through J4 G:** with J4 plugged, the supply shows 0.004–0.013 A with the output ON and no load; 0.000
  with J4 unplugged; same with or without the PC USB. `wifi off` → 0.002 A, `wifi on` → 0.004–0.009 A: part of our
  board's return current (12 V rail via J1) comes back through J4 G → display board → its ground wire to the power
  board, shifting the MS51 current reading. Not real load current. Isolating G completely kills the UART (the
  isolating tape probably also lifted S/D; to be redone). Proposed fix: ~100 Ω in series with J4 G (UART only carries
  µA, the return current is forced back through J1). Next revision: put that resistor on the board (footprint on G
  of J4, 0 Ω/100 Ω selectable).
- **J4 bad solder joints (2026-12-08):** Modbus stopped answering ("no reply") with everything plugged; fixed by
  resoldering the J4 pins. The header takes mechanical stress when plugged/unplugged onto VSGDR: inspect its joints
  first when the link fails (this may also explain the earlier "G isolated → no UART" result).
- **Decision (2026-12-08):** keep the board connected to VSGDR through a short Dupont extension for now (its contact
  resistance in G is enough to hide the ground-loop offset: the supply reads 0.000 A). The 100 Ω-in-G fix stays as
  the option for direct mounting and for the next board revision.

## Main firmware, layer 1 (2026-12-08): `firmware/esp32-bridge`

Control core + console (USB and TCP 23, password = OTA password, client `tools/bridge_console.py`) + read-only
status page. Rules implemented (see `src/control.h`):
- The cut-off stays closed ("armed") whatever the supply output state; the supply switches its own output.
- Arming: supply output off → wait V < 1 V → close the cut-off with the INA trip blanked for 30 ms (the residual
  charge still trips low limits: seen at 0.5 A into a shorting cable) → restore the output if it was on.
- Trip (ALERT low): GATE_EN low, supply output off, state TRIPPED until `rearm` or pressing OUTPUT on the panel.
  A latch seen at boot keeps it TRIPPED. Default trip 10.5 A; user V/I limits clamp requests and knob changes.
- OTA and `reboot` only with the supply output off.
Tested with the case closed (2026-12-08): on/off, CC at 0.5 A (INA 0.495–0.498 A vs supply 0.500 A), trip at
0.3 A (0.39 A peak) and rearm, 470 Modbus requests without errors, MS51 reply latency 4–7 ms.
Open issue: once, ~11 s after switching the output on, the Modbus link dropped (157 errors) and came back only after
rebooting the ESP32 (the MS51 was fine). Not reproduced since; `mbstat` now tells timeouts from invalid replies.
Earlier the link also dropped when fitting the metal cover; it works with the case closed now (fix to be noted).

## Main firmware, layer 2 (2026-12-08): HTTP/JSON API

`src/api.cpp` (endpoint list at the top of `api.h`). Reading (`/api/status`, `/api/events`, `GET /api/limits`) is
open on the LAN; anything that changes state needs `Authorization: Bearer <token>` (≥ 16 chars, NVS key
`apitoken`, constant-time compare, rejected attempts logged). The token lives in the gitignored
`firmware/esp32-bridge/.env` (`WANPTEK_API_TOKEN`) and is stored on the board with
`python tools/bridge_api.py install-token` (through the console). Client: `tools/bridge_api.py`.
Error mapping: 400 bad request / out of range, 401 token, 409 tripped or refused, 503 no Modbus link.
Tested 2026-12-08: auth (no token / wrong token → 401), 404, range check (`v 40` with a 5 V limit → 400),
`rearm` when not tripped → 409, on/off and setpoints (CC 0.5 A: INA 0.496 A), trip at 0.3 A → `on` refused with
409 until `rearm`, limits change. Seen on the way: switching on into a shorting cable at 0.5 A gives a turn-on
peak of ~0.57 A (supply CC loop settling); closing the cut-off after a rearm gives ~0.84 A of capacitor discharge,
hidden by the 30 ms trip blanking as intended.

## Main firmware, layer 3 (2026-12-08): MCP server on the board

`src/mcp.cpp`: Streamable HTTP at `POST /mcp`, stateless (no session id, GET/DELETE → 405), plain JSON
responses, JSON-RPC `initialize` (echoes 2024-11-05 … 2025-11-25, otherwise 2025-06-18), `ping`, `tools/list`,
`tools/call`; notifications and client responses → 202. Same Bearer token as the HTTP API; a browser `Origin`
other than the board itself → 403 (DNS rebinding). Tools: get_status, get_limits, get_events, measure (INA226
every ~2 ms for up to 10 s), set_setpoints, output_on (auto_off_s, default 300 s, 0 = never), output_off, rearm,
run_ramp (≤ 60 steps, ≤ 30 s, output must already be ON, restores the setpoint). Destructive tools are annotated
so the client asks for confirmation. Limits stay read-only over MCP.
Tested 2026-12-08 with a JSON-RPC script: 401 without token, 403 with a foreign Origin, handshake, unknown
method/tool errors, range check through the limits, measure at 0.5 A in CC (avg 0.4954 A, 415 samples/s),
ramp 0.5→2 V (all CC at 0.496 A into the shorting cable), auto-off after 20 s idle.
Claude Code: `claude mcp add --transport http wanptek http://wanptek.local/mcp --header "Authorization: Bearer <token>"`.

## Main firmware, layer 4 (2026-12-08): web interface

`web/index.html` (edited as a normal page; `embed_web.py` gzips it into the generated `src/web_page.h`,
36 kB → 11.6 kB). Live charts of the INA226 at 50 points/s (`/api/samples`, 30 s ring on the board, up to 10 min in
the browser): current and voltage in two charts with a shared time axis (no dual axis), synced crosshair tooltip,
end-value labels, table view. Controls (token kept in the browser's localStorage), voltage ramp run by the page
step by step through the API (result table + session), safety limits, events. Sessions are recorded in the
browser (localStorage), compared as A/B overlays and exported to CSV. Palette: dataviz reference steps, dark and
light both validated (light orange below 3:1: covered by end labels and the table view).
Not yet tested: the controls (the Modbus link was down at the time).

**Modbus dropout seen again (2026-12-08, ~310 s after boot, output off, no requests in progress):** only timeouts
(no invalid replies), it did not come back after reopening the ESP32 UART nor after rebooting the ESP32 → the MS51
stopped answering. The original firmware switches to SFR page 1 only in its init routine (0x1EA5, called from
0x2018), so the patch's main-loop `MOV SBUF1` is not suspected of hitting page 1. To check: whether the panel still
works and whether a mains power cycle of the supply brings the link back.
Follow-up: the mains power cycle did NOT bring the link back (so not an MS51 RAM state), nothing was touched, and
the link came back ~2 s after `mbscan` (frames at 2400–19200 bps, IDs 0–31, UART reopened); reopening the UART at
the same speed had not helped. Cause still unknown (a logic analyser on S/D during a dropout would settle it).
Firmware now repeats that sequence automatically when the link has been down > 10 s (every 30 s) and logs whether
it came back after it ("after N recovery attempt(s)").
Second follow-up: after another mains power cycle the link came up only at 20 s, with no recovery attempt yet, so
the scan was probably a coincidence. The panel worked normally during the dropout (MS51 main loop alive). Heavy
Wi-Fi/HTTP load (web page polling for 60 s) caused 0 Modbus errors in 287 requests. New console command
`mbpoke <V>` writes the voltage setpoint without checking the link: during a dropout, if the display follows, the
MS51 receives and runs the patch and its TX path (D, P1.6) is what fails; if not, it is S or the patch's receive.

MCP tested end to end (2026-12-09, no load): output_on/measure/run_ramp/output_off OK, INA226 11.97 V vs supply
12.00 V. With no load the supply cannot pull the output down (only the output capacitor's own discharge): a ramp
starting at 2 V from 12 V read 9.6 V and 7.0 V on its first steps. Ramps (MCP and web) now wait up to 5 s for the
first step and flag steps whose voltage is not within 2 % / 0.1 V of the setpoint (or in CC) as not settled.
