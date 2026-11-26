"""BOM para comprar en distribuidores con almacén o envío con aranceles incluidos a la UE (TME y DigiKey).

Uso:  python bom_ue.py [--placas N] [--exacto]        (antes: gen_bom.py, que escribe BOM_detalle.csv)
Lee   WanptekWifiBridge/fabricacion/BOM_detalle.csv  y cambia cada código LCSC por una referencia de fabricante que
      venden TME / DigiKey (las marcas chinas de LCSC -UniOhm, FH, KT, DDY, HRO, Xucheng, Brightking- no están).
Escribe (en fabricacion/):
  BOM_TME.csv       -> "símbolo TME;cantidad;comentario" SIN cabecera, para Quick Buy / cargar lista de tme.eu
  BOM_DigiKey_todo.csv -> todo el BOM en DigiKey (un solo pedido)
  BOM_DigiKey.csv   -> "Manufacturer Part Number,Quantity,Customer Reference" para el BOM Manager de digikey.es
  BOM_UE_detalle.csv -> todo junto: tienda propuesta, referencias, alternativa y avisos
Cantidades: por placa x N; los pasivos pequeños se redondean a 10 (cuestan céntimos y se pierden al soldar).

Importado en TME por el usuario (2026-11-18): TME busca por SU símbolo, no por la referencia del fabricante; lo que
no encontró (Yageo RC0603, ESP32, UCC27511A, SMAJ15A, SSW-105, SRN4026, UWT1V) y el GRM21 (sin stock) van a DigiKey.
Comprobado en tme.eu el 2026-11-18 (antes de que TME limitara las consultas): stock en TME de CL31A106KBHNNNE,
CL10B104KB8NNNC, CL31A226KAHNNNE, CC0603KRX5R9BB105, SMBJ33A, MPZ2012S601AT000, B2B-XH-A y T9AS1D12-12; SIN stock en
TME: INA229AIDGSR, AP63203WU-7, BSC014N06NS, AO3400A -> van a DigiKey. El resto NO está verificado: el importador de
BOM de cada tienda dice al momento qué tiene; lo que falte se pasa a la otra tienda (misma referencia).
"""
import csv
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "WanptekWifiBridge", "fabricacion")

# código LCSC -> (tienda, referencia de fabricante, fabricante, alternativa, aviso)
#   "verificar" en el aviso = cambia la marca de una pieza con huella propia: comparar el plano antes de pedir.
UE = {
    "C970678":   ("DigiKey", "EEE-1VA470WP", "Panasonic", "EEE-FK1V470P (Panasonic, 6,3x5,8)", "47 uF 35 V 6,3x5,4 SMD"),
    "C13585":    ("DigiKey", "UMK316BBJ106ML-T", "Taiyo Yuden", "CL31A106KBHNNNE (Samsung, sin stock)", "10 uF 50 V X5R 1206"),
    "C1591":     ("DigiKey", "CC0603KRX7R9BB104", "Yageo", "CL10B104KB8NNNC (Samsung, sin stock)", "100 nF 50 V X7R 0603"),
    "C12891":    ("DigiKey", "TMK316BBJ226ML-T", "Taiyo Yuden", "CL31A226KAHNNNE (Samsung, sin stock)", "22 uF 25 V X5R 1206"),
    "C16133":    ("TME", "T491B107K006AT", "KEMET", "TAJB107K006RNJ (AVX, DigiKey)", "tántalo caja B 3528"),
    "C128624":   ("DigiKey", "C1608X5R1H105M080AB", "TDK", "CC0603KRX5R9BB105 (Yageo)", "1 uF 50 V X5R 0603"),
    "C53987":    ("DigiKey", "CL10B472KB8NNNC", "Samsung", "", "4,7 nF 50 V X7R 0603"),
    "C86819":    ("DigiKey", "SMAJ15A-E3/61", "Vishay", "SMAJ15A-13-F (Diodes, sin stock)", "TVS 15 V unidireccional SMA"),
    "C8598":     ("DigiKey", "1N5819HW-7-F", "Diodes Inc.", "MBR0540T1G (onsemi, 0,5 A, SOD-123)",
                  "Schottky 40 V 1 A SOD-123"),
    "C2286":     ("DigiKey", "LTST-C191KRKT", "Lite-On", "KPT-1608SURCK (Kingbright)", "LED rojo 0603"),
    "C2290":     ("TME", "LTW-C191TS5", "Lite-On", "cualquier LED blanco 0603", "LED blanco 0603"),
    "C10219":    ("DigiKey", "SMBJ33A-E3/52", "Vishay", "SMBJ33A (Bourns)", "TVS 33 V unidireccional SMB"),
    "C20997":    ("DigiKey", "1812L075/33DR", "Littelfuse", "", "PTC 0,75 A hold 33 V 1812"),
    "C21519":    ("DigiKey", "MPZ2012S601ATD25", "TDK", "", "la misma MPZ2012S601A en otro embalaje"),
    "C158012":   ("DigiKey", "B2B-XH-A", "JST", "B2B-XH-A(LF)(SN)", ""),
    "C165948":   ("DigiKey", "USB4105-GF-A", "GCT", "HRO TYPE-C-31-M-12 (solo LCSC)",
                  "huella propia válida para HRO y GCT (gen_fp.py: pads alargados, ranuras traseras 0,6x1,4)"),
    "C50950":    ("DigiKey", "SSW-105-01-T-S", "Samtec", "cualquier tira hembra 1x5 2,54 mm vertical",
                  "conector VSGDR, huella estándar PinSocket 1x05"),
    "C52878":    ("DigiKey", "63824-1", "TE Connectivity", "",
                  "plano TE C-63824 rev. S2: patas 1,14-1,27 x 0,77-0,83 a 5,08 mm, 3,81 bajo placa de 1,57: entran "
                  "en las ranuras 2,0x1,2 a 5,05 mm de la huella EST026"),
    "C1524541":  ("TME", "T9AS1D12-12", "TE Connectivity", "", ""),
    "C148250":   ("DigiKey", "BSC028N06NSATMA1", "Infineon", "BSC014N06NSATMA1 (1,45 mOhm, 3 €)",
                  "2,8 mOhm; mismo encapsulado PG-TDSON-8 y mismo umbral de puerta"),
    "C20917":    ("DigiKey", "DMG3404L-7", "Diodes Inc.", "AO3400A (Alpha & Omega)",
                  "mismo patillaje SOT-23; Rds(on) especificada a 2,5 V de puerta"),
    "C2076167":  ("DigiKey", "CSS4J-4026K-2L00F", "Bourns", "", "shunt 2 mOhm 4 terminales; no aparece en TME"),
    "C21190":    ("DigiKey", "RC0603FR-071KL", "Yageo", "", ""),
    "C25804":    ("DigiKey", "RMCF0603FT10K0", "Stackpole", "RC0603FR-0710KL (Yageo, stock bajo)", ""),
    "C22775":    ("DigiKey", "RMCF0603FT100R", "Stackpole", "RC0603FR-07100RL (Yageo, sin stock)", ""),
    "C23186":    ("DigiKey", "RC0603FR-075K1L", "Yageo", "", ""),
    "C22935":    ("DigiKey", "RC0603FR-071ML", "Yageo", "", ""),
    "C23179":    ("DigiKey", "RC0603FR-07470RL", "Yageo", "", ""),
    "C23345":    ("DigiKey", "RMCF0603FT22R0", "Stackpole", "RC0603FR-0722RL (Yageo, sin stock)", ""),
    "C25803":    ("DigiKey", "RMCF0603FT100K", "Stackpole", "RC0603FR-07100KL (Yageo, sin stock)", ""),
    "C22859":    ("DigiKey", "RMCF0603FT10R0", "Stackpole", "RC0603FR-0710RL (Yageo, sin stock)", ""),
    "C318884":   ("TME", "TL3342F160QG", "E-Switch", "", "el original del que copia el TS-1187A; la huella es TL3342"),
    "C2980297":  ("DigiKey", "ESP32-S3-WROOM-1U-N8", "Espressif", "", ""),
    "C7519":     ("TME", "USBLC6-2SC6", "STMicroelectronics", "", "en DigiKey: elegir STMicroelectronics, cinta cortada (CT)"),
    "C2846803":  ("Mouser", "INA229AIDGSR", "Texas Instruments", "INA239AIDGSR (pin a pin, 16 bits; sí hay en DigiKey)", "sin stock en DigiKey, TME ni LCSC el 2026-11-18: comprar aparte (decisión del usuario: mantener INA229)"),
    "C2676982":  ("DigiKey", "UCC27511ADBVT", "Texas Instruments", "UCC27511ADBVR (bobina grande, sin stock)", "mismo chip"),
    "C296720":   ("DigiKey", "CL21A226KOQNNNE", "Samsung", "", "22 uF 16 V X5R 0805 (C9, en 3V3)"),
    "C5159670":  ("DigiKey", "SRN4026-4R7M", "Bourns", "SFE4030A-4R7M-F-HF (DDY, solo LCSC)", "4,7 uH, Isat 1,4 A (-30 %), 48 mOhm; pico ~1,1 A a 500 kHz. Terminales 1,35x3,6 (Bourns): caben en los pads 1,4x3,5 a +-1,4 mm de la huella SFE4030A"),
    "C2158012":  ("DigiKey", "AP63300WU-7", "Diodes Inc.", "AP63301WU-7 (PWM forzado, sin stock el 2026-11-18)", "ajustable con divisor R27/R28/C17 (tabla 1, igual que el AP63301)"),
    "C23266":    ("DigiKey", "RMCF0603FT93K1", "Stackpole", "", "93,1k 1 % (R27, divisor FB)"),
    "C137745":   ("DigiKey", "RC0603FR-0730K1L", "Yageo", "", "30,1k 1 % (R28, divisor FB)"),
    "C107053":   ("DigiKey", "C0603C560J5GACTU", "KEMET", "CC0603JRNPO9BN560 (Yageo)", "56 pF C0G (C17, divisor FB)"),
    # ---- abaratado 2026-11-18 (todo en DigiKey)
    "C49851":    ("DigiKey", "INA226AIDGSR", "Texas Instruments", "", "I2C, 16 bits, VSSOP-10 (sustituye al INA229)"),
    "C840614":   ("DigiKey", "CRE2512-FZ-R002E-3", "Bourns", "", "shunt 2512 2 mOhm 3 W +-50 ppm; huella propia con tomas Kelvin"),
    "C534325":   ("DigiKey", "BSC034N06NSATMA1", "Infineon", "BSC028N06NSATMA1 (2,8 mOhm, 2,06 €)",
                  "3,4 mOhm; mismo PG-TDSON-8 y mismo umbral de puerta"),
    "C78284":    ("DigiKey", "BSS138-7-F", "Diodes Inc.", "BSS138LT1G (onsemi)", "driver de puerta discreto (Q4, Q5)"),
    "C23162":    ("DigiKey", "RC0603FR-074K7L", "Yageo", "", "4,7k 1 %"),
}
# símbolo propio de TME cuando no coincide con la referencia del fabricante (el importador de TME busca por símbolo)
TME_SYM = {"SMBJ33A-13-F": "SMBJ33A-LF", "B2B-XH-A(LF)(SN)": "B2B-XH-A"}

# ---- versión TME (rama `tme`, 2026-11-19): piezas de DigiKey que TME no tiene o no tiene en stock -> equivalente que
# SÍ hay en tme.eu (comprobado en la web ese día). Todas caben en la huella actual: la placa no cambia, solo el BOM.
# código LCSC -> (referencia de fabricante, fabricante, aviso)
TME_ALT = {
    "C13585":   ("GRM31CR61H106KA12L", "Murata", "10 uF 50 V X5R 1206 (UMK316 sin stock en TME)"),
    "C128624":  ("CL10A105KB8NNNC", "Samsung", "1 uF 50 V X5R 0603 (C1608X5R1H105 no está en TME)"),
    "C50950":   ("DS1023-1*5S21", "Connfly", "tira hembra 1x5 2,54 mm recta THT (SSW-105-01-T-S no está en TME)"),
    "C5159670": ("DJNR4018-4R7-S", "Dio/DJ", "4,7 uH 4x4x1,8, Isat 2 A, 70 mOhm (SRN4026 sin stock). Datasheet FerroCore DJNR4018-S: land "
                 "1,2x3,7 a 2,8 mm entre centros = la huella (1,4x3,5 a +-1,4): vale sin cambios"),
    "C534325":  ("BSC028N06NSATMA1", "Infineon", "2,8 mOhm, mismo PG-TDSON-8 y umbral (BSC034N06NS sin stock en TME)"),
    "C840614":  ("MSMA2512R0020FGM", "-", "shunt metal strip 2512 2 mOhm 3 W 1 % (CRE2512 sin stock en TME). "
                 "Eaton ELX1179 (06/2022), 0,5-3 mOhm: pads A 4,0 x B 3,1, separación L 1,3 = huella CRE2512; "
                 "terminales C 2,2; toma Kelvin en la esquina interior del pad, como la huella"),
    "C25804":   ("RC0603FR-0710KL", "Yageo", ""),
    "C23345":   ("RC0603FR-0722RL", "Yageo", ""),
    "C25803":   ("RC0603FR-07100KL", "Yageo", ""),
    "C22859":   ("RC0603FR-0710RL", "Yageo", ""),
    "C23266":   ("ERA3AEB9312V", "Panasonic", "93,1k 0,1 % lámina delgada (no hay 93k1 1 % en stock en TME)"),
    "C23162":   ("CRCW06034K70FKEA", "Vishay", "4,7k 1 % (RC0603FR-074K7L sin stock en TME)"),
    "C2158012": ("AP63200WU-7", "Diodes Inc.", "misma familia que el AP63300: TSOT-26 con el mismo patillaje, FB 0,8 V, "
                 "500 kHz, 2 A (de sobra: pico ~0,6 A); el divisor R27/R28 no cambia (AP63300 sin stock en TME)"),
}
# referencia de fabricante -> (símbolo TME, múltiplo/mínimo de venta) cuando no coincide o no es 1
TME_PEDIDO = {
    "EEE-1VA470WP": ("EEE1VA470WP", 1), "C0603C560J5GACTU": ("C0603C560J5GAC", 1),
    "DS1023-1*5S21": ("ZL262-5SG", 10), "CL21A226KOQNNNE": ("CL21A226KOQNNNE", 10),
    "DJNR4018-4R7-S": ("DJNR4018-4R7-S", 10), "ESP32-S3-WROOM-1U-N8": ("ESP32S3-WRM1U-8", 1),
    "RC0603FR-071KL": ("RC0603FR-071K", 1), "RC0603FR-0710KL": ("RC0603FR-0710K", 1),
    "RC0603FR-071ML": ("RC0603FR-071M", 1), "RC0603FR-07100KL": ("RC0603FR-07100K", 1),
    "RC0603FR-0710RL": ("RC0603FR-0710R", 1),
}


def main():
    placas = int(sys.argv[sys.argv.index("--placas") + 1]) if "--placas" in sys.argv else 1
    exacto = "--exacto" in sys.argv
    if "--tme" in sys.argv:
        return main_tme(placas, exacto)
    filas = list(csv.DictReader(open(os.path.join(OUT, "BOM_detalle.csv"), encoding="utf-8")))
    out, faltan = [], []
    for f in filas:
        code = f["LCSC Part #"]
        if code not in UE:
            faltan.append(code or f["Designator"])
            continue
        tienda, mpn, fab, alt, aviso = UE[code]
        n = int(f["Cantidad"]) * placas
        if exacto:
            pass                                            # --exacto: cantidad justa por placa, sin repuestos
        elif f["Footprint"].endswith("0603_1608Metric") and f["Footprint"].startswith(("R_", "C_")):
            n = max(10, int(math.ceil(n * 1.2)))          # pasivos 0603: mínimo 10 (céntimos) y un 20 % de repuesto
        elif f["Footprint"].startswith(("C_", "D_", "LED_", "SOT-23", "TSSOP", "L_0805")):
            n = n + 1 if n < 10 else n                      # uno de repuesto
        out.append(dict(tienda=tienda, mpn=mpn, fab=fab, n=n, val=f["Comment"], refs=f["Designator"],
                        fp=f["Footprint"], lcsc=code, alt=alt, aviso=aviso))
    if faltan:
        print("AVISO: sin equivalencia para la UE (añadir a UE en bom_ue.py):", ", ".join(faltan))
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "BOM_TME.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter=";")
        for o in out:                                   # sin cabecera: el importador de TME la lee como un producto
            if o["tienda"] == "TME":
                w.writerow([TME_SYM.get(o["mpn"], o["mpn"]), o["n"], "%s %s" % (o["refs"].replace(",", " "), o["val"].split(" / ")[0])])
    with open(os.path.join(OUT, "BOM_DigiKey.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["Manufacturer Part Number", "Quantity", "Customer Reference"])
        for o in out:
            if o["tienda"] == "DigiKey":
                w.writerow([o["mpn"], o["n"], o["refs"].replace(",", " ")])
    with open(os.path.join(OUT, "BOM_DigiKey_todo.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)                              # opción de un solo pedido (envío gratis y aranceles incluidos)
        w.writerow(["Manufacturer Part Number", "Quantity", "Customer Reference"])
        for o in out:
            if o["tienda"] in ("DigiKey", "TME"):
                w.writerow([o["mpn"], o["n"], o["refs"].replace(",", " ")])
    with open(os.path.join(OUT, "BOM_UE_detalle.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["Tienda", "Referencia fabricante", "Fabricante", "Cantidad", "Valor", "Designator", "Footprint",
                    "LCSC original", "Alternativa", "Aviso"])
        for o in out:
            w.writerow([o["tienda"], o["mpn"], o["fab"], o["n"], o["val"], o["refs"], o["fp"], o["lcsc"], o["alt"],
                        o["aviso"]])
    for o in out:
        if o["tienda"] not in ("DigiKey", "TME"):
            print("APARTE (%s): %s x%d %s" % (o["tienda"], o["mpn"], o["n"], o["refs"]))
    for t in ("TME", "DigiKey"):
        sel = [o for o in out if o["tienda"] == t]
        print("%s: %d líneas" % (t, len(sel)))
        for o in sel:
            print("   %-22s x%-3d %-22s %s" % (o["mpn"], o["n"], o["refs"][:22], o["aviso"]))
    print("escrito:", os.path.abspath(OUT))


def main_tme(placas, exacto):
    """Todo el BOM en TME: BOM_TME_todo.csv ("símbolo;cantidad;comentario", sin cabecera, para cargar la lista en
    el carrito de tme.eu) y BOM_TME_detalle.csv. Cantidad redondeada al mínimo/múltiplo de venta de TME."""
    filas = list(csv.DictReader(open(os.path.join(OUT, "BOM_detalle.csv"), encoding="utf-8")))
    out, faltan = [], []
    for f in filas:
        code = f["LCSC Part #"]
        if code in TME_ALT:
            mpn, fab, aviso = TME_ALT[code]
        elif code in UE:
            _, mpn, fab, _, aviso = UE[code]
        else:
            faltan.append(code or f["Designator"])
            continue
        n = int(f["Cantidad"]) * placas
        if not exacto and f["Footprint"].startswith(("R_", "C_")) and f["Footprint"].endswith("0603_1608Metric"):
            n = max(10, int(math.ceil(n * 1.2)))
        sym, mult = TME_PEDIDO.get(mpn, (mpn, 1))
        n = int(math.ceil(n / mult)) * mult
        out.append(dict(sym=sym, mpn=mpn, fab=fab, n=n, val=f["Comment"], refs=f["Designator"], fp=f["Footprint"],
                        lcsc=code, aviso=aviso, cambio=code in TME_ALT))
    if faltan:
        print("AVISO: sin equivalencia (añadir a UE o TME_ALT):", ", ".join(faltan))
    with open(os.path.join(OUT, "BOM_TME_todo.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter=";")
        for o in out:
            w.writerow([o["sym"], o["n"], "%s %s" % (o["refs"].replace(",", " "), o["val"].split(" / ")[0])])
    with open(os.path.join(OUT, "BOM_TME_detalle.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["Símbolo TME", "Referencia fabricante", "Fabricante", "Cantidad", "Valor", "Designator",
                    "Footprint", "LCSC original", "Cambiada respecto a DigiKey", "Aviso"])
        for o in out:
            w.writerow([o["sym"], o["mpn"], o["fab"], o["n"], o["val"], o["refs"], o["fp"], o["lcsc"],
                        "sí" if o["cambio"] else "", o["aviso"]])
    print("TME: %d líneas (%d cambiadas respecto a DigiKey)" % (len(out), sum(o["cambio"] for o in out)))
    for o in out:
        print("   %s %-22s x%-3d %-22s %s" % ("*" if o["cambio"] else " ", o["sym"], o["n"], o["refs"][:22],
                                             o["aviso"][:70]))
    print("escrito:", os.path.abspath(OUT))


if __name__ == "__main__":
    main()
