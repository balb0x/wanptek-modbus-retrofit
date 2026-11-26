"""BOM para JLCPCB desde la placa (Python de KiCad).

Uso:  "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" gen_bom.py [--sin-red]
Escribe:
  WanptekWifiBridge/fabricacion/BOM_JLCPCB.csv   -> Comment, Designator, Footprint, LCSC Part # (lo que pide JLCPCB)
  WanptekWifiBridge/fabricacion/BOM_detalle.csv  -> lo anterior + Basic/Extended, stock y referencia del fabricante
  WanptekWifiBridge/fabricacion/BOM_LCSC.csv     -> para el importador de BOM de la tienda LCSC (montaje a mano):
                                                    una línea por código, cantidad x placas, texto único por línea y
                                                    sin lo que lleva campo "Compra" (se pide en Mouser/DigiKey)
Opciones: --placas N (por defecto 1) multiplica las cantidades del BOM_LCSC.csv.
Agrupa por (valor, huella, LCSC). Omite lo excluido del BOM (agujeros, NetTie, puntos de prueba) y lo marcado como
"no montar" en el campo Nota. Sin --sin-red consulta el buscador de JLCPCB (tools/jlc_search.py) y la ficha de la tienda LCSC para cada código
(la tienda LCSC tiene su propio stock, distinto del de JLCPCB: es lo que cuenta para el montaje a mano).
"""
import csv
import json
import os
import urllib.request
import sys
from collections import OrderedDict

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from gen_pcb import PCB, PROJ  # noqa: E402

OUT = os.path.join(PROJ, "fabricacion")


def lcsc_tienda(code):
    """Ficha de la tienda LCSC: (stock, compra mínima, precio unitario en el primer tramo) o None si no existe."""
    req = urllib.request.Request("https://wmsc.lcsc.com/ftps/wm/product/detail?productCode=" + code,
                                 headers={"User-Agent": "Mozilla/5.0"})
    d = (json.load(urllib.request.urlopen(req, timeout=20)) or {}).get("result")
    if not d:
        return None
    precios = d.get("productPriceList") or [{}]
    return d.get("stockNumber"), d.get("minBuyNumber"), precios[0].get("usdPrice")


def main():
    board = pcbnew.LoadBoard(PCB)
    groups = OrderedDict()
    omitidos = []
    compra = {}
    for fp in sorted(board.GetFootprints(), key=lambda f: (f.GetReference()[0], int("".join(c for c in f.GetReference() if c.isdigit()) or 0))):
        ref = fp.GetReference()
        nota = fp.GetFieldText("Note") if fp.HasField("Note") else ""
        if fp.IsExcludedFromBOM() or ref.startswith(("H", "NT", "TP")) or "not fitted" in nota.lower():
            omitidos.append(ref)
            continue
        lcsc = fp.GetFieldText("LCSC") if fp.HasField("LCSC") else ""
        fpn = fp.GetFPIDAsString().split(":")[1]
        key = (lcsc or fp.GetValue(), fpn)                 # una línea por código LCSC (y huella)
        g = groups.setdefault(key, {"vals": [], "refs": [], "lcsc": lcsc})
        if fp.HasField("Compra"):
            compra[lcsc or fp.GetValue()] = fp.GetFieldText("Compra")
        if fp.GetValue() not in g["vals"]:
            g["vals"].append(fp.GetValue())
        g["refs"].append(ref)
    groups = OrderedDict(((" / ".join(g["vals"]), fpn, g["lcsc"]), g["refs"]) for (k, fpn), g in groups.items())

    info, tienda = {}, {}
    if "--sin-red" not in sys.argv:
        import jlc_search
        for (_, _, lcsc) in groups:
            if lcsc and lcsc not in info:
                try:
                    res = [it for it in jlc_search.search(lcsc, 5) if it.get("componentCode") == lcsc]
                    info[lcsc] = res[0] if res else None
                except Exception as e:  # noqa: BLE001
                    print("aviso: no pude consultar", lcsc, e)
                try:
                    tienda[lcsc] = lcsc_tienda(lcsc)
                except Exception as e:  # noqa: BLE001
                    print("aviso: no pude consultar la tienda LCSC", lcsc, e)

    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "BOM_JLCPCB.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
        for (val, fpn, lcsc), refs in groups.items():
            w.writerow([val, ",".join(refs), fpn, lcsc])
    n_basic = n_ext = 0
    with open(os.path.join(OUT, "BOM_detalle.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Quantity", "Footprint", "LCSC Part #", "JLCPCB type", "Stock",
                    "Manufacturer", "Manufacturer part number", "LCSC store stock", "LCSC minimum", "LCSC USD/unit", "Buy from"])
        for (val, fpn, lcsc), refs in groups.items():
            it = info.get(lcsc) or {}
            tipo = {"base": "Basic", "expand": "Extended"}.get(it.get("componentLibraryType"), "?")
            if tipo == "Basic":
                n_basic += 1
            elif tipo == "Extended":
                n_ext += 1
            t = tienda.get(lcsc)
            st, mn, pr = t if t else ("no existe" if lcsc in tienda else "", "", "")
            w.writerow([val, ",".join(refs), len(refs), fpn, lcsc, tipo, it.get("stockCount", ""),
                        it.get("componentBrandEn", ""), it.get("componentModelEn", ""), st, mn, pr,
                        compra.get(lcsc or val, "")])
            aviso = "  <-- " + compra[lcsc] if lcsc in compra else ("  <-- SIN STOCK LCSC" if t is None and lcsc in tienda or (t and not st) else "")
            print("%-22s %-28s %-10s %-9s JLC %-8s LCSC %-9s min %-4s%s" % (val[:22], ",".join(refs)[:28], lcsc, tipo,
                  it.get("stockCount", ""), st, mn, aviso))
    placas = int(sys.argv[sys.argv.index("--placas") + 1]) if "--placas" in sys.argv else 1
    with open(os.path.join(OUT, "BOM_LCSC.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["LCSC Part Number", "Quantity", "Manufacturer Part Number", "Comment", "Designator"])
        for (val, fpn, lcsc), refs in groups.items():
            if not lcsc or lcsc in compra:
                continue
            mpn = (info.get(lcsc) or {}).get("componentModelEn", "")
            # texto único: valor (el primero si hay varios) + huella; evita que LCSC junte "22u/25V" 0805 y 1206
            w.writerow([lcsc, len(refs) * placas, mpn, "%s %s" % (val.split(" / ")[0], fpn), " ".join(refs)])
    print("\n%d líneas (%d Basic, %d Extended); omitidos: %s" % (len(groups), n_basic, n_ext, ", ".join(omitidos)))
    print("escrito:", OUT)


if __name__ == "__main__":
    main()
