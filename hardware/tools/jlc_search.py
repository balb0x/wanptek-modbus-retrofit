"""Consulta el buscador de piezas de JLCPCB (montaje SMT) y muestra: código LCSC, Basic/Extended, stock, fabricante,
referencia, encapsulado y descripción.

Uso:  python jlc_search.py [-n N] [--basic] "búsqueda 1" "búsqueda 2" ...
      (una búsqueda puede ser un código LCSC, p. ej. C25804, o palabras clave, p. ej. "100nF 0603 X7R")
"""
import json
import sys
import urllib.request

URL = "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList"


def search(keyword, n=8, basic_only=False):
    body = {"keyword": keyword, "currentPage": 1, "pageSize": n}
    if basic_only:
        body["componentLibraryType"] = "base"            # filtro del propio buscador (solo Basic)
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    items = (data.get("data") or {}).get("componentPageInfo", {}).get("list") or []
    return items[:n]


def fmt(it):
    tipo = {"base": "BASIC", "expand": "ext"}.get(it.get("componentLibraryType"), it.get("componentLibraryType"))
    pref = " pref" if it.get("preferredComponentFlag") else ""
    return "%-10s %-5s%-5s stock %-9s %-28s %-26s %-12s %s" % (
        it.get("componentCode"), tipo, pref, it.get("stockCount"), (it.get("componentBrandEn") or "")[:28],
        (it.get("componentModelEn") or "")[:26], it.get("componentSpecificationEn") or "", it.get("describe") or "")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    n, basic = 8, False
    if "-n" in args:
        i = args.index("-n"); n = int(args[i + 1]); del args[i:i + 2]
    if "--basic" in args:
        args.remove("--basic"); basic = True
    for kw in args:
        print("== " + kw)
        try:
            for it in search(kw, n, basic):
                print("  " + fmt(it))
        except Exception as e:  # noqa: BLE001
            print("  ERROR", e)
