"""HTML assembly plan for the Wi-Fi board (KiCad's Python).

Usage:  "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" gen_montaje.py
Reads the board (position, pads and courtyard of each footprint) and the TME order (BOM_TME_detalle.csv) and writes
WanptekWifiBridge/montaje/plan-montaje.html: placement steps on the paste with a board map per step,
hand soldering, unpowered checks, first power-up, bench tests and installation in the supply.
Progress (parts placed and tests done) is kept in the browser (localStorage).
The iBOM (placa-wifi-ibom.html) is generated separately with the InteractiveHtmlBom plugin.
"""
import csv
import json
import os
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from gen_pcb import PCB, PROJ  # noqa: E402

OUT_DIR = os.path.join(PROJ, "montaje")
OUT = os.path.join(OUT_DIR, "plan-montaje.html")
BOM_TME = os.path.join(PROJ, "fabricacion", "BOM_TME_detalle.csv")

KIND = {"R": "Resistor", "C": "Capacitor", "D": "Diode", "L": "Inductor", "FB": "Ferrite bead", "F": "PTC fuse",
        "Q": "Transistor", "U": "IC", "J": "Connector", "RS": "Shunt"}

PKG = {"R_0603_1608Metric": "0603", "C_0603_1608Metric": "0603", "C_0805_2012Metric": "0805",
       "L_0805_2012Metric": "0805", "C_1206_3216Metric": "1206", "LED_0603_1608Metric": "0603",
       "D_SOD-123": "SOD-123", "D_SMB": "SMB", "Fuse_1812_4532Metric": "1812", "CP_Elec_6.3x5.4": "6.3 × 5.4",
       "TSOT-23-6": "TSOT-23-6", "SOT-23": "SOT-23", "TSSOP-10_3x3mm_P0.5mm": "VSSOP-10",
       "Infineon_PG-TDSON-8_6.15x5.15mm": "PG-TDSON-8", "L_DDY_SFE4030A": "4 × 4",
       "R_Shunt_2512_Kelvin_Bourns_CRE2512": "2512", "ESP32-S3-WROOM-1U": "module",
       "USB_C_Receptacle_HRO_TYPE-C-31-M-12_GCT_USB4105": "USB-C", "JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical": "JST XH",
       "Faston_6.3mm_Xucheng_EST026": "Faston 6.3", "PinSocket_1x05_P2.54mm_Vertical": "female 1×5"}

LABEL = {"U1": "AP63200", "Q1": "BSC028N06NS", "U2": "ESP32-S3-WROOM-1U", "U4": "INA226", "J1": "JST XH 2-pin",
         "J2": "USB-C", "J4": "VSGDR socket", "J5": "Faston", "FB1": "Ferrite 600 Ω", "F1": "PTC 0.75 A",
         "D5": "Red LED", "RS1": "2 mΩ"}

# Placement steps. Each line: (references, note). Lines with the same value and footprint go together.
STAGES = [
    dict(id="fino", title="Fine-pitch parts, with the paste just applied", where="Whole board", kind="cama",
         tip="Start with U4: it is the only 0.5 mm pitch part and the one that needs the most precision. "
             "Every IC has pin 1 marked on the silkscreen.",
         lines=[
             (["U4"], "Pin 1 (dot) at the top right: pins 1-5 face the module. 0.5 mm pitch: "
                      "centre it under the microscope before letting go."),
             (["U1"], "Pin 1 (FB) at the top left. Rotated 180° it also fits the pads and dies at power-up: "
                      "look for the dot or the bevel with a magnifier."),
             (["Q1", "Q2"], "Q1: the four leads (1-3 source, 4 gate) facing down and the drain tab facing "
                            "up. Q2 the other way round: leads facing up. The sources of both face each other. "
                            "Do not add paste to the large pad: the MOSFET would float and lift off its leads."),
             (["Q4", "Q5"], "SOT-23: the single lead (drain) on the left."),
         ]),
    dict(id="modulo", title="ESP32-S3 module and USB-C", where="Top right", kind="cama",
         tip="The module is MSL 3: if its bag has been open for days, bake it first (as per the bag label).",
         lines=[
             (["U2"], "u.FL connector facing up (towards the USB-C) and pin 1 at the top left. Align the castellations "
                      "by checking two opposite corners under the microscope. The central ground pad already has the "
                      "stencil's grid of paste."),
             (["J2"], "The plastic pegs go into their holes and centre the connector; the opening sits flush "
                      "with the edge. The four shell legs are hand-soldered in step 7."),
         ]),
    dict(id="alim", title="Power", where="Top left", kind="cama",
         tip="12 V chain (F1 → FB1 → D3) and buck. Place the FB divider first: it sets the 3.3 V.",
         lines=[
             (["R28"], "FB divider: R28 (30k1) is the top one. Swapped with R27 the output stays at ~1 V and the "
                       "module does not start. 0603 parts are barely marked: do not mix up the tapes."),
             (["R27"], "FB divider: R27 (93k1) is the bottom one, right next to the FB pin."),
             (["C17"], "56 pF C0G capacitor in parallel with R27."),
             (["D3", "D4"], "Cathode band on the left (towards VIN_BUCK, the common node of the OR)."),
             (["F1"], "No polarity."),
             (["FB1"], "No polarity."),
             (["C4", "C5"], ""),
             (["C2", "C3"], ""),
             (["C6", "C7", "C8"], "Buck output, next to the module."),
         ]),
    dict(id="modpas", title="Around the module", where="Centre and right", kind="cama",
         tip="ESP32 decoupling and boot, USB, the two LEDs and the series resistors to the VSGDR header.",
         lines=[
             (["C9"], ""),
             (["C10"], ""),
             (["C11", "C13"], ""),
             (["R2", "R3"], "R2: EN pull-up. R3: BOOT pull-up."),
             (["R5", "R6"], "USB-C CC1 and CC2 (5k1 to ground)."),
             (["R7"], "USB shell to ground, in parallel with C12."),
             (["C12"], ""),
             (["R1", "R4"], "LED resistors."),
             (["D5", "D6"], "Cathode to ground: D5 with the cathode on the left, D6 on the right. Check the tape's "
                            "polarity with the multimeter in diode mode (it lights faintly) before placing."),
             (["R8", "R9"], "1 kΩ in series to S and D of the VSGDR header. R10 (to R): do not fit, an unpowered "
                            "ESP32 clamps the MS51 reset low and the supply never starts (hardware/README.md, \"Known issues\")."),
         ]),
    dict(id="medida", title="Measurement and cut-off", where="Bottom half", kind="cama",
         tip="INA226 and its network, the discrete gate driver and the ALERT trip diode.",
         lines=[
             (["C14"], "INA226 decoupling, right next to its pin 6."),
             (["C15"], "Driver supply (VDD_DRV)."),
             (["R25", "R26"], ""),
             (["R12", "R19", "R13"], "R12 and R19: SDA and SCL pull-ups. R13: gate soft turn-on."),
             (["R11", "R16", "R18"], ""),
             (["R15", "R17"], ""),
             (["R14"], ""),
             (["D9"], "Cathode band facing down (towards INA_ALERT). Reversed, the ALERT trip does not open the cut-off."),
         ]),
    dict(id="grande", title="Large parts, then onto the hot plate", where="Whole board", kind="cama",
         tip="Last before heating, so they do not get in the way of the small parts. Then: hot plate.",
         lines=[
             (["L1"], "No polarity."),
             (["C1"], "Electrolytic: positive on the left, so the black stripe on the negative side is on the "
                      "right."),
             (["RS1"], "No polarity. The two small Kelvin taps (top) only get paste, no part."),
             (["D7", "D8"], "Cathode band facing down, towards the board edge, on both."),
         ]),
    dict(id="mano", title="By hand, with the board cooled down", where="Through-hole connectors", kind="mano",
         tip="First of all, solder the four shell legs of J2 (USB-C). The Fastons go to 2 oz planes on "
             "both sides: preheat the board to ~130 °C on the hot plate and use a large tip at 380-400 °C. "
             "If the solder does not wet the hole in 3-4 s, raise the preheat, not the tip.",
         lines=[
             (["J1"], "The housing's latch tab facing off the board, as on the silkscreen. Pin 1 = +12 V."),
             (["J5", "J6", "J7", "J8"], "Perpendicular to the board and fully seated: solder one leg, straighten "
                                        "and solder the other. Fill the hole completely (it carries 10 A)."),
             (["J4"], "On the BOTTOM SIDE! Insert it from below and solder it from the top. To keep it straight, plug "
                      "a 5-pin male header into the socket while soldering. Check that the V S G D R silkscreen on the "
                      "bottom side matches the display's connector."),
         ]),
]

SKIP_NOTE = {"D1": "spare footprint in case it is needed", "SW1": "native USB resets by itself",
             "SW2": "bridge the pads with tweezers if the firmware stops booting",
             "U3": "USB is for development only, the traces run through its pads",
             "J3": "optional, 3-pin male header",
             "R10": "an unpowered ESP32 clamps the MS51 reset (R) low and the supply never starts; "
                    "see hardware/README.md, \"Known issues\""}

CHECKS = [
    dict(id="rev", title="Unpowered checks", tag="Multimeter",
         tip="With the board cold and nothing connected. If anything fails here, do not power it.",
         items=[
             ("Microscope: solder bridges on U4 (0.5 mm), U1, Q4/Q5 and the module castellations; clear them with flux and braid.", ""),
             ("Microscope: loose solder balls under the module or next to the USB-C.", ""),
             ("TP1 (+12V) to TP4 (GND): no short.", "rises towards kΩ as the capacitors charge"),
             ("TP3 (3V3) to TP4 (GND): no short.", "a few kΩ or more"),
             ("J7 (−IN) to TP4 (GND): joined by NT1.", "≈ 0 Ω"),
             ("J5 (+IN) to J6 (+OUT): continuity through the shunt.", "≈ 0 Ω (whatever the probes read)"),
             ("Diode mode, red on J7 and black on J6: D7 forward-biased.", "≈ 0.6-0.7 V; reversed, OL"),
             ("Diode mode, red on J7 and black on J8: D8 forward-biased.", "≈ 0.6-0.7 V"),
             ("Diode mode, red on J8 and black on J7: D8 reverse-biased and the MOSFETs off (gates at 0 through R15).", "OL"),
         ]),
    dict(id="arr", title="First power-up", tag="Current-limited supply",
         tip="Feed J1 with 12 V from a bench supply limited to 150 mA (the APS3010 itself will do, it is "
             "floating). No USB, no Fastons connected.",
         items=[
             ("Idle current, no firmware on the module.", "a few tens of mA; if it hits the limit, switch off and find the short"),
             ("TP2 (VIN_BUCK) to TP4.", "≈ 11.7 V (12 V minus D3)"),
             ("TP3 (3V3) to TP4. LED D5 on.", "3.27 V (± 2 %)"),
             ("Temperature of U1 and L1 by touch after one minute: lukewarm at most.", ""),
             ("Remove the 12 V and connect the USB-C to the PC: the PC sees the ESP32-S3 (USB JTAG/serial, VID 303A).", ""),
             ("esptool --chip esp32s3 flash_id", "8 MB flash"),
             ("With USB and 12 V at the same time nothing happens (OR of D3 and D4).", "3V3 stays at 3.27 V"),
         ]),
    dict(id="banco", title="Bench tests", tag="Test firmware",
         tip="Firmware from firmware/esp32-bringup flashed. Besides the USB, 12 V on J1: the MOSFET driver is "
             "powered from +12V and without it the cut-off never closes. Note: with the USB to the PC, GND is earthed through the PC.",
         items=[
             ("I²C scan: INA226 at 0x40.", "Manufacturer ID 0x5449, Die ID 0x2260"),
             ("Power path: 5 V / 1 A from another supply on J5 (+) and J7 (−), load resistor between J6 and J8.", ""),
             ("GATE_EN = 0: no voltage on the load.", "≈ 0 V"),
             ("GATE_EN = 1: the load sees the 5 V; the INA226 reads bus voltage and current.", "match the multimeter"),
             ("Trip: INA226 current limit below the load current → the cut-off opens by itself, without firmware.", "re-arm by reading Mask/Enable"),
             ("Heat run: APS3010 in CC at 10 A into J5/J7, with J6 and J8 joined by a thick wire, 5 minutes.", "Q1/Q2 and RS1 lukewarm (< 60 °C)"),
             ("Added drop at 10 A between input and output (J5→J6 plus J7→J8).", "≈ 0.1 V"),
         ]),
    dict(id="inst", title="Installation in the supply", tag="Mains off",
         tip="Supply unplugged and capacitors discharged (measure them). Take photos of the wiring before touching it.",
         items=[
             ("Design to-do: measure the USB 12 V rail with the output ON, under load and with a phone charging.", "write it down; the buck works from ~4 V"),
             ("Cable from J1 (JST XH 2-pin) to the + + / − − rail of the IP6525S: + to +12V, − to GND.", "check polarity before plugging in"),
             ("Red: power board → J5 (+IN); J6 (+OUT) → red terminal.", "insulated female Faston, ≥ 1.5 mm²"),
             ("Black: power board → J7 (−IN); J8 (−OUT) → black terminal.", "firm tug on each crimp"),
             ("Antenna: u.FL to the module BEFORE fixing the board; FPC antenna on a plastic area, away from the power wires.", ""),
             ("J4 plugged onto the display's VSGDR pins, with G in the centre and V in its place.", ""),
             ("Nylon standoffs at H1, H2 and H3; nothing metallic from the chassis near the Fastons.", ""),
         ]),
    dict(id="final", title="Final test", tag="Mains on",
         tip="First with no load and the output off.",
         items=[
             ("On plugging in: the MS51 display starts normally and D5 lights up.", ""),
             ("Modbus read of the MS51 from the ESP32.", "V and I setpoints match the display"),
             ("5 V with no load, cut-off closed: the terminals give 5 V.", ""),
             ("1 A, 5 A and 10 A load: the INA226 against the supply's display.", "note the drop to compensate for it"),
             ("Over-current trip with a real load.", ""),
             ("Case closed: Wi-Fi range.", ""),
         ]),
]

PREP = [
    ("Paste", "Board held in place by two others as stops, stencil aligned against the light and fixed along one edge. "
              "A single squeegee pass. Check U4 and the module under the microscope: no paste bridges and no empty pads."),
    ("Bags by reference", "Each line shows the TME symbol, the same as on the bag label, and says "
                          "whether that bag comes back in a later step or can already be put away."),
    ("Where each part goes", "Each step's map marks its parts; hover over a reference to see it. For "
                             "the exact position and polarity, open the iBOM: placa-wifi-ibom.html."),
    ("Hot plate", "Preheat to ~150 °C, raise until the paste melts (Sn63: 183 °C; SAC305: 217 °C) and hold "
                  "20-40 s above that. The module is the last to melt: wait until its castellations shine."),
]

MATERIAL = [
    "2.4 GHz FPC antenna with u.FL pigtail (IPEX MHF I), or a u.FL → panel SMA pigtail.",
    "4 insulated 6.3 mm female Fastons for 1.5 mm² (more if you cut the wires in the middle) and a crimper.",
    "Red and black 1.5 mm² wire (16 AWG or thicker) to extend any runs that fall short.",
    "JST XHP-2 housing, two SXH-001T-P0.6 contacts and 0.3 mm² wire for J1.",
    "Three nylon standoffs (adhesive or snap-in) for H1-H3.",
    "5-pin male header (only as a guide to solder J4 straight).",
    "Solder paste, flux, braid and isopropyl alcohol.",
]


def mm(v):
    return round(pcbnew.ToMM(v), 2)


def bom_tme_rows():
    with open(BOM_TME, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def bom_dk():
    """Reference -> TME symbol (the name is kept from when the order was from DigiKey)."""
    return {r: row["TME symbol"] for row in bom_tme_rows() for r in row["Designator"].split(",")}


def board_data(board):
    bb = board.GetBoardEdgesBoundingBox()
    ox, oy = bb.GetX(), bb.GetY()
    parts = []
    for f in board.GetFootprints():
        ref = f.GetReference()
        if ref.startswith(("H", "NT")):
            continue
        bot = f.IsFlipped()
        pads = []
        for p in f.Pads():
            q, s = p.GetPosition(), p.GetSize()
            if s.x <= 0 or s.y <= 0:
                continue
            round_ = p.GetShape() in (pcbnew.PAD_SHAPE_CIRCLE, pcbnew.PAD_SHAPE_OVAL)
            pads.append([mm(q.x - ox), mm(q.y - oy), mm(s.x), mm(s.y), round(p.GetOrientationDegrees(), 1),
                         1 if round_ else 0, 1 if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH else 0])
        try:
            cy = f.GetCourtyard(pcbnew.B_CrtYd if bot else pcbnew.F_CrtYd).BBox()
            box = [mm(cy.GetX() - ox), mm(cy.GetY() - oy), mm(cy.GetWidth()), mm(cy.GetHeight())]
        except Exception:
            box = None
        if not box or box[2] <= 0:
            xs = [p[0] for p in pads] or [mm(f.GetPosition().x - ox)]
            ys = [p[1] for p in pads] or [mm(f.GetPosition().y - oy)]
            box = [min(xs) - 1, min(ys) - 1, max(xs) - min(xs) + 2, max(ys) - min(ys) + 2]
        pos = f.GetPosition()
        parts.append(dict(r=ref, b=bot, x=mm(pos.x - ox), y=mm(pos.y - oy), box=box, pads=pads))
    return dict(w=mm(bb.GetWidth()), h=mm(bb.GetHeight()), parts=parts)


def main():
    board = pcbnew.LoadBoard(PCB)
    fps = {f.GetReference(): f for f in board.GetFootprints()}
    mpn = bom_dk()

    # which steps each code appears in (for "comes back in step X")
    used = {}
    for i, st in enumerate(STAGES):
        for refs, _ in st["lines"]:
            for r in refs:
                used.setdefault(mpn.get(r, r), set()).add(i)

    stages, placed = [], set()
    for i, st in enumerate(STAGES):
        lines = []
        for refs, note in st["lines"]:
            f = fps[refs[0]]
            fpn = str(f.GetFPID().GetLibItemName())
            prefix = "".join(c for c in refs[0] if c.isalpha())
            code = mpn.get(refs[0], "")
            vals = {fps[r].GetValue() for r in refs}
            for r in refs:
                if r in placed:
                    raise SystemExit(f"{r} appears twice")
                if mpn.get(r, "") != code:
                    raise SystemExit(f"{refs}: different TME symbols on the same line")
                placed.add(r)
            later = sorted(j + 1 for j in used.get(code, ()) if j > i)
            lines.append(dict(label=LABEL.get(refs[0], " / ".join(sorted(vals))), kind=KIND.get(prefix, prefix),
                              pkg=PKG.get(fpn, fpn), mpn=code, refs=refs, note=note, later=later))
        stages.append(dict(id=st["id"], title=st["title"], where=st["where"], tip=st["tip"], kind=st["kind"],
                           lines=lines))

    skip, missing = [], []
    for ref, f in sorted(fps.items()):
        if ref.startswith(("H", "NT", "TP")) or ref in placed:
            continue
        if ref in SKIP_NOTE:
            skip.append(dict(ref=ref, val=f.GetValue(), why=SKIP_NOTE[ref]))
        else:
            missing.append(ref)
    if missing:
        raise SystemExit(f"Neither in a step nor 'do not fit': {missing}")
    not_in_dk = sorted(r for r in placed if r not in mpn)
    if not_in_dk:
        raise SystemExit(f"No TME symbol: {not_in_dk}")
    extra_dk = sorted(r for r in mpn if r not in placed and r not in SKIP_NOTE)  # ordered but not fitted is fine
    if extra_dk:
        raise SystemExit(f"In the TME order but in no step: {extra_dk}")

    data = dict(stages=stages, skip=skip, total=len(placed), board=board_data(board),
                checks=[dict(id=c["id"], title=c["title"], tag=c["tag"], tip=c["tip"],
                             items=[dict(t=t, e=e) for t, e in c["items"]]) for c in CHECKS],
                prep=[dict(t=t, d=d) for t, d in PREP], material=MATERIAL)
    os.makedirs(OUT_DIR, exist_ok=True)
    html = TEMPLATE.replace("__DATA__", json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    html = html.replace("__W__", str(data["board"]["w"])).replace("__H__", str(data["board"]["h"]))
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write(html)
    print(f"{OUT}: {len(placed)} parts in {len(stages)} steps, {len(skip)} not fitted, "
          f"{sum(len(c['items']) for c in CHECKS)} checks")


TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Assembly · APS3010 Wi-Fi board</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans+Condensed:wght@500;600;700&family=IBM+Plex+Sans:wght@400;500;600&display=swap">
<style>
/* One column of numbered steps; each step pairs the board map (where) with its list (what). */
:root {
  --bg: #f4f6f2; --surface: #ffffff; --fg: #1b231e; --muted: #5a685f; --line: #d6ddd6;
  --accent: #9a4f12; --accent-soft: #f6e6d6; --mask: #1f3f6b; --mask-edge: #142c4d; --pad: #c8cfd8;
  --done: #23794a; --done-soft: #dcefe3; --warn: #8a5a00; --warn-soft: #fbefd2;
  --display: "IBM Plex Sans Condensed", "Arial Narrow", system-ui, sans-serif;
  --body: "IBM Plex Sans", system-ui, -apple-system, "Segoe UI", sans-serif;
  --mono: "IBM Plex Mono", ui-monospace, "Cascadia Mono", Consolas, monospace;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #111613; --surface: #192019; --fg: #e4eae5; --muted: #98a79d; --line: #2b352f;
    --accent: #e39a58; --accent-soft: #3a2a1b; --mask: #18304f; --mask-edge: #2a4c78; --pad: #56606c;
    --done: #5cc58a; --done-soft: #1c3427; --warn: #e5b44f; --warn-soft: #362b13; color-scheme: dark;
  }
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--fg); font-family: var(--body); font-size: 15px; line-height: 1.5;
  padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)); }
.wrap { max-width: 1100px; margin: 0 auto; padding-block: 28px 64px; display: grid; gap: 28px; }
h1, h2, h3 { font-family: var(--display); text-wrap: balance; margin: 0; line-height: 1.15; }
h1 { font-size: 2.1rem; font-weight: 700; }
h2 { font-size: 1.45rem; font-weight: 600; }
.eyebrow { font-family: var(--mono); font-size: 0.78rem; letter-spacing: 0.08em; text-transform: uppercase; color: var(--muted); }
.lede { color: var(--muted); max-width: 70ch; margin: 6px 0 0; }
header.top { display: grid; gap: 6px; }
.mono { font-family: var(--mono); }
a { color: var(--accent); }

.bar { position: sticky; top: 0; z-index: 5; background: var(--bg); display: flex; flex-wrap: wrap; align-items: center;
  gap: 10px 16px; padding-block: 10px; border-bottom: 1px solid var(--line); }
.bar .count { font-family: var(--mono); font-variant-numeric: tabular-nums; font-weight: 600; }
.meter { flex: 1 1 160px; height: 8px; background: var(--line); border-radius: 4px; overflow: hidden; min-width: 100px; }
.meter > i { display: block; height: 100%; width: 0; background: var(--done); transition: width .25s; }
.nav { display: flex; flex-wrap: wrap; gap: 4px 12px; font-size: 0.85rem; }
.btn { font: 500 0.85rem var(--body); color: var(--fg); background: var(--surface); border: 1px solid var(--line);
  border-radius: 6px; padding: 6px 12px; cursor: pointer; }
.btn:hover { border-color: var(--muted); }
.btn.danger { color: var(--warn); border-color: var(--warn); background: var(--warn-soft); }
.btn:focus-visible, .chip:focus-visible, input:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }

.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 12px; }
.cards div { background: var(--surface); border: 1px solid var(--line); border-radius: 8px; padding: 12px 14px; }
.cards b { display: block; font-family: var(--display); font-size: 1.02rem; margin-bottom: 2px; }
.cards p { margin: 0; color: var(--muted); font-size: 0.9rem; }

.part-title { display: flex; align-items: baseline; gap: 12px; padding-top: 10px; }
.part-title h2 { font-size: 1.7rem; }
.stage { display: grid; grid-template-columns: 300px minmax(0, 1fr); gap: 24px; padding-top: 22px; border-top: 1px solid var(--line); }
.stage-side { display: grid; gap: 10px; align-content: start; position: sticky; top: 60px; }
.stage-head { display: flex; flex-wrap: wrap; align-items: baseline; gap: 6px 12px; }
.step { font-family: var(--mono); font-weight: 600; color: var(--accent); font-size: 1.05rem; }
.where { color: var(--muted); }
.stage-count { font-family: var(--mono); font-size: 0.85rem; color: var(--muted); font-variant-numeric: tabular-nums; margin-left: auto; }
.stage.complete .stage-count, .chk.complete .stage-count { color: var(--done); font-weight: 600; }
.tag { font: 600 0.72rem var(--mono); letter-spacing: 0.06em; text-transform: uppercase; padding: 2px 7px; border-radius: 4px;
  background: var(--accent-soft); color: var(--accent); }
.tag.hand { background: var(--warn-soft); color: var(--warn); }
.tip { margin: 8px 0 0; color: var(--muted); font-size: 0.92rem; max-width: 72ch; }

svg.map { width: 100%; height: auto; display: block; }
svg.map .outline { fill: var(--mask); stroke: var(--mask-edge); stroke-width: 0.4; }
svg.map .fp .box { fill: none; stroke: none; }
svg.map .pd { fill: var(--pad); opacity: .45; }
svg.map .fp.bottom .pd { fill: none; stroke: var(--pad); stroke-width: .3; opacity: .7; }
svg.map .fp.on .box { fill: var(--accent); fill-opacity: .22; stroke: var(--accent); stroke-width: .35; }
svg.map .fp.on .pd { fill: var(--accent); opacity: 1; }
svg.map .fp.bottom.on .pd { fill: none; stroke: var(--accent); stroke-width: .5; }
svg.map .fp.ok .box { fill: var(--done); fill-opacity: .25; stroke: var(--done); }
svg.map .fp.ok .pd { fill: var(--done); opacity: 1; }
svg.map .fp.hot .box { fill-opacity: .55; stroke: #fff; stroke-width: .6; }
svg.map text { font: 600 1.7px var(--mono); fill: #fff; paint-order: stroke; stroke: var(--mask); stroke-width: .5; pointer-events: none; }
.legend { font-size: 0.78rem; color: var(--muted); display: flex; flex-wrap: wrap; gap: 4px 10px; }
.legend i { display: inline-block; width: 9px; height: 9px; border-radius: 2px; margin-right: 4px; vertical-align: -1px; }

.lines { list-style: none; margin: 12px 0 0; padding: 0; display: grid; gap: 8px; }
.ln { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 4px 12px; align-items: start;
  background: var(--surface); border: 1px solid var(--line); border-radius: 8px; padding: 10px 12px; }
.ln.done { background: var(--done-soft); border-color: transparent; }
.ln input { width: 20px; height: 20px; margin: 3px 0 0; accent-color: var(--done); cursor: pointer; }
.ln-main { display: grid; gap: 6px; min-width: 0; }
.ln-top { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 12px; }
.val { font-family: var(--mono); font-weight: 600; font-size: 1.02rem; }
.ln.done .val { color: var(--done); }
.meta { font-size: 0.85rem; color: var(--muted); }
.meta .code { font-family: var(--mono); color: var(--fg); }
.qty { font-family: var(--mono); font-size: 0.85rem; color: var(--muted); margin-left: auto; font-variant-numeric: tabular-nums; }
.chips { display: flex; flex-wrap: wrap; gap: 5px; }
.chip { font: 500 0.82rem var(--mono); padding: 3px 8px; border-radius: 5px; border: 1px solid var(--line);
  background: var(--bg); color: var(--fg); cursor: pointer; font-variant-numeric: tabular-nums; }
.chip:hover { border-color: var(--accent); }
.chip.ok { background: var(--done); border-color: var(--done); color: var(--surface); }
.bag { font: 500 0.78rem var(--body); padding: 2px 8px; border-radius: 4px; background: var(--bg); color: var(--muted); border: 1px solid var(--line); }
.bag.last { background: var(--accent-soft); color: var(--accent); border-color: transparent; font-weight: 600; }
.note { font-size: 0.88rem; color: var(--fg); border-left: 2px solid var(--accent); padding-left: 8px; max-width: 72ch; }

.chk { display: grid; gap: 8px; padding-top: 22px; border-top: 1px solid var(--line); }
.chk ul { list-style: none; margin: 4px 0 0; padding: 0; display: grid; gap: 6px; }
.chk li label { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; gap: 4px 12px; align-items: start;
  background: var(--surface); border: 1px solid var(--line); border-radius: 8px; padding: 9px 12px; cursor: pointer; }
.chk li.done label { background: var(--done-soft); border-color: transparent; }
.chk li input { width: 20px; height: 20px; margin: 2px 0 0; accent-color: var(--done); cursor: pointer; }
.chk .exp { font-family: var(--mono); font-size: 0.82rem; color: var(--muted); text-align: right; max-width: 34ch; }
.chk li.done .exp { color: var(--done); }

.end { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 14px; }
.end section { background: var(--surface); border: 1px solid var(--line); border-radius: 8px; padding: 14px 16px; }
.end h3 { font-size: 1.1rem; margin-bottom: 6px; }
.end ul { margin: 0; padding-left: 20px; display: grid; gap: 4px; }
.end li { font-size: 0.92rem; }

@media (max-width: 760px) {
  h1 { font-size: 1.7rem; }
  .stage { grid-template-columns: minmax(0, 1fr); gap: 12px; }
  .stage-side { position: static; max-width: 360px; }
  .chk li label { grid-template-columns: auto minmax(0, 1fr); }
  .chk .exp { grid-column: 2; text-align: left; }
}
@media (prefers-reduced-motion: reduce) { .meter > i { transition: none; } }
</style>
</head>
<body>
<div class="wrap">
  <header class="top">
    <span class="eyebrow">APS3010 · Wi-Fi board (ESP32-S3 + INA226) · __W__ × __H__ mm</span>
    <h1>Assembly plan</h1>
    <p class="lede">First all the SMD parts on the paste, area by area: the fine-pitch parts with the paste just applied and the large ones last. Then the hot plate, the through-hole connectors by hand and the checks before fitting it in the supply. Click each reference as you place it and tick each test as you do it: progress is saved in this browser.</p>
  </header>

  <div class="bar" role="status">
    <span class="count" id="count"></span>
    <div class="meter" aria-hidden="true"><i id="meter"></i></div>
    <span class="count" id="count2"></span>
    <div class="meter" aria-hidden="true"><i id="meter2"></i></div>
    <button class="btn" id="reset" type="button">Start over</button>
  </div>

  <div class="cards" id="prep"></div>

  <div class="part-title"><span class="eyebrow">Part 1</span><h2>Place and solder</h2></div>
  <main id="stages" style="display:grid;gap:28px"></main>

  <div class="part-title"><span class="eyebrow">Part 2</span><h2>Check and install</h2></div>
  <div id="checks" style="display:grid;gap:28px"></div>

  <div class="end">
    <section>
      <h3>Do not fit</h3>
      <ul id="skip"></ul>
      <p class="meta" style="margin:8px 0 0">TP1-TP6 are test pads, not parts.</p>
    </section>
    <section>
      <h3>Material not in the TME order</h3>
      <ul id="material"></ul>
    </section>
  </div>
</div>

<script>
const DATA = __DATA__;
const KEY = 'wanptek-wifi-montaje';
let done = new Set();
try { done = new Set(JSON.parse(localStorage.getItem(KEY) || '[]')); } catch (e) {}
const save = () => { try { localStorage.setItem(KEY, JSON.stringify([...done])); } catch (e) {} };
const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
const B = DATA.board;
const nChecks = DATA.checks.reduce((a, c) => a + c.items.length, 0);

function map(stageRefs) {
  const on = new Set(stageRefs);
  const fps = B.parts.map(p => {
    const cls = 'fp' + (p.b ? ' bottom' : '') + (on.has(p.r) ? ' on' : '');
    const pads = p.pads.map(([x, y, w, h, a, rnd, th]) => {
      const r = rnd ? Math.min(w, h) / 2 : Math.min(w, h) * 0.15;
      return `<rect class="pd" x="${(x - w / 2).toFixed(2)}" y="${(y - h / 2).toFixed(2)}" width="${w}" height="${h}" rx="${r.toFixed(2)}"${a ? ` transform="rotate(${-a} ${x} ${y})"` : ''}/>`;
    }).join('');
    const [bx, by, bw, bh] = p.box;
    const label = on.has(p.r) ? `<text x="${p.x}" y="${(p.y + 0.6).toFixed(2)}" text-anchor="middle">${p.r}</text>` : '';
    return `<g class="${cls}" data-r="${p.r}"><rect class="box" x="${bx}" y="${by}" width="${bw}" height="${bh}" rx=".4"/>${pads}${label}</g>`;
  });
  // this step's parts on top, so their labels are not covered
  const order = B.parts.map((p, i) => [on.has(p.r) ? 1 : 0, i]).sort((a, b) => a[0] - b[0]).map(x => fps[x[1]]).join('');
  return `<svg class="map" viewBox="-1.5 -1.5 ${B.w + 3} ${B.h + 3}" role="img" aria-label="Board map with the parts of this step"><rect class="outline" x="0" y="0" width="${B.w}" height="${B.h}" rx="3"/>${order}</svg>`;
}

function bag(l) {
  if (!l.later.length) return '<span class="bag last">Last time: put the bag away</span>';
  const s = l.later.length === 1 ? `step ${l.later[0]}` : `steps ${l.later.slice(0, -1).join(', ')} and ${l.later.at(-1)}`;
  return `<span class="bag">Comes back in ${s}</span>`;
}

function render() {
  document.getElementById('prep').innerHTML = DATA.prep.map(p => `<div><b>${esc(p.t)}</b><p>${esc(p.d)}</p></div>`).join('');
  document.getElementById('stages').innerHTML = DATA.stages.map((st, i) => {
    const refs = st.lines.flatMap(l => l.refs);
    const tag = st.kind === 'mano' ? '<span class="tag hand">By hand</span>' : '<span class="tag">On the paste</span>';
    const lines = st.lines.map((l, j) => `<li class="ln" data-line="${i}-${j}">
        <input type="checkbox" aria-label="${esc(l.label)}: all placed">
        <div class="ln-main">
          <div class="ln-top"><span class="val">${esc(l.label)}</span>
            <span class="meta">${esc(l.kind)} · ${esc(l.pkg)} · <span class="code">${esc(l.mpn)}</span></span>
            <span class="qty">× ${l.refs.length}</span>${bag(l)}</div>
          <div class="chips">${l.refs.map(r => `<button type="button" class="chip" data-r="${r}" aria-pressed="false">${r}</button>`).join('')}</div>
          ${l.note ? `<div class="note">${esc(l.note)}</div>` : ''}
        </div></li>`).join('');
    return `<section class="stage" id="st-${st.id}">
      <div class="stage-side">${map(refs)}
        <div class="legend"><span><i style="background:var(--accent)"></i>this step</span><span><i style="background:var(--done)"></i>placed</span><span><i style="border:1px solid var(--pad)"></i>bottom side</span></div></div>
      <div>
        <div class="stage-head"><span class="step">${i + 1}</span><h2>${esc(st.title)}</h2>${tag}<span class="where">${esc(st.where)}</span><span class="stage-count" data-count="${i}"></span></div>
        <p class="tip">${esc(st.tip)}</p>
        <ul class="lines">${lines}</ul>
      </div></section>`;
  }).join('');
  const base = DATA.stages.length;
  document.getElementById('checks').innerHTML = DATA.checks.map((c, i) => `<section class="chk" id="ck-${c.id}">
      <div class="stage-head"><span class="step">${base + i + 1}</span><h2>${esc(c.title)}</h2><span class="tag hand">${esc(c.tag)}</span><span class="stage-count" data-ccount="${c.id}"></span></div>
      <p class="tip">${esc(c.tip)}</p>
      <ul>${c.items.map((it, j) => `<li data-k="t:${c.id}:${j}"><label><input type="checkbox"><span>${esc(it.t)}</span>${it.e ? `<span class="exp">${esc(it.e)}</span>` : '<span></span>'}</label></li>`).join('')}</ul>
    </section>`).join('');
  document.getElementById('skip').innerHTML = DATA.skip.map(s => `<li><span class="mono">${s.ref}</span> · ${esc(s.val)}: ${esc(s.why)}</li>`).join('');
  document.getElementById('material').innerHTML = DATA.material.map(m => `<li>${esc(m)}</li>`).join('');
  refresh();
}

function refresh() {
  document.querySelectorAll('.chip').forEach(c => { const ok = done.has(c.dataset.r); c.classList.toggle('ok', ok); c.setAttribute('aria-pressed', ok); });
  document.querySelectorAll('svg.map .fp').forEach(g => g.classList.toggle('ok', done.has(g.dataset.r)));
  let all = 0;
  DATA.stages.forEach((st, i) => {
    let n = 0, total = 0;
    st.lines.forEach((l, j) => {
      const k = l.refs.filter(r => done.has(r)).length;
      n += k; total += l.refs.length;
      const li = document.querySelector(`[data-line="${i}-${j}"]`);
      const box = li.querySelector('input');
      box.checked = k === l.refs.length;
      box.indeterminate = k > 0 && k < l.refs.length;
      li.classList.toggle('done', k === l.refs.length);
    });
    all += n;
    document.querySelector(`[data-count="${i}"]`).textContent = `${n} / ${total}`;
    document.getElementById(`st-${st.id}`).classList.toggle('complete', n === total);
  });
  let chk = 0;
  DATA.checks.forEach(c => {
    let n = 0;
    c.items.forEach((_, j) => {
      const k = `t:${c.id}:${j}`, li = document.querySelector(`[data-k="${k}"]`), ok = done.has(k);
      li.querySelector('input').checked = ok; li.classList.toggle('done', ok); n += ok;
    });
    chk += n;
    document.querySelector(`[data-ccount="${c.id}"]`).textContent = `${n} / ${c.items.length}`;
    document.getElementById(`ck-${c.id}`).classList.toggle('complete', n === c.items.length);
  });
  document.getElementById('count').textContent = `${all} / ${DATA.total} parts`;
  document.getElementById('meter').style.width = `${(100 * all / DATA.total).toFixed(1)}%`;
  document.getElementById('count2').textContent = `${chk} / ${nChecks} tests`;
  document.getElementById('meter2').style.width = `${(100 * chk / nChecks).toFixed(1)}%`;
}

document.addEventListener('click', e => {
  const chip = e.target.closest('.chip');
  if (!chip) return;
  const r = chip.dataset.r;
  done.has(r) ? done.delete(r) : done.add(r);
  save(); refresh();
});
document.addEventListener('change', e => {
  const li = e.target.closest('.ln');
  if (li) {
    const [i, j] = li.dataset.line.split('-').map(Number);
    DATA.stages[i].lines[j].refs.forEach(r => e.target.checked ? done.add(r) : done.delete(r));
  } else {
    const t = e.target.closest('[data-k]');
    if (!t) return;
    e.target.checked ? done.add(t.dataset.k) : done.delete(t.dataset.k);
  }
  save(); refresh();
});
function hot(e, on) {
  const chip = e.target.closest && e.target.closest('.chip');
  if (!chip) return;
  document.querySelectorAll(`svg.map .fp[data-r="${chip.dataset.r}"]`).forEach(g => g.classList.toggle('hot', on));
}
document.addEventListener('mouseover', e => hot(e, true));
document.addEventListener('mouseout', e => hot(e, false));
document.addEventListener('focusin', e => hot(e, true));
document.addEventListener('focusout', e => hot(e, false));

const reset = document.getElementById('reset');
let armed = null;
reset.addEventListener('click', () => {
  if (!armed) {
    reset.textContent = 'Click again to clear'; reset.classList.add('danger');
    armed = setTimeout(() => { armed = null; reset.textContent = 'Start over'; reset.classList.remove('danger'); }, 4000);
    return;
  }
  clearTimeout(armed); armed = null;
  reset.textContent = 'Start over'; reset.classList.remove('danger');
  done = new Set(); save(); refresh();
});

render();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
