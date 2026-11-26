"""Genera la librería de símbolos propia del proyecto: WanptekWifiBridge.kicad_sym

Pinouts verificados contra los datasheets (2026-11-13):
  INA301  TI SBOS713A, DGK (VSSOP-8): 1 VS, 2 OUT, 3 LIMIT, 4 GND, 5 RESET, 6 ALERT, 7 IN-, 8 IN+
  UCC5304 TI SLUSDV5B, DWV (SOIC-8 5,85x7,5): 1 IN, 2/3 VCCI, 4 GND, 5/6 VSS, 7 OUT, 8 VDD
  MEJ1S1212SC Murata KDC_MEJ1_F01, SIP-7 (solo 1, 2, 5, 7 montados): 1 +Vin, 2 -Vin, 5 -Vout, 7 +Vout

Uso:  python gen_lib.py   (escribe ../WanptekWifiBridge/WanptekWifiBridge.kicad_sym)
"""
import os
from sexp import Q, dump

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "WanptekWifiBridge", "WanptekWifiBridge.kicad_sym")


def font(size=1.27):
    return ["effects", ["font", ["size", size, size]]]


def prop(key, val, at=(0, 0), hide=True):
    p = ["property", Q(key), Q(val), ["at", at[0], at[1], 0],
         ["show_name", "no"], ["do_not_autoplace", "no"]]
    if hide:
        p.append(["hide", "yes"])
    p.append(font())
    return p


def pin(etype, x, y, ang, name, num, length=2.54):
    return ["pin", etype, "line", ["at", x, y, ang], ["length", length],
            ["name", Q(name), font()], ["number", Q(num), font()]]


def rect(x1, y1, x2, y2):
    return ["rectangle", ["start", x1, y1], ["end", x2, y2],
            ["stroke", ["width", 0.254], ["type", "default"]], ["fill", ["type", "background"]]]


def dashed(x1, y1, x2, y2):
    return ["polyline", ["pts", ["xy", x1, y1], ["xy", x2, y2]],
            ["stroke", ["width", 0.254], ["type", "dash"]], ["fill", ["type", "none"]]]


def symbol(name, ref, value, footprint, datasheet, descr, keywords, fp_filter, top, body, pins):
    s = ["symbol", Q(name),
         ["exclude_from_sim", "no"], ["in_bom", "yes"], ["on_board", "yes"],
         ["in_pos_files", "yes"], ["duplicate_pin_numbers_are_jumpers", "no"],
         prop("Reference", ref, (-7.62, top + 1.27), hide=False),
         prop("Value", value, (2.54, top + 1.27), hide=False),
         prop("Footprint", footprint),
         prop("Datasheet", datasheet),
         prop("Description", descr),
         prop("ki_keywords", keywords),
         prop("ki_fp_filters", fp_filter),
         ["symbol", Q(name + "_0_1")] + body,
         ["symbol", Q(name + "_1_1")] + pins]
    return s


def ina301():
    return symbol(
        "INA301", "U", "INA301A3",
        "Package_SO:VSSOP-8_3x3mm_P0.65mm",
        "https://www.ti.com/lit/ds/symlink/ina301.pdf",
        "Amplificador de corriente 0-36 V con comparador de sobrecorriente rapido (<1 us), "
        "salida ALERT open-drain con latch. A1=20 V/V, A2=50 V/V, A3=100 V/V. VSSOP-8 (DGK)",
        "current sense comparator overcurrent alert latch high-side",
        "VSSOP*3x3mm*P0.65mm*",
        7.62,
        [rect(-7.62, 7.62, 7.62, -7.62)],
        [pin("power_in", 0, 10.16, 270, "VS", "1"),
         pin("output", 10.16, 2.54, 180, "OUT", "2"),
         pin("input", -10.16, -2.54, 0, "LIMIT", "3"),
         pin("power_in", 0, -10.16, 90, "GND", "4"),
         pin("input", -10.16, -5.08, 0, "RESET", "5"),
         pin("open_collector", 10.16, -2.54, 180, "~{ALERT}", "6"),
         pin("input", -10.16, 2.54, 0, "IN-", "7"),
         pin("input", -10.16, 5.08, 0, "IN+", "8")])


def ucc5304():
    return symbol(
        "UCC5304", "U", "UCC5304",
        "Package_SO:SOIC-8_7.5x5.85mm_P1.27mm",
        "https://www.ti.com/lit/ds/symlink/ucc5304.pdf",
        "Driver de puerta aislado de un canal, 4 A/6 A, VCCI 3-5,5 V, VDD 6-18 V (UVLO 5 V), "
        "IN con pull-down interno. SOIC-8 ancho (DWV)",
        "isolated gate driver MOSFET IGBT single channel",
        "SOIC*7.5x5.85mm*P1.27mm*",
        7.62,
        [rect(-7.62, 7.62, 7.62, -7.62), dashed(0, 7.62, 0, -7.62)],
        [pin("input", -10.16, -2.54, 0, "IN", "1"),
         pin("power_in", -10.16, 5.08, 0, "VCCI", "2"),
         pin("power_in", -10.16, 2.54, 0, "VCCI", "3"),
         pin("power_in", -10.16, -5.08, 0, "GND", "4"),
         pin("power_in", 10.16, -5.08, 180, "VSS", "5"),
         pin("power_in", 10.16, -2.54, 180, "VSS", "6"),
         pin("output", 10.16, 2.54, 180, "OUT", "7"),
         pin("power_in", 10.16, 5.08, 180, "VDD", "8")])


def mej1():
    return symbol(
        "MEJ1S1212SC", "PS", "MEJ1S1212SC",
        "Converter_DCDC:Converter_DCDC_muRata_MEJ1SxxxxSC_THT",
        "https://power.murata.com/data/power/ncl/kdc_mej1.pdf",
        "Convertidor DC/DC aislado 1 W, 12 V -> 12 V/83 mA, 5,2 kVDC, NO regulado "
        "(carga minima 10 %; por debajo del 5 % la salida puede llegar al doble). SIP-7",
        "isolated DC-DC converter 1W unregulated",
        "Converter*DCDC*muRata*MEJ1S*",
        5.08,
        [rect(-7.62, 5.08, 7.62, -5.08), dashed(0, 5.08, 0, -5.08)],
        [pin("power_in", -10.16, 2.54, 0, "+VIN", "1"),
         pin("power_in", -10.16, -2.54, 0, "-VIN", "2"),
         pin("passive", 10.16, -2.54, 180, "-VOUT", "5"),
         pin("power_out", 10.16, 2.54, 180, "+VOUT", "7")])


def main():
    lib = ["kicad_symbol_lib", ["version", 20251024], ["generator", Q("kicad_symbol_editor")],
           ["generator_version", Q("10.0")], ina301(), mej1(), ucc5304()]
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write(dump(lib) + "\n")
    print("escrito", os.path.normpath(OUT))


if __name__ == "__main__":
    main()
