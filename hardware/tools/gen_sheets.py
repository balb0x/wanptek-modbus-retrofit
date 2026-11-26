"""Genera las hojas del esquemático, verifica la netlist con kicad-cli y pasa el ERC.

Uso:  python gen_sheets.py
OJO: sobrescribe los .kicad_sch generados. Una vez que se editen a mano en KiCad, no regenerar
     (o pasar los cambios a este script primero).
"""
import sys

from schgen import Sheet, erc, verify, write_root

R0603 = "Resistor_SMD:R_0603_1608Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"
C1206 = "Capacitor_SMD:C_1206_3216Metric"

# ================= códigos LCSC para el BOM de JLCPCB (comprobados 2026-11-15 con tools/jlc_search.py)
# Basic siempre que existe; Extended solo en piezas sin equivalente Basic. Se añaden como campo "LCSC" a cada símbolo.
LCSC = {
    # ---- Basic
    **{r: "C25804" for r in ("R2", "R3", "R11", "R16", "R18")},          # 10k 0603 1%
    **{r: "C23162" for r in ("R12", "R13", "R19")},                        # 4k7 0603 1%
    **{r: "C21190" for r in ("R1", "R4", "R8", "R9", "R10")},                    # 1k 0603 1%
    **{r: "C25803" for r in ("R15", "R17")},                                              # 100k 0603 1%
    **{r: "C22859" for r in ("R25", "R26")},                                              # 10 0603 1%
    "R14": "C23345", "R7": "C22935",                                                      # 22 / 1M 0603
    "R5": "C23186", "R6": "C23186",                                                       # 5k1 0603 1%
    **{c: "C1591" for c in ("C4", "C5", "C10", "C14")},              # 100n 50V X7R 0603 Samsung CL10B104KB8NNNC (C14663 sin stock en LCSC)
    **{c: "C128624" for c in ("C11", "C13", "C15")},                                      # 1u 50V X5R 0603 Yageo CC0603KRX5R9BB105
    "C12": "C53987",                                                                      # 4n7 50V X7R 0603
    "C9": "C296720",                                                                      # 22u 16V X5R 0805 Samsung CL21A226KOQNNNE (en 3V3)
    "C2": "C13585", "C3": "C13585",                                                       # 10u 50V X5R 1206
    "C6": "C12891", "C7": "C12891", "C8": "C12891",                                       # 22u 25V X5R 1206
    "FB1": "C21519",                                                                      # TDK MPZ2012S601AT000 600R 2 A 0805
    "D3": "C8598", "D4": "C8598", "D9": "C8598",                                  # B5819W
    "D5": "C2286", "D6": "C2286",                                                         # LED 0603 rojo
    "Q4": "C78284", "Q5": "C78284",                                                       # BSS138 (driver de puerta)
    "SW1": "C318884", "SW2": "C318884",                                                   # XKB TS-1187A-B-A-B 5,1x5,1
    # ---- Extended (sin alternativa Basic)
    "C1": "C970678",                                                                      # 47u 35V electrolítico 6,3x5,4
    "D1": "C86819",                                                                       # SMAJ15A (Brightking)
    "D7": "C10219", "D8": "C10219",                                                       # SMBJ33A (Ruilon)
    "F1": "C20997", "L1": "C5159670",                                                     # L1: DDY SFE4030A-4R7M-F-HF
    "U1": "C2158012", "U2": "C2980297", "U3": "C7519",
    "U4": "C49851",            # INA226AIDGSR (I2C, 16 bits)
    "Q1": "C534325", "Q2": "C534325",                                                     # Infineon BSC034N06NS
    "RS1": "C840614",          # Bourns CRE2512-FZ-R002E-3 (2512, 2 mOhm, 3 W)
    "J1": "C158012", "J2": "C165948", "J4": "C50950",
    **{j: "C52878" for j in ("J5", "J6", "J7", "J8")},
    "J3": "C49257",            # opcional: no montar
    "R27": "C23266", "R28": "C137745", "C17": "C107053",   # divisor de FB del AP63301: 93,1k / 30,1k / 56 pF C0G
}

_orig_add = Sheet.add


def _add_lcsc(self, lib_id, ref, value, at, *a, **kw):
    if ref in LCSC:
        kw["fields"] = {**(kw.get("fields") or {}), "LCSC": LCSC[ref]}
    return _orig_add(self, lib_id, ref, value, at, *a, **kw)


Sheet.add = _add_lcsc



def hoja_alimentacion():
    s = Sheet("Alimentación", "alimentacion.kicad_sch", 2, "Sheet 1 - Power",
              ("USB 12 V rail (IP6525S) -> +12V (gate driver) and AP63300 buck -> +3V3",
               "AP63300: datasheet table 1, 3.3 V (93.1k/30.1k, 56p, 4.7u, Cin 10u, Cout 2x22u)",
               "Do NOT power from pin V of the VSGDR header (the MS51's 3.3 V)"))
    W = s.wire
    UP, DOWN = (0, -1), (0, 1)

    # ================= entrada 12 V: conector -> PTC -> TVS -> Schottky antiinversión -> +12V
    s.text("12 V INPUT: PTC + TVS (reverse polarity: the TVS conducts and trips the PTC) + ferrite", (17.78, 45.72), 1.5)
    s.add("Connector:Conn_01x02_Pin", "J1", "USB 12 V rail", (17.78, 60.96), ref_at=(15.24, 54.61), val_at=(15.24, 57.15),
          nets={1: "~+12V_ENT", 2: "~GND"},
          footprint="Connector_JST:JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical",
          fields={"MPN": "JST B2B-XH-A", "LCSC": "C158012",
                  "Note": "To the '+ +' / '- -' rail of the IP6525S charger (12 V measured, output OFF)"})
    W(("J1", 2), (25.4, 63.5), (25.4, 66.04)); s.power("GND", (25.4, 66.04), DOWN)
    s.add("Device:Polyfuse", "F1", "0.75 A hold", (38.1, 60.96), rotd=90,
          nets={1: "~+12V_ENT", 2: "~+12V_F"}, footprint="Fuse:Fuse_1812_4532Metric",
          fields={"MPN": "RUILON SMD1812P075TF/33 (0,75 A hold, 1,5 A trip, 33 V)", "LCSC": "C20997",
                  "Note": "~0.55 A hold at 60 °C. C20996 rejected: only 13.2 V",
                  "Reason": "Estimated max. draw ~0.35 A on +12V; 0.5 A had no margin when hot"})
    W(("J1", 1), (27.94, 60.96), ("F1", 1)); s.label_at("+12V_ENT", (27.94, 60.96))
    s.add("Device:D_Zener", "D1", "SMAJ15A", (50.8, 66.04), rotd=270,
          nets={1: "~+12V_F", 2: "GND"}, footprint="Diode_SMD:D_SMA",
          fields={"Note": "Not fitted (cost reduction 2026-11-18): internal rail, F1 and the keyed JST are enough. "
                          "Footprint kept: 15 V TVS, with reversed polarity it would conduct and trip F1"})
    s.add("Device:FerriteBead", "FB1", "600R@100MHz", (58.42, 60.96), rotd=90,
          ref_at=(64.77, 54.61), val_at=(64.77, 57.15),
          nets={1: "~+12V_F", 2: "~+12V"}, footprint="Inductor_SMD:L_0805_2012Metric",
          fields={"MPN": "TDK MPZ2012S601AT000 (600 ohm @100 MHz, 2 A, 100 mOhm)", "LCSC": "C21519",
                  "Reason": "Keeps the buck's noise off the rail shared with the IP6525S charger"})
    W(("F1", 2), (50.8, 60.96), ("FB1", 1)); W((50.8, 60.96), ("D1", 1)); W(("FB1", 2), (78.74, 60.96))
    s.label_at("+12V_F", (44.45, 60.96))
    s.add("Device:C_Polarized", "C1", "47u/35V", (86.36, 66.04),
          nets={1: "~+12V", 2: "GND"}, footprint="Capacitor_SMD:CP_Elec_6.3x5.4",
          fields={"Note": "Long-life 105 °C electrolytic (>= 2000 h) or polymer: it sits in a hot area"})
    s.add("Device:C", "C2", "10u/50V", (96.52, 66.04),
          nets={1: "~+12V", 2: "GND"}, footprint=C1206, fields={"Dielectric": "X5R"})
    s.add("Connector:TestPoint", "TP1", "TP_12V", (104.14, 60.96),
          nets={1: "~+12V"}, footprint="TestPoint:TestPoint_Pad_D1.5mm")
    W((78.74, 60.96), (86.36, 60.96), (96.52, 60.96), (104.14, 60.96), (111.76, 60.96))
    W((86.36, 60.96), ("C1", 1)); W((96.52, 60.96), ("C2", 1))
    s.flag_at((78.74, 60.96)); s.power("+12V", (111.76, 60.96), UP)

    # ================= OR de alimentación del buck: +12V o VBUS (desarrollo con solo USB)
    s.text("POWER OR + 3.3 V BUCK (AP63300)", (17.78, 83.82), 1.5)
    s.add("Device:D_Schottky", "D3", "B5819W", (30.48, 93.98), rotd=180,
          nets={2: "~+12V", 1: "~VIN_BUCK"}, footprint="Diode_SMD:D_SOD-123",
          fields={"MPN": "B5819W (40 V, 1 A)"})
    s.add("Device:D_Schottky", "D4", "B5819W", (30.48, 104.14), rotd=180,
          nets={2: "~VBUS", 1: "~VIN_BUCK"}, footprint="Diode_SMD:D_SOD-123",
          fields={"MPN": "B5819W (40 V, 1 A)"})
    W(("D3", 2), (21.59, 93.98)); s.power("+12V", (21.59, 93.98), UP)
    W(("D4", 2), (21.59, 104.14), (16.51, 104.14)); s.power("VBUS", (21.59, 104.14), UP)
    s.power("power:PWR_FLAG", (16.51, 104.14), DOWN)
    W(("D3", 1), (40.64, 93.98), (40.64, 99.06)); W(("D4", 1), (40.64, 104.14), (40.64, 99.06))
    s.add("Device:C", "C3", "10u/50V", (50.8, 104.14),
          nets={1: "~VIN_BUCK", 2: "GND"}, footprint=C1206, fields={"Dielectric": "X5R"})
    s.add("Device:C", "C4", "100n", (63.5, 104.14),
          nets={1: "~VIN_BUCK", 2: "GND"}, footprint=C0603)
    s.add("Connector:TestPoint", "TP2", "TP_VIN_BUCK", (69.85, 99.06),
          nets={1: "~VIN_BUCK"}, footprint="TestPoint:TestPoint_Pad_D1.5mm")

    # ================= buck 3,3 V
    # símbolo del AP63203WU: mismo patillaje que el AP63301 (1 FB, 2 EN, 3 VIN, 4 GND, 5 SW, 6 BST); KiCad no trae el AP633xx
    s.add("Regulator_Switching:AP63203WU", "U1", "AP63300WU", (88.9, 101.6),
          nets={1: "FB", 2: "~VIN_BUCK", 3: "~VIN_BUCK", 4: "GND", 5: "~SW", 6: "BST"},
          footprint="Package_TO_SOT_SMD:TSOT-23-6",
          datasheet="https://www.diodes.com/assets/Datasheets/AP63300-AP63301.pdf",
          fields={"MPN": "Diodes AP63300WU-7 (3 A, 500 kHz, PFM at light load). Same chip and divider as the AP63301 "
                         "(forced PWM), out of stock at DigiKey on 2026-11-18"})
    # divisor de FB (tabla 1 del datasheet, 3,3 V): VOUT = 0,8 V x (1 + 93,1k/30,1k) = 3,27 V ; Cff en paralelo con R27
    s.add("Device:R", "R27", "93k1", (101.6, 121.92), nets={1: "+3V3", 2: "FB"}, footprint=R0603,
          fields={"Note": "1 %, next to the FB pin"})
    s.add("Device:C", "C17", "56p", (109.22, 121.92), nets={1: "+3V3", 2: "FB"}, footprint=C0603,
          fields={"Dielectric": "C0G"})
    s.add("Device:R", "R28", "30k1", (116.84, 121.92), nets={1: "FB", 2: "GND"}, footprint=R0603,
          fields={"Note": "1 %"})
    W((40.64, 99.06), (43.18, 99.06), (50.8, 99.06), (57.15, 99.06), (63.5, 99.06), (69.85, 99.06),
      (74.93, 99.06), ("U1", 3))
    W((50.8, 99.06), ("C3", 1)); W((63.5, 99.06), ("C4", 1))
    W(("U1", 2), (74.93, 104.14), (74.93, 99.06))
    s.label_at("VIN_BUCK", (43.18, 99.06)); s.flag_at((57.15, 99.06))
    s.add("Device:C", "C5", "100n", (106.68, 93.98),
          nets={1: "BST", 2: "~SW"}, footprint=C0603)
    s.add("Device:L", "L1", "4.7u", (124.46, 99.06), rotd=90,
          nets={1: "~SW", 2: "~+3V3"}, footprint="WanptekWifiBridge:L_DDY_SFE4030A",
          fields={"MPN": "DDY SFE4030A-4R7M-F-HF (4.7 uH, Isat 3.2 A, 67 mOhm) or Bourns SRN4026-4R7M (Isat 1.4 A, "
                         "48 mOhm; 1.35x3.6 terminals: they fit the footprint pads)",
                  "LCSC": "C22464072", "Note": "Real peak ~0.6 A (ESP32 transmitting)"})
    W(("U1", 5), (106.68, 99.06), (111.76, 99.06), ("L1", 1)); W((106.68, 99.06), ("C5", 2))
    s.label_at("SW", (111.76, 99.06))

    # ================= salida +3V3
    for ref, val, x, fp, extra in (
            ("C6", "22u/25V", 139.7, C1206, {"Dielectric": "X5R"}),
            ("C7", "22u/25V", 152.4, C1206, {"Dielectric": "X5R"}),
            ("C8", "22u/25V", 165.1, C1206,
             {"Dielectric": "X5R", "Note": "Was 100 uF tantalum: 3 x 22 uF ceramics leave enough margin for TX peaks"})):
        s.add("Device:C", ref, val, (x, 104.14),
              nets={1: "~+3V3", 2: "GND"}, footprint=fp, fields=extra)
    s.add("Connector:TestPoint", "TP3", "TP_3V3", (177.8, 99.06),
          nets={1: "~+3V3"}, footprint="TestPoint:TestPoint_Pad_D1.5mm")
    s.add("Device:R", "R1", "1k", (185.42, 104.14),
          nets={1: "~+3V3", 2: "~LED_PWR"}, footprint=R0603)
    s.add("Device:LED", "D5", "Red", (185.42, 115.57), rotd=90,
          nets={2: "~LED_PWR", 1: "GND"}, footprint="LED_SMD:LED_0603_1608Metric")
    W(("L1", 2), (132.08, 99.06), (139.7, 99.06), (146.05, 99.06), (152.4, 99.06), (165.1, 99.06), (172.72, 99.06),
      (177.8, 99.06), (185.42, 99.06), ("R1", 1))
    for x in (139.7, 152.4, 165.1):
        W((x, 99.06), (x, 100.33))
    W(("R1", 2), ("D5", 2))
    s.power("+3V3", (132.08, 99.06), UP); s.flag_at((146.05, 99.06))

    # ================= masa: punto de prueba y bandera
    s.add("Connector:TestPoint", "TP4", "TP_GND", (203.2, 99.06),
          nets={1: "GND"}, footprint="TestPoint:TestPoint_Pad_D1.5mm")
    s.flag("GND", (215.9, 99.06))

    s.text("Design notes\n"
           "- Estimated draw on +12V: ESP32 ~0.16 A (Wi-Fi peaks) + gate driver ~4 mA -> F1 0.75 A hold\n"
           "  (a PTC loses ~25 % of its hold current at 60 °C). D1 not fitted.\n"
           "- FB1: ferrite so the buck's noise doesn't go back into the IP6525S charger rail (shared rail).\n"
           "- D3/D4: diode OR. With only the ESP32's USB (VBUS 5 V) the buck starts (VIN min. 3.8 V);\n"
           "  the gate driver has no 12 V, so the cut-off stays OPEN (safe state).\n"
           "- VBUS comes from the USB-C on the ESP32-S3 sheet. With USB to a PC, the output negative is grounded.\n"
           "- To do: measure the 12 V rail with the output ON, under load and with a phone charging.",
           (17.78, 132.08))
    return s


# señales que cruzan hojas (etiqueta global)
SCHGEN_GLOBALS = {
    "GATE_EN",                                                           # hoja 4 (corte)
    "INA_SCL", "INA_SDA", "INA_ALERT",                                   # hoja 3 (medida)
    "MS_TX", "MS_RX", "MS_RST",                                          # hoja 5 (VSGDR)
}


def hoja_esp32():
    s = Sheet("ESP32-S3", "esp32.kicad_sch", 3, "Sheet 2 - ESP32-S3",
              ("ESP32-S3-WROOM-1U-N8/N16 (u.FL antenna, no PSRAM, 85 °C) + native USB-C",
               "INA226 I2C on IO12 (SCL) / IO13 (SDA); UART1 to the MS51 on IO17/IO18",
               "Strapping: IO0 = BOOT; IO3, IO45, IO46 left unconnected (defaults)"))
    UP = (0, -1)

    # ================= módulo
    esp = {3: "EN", 27: "BOOT", 2: "+3V3", 1: "GND", 40: "GND", 41: "GND",
           5: "GATE_EN",
           12: "MS_RST", 10: "MS_TX", 11: "MS_RX",
           20: "INA_SCL", 21: "INA_SDA", 22: "INA_ALERT",
           37: "TXD0", 36: "RXD0", 13: "USB_DN", 14: "USB_DP", 23: "LED_EST"}
    for n in (4, 18, 19, 6, 7, 8, 17, 39, 38, 15, 9, 28, 29, 30, 31, 32, 33, 34, 35, 26, 16, 24, 25):   # IO4, 10, 11, 1, 2, 3, 16, 35-42, 45-48
        esp[n] = "NC"
    s.add("RF_Module:ESP32-S3-WROOM-1", "U2", "ESP32-S3-WROOM-1U-N8", (139.7, 88.9), nets=esp,
          footprint="RF_Module:ESP32-S3-WROOM-1U",
          datasheet="https://www.espressif.com/sites/default/files/documentation/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf",
          fields={"Note": "1U version: u.FL connector (IPEX MHF I) for an EXTERNAL antenna, the case is metal. "
                          "Same pinout as the WROOM-1 (checked pad by pad). N8 or N16, no PSRAM"})
    s.add("Device:C", "C9", "22u/16V", (190.5, 55.88), nets={1: "+3V3", 2: "GND"},
          footprint="Capacitor_SMD:C_0805_2012Metric", fields={"Dielectric": "X5R"})
    s.add("Device:C", "C10", "100n", (200.66, 55.88), nets={1: "+3V3", 2: "GND"}, footprint=C0603)

    # ================= reset (EN) y arranque (BOOT = IO0)
    s.text("RESET (EN, RC 10k/1u) and BOOT (IO0)", (50.8, 45.72), 1.5)
    s.add("Device:R", "R2", "10k", (60.96, 60.96), nets={1: "+3V3", 2: "EN"}, footprint=R0603)
    s.add("Device:C", "C11", "1u/50V", (71.12, 60.96), nets={1: "EN", 2: "GND"}, footprint=C0603)
    s.add("Switch:SW_Push", "SW1", "RESET", (83.82, 60.96), rotd=90, nets={2: "EN", 1: "GND"},
          footprint="Button_Switch_SMD:SW_SPST_TL3342",
          fields={"Note": "Not fitted: the native USB resets and enters programming mode by itself. Pads for emergencies"})
    s.add("Device:R", "R3", "10k", (60.96, 88.9), nets={1: "+3V3", 2: "BOOT"}, footprint=R0603)
    s.add("Switch:SW_Push", "SW2", "BOOT", (73.66, 88.9), rotd=90, nets={2: "BOOT", 1: "GND"},
          footprint="Button_Switch_SMD:SW_SPST_TL3342",
          fields={"Note": "Not fitted: short the pads with tweezers if the firmware stops booting"})

    # ================= LED de estado y UART0 de depuración
    s.add("Device:R", "R4", "1k", (185.42, 93.98), nets={1: "LED_EST", 2: "~LED_EST_A"}, footprint=R0603)
    s.add("Device:LED", "D6", "Red", (185.42, 106.68), rotd=90, nets={2: "~LED_EST_A", 1: "GND"},
          footprint="LED_SMD:LED_0603_1608Metric")
    s.wire(("R4", 2), ("D6", 2))
    s.add("Connector_Generic:Conn_01x03", "J3", "UART0 debug", (215.9, 78.74),
          nets={1: "TXD0", 2: "RXD0", 3: "GND"}, footprint="Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical",
          fields={"Note": "Optional (not fitted). No 3V3, so the board is not powered from the adapter"})

    # ================= USB-C (solo dispositivo) + ESD
    s.text("USB-C (ESP32-S3 native USB) + ESD", (25.4, 116.84), 1.5)
    s.add("Connector:USB_C_Receptacle_USB2.0_16P", "J2", "USB-C", (40.64, 147.32), ref_at=(25.4, 124.46), val_at=(25.4, 127.0),
          nets={"A4": "VBUS", "A9": "VBUS", "B4": "VBUS", "B9": "VBUS", "A5": "CC1", "B5": "CC2",
                "A7": "USB_DN", "B7": "USB_DN", "A6": "USB_DP", "B6": "USB_DP", "A8": "NC", "B8": "NC",
                "A1": "GND", "A12": "GND", "B1": "GND", "B12": "GND", "SH": "USB_SH"},
          footprint="WanptekWifiBridge:USB_C_Receptacle_HRO_TYPE-C-31-M-12_GCT_USB4105",
          fields={"LCSC": "C165948", "MPN": "HRO TYPE-C-31-M-12 or GCT USB4105-GF-A (footprint fits both)"})
    s.add("Device:R", "R5", "5k1", (73.66, 157.48), nets={1: "CC1", 2: "GND"}, footprint=R0603)
    s.add("Device:R", "R6", "5k1", (83.82, 157.48), nets={1: "CC2", 2: "GND"}, footprint=R0603)
    s.add("Device:R", "R7", "1M", (93.98, 157.48), nets={1: "USB_SH", 2: "GND"}, footprint=R0603)
    s.add("Device:C", "C12", "4n7", (104.14, 157.48), nets={1: "USB_SH", 2: "GND"}, footprint=C0603)
    s.add("Power_Protection:USBLC6-2SC6", "U3", "USBLC6-2SC6", (127.0, 152.4), ref_at=(130.81, 144.78), val_at=(130.81, 162.56),
          nets={1: "USB_DP", 6: "USB_DP", 3: "USB_DN", 4: "USB_DN", 5: "VBUS", 2: "GND"},
          footprint="Package_TO_SOT_SMD:SOT-23-6",
          fields={"Note": "Not fitted: internal USB, development only. The D+/D- traces run through its pads"})
    s.add("Device:C", "C13", "1u/50V", (147.32, 157.48), nets={1: "VBUS", 2: "GND"}, footprint=C0603)

    s.text("Design notes\n"
           "- GATE_EN (IO5) needs a pull-down on sheet 4: during boot and programming\n"
           "  the GPIOs float and the cut-off must stay OPEN.\n"
           "- VBUS goes to sheet 1 (diode OR with +12V). With USB to a PC, the supply's output negative is grounded.\n"
           "- USB shield to GND through 1M || 4n7 (not direct): avoids ground loops through the cable shield.\n"
           "- Free for expansion: IO1, IO2, IO4, IO6, IO7, IO9, IO10, IO11, IO15, IO16, IO35-IO42, IO47, IO48.\n"
           "- SW1/SW2 and U3 not fitted (cost reduction 2026-11-18).\n"
           "- Antenna: metal case -> 1U module + u.FL pigtail to a panel SMA, or a stick-on antenna on a plastic area.",
           (25.4, 182.88))
    return s


SCHGEN_GLOBALS |= {
    "PWR_IN", "VOUT",                      # camino de potencia: J5 (hoja 4) -> shunt (hoja 3) -> borne + (hoja 4)
    "SENSE_P", "SENSE_N",                  # tomas Kelvin del shunt (nombre de red para la clase Kelvin)
}


def hoja_medida():
    s = Sheet("Medida", "medida.kicad_sch", 4, "Sheet 3 - Measurement (INA226 + Kelvin shunt)",
              ("2 mOhm Kelvin shunt on the positive: 20 mV at 10 A (INA226: 2.5 uV/LSB)",
               "INA226 VBUS = voltage at the + terminal (VOUT), after the cut-off (max. 36 V)",
               "SENSE_P/N: own Kelvin traces to the INA226. ALERT trips the cut-off (sheet 4)"))
    W = s.wire
    s.text("KELVIN SHUNT + INA226 (I2C, address 0x40)", (50.8, 60.96), 1.5)
    s.add("Device:R_Shunt", "RS1", "2m 1% 3W", (60.96, 88.9), ref_at=(43.18, 87.63), val_at=(43.18, 90.17),
          nets={1: "PWR_IN", 4: "VOUT", 2: "~SENSE_P", 3: "~SENSE_N"},
          footprint="WanptekWifiBridge:R_Shunt_2512_Kelvin_Bourns_CRE2512",
          fields={"MPN": "Bourns CRE2512-FZ-R002E-3 (2512, 2 mOhm, 3 W, +-50 ppm)",
                  "Note": "Custom footprint: 3.1x4.0 pads from the CRE2512 datasheet and Kelvin taps at the inner corner "
                          "(was the 4-terminal CSS4J-4026, 3.9 €)",
                  "Dissipation": "0.21 W at 10.2 A"})
    s.add("Sensor_Energy:INA226", "U4", "INA226", (101.6, 88.9),
          nets={10: "~SENSE_P", 9: "~SENSE_N", 8: "~VBUS_INA", 6: "+3V3", 7: "GND",
                1: "GND", 2: "GND", 4: "INA_SDA", 5: "INA_SCL", 3: "INA_ALERT"},
          footprint="Package_SO:TSSOP-10_3x3mm_P0.5mm",
          datasheet="https://www.ti.com/lit/ds/symlink/ina226.pdf",
          fields={"MPN": "TI INA226AIDGSR (VSSOP-10, mismo encapsulado y patillaje de potencia que el INA229)",
                  "Note": "A0 = A1 = GND -> I2C address 0x40"})
    # tomas Kelvin: pistas propias desde los pads de sense hasta el INA226, sin cruzarse
    W(("RS1", 2), (76.2, 86.36), (76.2, 91.44), ("U4", 10))
    W(("RS1", 3), (71.12, 91.44), (71.12, 93.98), (81.28, 93.98), ("U4", 9))
    W((76.2, 86.36), (76.2, 73.66)); s._glabel("SENSE_P", 76.2, 73.66, (-1, 0))
    s.add("Device:R", "R25", "10", (88.9, 66.04), nets={1: "VOUT", 2: "~VBUS_INA"}, footprint=R0603,
          fields={"Note": "Next to the INA226: separates VOUT (Potencia net class) from the VBUS pin and limits transients. Error ~10 ppm"})
    W(("U4", 8), (88.9, 81.28), ("R25", 2))
    W((81.28, 93.98), (81.28, 99.06)); s._glabel("SENSE_N", 81.28, 99.06, (1, 0))
    s.add("Device:C", "C14", "100n", (124.46, 68.58), nets={1: "+3V3", 2: "GND"}, footprint=C0603)
    s.add("Device:R", "R11", "10k", (139.7, 106.68), nets={1: "+3V3", 2: "INA_ALERT"}, footprint=R0603,
          fields={"Note": "ALERT pull-up (open-drain)"})
    s.add("Device:R", "R12", "4k7", (160.02, 106.68), nets={1: "+3V3", 2: "INA_SDA"}, footprint=R0603,
          fields={"Note": "Pull-up I2C (SDA)"})
    s.add("Device:R", "R19", "4k7", (180.34, 106.68), nets={1: "+3V3", 2: "INA_SCL"}, footprint=R0603,
          fields={"Note": "Pull-up I2C (SCL)"})
    s.text("Design notes\n"
           "- Shunt: 2 mOhm x 10.2 A = 20.4 mV (INA226 full scale: 81.92 mV). 2.5 uV/LSB -> 1.25 mA/LSB.\n"
           "- Layout: Kelvin taps from the inner corner of the pads (footprint with net tie), parallel traces kept together\n"
           "  up to the INA226; no power current through them. VS capacitor right at pin 6.\n"
           "- No RC filter on IN+/IN-: the ALERT (SOL, latch) opens the cut-off in hardware and must react within one conversion\n"
           "  (CT = 140 us, AVG = 1 in the configuration register for the fastest trip).\n"
           "- INA226 VBUS: max. 36 V (abs. 40 V). The supply goes up to 31 V; R25 limits the current if TVS D7 clamps.\n"
           "- VOUT (INA226 VBUS) is measured at the + terminal, after the cut-off: with the cut-off open it reads the load.",
           (50.8, 129.54))
    return s




def hoja_corte():
    s = Sheet("Corte", "corte.kicad_sch", 5, "Sheet 4 - Cut-off and hardware OCP",
              ("Positive: J5 -> shunt (sheet 3) -> J6. Negative cut by back-to-back Q1/Q2",
               "Hardware trip: INA226 ALERT AND GATE_EN -> discrete driver, no firmware",
               "No floating supply: MOS_S within 0.7 V of GND; gate referred to GND from +12V"),
              paper="A3")
    W = s.wire
    FASTON_FP = "WanptekWifiBridge:Faston_6.3mm_Xucheng_EST026"

    def faston(note):
        return {"Note": note + ". 6.3 mm Faston, 2 pins (drawing WI05-1-028 A3)", "MPN": "Xucheng EST026",
                "LCSC": "C52878"}

    # ================= positivo: J5 -> [shunt, hoja 3] -> VOUT -> J6
    s.text("POSITIVE: J5 -> [shunt, sheet 3] -> VOUT -> J6 (+ terminal). No relay (cost reduction 2026-11-18)", (20.32, 33.02), 1.5)
    s.add("Connector:Conn_01x01_Pin", "J5", "+ power board", (20.32, 63.5), nets={1: "PWR_IN"},
          ref_at=(12.7, 57.15), val_at=(12.7, 59.69), footprint=FASTON_FP, fields=faston("Positive from the power board"))
    s.add("Device:D_Zener", "D7", "SMBJ33A", (139.7, 66.04), rotd=270, nets={1: "VOUT", 2: "PGND"},
          footprint="Diode_SMD:D_SMB", fields={"Note": "33 V TVS on the + terminal"})
    s.add("Connector_Generic:Conn_01x01", "J6", "Faston -> + terminal", (160.02, 63.5), nets={1: "VOUT"},
          footprint=FASTON_FP, fields=faston("To the + terminal (red)"))

    # ================= negativo: J7 -> Q1 <-> Q2 (antiserie) -> J8
    s.text("NEGATIVE: J7 (power board negative = PGND) -> Q1 / Q2 back-to-back -> OUT_N -> J8 (- terminal)",
           (120.65, 73.66), 1.5)
    s.add("Connector:Conn_01x01_Pin", "J7", "- power board", (127.0, 88.9), nets={1: "PGND"},
          ref_at=(119.38, 82.55), val_at=(119.38, 85.09), footprint=FASTON_FP,
          fields=faston("Negative from the power board (supply ground)"))
    for ref, x, d in (("Q1", 152.4, "PGND"), ("Q2", 175.26, "OUT_N")):
        s.add("Transistor_FET:BSC026N08NS5", ref, "BSC034N06NS", (x, 88.9),
              nets={1: "~MOS_S", 2: "~MOS_S", 3: "~MOS_S", 4: "GATE", 5: d},
              footprint="Package_SON:Infineon_PG-TDSON-8_6.15x5.15mm",
              datasheet="https://www.infineon.com/dgdl/Infineon-BSC034N06NS-DS-v02_02-en.pdf",
              fields={"MPN": "Infineon BSC034N06NSATMA1 (60 V, 3,4 mOhm @10 V, VGS(th) 2,1-3,3 V, VGS +-20 V). "
                             "Antes BSC028N06NS (2,8 mOhm, 2,06 €): mismo encapsulado y umbral, 1,50 €",
                      "Note": "PG-TDSON-8: source on pads 1-3 -> joined with copper. ~0.35 W each at 10 A"})
    W(("Q1", 1), (154.94, 99.06), (165.1, 99.06), (177.8, 99.06), ("Q2", 1))
    W((165.1, 99.06), (165.1, 101.6)); s.label_at("MOS_S", (165.1, 101.6))
    s.add("Device:R", "R15", "100k", (190.5, 104.14), nets={1: "GATE", 2: "MOS_S"}, footprint=R0603,
          fields={"Note": "Gate-source: MOSFETs off when not driven. 100k against R13 4k7: VGS ~11.5 V"})
    s.add("Device:D_Zener", "D8", "SMBJ33A", (200.66, 91.44), rotd=270, nets={1: "OUT_N", 2: "PGND"},
          footprint="Diode_SMD:D_SMB",
          fields={"Note": "Recorta la sobretensión de OUT_N al cortar cargas inductivas y, en directa, limita OUT_N a "
                          "-0,7 V (evita que MOS_S baje y encienda los MOSFET)"})
    s.add("Connector_Generic:Conn_01x01", "J8", "Faston -> - terminal", (220.98, 88.9), nets={1: "OUT_N"},
          footprint=FASTON_FP, fields=faston("To the - terminal (black)"))
    s.add("Device:NetTie_2", "NT1", "PGND-GND", (127.0, 106.68), nets={1: "PGND", 2: "GND"},
          footprint="NetTie:NetTie-2_SMD_Pad2.0mm",
          fields={"Note": "Only joint between the power ground (10 A) and the signal ground: next to J7"})

    # ================= disparo por hardware: ALERT del INA226 AND GATE_EN (AND de diodo)
    s.text("HARDWARE TRIP: INA226 ALERT (SOL, latch) AND GATE_EN -> DRV_IN", (20.32, 124.46), 1.5)
    s.add("Device:R", "R17", "100k", (66.04, 152.4), nets={1: "GATE_EN", 2: "GND"}, footprint=R0603,
          fields={"Note": "Cut-off open while the ESP32 boots"})
    s.add("Device:R", "R18", "10k", (101.6, 152.4), nets={1: "GATE_EN", 2: "DRV_IN"}, footprint=R0603,
          fields={"Note": "Diode AND: a high GATE_EN only reaches the driver if INA_ALERT is high"})
    s.add("Device:D_Schottky", "D9", "B5819W", (134.62, 152.4), nets={1: "INA_ALERT", 2: "DRV_IN"},
          footprint="Diode_SMD:D_SOD-123",
          fields={"MPN": "B5819W (40 V, 1 A)", "Note": "ALERT (open-drain, active low) pulls DRV_IN to ~0.3 V"})

    # ================= driver de puerta discreto (sustituye al UCC27511A)
    s.text("DISCRETE DRIVER: Q4 inverts DRV_IN to 12 V; Q5 discharges the gate. Slow turn-on through R13, fast turn-off through R14",
           (172.72, 124.46), 1.5)
    s.add("Transistor_FET:BSS138", "Q4", "BSS138", (190.5, 152.4),
          nets={1: "DRV_IN", 2: "GND", 3: "DRV_N"}, footprint="Package_TO_SOT_SMD:SOT-23",
          fields={"MPN": "Diodes BSS138-7-F (50 V, VGS(th) 0,8-1,5 V, VGS +-20 V)",
                  "Note": "DRV_IN high (3.3 V) -> DRV_N low. With ALERT active DRV_IN ~0.3 V < VGS(th) min."})
    s.add("Device:R", "R16", "10k", (190.5, 137.16), nets={1: "VDD_DRV", 2: "DRV_N"}, footprint=R0603,
          fields={"Note": "DRV_N pull-up: with no ESP32 or with ALERT, Q5 is on and the gate is held at GND"})
    s.add("Transistor_FET:BSS138", "Q5", "BSS138", (226.06, 152.4),
          nets={1: "DRV_N", 2: "GND", 3: "GATE_DIS"}, footprint="Package_TO_SOT_SMD:SOT-23",
          fields={"MPN": "Diodes BSS138-7-F", "Note": "Discharges the Q1/Q2 gate (turn-off < 1 us)"})
    s.add("Device:R", "R13", "4k7", (241.3, 137.16), nets={1: "VDD_DRV", 2: "GATE"}, footprint=R0603,
          fields={"Note": "Slow turn-on (soft start, ~100 us) and idle current with Q5 on: 2.5 mA"})
    s.add("Device:R", "R14", "22", (241.3, 162.56), nets={1: "GATE_DIS", 2: "GATE"}, footprint=R0603,
          fields={"Note": "Turn-off ~0.2-0.5 us: limits L*di/dt in the wiring"})
    s.text("Driver supply: filtered +12V (10 ohm + 1 uF)", (172.72, 172.72), 1.27)
    s.add("Device:R", "R26", "10", (175.26, 185.42), nets={1: "+12V", 2: "VDD_DRV"}, footprint=R0603)
    s.add("Device:C", "C15", "1u/50V", (187.96, 185.42), nets={1: "VDD_DRV", 2: "GND"}, footprint=C0603)
    s.flag("VDD_DRV", (213.36, 180.34))

    s.text("Design notes\n"
           "- Cut-off on the NEGATIVE with back-to-back Q1/Q2 (blocks both ways). The supply is floating (measured: no\n"
           "  continuity black terminal - case/earth): no loop bypasses the cut-off. CAREFUL when programming over USB (GND to earth).\n"
           "- No relay (cost reduction 2026-11-18): if one MOSFET fails short, the other still blocks one direction; the\n"
           "  last-resort cut-off is turning the supply OFF over Modbus (setpoints to 0).\n"
           "- MOS_S stays within 0.7 V of PGND (Q1 body diode): the gate is driven relative to GND from +12V. D8 clamps OUT_N.\n"
           "- OCP: threshold in the INA226 Alert Limit register (SOL bit of Mask/Enable), LEN = 1 (latch), CNVR = 0.\n"
           "  Time ~ 1 conversion (140 us with AVG = 1). Re-arm: read Mask/Enable.\n"
           "- Diode AND: ALERT low -> DRV_IN ~0.3 V (< Q4 VGS(th) min. 0.8 V). ESP32 not booted: R17 -> cut-off open.\n"
           "- Driver: DRV_IN high -> Q4 on -> DRV_N low -> Q5 off -> R13 charges the gate (soft turn-on).\n"
           "  DRV_IN low -> Q4 off -> R16 pulls DRV_N to 12 V -> Q5 discharges the gate through R14 (fast turn-off).\n"
           "- VOUT (INA226) is measured relative to GND: with the output on, the - terminal sits ~35 mV higher at 10 A (2 x 1.7 mOhm)\n"
           "  -> compensate in firmware using the measured current.\n"
           "- PGND (10 A: J7, Q1, TVS) and GND (signal) only join at NT1, next to J7.",
           (20.32, 238.76))
    return s


def hoja_vsgdr():
    s = Sheet("Conector VSGDR", "vsgdr.kicad_sch", 6, "Sheet 5 - VSGDR header (MS51)",
              ("Link to the display board: MS51 UART1 (Modbus) + ICP (S, D, R)",
               "1 kOhm in series on every line: limits the current if one side is unpowered",
               "Pin V (the MS51's 3.3 V) NOT USED: the ESP32 runs from its own buck"))
    s.text("VSGDR HEADER (display board, MS51FB9AE)", (38.1, 60.96), 1.5)
    s.add("Connector:Conn_01x05_Pin", "J4", "VSGDR", (45.72, 88.9),
          nets={1: "NC", 2: "VSG_S", 3: "~GND", 4: "VSG_D", 5: "VSG_R"},
          footprint="Connector_PinSocket_2.54mm:PinSocket_1x05_P2.54mm_Vertical",
          ref_at=(38.1, 78.74), val_at=(38.1, 81.28),
          fields={"Note": "1 V (do not use) / 2 S = MS51 RX, ICP_CLK (P0.2) / 3 G = output negative / "
                          "4 D = MS51 TX, ICP_DAT (P1.6) / 5 R = nRESET (P2.0). 2.54 mm female strip that plugs onto the pins "
                          "of the display board (boards in parallel). Electrical connection only: fix the board with M3 + standoffs. "
                          "CAREFUL: check the pin order in the layout (mounting side)"})
    s.wire(("J4", 3), (63.5, 88.9)); s.power("GND", (63.5, 88.9), (1, 0))
    s.add("Device:R", "R8", "1k", (91.44, 88.9), nets={1: "VSG_S", 2: "MS_TX"}, footprint=R0603,
          fields={"Note": "ESP32 TX -> S (MS51 RX / ICP_CLK)"})
    s.add("Device:R", "R9", "1k", (114.3, 88.9), nets={1: "VSG_D", 2: "MS_RX"}, footprint=R0603,
          fields={"Note": "D (MS51 TX / ICP_DAT) -> ESP32 RX"})
    s.add("Device:R", "R10", "1k", (137.16, 88.9), nets={1: "VSG_R", 2: "MS_RST"}, footprint=R0603,
          fields={"Note": "ESP32 -> MS51 nRESET (ICP only; the GPIO is high-impedance when idle)"})
    s.text("MECHANICAL: 3.2 mm holes for nylon standoffs (stick-on or snap-in)", (38.1, 147.32), 1.5)
    for i, x in enumerate((50.8, 66.04, 81.28)):
        s.add("Mechanical:MountingHole", "H%d" % (i + 1), "Standoff", (x, 160.02), nets={},
              footprint="MountingHole:MountingHole_3.2mm_M3", in_bom=False)
    for i, (net, x) in enumerate((("VSG_S", 160.02), ("VSG_D", 175.26))):
        s.add("Connector:TestPoint", "TP%d" % (5 + i), "TP_" + net, (x, 83.82), nets={1: net},
              footprint="TestPoint:TestPoint_Pad_D1.5mm")
    s.text("Design notes\n"
           "- 3.3 V logic on both sides (V measured = 3.3 V). S has a pull-up on the display board.\n"
           "- G is tied to the supply's output negative: it's the same ground as this board's GND.\n"
           "- No TVS: it's a short internal link between two boards on the same ground; the 1 kOhm resistors limit\n"
           "  the current through the protection diodes to ~3 mA if one of the boards is off.\n"
           "- MS_RST is only used to reflash the MS51 over ICP; the firmware leaves it high-impedance.\n"
           "- TP5/TP6: for the logic analyser (Modbus frames).\n"
           "- J4 is only the electrical connection: the board must not hang from the 5 pins (power wires).",
           (38.1, 116.84))
    return s


def main():
    import schgen
    schgen.GLOBALS |= SCHGEN_GLOBALS
    sheets = [hoja_alimentacion(), hoja_esp32(), hoja_medida(), hoja_corte(), hoja_vsgdr()]
    for sh in sheets:
        print("escrito", sh.write())
    print("escrito", write_root(sheets))
    errs = verify(sheets)
    erc()
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
