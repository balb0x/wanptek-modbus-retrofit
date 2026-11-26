"""Alinea los modelos 3D de EasyEDA (easyeda2kicad) con NUESTRAS huellas.

Para cada pieza compara los pads de la huella de EasyEDA con los de la huella usada en el proyecto, busca el giro
(0/90/180/270) y la traslación que mejor los superponen, y transforma con ellos la colocación del modelo.
Convenciones de KiCad: pads en mm con Y hacia abajo; 'offset' del modelo con Y hacia ARRIBA; giro en Z antihorario.

Uso:  python align3d.py <carpeta_easyeda>   (contiene lib.pretty y lib.3dshapes)
Escribe ../WanptekWifiBridge/3d/*.step|wrl y muestra offset/giro para cada referencia.
"""
import itertools
import json
import math
import os
import shutil
import sys

from sexp import find, find_all, parse

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.normpath(os.path.join(HERE, "..", "WanptekWifiBridge"))
STD = r"C:\Program Files\KiCad\10.0\share\kicad\footprints"

# huella del proyecto  <-  huella EasyEDA (por nombre de fichero) ; refs que la usan
PARTS = {
    "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12": ("USB-C_SMD-TYPE-C-31-M-12_1", ["J2"]),
    "Converter_DCDC:Converter_DCDC_muRata_MEJ1SxxxxSC_THT": ("PWRM-TH_MEJ1D0512SC", ["PS1"]),
    "Fuse:Fuse_1812_4532Metric": ("F1812", ["F1"]),
    "Package_SON:Infineon_PG-TDSON-8_6.15x5.15mm": ("POWERVDFN-8_L6.2-W5.2-P1.27-LS6.0-BL", ["Q1", "Q2"]),
    "RF_Module:ESP32-S3-WROOM-1U": ("WIRELM-SMD_ESP32-S3-WROOM-1U", ["U2"]),
    "WanptekWifiBridge:Faston_6.3mm_Xucheng_EST026": ("CONN-TH_L6.3-W0.8-EST026", ["J5", "J6"]),
}
# pads usados para alinear (el pad 5 de drenador tiene formas distintas en las dos huellas)
ONLY = {"Package_SON:Infineon_PG-TDSON-8_6.15x5.15mm": {"1", "2", "3", "4"}}


def fp_file(libid):
    lib, name = libid.split(":")
    d = os.path.join(PROJ, lib + ".pretty") if lib == "WanptekWifiBridge" else os.path.join(STD, lib + ".pretty")
    return os.path.join(d, name + ".kicad_mod")


def pads(path):
    with open(path, encoding="utf-8") as f:
        fp = parse(f.read())
    out = []
    for p in find_all(fp, "pad"):
        at = find(p, "at")
        out.append((str(p[1]), float(at[1]), float(at[2])))
    return fp, out


def rot(x, y, deg):
    """Giro antihorario visto desde arriba, en coordenadas con Y hacia abajo."""
    r = math.radians(deg)
    return x * math.cos(r) + y * math.sin(r), -x * math.sin(r) + y * math.cos(r)


def best_fit(src, dst, only=None):
    """src, dst: listas de (num, x, y). Devuelve (giro, tx, ty, residuo_max)."""
    best = None
    names_s = {n for n, _, _ in src}
    names_d = {n for n, _, _ in dst}
    common = [n for n in names_s & names_d if n and (only is None or n in only)]
    for deg in (0, 90, 180, 270):
        rs = [(n, *rot(x, y, deg)) for n, x, y in src]
        if len(common) >= 2:   # emparejar por número (centro de los pads de igual número)
            def centroid(lst, n):
                pts = [(x, y) for m, x, y in lst if m == n]
                return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
            pairs = [(centroid(rs, n), centroid(dst, n)) for n in common]
        else:                  # sin numeración común: emparejar por geometría (pocas pads)
            pd = [(x, y) for _, x, y in dst][:6]
            ps = [(x, y) for _, x, y in rs][:6]
            bestp = None
            for perm in itertools.permutations(range(len(ps)), min(len(ps), len(pd))):
                pr = [(ps[i], pd[j]) for j, i in enumerate(perm)]
                tx = sum(b[0] - a[0] for a, b in pr) / len(pr)
                ty = sum(b[1] - a[1] for a, b in pr) / len(pr)
                e = max(math.hypot(a[0] + tx - b[0], a[1] + ty - b[1]) for a, b in pr)
                if bestp is None or e < bestp[0]:
                    bestp = (e, pr)
            pairs = bestp[1]
        tx = sum(b[0] - a[0] for a, b in pairs) / len(pairs)
        ty = sum(b[1] - a[1] for a, b in pairs) / len(pairs)
        err = max(math.hypot(a[0] + tx - b[0], a[1] + ty - b[1]) for a, b in pairs)
        if best is None or err < best[3]:
            best = (deg, tx, ty, err, len(pairs))
    return best


def main(src):
    out3d = os.path.join(PROJ, "3d")
    os.makedirs(out3d, exist_ok=True)
    result = {}
    for libid, (ee_name, refs) in PARTS.items():
        ee_fp, ee_pads = pads(os.path.join(src, "lib.pretty", ee_name + ".kicad_mod"))
        _, our_pads = pads(fp_file(libid))
        model = find(ee_fp, "model")
        mfile = os.path.basename(str(model[1]))
        mname = os.path.splitext(mfile)[0]
        off = find(find(model, "offset"), "xyz")
        rt = find(find(model, "rotate"), "xyz")
        deg, tx, ty, err, n = best_fit(ee_pads, our_pads, ONLY.get(libid))
        # posición del origen del modelo en la huella EasyEDA (Y abajo) -> en la nuestra
        mx, my = rot(float(off[1]), -float(off[2]), deg)
        ox, oy = mx + tx, -(my + ty)
        for ext in (".step", ".wrl"):
            f = os.path.join(src, "lib.3dshapes", mname + ext)
            if os.path.exists(f):
                shutil.copy(f, os.path.join(out3d, mname + ext))
        res = {"model": "${KIPRJMOD}/3d/%s.step" % mname, "offset": [round(ox, 4), round(oy, 4), float(off[3])],
               "rotate": [float(rt[1]), float(rt[2]), (float(rt[3]) + deg) % 360], "refs": refs}
        result[libid] = res
        print("%-55s giro %3d  residuo %.3f mm (%d pads)  offset %s rot %s" %
              (libid, deg, err, n, res["offset"], res["rotate"]))
    with open(os.path.join(HERE, "models3d.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)


if __name__ == "__main__":
    main(sys.argv[1])
