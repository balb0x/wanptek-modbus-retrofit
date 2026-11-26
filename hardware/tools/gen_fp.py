"""Genera las huellas propias del proyecto en WanptekWifiBridge.pretty.

Cada huella se dibuja a partir de las cotas del plano del fabricante (referenciado en 'descr').
Uso:  python gen_fp.py
"""
import os

from sexp import Q, dump

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, "..", "WanptekWifiBridge", "WanptekWifiBridge.pretty")


def _stroke(w):
    return ["stroke", ["width", w], ["type", "solid"]]


def _font(size=1.0, th=0.15):
    return ["effects", ["font", ["size", size, size], ["thickness", th]]]


def rect(layer, x1, y1, x2, y2, w):
    return ["fp_rect", ["start", x1, y1], ["end", x2, y2], _stroke(w), ["fill", "no"], ["layer", Q(layer)]]


def line(layer, x1, y1, x2, y2, w):
    return ["fp_line", ["start", x1, y1], ["end", x2, y2], _stroke(w), ["layer", Q(layer)]]


def tht_pad(num, x, y, size, drill, shape="circle"):
    dr = ["drill", "oval", drill[0], drill[1]] if isinstance(drill, tuple) else ["drill", drill]
    return ["pad", Q(num), "thru_hole", shape, ["at", x, y], ["size", size[0], size[1]], dr,
            ["layers", Q("*.Cu"), Q("*.Mask")], ["remove_unused_layers", "no"]]


def model(path, offset=(0, 0, 0), rotate=(0, 0, 0)):
    return ["model", Q(path), ["offset", ["xyz", *offset]], ["scale", ["xyz", 1, 1, 1]], ["rotate", ["xyz", *rotate]]]


def footprint(name, descr, tags, ref_y, val_y, items, attr="through_hole", model3d=None):
    fp = ["footprint", Q(name), ["version", 20260206], ["generator", Q("pcbnew")], ["generator_version", Q("10.0")],
          ["layer", Q("F.Cu")], ["descr", Q(descr)], ["tags", Q(tags)],
          ["property", Q("Reference"), Q("REF**"), ["at", 0, ref_y, 0], ["layer", Q("F.SilkS")], _font()],
          ["property", Q("Value"), Q(name), ["at", 0, val_y, 0], ["layer", Q("F.Fab")], _font()],
          ["attr", attr], ["duplicate_pad_numbers_are_jumpers", "no"]] + items + \
         [["fp_text", "user", Q("${REFERENCE}"), ["at", 0, 0, 0], ["layer", Q("F.Fab")], _font(0.8, 0.12)]] +          ([model3d] if model3d else [])
    os.makedirs(LIB, exist_ok=True)
    path = os.path.join(LIB, name + ".kicad_mod")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(dump(fp) + "\n")
    print("escrito", os.path.normpath(path))


def faston_est026():
    """Xucheng EST026 (LCSC C52878), Faston 6,3 mm de dos patillas para PCB.

    Plano WI05-1-028 rev. A3 (2025-12-25):
      - patillas 1,25 +-0,05 x 0,8 mm; 6,3 +-0,1 mm de borde exterior a borde exterior -> 5,05 mm entre centros
      - patillas de 3,9 +-0,2 mm bajo el hombro (válido para PCB de 1,6 mm); hombro 8 +-0,3 mm; fondo total 2,6 mm
    Taladro OVALADO 2,0 x 1,2 mm (eje largo en el plano de la lengüeta): patilla 1,25 x 0,8 con lengüetas de
    retención de 1,62 mm. Contrastado con la huella de EasyEDA de C52878 (mismo ovalado, 5,08 mm entre centros;
    aquí se mantienen los 5,05 mm del plano). Ambas patillas = pad 1.
    """
    p = 5.05 / 2
    items = [tht_pad("1", -p, 0, (3.4, 2.8), (2.0, 1.2), "oval"), tht_pad("1", p, 0, (3.4, 2.8), (2.0, 1.2), "oval"),
             rect("F.Fab", -4.0, -1.3, 4.0, 1.3, 0.1),          # hombro 8 mm x fondo 2,6 mm
             rect("F.Fab", -3.125, -0.4, 3.125, 0.4, 0.1),      # lengüeta 6,25 x 0,8 mm
             rect("F.SilkS", -4.45, -2.0, 4.45, 2.0, 0.12),
             rect("F.CrtYd", -4.75, -2.25, 4.75, 2.25, 0.05)]
    footprint("Faston_6.3mm_Xucheng_EST026", "Faston 6,3 mm macho para PCB, 2 patillas, Xucheng EST026 (LCSC C52878); "
              "plano WI05-1-028 A3: patillas 1,25x0,8 mm a 5,05 mm entre centros, taladro ovalado 2,0x1,2; PCB 1,6 mm. "
              "https://datasheet.lcsc.com/datasheet/pdf/f1a637f1cab3f873d333a28560299da8.pdf",
              "faston tab 6.3 6.35 quick connect blade", -3.2, 3.2, items,
              model3d=model("${KIPRJMOD}/3d/CONN-TH_L6.3-W0.8-EST026.step"))   # EasyEDA C52878, alineado


def poly(layer, pts, w):
    return [line(layer, a[0], a[1], b[0], b[1], w) for a, b in zip(pts, pts[1:] + pts[:1])]


def relay_832a_1a():
    """Song Chuan 832A-1A (SPNO, terminales de PCB). Vale también para TE T9AS1Dxx-xx (montaje código 1):
    su "PCB layout" (datasheet T9A rev. 0426, pág. 3) da NO (0; 7,62), COM (17,78; 10,16), bobina (3,81 y 13,97; 22,86),
    taladros Ø2,06 / Ø1,09 y cuerpo en T 27,43 x 32,51 x 20,4 mm -> mismo taladrado.

    Datasheet serie 832 (págs. 168 y 170): 'PC Board Layout 832A, BOTTOM VIEW' y 'Outline Dimensions 832A'.
    Vista inferior, origen en el agujero NC (no montado en la versión 1A):
      NO (0; 7,6)  COM (17,8; 10,14)  contactos Ø2,1 mm  |  bobina (3,8; 22,8) y (14; 22,8) Ø1,1 mm
      Cuerpo en T: parte ancha 27,5 x 17,6 mm desde (-4,8; -2,5); parte estrecha 20 mm, total 32,2 mm; alto 20,4 mm.
    La huella es vista SUPERIOR: se refleja X.
    Pads: 13 = COM, 14 = NO, A1/A2 = bobina (sin polaridad), como el símbolo Relay:Relay_SPST-NO.
    """
    m = lambda x: -x                                          # vista inferior -> superior
    items = [tht_pad("14", m(0.0), 7.6, (4.0, 4.0), 2.1, "rect"),
             tht_pad("13", m(17.8), 10.14, (4.0, 4.0), 2.1),
             tht_pad("A1", m(3.8), 22.8, (2.0, 2.0), 1.1),
             tht_pad("A2", m(14.0), 22.8, (2.0, 2.0), 1.1)]
    body = [(-4.8, -2.5), (22.7, -2.5), (22.7, 15.1), (20.0, 15.1), (20.0, 29.7), (0.0, 29.7), (0.0, 15.1),
            (-4.8, 15.1)]
    def grow(pts, d):
        cx = sum(p[0] for p in pts) / len(pts)
        out = []
        for x, y in pts:          # polígono ortogonal: desplaza cada vértice hacia fuera
            dx = d if x > (min(p[0] for p in pts) + max(p[0] for p in pts)) / 2 else -d
            dy = d if y > 6 else -d
            out.append((round(m(x) - dx, 3), round(y + dy, 3)))
        return out
    fab = [(m(x), y) for x, y in body]
    items += poly("F.Fab", fab, 0.1)
    items += poly("F.SilkS", grow(body, 0.15), 0.12)
    items += poly("F.CrtYd", grow(body, 0.5), 0.05)
    footprint("Relay_SPST-NO_SongChuan_832A-1A", "Relé de potencia Song Chuan 832A-1A / TE T9AS1D12 (SPNO), 20 A 30 VDC / 30 A 240 VAC; "
              "27,5 x 32,2 x 20,4 mm. Taladrado del datasheet serie 832 (PC Board Layout 832A, reflejado a vista "
              "superior). https://www.electrokit.com/upload/product/41004/41004360/832.pdf",
              "relay SPST NO power 30A Song Chuan 832A TE T9A", -4.5, 31.5, items,
              model3d=model("${KIPRJMOD}/3d/Relay_SongChuan_832A-1A.wrl"))   # bloque de gen_wrl.py


def smd_pad(num, x, y, size):
    return ["pad", Q(num), "smd", "rect", ["at", x, y], ["size", size[0], size[1]],
            ["layers", Q("F.Cu"), Q("F.Paste"), Q("F.Mask")]]


def inductor_sfe4030a():
    """DDY SFE4030A (4,0 x 4,0 x 3,0 mm), p. ej. SFE4030A-3R9M-F-HF (LCSC C22464072).

    Datasheet DDY rev. A 2023-05-05, 'Recommended Land Pattern': a = 1,4 (separación), b = 1,4 (ancho de pad),
    c = 3,5 (largo) -> pads 1,4 x 3,5 mm con centros a +-1,4 mm. Coincide con la huella de EasyEDA de C22464072.
    """
    items = [smd_pad("1", -1.4, 0, (1.4, 3.5)), smd_pad("2", 1.4, 0, (1.4, 3.5)),
             rect("F.Fab", -2.0, -2.0, 2.0, 2.0, 0.1),
             line("F.SilkS", -2.15, -2.15, 2.15, -2.15, 0.12), line("F.SilkS", -2.15, 2.15, 2.15, 2.15, 0.12),
             rect("F.CrtYd", -2.45, -2.45, 2.45, 2.45, 0.05)]
    footprint("L_DDY_SFE4030A", "Bobina de potencia DDY SFE4030A, 4,0x4,0x3,0 mm; patrón de pads del datasheet DDY "
                   "(1,4x3,5 mm, centros a +-1,4 mm). https://datasheet.lcsc.com/datasheet/pdf/a9a867d5a3ad5f8fcecf9d3c0a773f0c.pdf",
                   "inductor power shielded 4030 DDY SFE4030A", -3.2, 3.2, items, attr="smd",
                   model3d=model("${KIPRJMOD}/3d/L_DDY_SFE4030A.wrl"))


def shunt_cre2512_kelvin():
    """Bourns CRE2512-FZ-R002E-3 (2512, 2 mOhm, 3 W, +-50 ppm) con tomas Kelvin (4 pads para el símbolo R_Shunt).

    Datasheet Bourns CRE2512 rev. 06/25, 'Recommended Solder Pad Layout' para R001-R004: A = 4,0 (alto del pad),
    B = 3,1 (ancho del pad), L = 1,3 (separación entre pads) -> pads de potencia 3,1 x 4,0 con centros a +-2,2 mm.
    Cuerpo 6,4 x 3,2 mm, terminales C = 2,0 mm. La toma de sentido sale de la esquina INTERIOR de cada pad (dibujo
    'SENSING TRACE' del datasheet): pads 2/3 de 0,5 x 0,5 solo en cobre, justo debajo de esa esquina y unidos al pad
    de potencia con un puente de cobre de la propia huella (grupos de net tie '1, 2' y '3, 4').
    Pads: 1 = potencia (lado SENSE_P), 2 = SENSE_P, 3 = SENSE_N, 4 = potencia (lado SENSE_N).
    """
    px, pw, ph = 2.2, 3.1, 4.0
    sx, sy, ss = 0.9, 2.65, 0.5                      # tomas: x = borde interior (0,65) + 0,25; y a 0,65 del pad (margen 0,5 de la clase Potencia)
    items = [smd_pad("1", -px, 0, (pw, ph)), smd_pad("4", px, 0, (pw, ph)),
             ["pad", Q("2"), "smd", "rect", ["at", -sx, sy], ["size", ss, ss], ["layers", Q("F.Cu")]],
             ["pad", Q("3"), "smd", "rect", ["at", sx, sy], ["size", ss, ss], ["layers", Q("F.Cu")]],
             # puentes de cobre pad de potencia -> toma (permitidos por los grupos de net tie)
             ["fp_rect", ["start", -sx - ss / 2, ph / 2 - 0.1], ["end", -sx + ss / 2, sy], _stroke(0),
              ["fill", "yes"], ["layer", Q("F.Cu")]],
             ["fp_rect", ["start", sx - ss / 2, ph / 2 - 0.1], ["end", sx + ss / 2, sy], _stroke(0),
              ["fill", "yes"], ["layer", Q("F.Cu")]],
             ["net_tie_pad_groups", Q("1, 2"), Q("3, 4")],
             rect("F.Fab", -3.2, -1.6, 3.2, 1.6, 0.1),
             rect("F.Fab", -3.2, -1.6, -1.2, 1.6, 0.1), rect("F.Fab", 1.2, -1.6, 3.2, 1.6, 0.1),   # terminales C = 2,0
             line("F.SilkS", -0.45, -2.15, 0.45, -2.15, 0.12),
             rect("F.CrtYd", -4.0, -2.25, 4.0, 2.95, 0.05)]
    footprint("R_Shunt_2512_Kelvin_Bourns_CRE2512", "Shunt 2512 Bourns CRE2512 (1-4 mOhm) con tomas Kelvin en la esquina "
              "interior de los pads; pads 3,1x4,0 a +-2,2 mm (datasheet CRE2512 rev. 06/25). "
              "https://www.bourns.com/docs/product-datasheets/cre.pdf",
              "shunt current sense kelvin 2512 CRE2512", -3.2, 3.9, items, attr="smd",
              model3d=model("${KIPRJMOD}/3d/R_Shunt_2512.wrl"))


KICAD_FP = r"C:\Program Files\KiCad\10.0\share\kicad\footprints"
USB_C = "USB_C_Receptacle_HRO_TYPE-C-31-M-12_GCT_USB4105"


def usb_c_hro_gct():
    """USB-C válida para HRO TYPE-C-31-M-12 (LCSC) y GCT USB4105-GF-A (DigiKey/TME), a partir de la huella HRO de KiCad.

    Comparadas las dos huellas de la biblioteca de KiCad 10: mismos pines y paso, pivotes (+-2,89) y patas de la
    carcasa (+-4,32). Diferencias que se cubren aquí:
      - pads de señal: HRO y = -4,045 largo 1,45 (-4,77..-3,32); GCT y = -3,68 largo 1,15 (-4,255..-3,105)
        -> pad de -4,77 a -3,2 (centro -3,985, largo 1,57): no se llega a -3,105 para dejar 0,25 mm a los
        taladros de los pivotes (la propia huella GCT de KiCad no los respeta); el pin GCT sigue bien apoyado.
        En x se mantienen los del HRO (GCT +-0,05, dentro del pad).
      - ranuras traseras de la carcasa: HRO 0,6x1,2 en y = 1,05; GCT 0,6x1,4 en y = 1,075 -> 0,6x1,4 en y = 1,06
        (pad 1,0x1,8, como el GCT).
    """
    src = os.path.join(KICAD_FP, "Connector_USB.pretty", "USB_C_Receptacle_HRO_TYPE-C-31-M-12.kicad_mod")
    s = open(src, encoding="utf-8").read()

    def rep(a, b, n):
        nonlocal s
        assert s.count(a) == n, (a, s.count(a))
        s = s.replace(a, b)

    rep('(footprint "USB_C_Receptacle_HRO_TYPE-C-31-M-12"', '(footprint "%s"' % USB_C, 1)
    rep('(property "Value" "USB_C_Receptacle_HRO_TYPE-C-31-M-12"', '(property "Value" "%s"' % USB_C, 1)
    rep('(descr "USB Type-C receptacle for USB 2.0 and PD, ',
        '(descr "USB-C 16P para HRO TYPE-C-31-M-12 y GCT USB4105-GF-A (pads de señal alargados y ranuras traseras '
        '0,6x1,4 que valen para los dos; generada por gen_fp.py desde la huella HRO de KiCad). ', 1)
    rep('-4.045)\n\t\t(size 0.6 1.45)', '-3.985)\n\t\t(size 0.6 1.57)', 8)
    rep('-4.045)\n\t\t(size 0.3 1.45)', '-3.985)\n\t\t(size 0.3 1.57)', 8)
    for x in ("-4.32", "4.32"):
        rep('(at %s 1.05)\n\t\t(size 1 1.6)\n\t\t(drill oval 0.6 1.2)' % x,
            '(at %s 1.06)\n\t\t(size 1 1.8)\n\t\t(drill oval 0.6 1.4)' % x, 1)
    path = os.path.join(LIB, USB_C + ".kicad_mod")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(s)
    print("escrito", os.path.normpath(path))


if __name__ == "__main__":
    usb_c_hro_gct()
    faston_est026()
    relay_832a_1a()
    inductor_sfe4030a()
    shunt_cre2512_kelvin()
