"""Generador de hojas de esquemático KiCad 10 (estilo "etiquetas en cada pin").

Cada pin conectado recibe un tramo de cable corto hacia fuera y, en su extremo, una etiqueta local,
un símbolo de alimentación (redes globales) o una cruz de no conexión ("NC").
Los UUID son deterministas (uuid5) para que regenerar no cambie identificadores.
Después de generar, verify() exporta la netlist con kicad-cli y la compara con lo pretendido.
"""
import math
import os
import re
import subprocess
import uuid as _uuid

from sexp import Q, dump, find, find_all, parse

KICAD = r"C:\Program Files\KiCad\10.0"
KICAD_CLI = os.path.join(KICAD, "bin", "kicad-cli.exe")
STD_SYM = os.path.join(KICAD, "share", "kicad", "symbols")
PROJ_DIR = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "WanptekWifiBridge"))
PROJECT = "WanptekWifiBridge"
ROOT_UUID = "57aaef1d-883a-4772-afad-beda03c5b014"   # uuid del .kicad_sch raíz creado por el usuario
NS = _uuid.UUID("6f1c3a52-7d1e-4b8a-9a43-0c2b5e7d9f10")

# redes que se dibujan con símbolo de alimentación (lib power:)
POWER_NETS = {"GND": "power:GND", "+12V": "power:+12V", "+3V3": "power:+3V3", "VBUS": "power:VBUS"}
DOWN_BODY = {"GND"}
GLOBALS = set()               # redes entre hojas: se dibujan con etiqueta global (las rellena gen_sheets)           # símbolos cuyo cuerpo cuelga por debajo del pin


def uid(*parts):
    return str(_uuid.uuid5(NS, "/".join(str(p) for p in parts)))


def font(size=1.27, hide=False, justify=None):
    e = ["effects", ["font", ["size", size, size]]]
    if justify:
        e.append(["justify"] + justify.split())
    if hide:
        e.append(["hide", "yes"])
    return e


def snap(v):
    return round(round(v / 1.27) * 1.27, 4)


# ----------------------------------------------------------------------------- librerías
class Libs:
    def __init__(self):
        self.cache = {}
        self.files = {}

    def _file(self, lib):
        if lib not in self.files:
            path = os.path.join(PROJ_DIR, lib + ".kicad_sym") if lib == PROJECT else \
                os.path.join(STD_SYM, lib + ".kicad_sym")
            with open(path, encoding="utf-8") as f:
                self.files[lib] = parse(f.read())
        return self.files[lib]

    def _raw(self, lib, name):
        for s in find_all(self._file(lib), "symbol"):
            if s[1] == name:
                return s
        raise KeyError("%s:%s no encontrado" % (lib, name))

    def get(self, lib_id):
        """Devuelve (nodo aplanado con nombre lib:Name, pines, es_power)."""
        if lib_id in self.cache:
            return self.cache[lib_id]
        lib, name = lib_id.split(":")
        raw = self._raw(lib, name)
        ext = find(raw, "extends")
        if ext:
            parent = self._raw(lib, ext[1])
            node = [x for x in raw if not (isinstance(x, list) and x[0] in ("extends",))]
            # copia ajustes del padre que el hijo no tenga
            have = {x[0] for x in node if isinstance(x, list)}
            for x in parent:
                if isinstance(x, list) and x[0] not in have and x[0] not in ("symbol", "property"):
                    node.insert(2, x)
            for sub in find_all(parent, "symbol"):
                sub = list(sub)
                sub[1] = Q(sub[1].replace(ext[1], name, 1))
                node.append(sub)
        else:
            node = list(raw)
        node[1] = Q(lib_id)
        pins = []
        for sub in find_all(node, "symbol"):
            for p in find_all(sub, "pin"):
                at = find(p, "at")
                pins.append({"num": str(find(p, "number")[1]), "name": str(find(p, "name")[1]),
                             "type": p[1], "x": float(at[1]), "y": float(at[2]),
                             "ang": float(at[3]) if len(at) > 3 else 0.0})
        is_power = find(node, "power") is not None
        self.cache[lib_id] = (node, pins, is_power)
        return self.cache[lib_id]


LIBS = Libs()


def rot(x, y, deg):
    r = math.radians(deg)
    return x * math.cos(r) - y * math.sin(r), x * math.sin(r) + y * math.cos(r)


DIRS = {0: (1, 0), 90: (0, -1), 180: (-1, 0), 270: (0, 1)}   # en pantalla (y hacia abajo)


# ----------------------------------------------------------------------------- hoja
class Sheet:
    def __init__(self, name, filename, page, title, comments=(), paper="A4"):
        self.name, self.filename, self.page, self.paper = name, filename, page, paper
        self.title, self.comments = title, comments
        self.sheet_uuid = uid("sheet", filename)
        self.items, self.used = [], []
        self.intent = []          # (ref, pin, net)
        self.pwr_n = 0
        self.refs = set()
        self.pinpos = {}          # (ref, pin) -> (x, y) en pantalla
        self.segs = []            # tramos de cable

    @property
    def inst_path(self):
        return "/%s/%s" % (ROOT_UUID, self.sheet_uuid)

    def _use(self, lib_id):
        if lib_id not in self.used:
            self.used.append(lib_id)
        return LIBS.get(lib_id)

    def _instance(self, lib_id, ref, value, x, y, rotd, footprint="", datasheet="", fields=None,
                  hide_ref=False, ref_at=None, val_at=None, in_bom=True):
        node, pins, _ = self._use(lib_id)
        lp = {str(q[1]): str(q[2]) for q in find_all(node, "property")}
        footprint = footprint or lp.get("Footprint", "")          # heredar de la librería si no se indica
        datasheet = datasheet or lp.get("Datasheet", "")
        descr = lp.get("Description", "")
        u = uid(self.filename, "sym", ref)
        rj = vj = "left"
        fa = 90 if (in_bom and rotd in (90, 270)) else 0      # texto horizontal en piezas giradas
        if ref_at is None:
            pp = [rot(p["x"], p["y"], rotd) for p in pins]
            if len(pins) == 2 and abs(pp[0][1] - pp[1][1]) < 0.01:      # 2 pines en horizontal
                ra, va, rj, vj = (x, y - 3.175), (x, y + 3.175), None, None
            elif len(pins) == 2:                                        # 2 pines en vertical
                ra, va = (x + 2.54, y - 1.27), (x + 2.54, y + 1.27)
                if rotd == 90:          # KiCad invierte la justificación con el giro de 90°
                    rj = vj = "right"
            else:                                                       # posiciones de la librería
                lp = {str(q[1]): q for q in find_all(node, "property")}
                def lib_at(k):
                    a = find(lp[k], "at"); e = find(lp[k], "effects"); j = find(e, "justify") if e else None
                    rx, ry = rot(float(a[1]), float(a[2]), rotd)
                    return (snap(x + rx), snap(y - ry)), (" ".join(j[1:]) if j else None)
                ra, rj = lib_at("Reference")
                va, vj = lib_at("Value")
        else:
            ra, va = ref_at, val_at
            rj = vj = None if ref.startswith("#") else "left"
        s = ["symbol", ["lib_id", Q(lib_id)], ["at", x, y, rotd], ["unit", 1],
             ["exclude_from_sim", "no"], ["in_bom", "yes" if in_bom else "no"],
             ["on_board", "no" if ref.startswith("#") else "yes"],
             ["dnp", "no"], ["fields_autoplaced", "yes"], ["uuid", Q(u)],
             ["property", Q("Reference"), Q(ref), ["at", ra[0], ra[1], fa], font(hide=hide_ref, justify=rj)],
             ["property", Q("Value"), Q(value), ["at", va[0], va[1], fa], font(justify=vj)],
             ["property", Q("Footprint"), Q(footprint), ["at", x, y, 0], font(hide=True)],
             ["property", Q("Datasheet"), Q(datasheet), ["at", x, y, 0], font(hide=True)],
             ["property", Q("Description"), Q(descr), ["at", x, y, 0], font(hide=True)]]
        for k, v in (fields or {}).items():
            s.append(["property", Q(k), Q(v), ["at", x, y, 0], font(hide=True)])
        for p in pins:
            s.append(["pin", Q(p["num"]), ["uuid", Q(uid(u, "pin", p["num"]))]])
            rx, ry = rot(p["x"], p["y"], rotd)
            self.pinpos[(ref, p["num"])] = (snap(x + rx), snap(y - ry))
        s.append(["instances", ["project", Q(PROJECT), ["path", Q(self.inst_path), ["reference", Q(ref)], ["unit", 1]]]])
        self.items.append(s)
        return pins

    def _wire(self, x1, y1, x2, y2):
        x1, y1, x2, y2 = snap(x1), snap(y1), snap(x2), snap(y2)
        self.segs.append(((x1, y1), (x2, y2)))
        self.items.append(["wire", ["pts", ["xy", x1, y1], ["xy", x2, y2]],
                           ["stroke", ["width", 0], ["type", "default"]],
                           ["uuid", Q(uid(self.filename, "wire", x1, y1, x2, y2))]])

    def _power(self, net, x, y, d):
        lib_id = POWER_NETS[net] if net in POWER_NETS else net
        name = lib_id.split(":")[1]
        if name in DOWN_BODY:
            rotd = {(0, 1): 0, (1, 0): 90, (0, -1): 180, (-1, 0): 270}[d]
        else:
            rotd = {(0, -1): 0, (-1, 0): 90, (0, 1): 180, (1, 0): 270}[d]
        self.pwr_n += 1
        ref = "#PWR%02d%02d" % (self.page, self.pwr_n) if name != "PWR_FLAG" else "#FLG%02d%02d" % (self.page, self.pwr_n)
        off = 3.81 if name in DOWN_BODY else -3.81
        tx, ty = (x, y + 5.08 * d[1]) if d[1] else (x + 3.81 * d[0], y)
        self._instance(lib_id, ref, name, x, y, rotd, hide_ref=True, ref_at=(x, y + off),
                       val_at=(tx, ty), in_bom=False)

    def _label(self, net, x, y, d):
        # texto siempre horizontal: a la izquierda solo si el tramo va hacia la izquierda
        ang = 180 if d == (-1, 0) else 0
        just = "right bottom" if ang == 180 else "left bottom"
        self.items.append(["label", Q(net), ["at", x, y, ang], font(justify=just),
                           ["uuid", Q(uid(self.filename, "label", net, x, y))]])

    def add(self, lib_id, ref, value, at, rotd=0, nets=None, footprint="", datasheet="", fields=None, stub=2.54,
            ref_at=None, val_at=None, in_bom=True):
        """nets: {numero_de_pin: red}. Red "NC" = sin conexión. Todos los pines deben figurar."""
        assert ref not in self.refs, ref
        self.refs.add(ref)
        x, y = at
        pins = self._instance(lib_id, ref, value, x, y, rotd, footprint, datasheet, fields,
                              ref_at=ref_at, val_at=val_at, in_bom=in_bom)
        nets = {str(k): v for k, v in (nets or {}).items()}
        missing = {p["num"] for p in pins} - set(nets)
        if missing:
            raise ValueError("%s: pines sin asignar %s" % (ref, sorted(missing)))
        done = {}                                     # pines apilados: un solo tramo por posición
        for p in pins:
            net = nets[p["num"]]
            rx, ry = rot(p["x"], p["y"], rotd)
            px, py = snap(x + rx), snap(y - ry)
            if (px, py) in done:
                if done[(px, py)] != net:
                    raise ValueError("%s: pines apilados en %s con redes distintas" % (ref, (px, py)))
                self.intent.append((ref, p["num"], net.lstrip("~")))
                continue
            done[(px, py)] = net
            a = int(round(p["ang"] + rotd)) % 360
            d = tuple(-c for c in DIRS[a])            # hacia fuera del cuerpo
            manual = net.startswith("~")
            net = net.lstrip("~")
            self.intent.append((ref, p["num"], net))
            if manual:
                continue
            if net == "NC":
                self.items.append(["no_connect", ["at", px, py], ["uuid", Q(uid(self.filename, "nc", ref, p["num"]))]])
                continue
            ex, ey = snap(px + d[0] * stub), snap(py + d[1] * stub)
            self._wire(px, py, ex, ey)
            if net in POWER_NETS:
                self._power(net, ex, ey, d)
            elif net in GLOBALS:
                self._glabel(net, ex, ey, d)
            else:
                self._label(net, ex, ey, d)

    def _glabel(self, net, x, y, d):
        ang = 180 if d == (-1, 0) else 0
        just = "right" if ang == 180 else "left"
        self.items.append(["global_label", Q(net), ["shape", "bidirectional"], ["at", x, y, ang],
                           ["fields_autoplaced", "yes"], font(justify=just),
                           ["uuid", Q(uid(self.filename, "glabel", net, x, y))],
                           ["property", Q("Intersheetrefs"), Q("${INTERSHEET_REFS}"), ["at", x, y, ang],
                            font(justify=just, hide=True)]])

    def flag(self, net, at):
        """PWR_FLAG con un tramo hacia abajo hasta la red."""
        x, y = at
        self._power("power:PWR_FLAG", x, y, (0, -1))
        self._wire(x, y, x, y + 2.54)
        if net in POWER_NETS:
            self._power(net, x, y + 2.54, (0, 1))
        else:
            self._label(net, x, y + 2.54, (1, 0))

    # --- cableado manual -------------------------------------------------------------
    def P(self, ref, pin):
        return self.pinpos[(ref, str(pin))]

    def wire(self, *pts):
        """Polilínea ortogonal; cada punto es (x, y) o (ref, pin)."""
        pts = [self.P(*p) if isinstance(p[0], str) else (snap(p[0]), snap(p[1])) for p in pts]
        for a, b in zip(pts, pts[1:]):
            assert a[0] == b[0] or a[1] == b[1], "tramo no ortogonal %s-%s" % (a, b)
            self._wire(a[0], a[1], b[0], b[1])
        return pts[-1]

    def power(self, net, at, d=(0, -1)):
        """Símbolo de alimentación con el pin en 'at'; d = hacia dónde apunta el cuerpo."""
        self._power(net, snap(at[0]), snap(at[1]), d)

    def flag_at(self, at):
        self.power("power:PWR_FLAG", at, (0, -1))

    def label_at(self, net, at, d=(1, 0)):
        self._label(net, snap(at[0]), snap(at[1]), d)

    def _junctions(self):
        """Uniones donde se tocan 3 o más extremos, o un extremo cae dentro de otro tramo."""
        def inside(p, seg):
            (x1, y1), (x2, y2) = seg
            if p in seg:
                return False
            if x1 == x2 == p[0]:
                return min(y1, y2) < p[1] < max(y1, y2)
            if y1 == y2 == p[1]:
                return min(x1, x2) < p[0] < max(x1, x2)
            return False
        ends = {}
        for seg in self.segs:
            for e in seg:
                ends[e] = ends.get(e, 0) + 1
        pins = [pos for (_r, pos) in {(r, pos) for (r, _n), pos in self.pinpos.items()}]
        out = set()
        for e, n in ends.items():
            n += pins.count(e) + 2 * sum(inside(e, s) for s in self.segs)
            if n >= 3:
                out.add(e)
        for pp in set(pins):
            if any(inside(pp, s) for s in self.segs):
                raise ValueError("pin en mitad de un cable en %s: parte el tramo" % (pp,))
        for x, y in sorted(out):
            self.items.append(["junction", ["at", x, y], ["diameter", 0], ["color", 0, 0, 0, 0],
                               ["uuid", Q(uid(self.filename, "junction", x, y))]])

    def text(self, txt, at, size=1.27):
        self.items.append(["text", Q(txt), ["exclude_from_sim", "no"], ["at", at[0], at[1], 0],
                           font(size, justify="left top"), ["uuid", Q(uid(self.filename, "text", txt[:40]))]])

    def write(self):
        self._junctions()
        libsyms = ["lib_symbols"] + [LIBS.get(l)[0] for l in self.used]
        tb = ["title_block", ["title", Q(self.title)], ["date", Q("2026-11-13")], ["rev", Q("0.1")],
              ["company", Q("Pasarela Wi-Fi APS3010")]]
        for i, c in enumerate(self.comments, 1):
            tb.append(["comment", i, Q(c)])
        doc = ["kicad_sch", ["version", 20260306], ["generator", Q("eeschema")], ["generator_version", Q("10.0")],
               ["uuid", Q(self.sheet_uuid)], ["paper", Q(self.paper)], tb, libsyms] + self.items + \
              [["embedded_fonts", "no"]]
        path = os.path.join(PROJ_DIR, self.filename)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(dump(doc) + "\n")
        return path


# ----------------------------------------------------------------------------- raíz
def write_root(sheets):
    path = os.path.join(PROJ_DIR, PROJECT + ".kicad_sch")
    items = []
    for i, sh in enumerate(sheets):
        x, y = 25.4 + (i % 4) * 63.5, 38.1 + (i // 4) * 50.8
        items.append(["sheet", ["at", x, y], ["size", 50.8, 30.48],
                      ["exclude_from_sim", "no"], ["in_bom", "yes"], ["on_board", "yes"], ["dnp", "no"],
                      ["fields_autoplaced", "yes"],
                      ["stroke", ["width", 0.1524], ["type", "solid"]], ["fill", ["color", 0, 0, 0, 0.0]],
                      ["uuid", Q(sh.sheet_uuid)],
                      ["property", Q("Sheetname"), Q(sh.name), ["at", x, y - 0.7116, 0], font(justify="left bottom")],
                      ["property", Q("Sheetfile"), Q(sh.filename), ["at", x, y + 31.0716, 0], font(justify="left top")],
                      ["instances", ["project", Q(PROJECT), ["path", Q("/" + ROOT_UUID), ["page", Q(str(sh.page))]]]]])
    tb = ["title_block", ["title", Q("Pasarela Wi-Fi para fuente APS3010")], ["date", Q("2026-11-13")],
          ["rev", Q("0.1")], ["company", Q("Pasarela Wi-Fi APS3010")],
          ["comment", 1, Q("ESP32-S3 + INA229 + corte hibrido MOSFET/rele. Requisitos: pcb/requisitos.md")]]
    doc = ["kicad_sch", ["version", 20260306], ["generator", Q("eeschema")], ["generator_version", Q("10.0")],
           ["uuid", Q(ROOT_UUID)], ["paper", Q("A4")], tb, ["lib_symbols"]] + items + \
          [["sheet_instances", ["path", Q("/"), ["page", Q("1")]]], ["embedded_fonts", "no"]]
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(dump(doc) + "\n")
    return path


# ----------------------------------------------------------------------------- verificación
def netlist():
    sch = os.path.join(PROJ_DIR, PROJECT + ".kicad_sch")
    out = os.path.join(PROJ_DIR, PROJECT + ".net")
    subprocess.run([KICAD_CLI, "sch", "export", "netlist", "--format", "kicadsexpr", "-o", out, sch],
                   check=True, capture_output=True)
    with open(out, encoding="utf-8") as f:
        net = parse(f.read())
    os.remove(out)
    got = {}
    for n in find_all(find(net, "nets"), "net"):
        name = re.sub(r"^/[^/]*/", "", str(find(n, "name")[1]))
        for node in find_all(n, "node"):
            got[(str(find(node, "ref")[1]), str(find(node, "pin")[1]))] = name
    return got


def verify(sheets):
    got = netlist()
    errors = 0
    # cada red pretendida debe estar en UNA sola red de la netlist (comparación por particiones:
    # las redes sin etiqueta salen con nombres automáticos tipo Net-(D2-A))
    groups = {}
    for sh in sheets:
        for ref, pin, net in sh.intent:
            g = got.get((ref, pin))
            if net == "NC":
                if not (g is None or g.startswith("unconnected-")):
                    errors += 1
                    print("  %s.%s debería estar sin conectar y está en %s" % (ref, pin, g))
                continue
            if g is None or g.startswith("unconnected-"):
                errors += 1
                print("  %s.%s SIN CONECTAR (esperado %s)" % (ref, pin, net))
            groups.setdefault(net, {}).setdefault(g, []).append("%s.%s" % (ref, pin))
    for net, parts in groups.items():
        if len(parts) > 1:
            errors += 1
            print("  RED PARTIDA %s: %s" % (net, parts))
    # comprobar que redes distintas no se han unido por accidente
    by_net = {}
    for sh in sheets:
        for ref, pin, net in sh.intent:
            if net != "NC":
                by_net.setdefault(got.get((ref, pin)), set()).add(net)
    for g, nets in by_net.items():
        if len(nets) > 1:
            errors += 1
            print("  CORTO: la red %s une %s" % (g, sorted(nets)))
    print("netlist: %d pines comprobados, %d errores" % (sum(len(s.intent) for s in sheets), errors))
    return errors


def erc():
    sch = os.path.join(PROJ_DIR, PROJECT + ".kicad_sch")
    rpt = os.path.join(os.path.dirname(os.path.abspath(__file__)), "erc.rpt")
    r = subprocess.run([KICAD_CLI, "sch", "erc", "--severity-all", "-o", rpt, sch], capture_output=True, text=True)
    with open(rpt, encoding="utf-8", errors="replace") as f:
        txt = f.read()
    print(txt)
    return txt
