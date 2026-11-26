"""Crea / actualiza WanptekWifiBridge.kicad_pcb desde la netlist del esquemático (Python de KiCad: pcbnew).

Uso:  "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" gen_pcb.py [--nuevo] [--recargar REF,...]
  - Sin --nuevo: conserva la posición de las huellas que ya están en la placa (solo coloca las nuevas)
    y actualiza valores y nets. Así no se pierde lo que se mueva a mano en KiCad.
  - Con --nuevo: rehace la placa entera con la colocación inicial de PLACE.
Cada huella queda enlazada a su símbolo (ruta de hoja + uuid), como hace "Actualizar PCB desde esquemático".
"""
import os
import subprocess
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from sexp import find, find_all, parse  # noqa: E402

KICAD = r"C:\Program Files\KiCad\10.0"
CLI = os.path.join(KICAD, "bin", "kicad-cli.exe")
FPDIR = os.path.join(KICAD, "share", "kicad", "footprints")
PROJ = os.path.normpath(os.path.join(HERE, "..", "WanptekWifiBridge"))
SCH = os.path.join(PROJ, "WanptekWifiBridge.kicad_sch")
PCB = os.path.join(PROJ, "WanptekWifiBridge.kicad_pcb")

OX, OY = 100.0, 100.0          # esquina superior izquierda de la placa en la hoja (mm)
W, H = 63.0, 72.5              # contorno (72,5 desde 2026-11-18: sin relé, potencia compactada abajo): alineado con la esquina sup. izq. de la placa del display
R_ESQ = 3.0                    # radio de las esquinas redondeadas
# Placa del display (foto IMG_4932, vista desde dentro de la fuente = vista superior de nuestra placa):
#   79 x 103,5 mm (medido); pin V del conector VSGDR a 18,5 mm del borde izq. y 36 mm del superior (medido);
#   conectores JST blancos con cables en x > ~70,7 mm (foto, ~15,7 px/mm) -> no pasar de ~68 mm de ancho.
J4_PIN_V = (18.5, 36.0)        # posición del pin V (pin 1 de J4) en coordenadas de nuestra placa

# Colocación inicial (coordenadas relativas a la esquina de la placa, mm): ref -> (x, y, giro, cara)
PLACE = {
    # ================= arriba: USB-C (borde superior), protección USB, módulo, pulsadores
    "J2": (50.0, 3.65, 180, "F"),        # boca a ras del borde superior (cuerpo +-3,65 mm)
    "U3": (50.0, 12.6, 90, "F"),         # USBLC6 en línea: D+ 6->1 (x 49,05), D- 4->3 (x 50,95); VBUS arriba, GND abajo
    "R6": (45.5, 12.6, 180, "F"), "R5": (54.5, 12.6, 0, "F"), "C13": (58.0, 12.6, 0, "F"),  # CC2 (B5) izq., CC1 (A5) dcha.
    "R7": (59.5, 3.5, 90, "F"), "C12": (59.5, 7.5, 90, "F"),     # blindaje USB -> GND
    "U2": (50.0, 25.0, 0, "F"),
    "C9": (37.5, 15.5, 0, "F"), "C10": (37.5, 18.5, 0, "F"),     # desacoplo 3V3 del módulo (pin 2)
    "R2": (37.5, 21.0, 0, "F"), "C11": (37.5, 23.5, 0, "F"),     # RC del EN (pin 3)
    "R3": (40.6, 13.3, 90, "F"),     # pull-up de IO0: junto al tramo inferior de BOOT y al 3V3 del pin 2
    "SW1": (30.0, 5.0, 0, "F"), "SW2": (30.0, 13.0, 0, "F"),
    "R4": (55.5, 37.0, 0, "F"), "D6": (58.6, 37.0, 180, "F"),      # LED de estado (IO21), al este del SPI
    "J3": (55.0, 41.0, 90, "F"),                                  # UART0 de depuración (opcional)
    # ================= alimentación (arriba a la izquierda): J1 -> F1 -> D1 -> FB1 -> D2 -> +12V
    "J1": (4.0, 10.0, 90, "F"),
    "F1": (10.0, 10.0, 90, "F"), "D1": (14.5, 10.0, 90, "F"), "FB1": (18.0, 10.0, 90, "F"),
    "C1": (7.0, 19.0, 0, "F"), "C2": (14.5, 17.0, 0, "F"),
    "D3": (19.5, 17.0, 0, "F"), "D4": (19.5, 20.0, 0, "F"),      # OR de +12V y VBUS
    "U1": (20.0, 26.0, 0, "F"),
    "C3": (15.5, 26.5, 90, "F"), "C4": (19.5, 29.8, 0, "F"),     # entrada del buck
    "C5": (23.0, 23.5, 90, "F"),                                  # BST
    # divisor de FB del AP63301, encima de L1: columna de 0603 con FB a la izquierda (x 24,18)
    "R28": (25.0, 18.2, 0, "F"), "C17": (25.0, 19.7, 180, "F"), "R27": (25.0, 21.2, 180, "F"),
    "L1": (26.5, 27.0, 0, "F"),
    "C6": (30.5, 27.0, 90, "F"), "C7": (33.5, 27.0, 90, "F"), "C8": (37.5, 27.0, 90, "F"),   # C8: 1206 (antes tántalo 3528)
    "R1": (31.5, 31.5, 0, "F"), "D5": (35.0, 31.5, 0, "F"),      # LED de 3V3
    "TP1": (4.0, 41.0, 0, "F"), "TP2": (7.5, 41.0, 0, "F"), "TP3": (11.0, 41.0, 0, "F"), "TP4": (14.5, 41.0, 0, "F"),
    # ================= conector VSGDR (J4 se coloca aparte, cara inferior)
    # R8-R10 con el lado VSG (pin 1) arriba, hacia J4; MS_* (pin 2) abajo. TP5/TP6 entre ellas
    "R8": (21.0, 40.0, 270, "F"), "R9": (23.6, 40.0, 270, "F"), "R10": (28.2, 40.0, 270, "F"),
    "TP5": (18.8, 39.5, 0, "F"), "TP6": (25.8, 39.8, 0, "F"),
    # ================= bloque de potencia (sin relé desde 2026-11-18: J5 va directo al shunt por una zona)
    "J5": (49.0, 67.4, 90, "F"),         # + de la placa de potencia -> RS1 pad 1 (fila inferior)
    # --- columna izquierda: negativo J7 -> Q1 <-> Q2 -> J8 ; positivo RS1 -> J6
    "J7": (4.5, 48.0, 90, "F"),          # <- negativo (PGND); vertical y a la misma altura que J5
    "NT1": (12.5, 51.5, 0, "F"),         # único punto PGND-GND
    "Q1": (6.0, 58.5, 90, "F"),          # drenador (PGND) arriba
    "Q2": (6.0, 67.0, 270, "F"),         # drenador (OUT_N) abajo; surtidores enfrentados
    "R15": (10.34, 62.9, 180, "F"),   # GATE a la dcha. (11,17), MOS_S a la izq. (lengüeta de la zona)
    # fila inferior (2026-11-18): J8 | D8 | D7 | J6 | RS1 | J5 ; TVS verticales con PGND arriba (vías a la franja PGND inferior)
    "J8": (14.2, 67.0, 90, "F"),         # -> borne - (a la dcha. de Q2)
    "D8": (19.2, 67.4, 90, "F"),         # TVS OUT_N: cátodo abajo (OUT_N), ánodo arriba (PGND)
    "D7": (24.8, 67.4, 90, "F"),         # TVS VOUT: cátodo abajo (VOUT), ánodo arriba (PGND)
    "J6": (32.5, 67.4, 90, "F"),         # -> borne +
    "RS1": (42.0, 69.6, 180, "F"),       # 2512 Kelvin: pad 1 (PWR_IN) a la dcha. hacia J5, pad 4 (VOUT) hacia J6; tomas arriba
    # --- driver de puerta discreto y AND
    "R13": (12.0, 57.6, 180, "F"), "R14": (12.0, 60.0, 180, "F"),   # R13 (VDD_DRV) arriba, R14 (GATE_DIS) abajo; GATE en x 11,17
    "Q5": (15.5, 60.0, 180, "F"),        # drenador (GATE_DIS) a la izq. junto a R14; G (DRV_N) abajo, S (GND) arriba
    "Q4": (24.0, 60.95, 180, "F"),       # drenador (DRV_N) a la izq.; G (DRV_IN) abajo dcha., S (GND) arriba dcha.
    "R16": (22.45, 57.6, 270, "F"),      # pull-up de DRV_N: VDD_DRV arriba, DRV_N abajo
    "R26": (20.5, 55.0, 0, "F"), "C15": (20.2, 58.0, 0, "F"),
    # AND de diodo: R17 (pull-down GATE_EN) arriba, R18 (GATE_EN -> DRV_IN) debajo, D9 (DRV_IN -> INA_ALERT) vertical
    "R17": (25.3, 55.9, 0, "F"), "R18": (25.2, 57.55, 0, "F"), "D9": (27.8, 61.1, 90, "F"),
    # --- medida sobre el shunt
    # U4 a 270°: A1/A0/ALERT/SDA/SCL (pines 1-5) arriba, 3V3/GND/VBUS/sense (6-10) abajo
    "U4": (37.3, 59.2, 270, "F"),        # misma geometría relativa a RS1 que antes (Kelvin al sur, I2C al norte)
    "C14": (34.4, 60.2, 270, "F"), "R25": (35.6, 64.6, 90, "F"),        # desacoplo y VBUS (10 Ω) del INA226
    # pull-ups al este del pasillo I2C (pad 1 = +3V3 a la dcha.)
    "R11": (40.5, 46.0, 180, "F"), "R12": (40.5, 47.6, 180, "F"), "R19": (40.5, 49.2, 180, "F"),
    # ================= agujeros para soportes adhesivos (zonas lisas de la placa del display)
    "H1": (40.0, 7.0, 0, "F"),
    "H2": (30.0, 46.0, 0, "F"),
    "H3": (58.5, 66.5, 0, "F"),          # antes (4; 86,5): la placa ya no llega ahí. COMPROBAR sobre el display
}


def mm(v):
    return pcbnew.FromMM(v)


def netlist():
    out = os.path.join(HERE, "_tmp.net")
    subprocess.run([CLI, "sch", "export", "netlist", "--format", "kicadsexpr", "-o", out, SCH],
                   check=True, capture_output=True)
    with open(out, encoding="utf-8") as f:
        n = parse(f.read())
    os.remove(out)
    comps = {}
    for c in find_all(find(n, "components"), "comp"):
        ref = str(find(c, "ref")[1])
        sp = find(c, "sheetpath")
        fields = {}
        fl = find(c, "fields")
        for fld in find_all(fl, "field") if fl else []:
            name = str(find(fld, "name")[1])
            val = str(fld[2]) if len(fld) > 2 and not isinstance(fld[2], list) else ""
            if name not in ("Footprint", "Reference", "Value"):
                fields[name] = val
        props = {str(find(pr, "name")[1]): (str(find(pr, "value")[1]) if find(pr, "value") else "")
                 for pr in find_all(c, "property")}
        comps[ref] = {"value": str(find(c, "value")[1]), "fp": str(find(c, "footprint")[1]),
                      "path": str(find(sp, "tstamps")[1]) + str(find(c, "tstamps")[1]),
                      "sheet": str(find(sp, "names")[1]), "fields": fields,
                      "sheetname": props.get("Sheetname", ""), "sheetfile": props.get("Sheetfile", ""),
                      "no_bom": "exclude_from_bom" in props}
    pins = {}
    for net in find_all(find(n, "nets"), "net"):
        name = str(find(net, "name")[1])
        for node in find_all(net, "node"):
            pins[(str(find(node, "ref")[1]), str(find(node, "pin")[1]))] = name
    return comps, pins


def load_fp(libid):
    lib, name = libid.split(":")
    path = os.path.join(PROJ, lib + ".pretty") if lib == "WanptekWifiBridge" else os.path.join(FPDIR, lib + ".pretty")
    fp = pcbnew.FootprintLoad(path, name)
    if fp is None:
        raise RuntimeError("no encuentro la huella " + libid)
    fp.SetFPID(pcbnew.LIB_ID(lib, name))
    return fp


def outline(board):
    """Rectángulo W x H con las esquinas redondeadas (radio R_ESQ): 4 rectas + 4 arcos de 90°."""
    import math
    r = R_ESQ
    v = lambda x, y: pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))
    rectas = [((r, 0), (W - r, 0)), ((W, r), (W, H - r)), ((W - r, H), (r, H)), ((0, H - r), (0, r))]
    # (centro, ángulo de inicio, ángulo final) en grados, sentido horario en pantalla (y hacia abajo)
    arcos = [((W - r, r), -90, 0), ((W - r, H - r), 0, 90), ((r, H - r), 90, 180), ((r, r), 180, 270)]
    for a, b in rectas:
        seg = pcbnew.PCB_SHAPE(board)
        seg.SetShape(pcbnew.SHAPE_T_SEGMENT)
        seg.SetLayer(pcbnew.Edge_Cuts)
        seg.SetWidth(mm(0.1))
        seg.SetStart(v(*a))
        seg.SetEnd(v(*b))
        board.Add(seg)
    for (cx, cy), a0, a1 in arcos:
        p = lambda ang: (cx + r * math.cos(math.radians(ang)), cy + r * math.sin(math.radians(ang)))
        arc = pcbnew.PCB_SHAPE(board)
        arc.SetShape(pcbnew.SHAPE_T_ARC)
        arc.SetLayer(pcbnew.Edge_Cuts)
        arc.SetWidth(mm(0.1))
        arc.SetArcGeometry(v(*p(a0)), v(*p((a0 + a1) / 2)), v(*p(a1)))
        board.Add(arc)


def place(fp, x, y, rot, side):
    pos = pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))
    fp.SetPosition(pos)
    fp.SetOrientationDegrees(rot)
    if side == "B" and not fp.IsFlipped():
        fp.Flip(pos, pcbnew.FLIP_DIRECTION_LEFT_RIGHT)


PRO = os.path.join(PROJ, "WanptekWifiBridge.kicad_pro")
NETCLASSES = [
    # nombre, ancho de pista, margen, vía (diámetro, taladro), patrones de red
    ("Potencia", 3.0, 0.5, 0.8, 0.4, ["*PWR_IN", "VOUT", "*MOS_S", "*OUT_N", "*PGND"]),
    ("Alimentacion", 0.6, 0.15, 0.8, 0.4, ["+12V", "+3V3", "VBUS", "*VIN_BUCK", "*/SW", "*+12V_*", "*VDD_DRV"]),
    ("Kelvin", 0.25, 0.15, 0.6, 0.3, ["SENSE_P", "SENSE_N"]),
]


def project_rules():
    """Reglas de placa y clases de red en el .kicad_pro (KiCad completa el resto con valores por defecto)."""
    import json
    with open(PRO, encoding="utf-8") as f:
        pro = json.load(f)
    ds = pro.setdefault("board", {}).setdefault("design_settings", {})
    ds.setdefault("rules", {}).update({
        "min_clearance": 0.15, "min_track_width": 0.15, "min_through_hole_diameter": 0.2,
        "min_via_diameter": 0.45, "min_via_annular_width": 0.1, "min_copper_edge_clearance": 0.3,
        "min_hole_to_hole": 0.25})
    ns = pro.setdefault("net_settings", {})
    classes = [{"name": "Default", "clearance": 0.15, "track_width": 0.25, "via_diameter": 0.6, "via_drill": 0.3,
                "priority": 2147483647, "schematic_color": "rgba(0, 0, 0, 0.000)", "pcb_color": "rgba(0, 0, 0, 0.000)",
                "wire_width": 6, "bus_width": 12, "line_style": 0, "microvia_diameter": 0.3, "microvia_drill": 0.1,
                "diff_pair_width": 0.2, "diff_pair_gap": 0.25, "diff_pair_via_gap": 0.25}]
    patterns = []
    for i, (name, tw, cl, vd, vdr, pats) in enumerate(NETCLASSES):
        classes.append({"name": name, "clearance": cl, "track_width": tw, "via_diameter": vd, "via_drill": vdr,
                        "priority": i, "schematic_color": "rgba(0, 0, 0, 0.000)", "pcb_color": "rgba(0, 0, 0, 0.000)",
                        "wire_width": 6, "bus_width": 12, "line_style": 0, "microvia_diameter": 0.3,
                        "microvia_drill": 0.1, "diff_pair_width": 0.2, "diff_pair_gap": 0.25, "diff_pair_via_gap": 0.25})
        patterns += [{"netclass": name, "pattern": p} for p in pats]
    ns["classes"] = classes
    ns["netclass_patterns"] = patterns
    ns.setdefault("meta", {"version": 4})
    with open(PRO, "w", encoding="utf-8", newline="\n") as f:
        json.dump(pro, f, indent=2, ensure_ascii=False)


def place_j4(fp):
    """Cara inferior, fila horizontal V-S-G-D-R de izquierda a derecha vista desde arriba, pin V en J4_PIN_V."""
    for rot in (90, 270, 0, 180):
        place(fp, J4_PIN_V[0], J4_PIN_V[1], rot, "B")
        pads = {p.GetNumber(): p.GetPosition() for p in fp.Pads()}
        p1, p5 = pads["1"], pads["5"]
        if p5.x > p1.x and abs(p5.y - p1.y) < mm(0.01):
            off = pcbnew.VECTOR2I(mm(OX + J4_PIN_V[0]) - p1.x, mm(OY + J4_PIN_V[1]) - p1.y)
            fp.Move(off)
            return
        if fp.IsFlipped():
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    raise RuntimeError("no encuentro un giro de J4 con V-S-G-D-R de izquierda a derecha")


def models3d():
    """Modelos 3D por huella (lib:nombre). Fuente: models3d.json (align3d.py) + bloques de gen_wrl.py."""
    import json
    m = {}
    path = os.path.join(HERE, "models3d.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for libid, d in json.load(f).items():
                m[libid] = (d["model"], d["offset"], d["rotate"])
    hro = "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12"
    if hro in m:     # la huella propia HRO/GCT (gen_fp.py) usa el mismo modelo alineado del HRO
        m["WanptekWifiBridge:USB_C_Receptacle_HRO_TYPE-C-31-M-12_GCT_USB4105"] = m[hro]
    m["Resistor_SMD:R_Shunt_Isabellenhuette_BVR4026"] = ("${KIPRJMOD}/3d/R_Shunt_4026.wrl", [0, 0, 0], [0, 0, 0])
    m["WanptekWifiBridge:R_Shunt_2512_Kelvin_Bourns_CRE2512"] = ("${KIPRJMOD}/3d/R_Shunt_2512.wrl", [0, 0, 0], [0, 0, 0])
    m["WanptekWifiBridge:Relay_SPST-NO_SongChuan_832A-1A"] = ("${KIPRJMOD}/3d/Relay_SongChuan_832A-1A.wrl", [0, 0, 0], [0, 0, 0])
    m["WanptekWifiBridge:L_DDY_SFE4030A"] = ("${KIPRJMOD}/3d/L_DDY_SFE4030A.wrl", [0, 0, 0], [0, 0, 0])
    return m


def apply_models(board):
    table = models3d()
    for fp in board.GetFootprints():
        spec = table.get(fp.GetFPIDAsString())
        if not spec:
            continue
        fp.Models().clear()
        md = pcbnew.FP_3DMODEL()
        md.m_Filename = spec[0]
        md.m_Offset = pcbnew.VECTOR3D(*spec[1])
        md.m_Rotation = pcbnew.VECTOR3D(*spec[2])
        md.m_Scale = pcbnew.VECTOR3D(1, 1, 1)
        fp.Add3DModel(md)


# referencias colocadas a mano (x, y, giro) donde el colocador automático no encuentra hueco
# etiquetas de serigrafía: texto, x, y, giro, alto (mm), cara, negrita
LABELS = [
    # potencia (Faston)
    ("+IN", 51.9, 67.4, 90, 1.2, "F", True),       # J5 <- + de la placa de potencia
    ("-IN", 7.6, 48.0, 90, 1.2, "F", True),        # J7 <- - de la placa de potencia
    ("+OUT", 35.4, 69.6, 90, 1.2, "F", True),      # J6 -> borne +
    ("-OUT", 11.0, 69.8, 90, 1.2, "F", True),     # J8 -> borne -
    # J1 (12 V del raíl USB de la fuente)
    ("GND", 3.6, 3.6, 0, 0.8, "F", False), ("+12V", 4.0, 13.4, 0, 0.8, "F", True),   # pin 2 arriba, pin 1 abajo
    # J3 (UART0 de depuración)
    ("TX", 55.0, 38.9, 0, 0.8, "F", False), ("RX", 57.54, 38.9, 0, 0.8, "F", False), ("G", 60.08, 38.9, 0, 0.8, "F", False),
    # J4 (VSGDR, cara inferior): letras en las dos caras
    ("V", 18.5, 34.4, 0, 0.8, "F", False), ("S", 21.04, 34.4, 0, 0.8, "F", False), ("G", 23.58, 34.4, 0, 0.8, "F", False),
    ("D", 26.12, 34.4, 0, 0.8, "F", False), ("R", 28.66, 34.4, 0, 0.8, "F", False),
    ("V", 18.5, 38.0, 0, 0.8, "B", False), ("S", 21.04, 38.0, 0, 0.8, "B", False), ("G", 23.58, 38.0, 0, 0.8, "B", False),
    ("D", 26.12, 38.0, 0, 0.8, "B", False), ("R", 28.66, 38.0, 0, 0.8, "B", False),
    ("VSGDR", 23.58, 39.6, 0, 1.0, "B", True),
    # puntos de prueba
    ("+12V", 4.0, 42.75, 0, 0.8, "F", False), ("VIN", 7.5, 42.75, 0, 0.8, "F", False),
    ("3V3", 11.0, 42.75, 0, 0.8, "F", False), ("GND", 14.5, 42.75, 0, 0.8, "F", False),
    ("S", 18.8, 37.85, 0, 0.8, "F", False), ("D", 25.8, 38.15, 0, 0.8, "F", False),
    # pulsadores
    ("RESET", 24.1, 3.6, 0, 0.8, "F", False), ("BOOT", 24.0, 14.9, 0, 0.8, "F", False),
]


def labels(board):
    for txt, x, y, ang, h, cara, bold in LABELS:
        t = pcbnew.PCB_TEXT(board)
        t.SetText(txt)
        t.SetLayer(pcbnew.F_SilkS if cara == "F" else pcbnew.B_SilkS)
        t.SetTextSize(pcbnew.VECTOR2I(mm(h), mm(h)))
        t.SetTextThickness(mm(h * (0.2 if bold else 0.15)))
        t.SetPosition(pcbnew.VECTOR2I(mm(OX + x), mm(OY + y)))
        t.SetTextAngleDegrees(ang)
        if cara == "B":
            t.SetMirrored(True)
        board.Add(t)


REF_OVERRIDE = {
    "C11": (35.0, 23.5, 0), "C7": (33.5, 29.9, 0),
    "C15": (20.2, 56.9, 0),
    "R28": (27.9, 18.2, 0), "C17": (27.9, 19.7, 0), "R27": (27.9, 21.0, 0),     # divisor de FB: a la derecha de la columna
    "J2": (56.8, 6.0, 90),
    "D6": (61.3, 37.0, 0), "J1": (7.8, 3.4, 0), "R18": (28.6, 57.55, 0), "R16": (20.6, 59.6, 0), "D9": (29.5, 60.6, 90), "J8": (11.0, 65.4, 90), "R15": (6.0, 62.75, 0),
}


def place_refs(board):
    """Referencias en serigrafía: 0,8 mm, horizontales, en la primera posición libre alrededor de cada pieza."""
    T = mm(0.8)
    edge = board.GetBoardEdgesBoundingBox()
    edge.Inflate(-mm(0.35))
    pads, crt = [], {}
    for fp in board.GetFootprints():
        side = pcbnew.B_CrtYd if fp.IsFlipped() else pcbnew.F_CrtYd
        cy = fp.GetCourtyard(side)
        crt[fp.GetReference()] = cy.BBox() if cy.OutlineCount() else fp.GetBoundingBox(False)
        if not fp.IsFlipped() or fp.GetAttributes() & pcbnew.FP_THROUGH_HOLE:
            for pd in fp.Pads():
                if pd.IsOnLayer(pcbnew.F_Cu):
                    bb = pd.GetBoundingBox()
                    bb.Inflate(mm(0.15))
                    pads.append(bb)
    placed, sin_sitio = [], []
    fps = sorted(board.GetFootprints(), key=lambda f: -crt[f.GetReference()].GetArea())
    for fp in fps:
        ref = fp.Reference()
        if fp.GetReference().startswith(("H", "NT")):
            ref.SetVisible(False)          # agujeros y NetTie: sin referencia en serigrafía
            continue
        if fp.IsFlipped():
            continue                        # J4 (cara inferior): se deja como está
        ref.SetVisible(True)
        ref.SetLayer(pcbnew.F_SilkS)
        ref.SetTextSize(pcbnew.VECTOR2I(T, T))
        ref.SetTextThickness(mm(0.12))
        ref.SetKeepUpright(True)
        ref.SetTextAngleDegrees(0)
        c = crt[fp.GetReference()]
        cx, cy = c.GetCenter().x, c.GetCenter().y
        ref.SetPosition(pcbnew.VECTOR2I(cx, cy))
        w, h = ref.GetBoundingBox().GetWidth(), ref.GetBoundingBox().GetHeight()
        g = mm(0.25)
        cands = [(cx, c.GetTop() - h // 2 - g), (cx, c.GetBottom() + h // 2 + g),
                 (c.GetLeft() - w // 2 - g, cy), (c.GetRight() + w // 2 + g, cy),
                 (c.GetLeft() + w // 2, c.GetTop() - h // 2 - g), (c.GetRight() - w // 2, c.GetTop() - h // 2 - g),
                 (c.GetLeft() + w // 2, c.GetBottom() + h // 2 + g), (c.GetRight() - w // 2, c.GetBottom() + h // 2 + g),
                 (c.GetLeft() - w // 2 - g, c.GetTop() + h // 2), (c.GetRight() + w // 2 + g, c.GetTop() + h // 2),
                 (c.GetLeft() - w // 2 - g, c.GetBottom() - h // 2), (c.GetRight() + w // 2 + g, c.GetBottom() - h // 2)]
        def libre(strict):
            bb = ref.GetBoundingBox()
            bb.Inflate(mm(0.1))
            if not edge.Contains(bb):
                return False
            if any(bb.Intersects(p) for p in pads) or any(bb.Intersects(q) for q in placed):
                return False
            if strict and any(bb.Intersects(q) for r, q in crt.items() if r != fp.GetReference()):
                return False
            return True
        ok = False
        # pasada 1: fuera de cualquier recinto; pasada 2: puede caer sobre el cuerpo de otra pieza, y girada 90°
        for strict, angles in ((True, (0,)), (False, (0, 90))):
            for ang in angles:
                ref.SetTextAngleDegrees(ang)
                ref.SetPosition(pcbnew.VECTOR2I(cx, cy))
                w, h = ref.GetBoundingBox().GetWidth(), ref.GetBoundingBox().GetHeight()
                cs = [(cx, c.GetTop() - h // 2 - g), (cx, c.GetBottom() + h // 2 + g),
                      (c.GetLeft() - w // 2 - g, cy), (c.GetRight() + w // 2 + g, cy)] + cands[4:] + [(cx, cy)]
                for x, y in cs:
                    ref.SetPosition(pcbnew.VECTOR2I(int(x), int(y)))
                    if libre(strict):
                        ok = True
                        break
                if ok:
                    break
            if ok:
                break
        if not ok:
            sin_sitio.append(fp.GetReference())
            ref.SetTextAngleDegrees(0)
            ref.SetPosition(pcbnew.VECTOR2I(*cands[0]))
        placed.append(ref.GetBoundingBox())
    for r, (x, y, ang) in REF_OVERRIDE.items():
        fp = board.FindFootprintByReference(r)
        if fp is not None:
            fp.Reference().SetTextAngleDegrees(ang)
            fp.Reference().SetPosition(pcbnew.VECTOR2I(mm(OX + x), mm(OY + y)))
    sin_sitio = [r for r in sin_sitio if r not in REF_OVERRIDE]
    if sin_sitio:
        print("referencias sin hueco libre (revisar a mano):", ", ".join(sin_sitio))


def main():
    nuevo = "--nuevo" in sys.argv or not os.path.exists(PCB) or os.path.getsize(PCB) < 200
    comps, pins = netlist()
    board = pcbnew.BOARD() if nuevo else pcbnew.LoadBoard(PCB)
    existing = {fp.GetReference(): fp for fp in board.GetFootprints()}
    forzar = set()
    if "--recolocar" in sys.argv:
        forzar = set(sys.argv[sys.argv.index("--recolocar") + 1].split(","))
    recargar = set()   # --recargar REF,...: vuelve a cargar la huella de la biblioteca (tras cambiarla en gen_fp.py)
    if "--recargar" in sys.argv:
        recargar = set(sys.argv[sys.argv.index("--recargar") + 1].split(","))
    if nuevo:
        board.SetCopperLayerCount(2)

    nets = {}
    for name in sorted(set(pins.values())):
        ni = board.FindNet(name)
        if ni is None:
            ni = pcbnew.NETINFO_ITEM(board, name)
            board.Add(ni)
        nets[name] = ni

    # zona de espera para lo que aún no tiene sitio: por hojas, debajo de la placa
    stage = {}
    for ref in sorted(comps, key=lambda r: (comps[r]["sheet"], r)):
        c = comps[ref]
        fp = existing.get(ref)
        keep = None
        if fp is not None and (fp.GetFPIDAsString() != c["fp"] or ref in recargar):
            if ref in recargar:   # misma posición, giro y cara
                keep = (fp.GetPosition(), fp.GetOrientation(), fp.IsFlipped())
            board.Remove(fp)
            fp = None
        fresh = fp is None
        if fresh:
            fp = load_fp(c["fp"])
            board.Add(fp)
            if keep:
                if keep[2]:
                    fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
                fp.SetPosition(keep[0])
                fp.SetOrientation(keep[1])
        fp.SetReference(ref)
        fp.SetValue(c["value"])
        fp.SetPath(pcbnew.KIID_PATH(c["path"]))
        for k, v in c["fields"].items():
            try:
                fp.SetField(k, v)
            except AttributeError as e:
                print("AVISO campo", ref, k, e)
                continue
            f = fp.GetField(k)
            if f is not None and k not in ("Reference", "Value"):
                f.SetVisible(False)
        fp.SetSheetname(c["sheetname"])
        fp.SetSheetfile(c["sheetfile"])
        fp.SetExcludedFromBOM(c["no_bom"])
        if fresh or ref in forzar:
            if ref == "J4":
                place_j4(fp)
            elif ref in PLACE:
                place(fp, *PLACE[ref])
            else:
                col = stage.setdefault(c["sheet"], [len(stage), 0])
                place(fp, col[0] * 24.0, H + 12.0 + col[1] * 7.0, 0, "F")
                col[1] += 1
        for pad in fp.Pads():
            name = pins.get((ref, pad.GetNumber()))
            if name:
                pad.SetNet(nets[name])
    for ref, fp in existing.items():
        if ref not in comps:
            board.Remove(fp)
    apply_models(board)
    if "--serigrafia" in sys.argv:
        place_refs(board)
    # contorno y etiquetas se redibujan siempre (recoger antes de borrar: borrar mientras se recorre rompe SWIG)
    old = [it for it in board.GetDrawings()
           if it.GetLayer() == pcbnew.Edge_Cuts
           or (it.GetClass() == "PCB_TEXT" and it.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS))]
    for it in old:
        board.Remove(it)
    outline(board)
    labels(board)
    board.Save(PCB)
    project_rules()
    print("placa guardada:", PCB, "-", len(comps), "huellas,", len(nets), "redes")


if __name__ == "__main__":
    main()
