"""Stock y precio en TME con la API oficial (api.tme.eu, firma HMAC-SHA1).

Credenciales: variables de entorno TME_TOKEN y TME_SECRET (developers.tme.eu; basta el token anónimo). Si el proceso
no las ve (creadas con setx después de abrir la consola) se leen del registro de usuario de Windows.
TME usa SUS símbolos (no siempre la referencia del fabricante): cada MPN se busca primero con Products/Search.

Uso:
  python stock_tme.py MPN [MPN...]          -> símbolo TME, stock y precio de cada referencia
  python stock_tme.py --bom [fichero.csv]   -> todas las líneas (por defecto fabricacion/BOM_DigiKey_todo.csv)
  python stock_tme.py --buscar PALABRAS     -> búsqueda libre (primeros resultados con stock)
"""
import base64
import csv
import hashlib
import hmac
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")
API = "https://api.tme.eu/"
AQUI = os.path.dirname(os.path.abspath(__file__))
PAIS, MONEDA, IDIOMA = "ES", "EUR", "ES"


def credencial(n):
    v = os.environ.get(n)
    if not v and os.name == "nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                v = winreg.QueryValueEx(k, n)[0]
        except OSError:
            v = None
    if not v:
        sys.exit("falta la variable de entorno " + n)
    return v


def _q(s):
    return urllib.parse.quote(str(s), safe="~")


def api(accion, params):
    """POST firmado: ApiSignature = base64(HMAC-SHA1(secret, 'POST&' + url + '&' + parámetros ordenados))."""
    url = API + accion + ".json"
    p = dict(params, Token=credencial("TME_TOKEN"))
    cuerpo = "&".join("%s=%s" % (_q(k), _q(v)) for k, v in sorted(p.items()))
    base = "POST&" + _q(url) + "&" + _q(cuerpo)
    firma = base64.b64encode(hmac.new(credencial("TME_SECRET").encode(), base.encode(), hashlib.sha1).digest()).decode()
    p["ApiSignature"] = firma
    req = urllib.request.Request(url, data=urllib.parse.urlencode(p).encode(),
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            d = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise RuntimeError("HTTP %d %s: %s" % (e.code, accion, e.read().decode("utf-8", "replace")[:300])) from None
    if d.get("Status") != "OK":
        raise RuntimeError("%s: %s %s" % (accion, d.get("Status"), d.get("Error", "")))
    return d["Data"]


def comun():
    return {"Country": PAIS, "Language": IDIOMA}


def buscar(texto, solo_stock=False):
    p = dict(comun(), SearchPlain=texto)
    if solo_stock:
        p["SearchWithStock"] = "true"
    return api("Products/Search", p).get("ProductList") or []


def precios(simbolos):
    p = dict(comun(), Currency=MONEDA, GrossPrices="false")
    for i, s in enumerate(simbolos):
        p["SymbolList[%d]" % i] = s
    return {x["Symbol"]: x for x in api("Products/GetPricesAndStocks", p).get("ProductList") or []}


def norm(s):
    return re.sub(r"[^A-Z0-9]", "", (s or "").upper())


def resumen(mpn, cant=1):
    lista = buscar(mpn)
    # prioridad: referencia del fabricante idéntica; si no, que empiece igual (TME añade sufijos de embalaje)
    exactos = [x for x in lista if norm(x.get("OriginalSymbol")) == norm(mpn) or norm(x.get("Symbol")) == norm(mpn)]
    cand = exactos or [x for x in lista if norm(x.get("OriginalSymbol")).startswith(norm(mpn))]
    if not cand:
        return {"mpn": mpn, "error": "no encontrado (%d resultados de búsqueda)" % len(lista)}
    pr = precios([x["Symbol"] for x in cand[:10]])
    mejor = None
    for x in cand[:10]:
        q = pr.get(x["Symbol"]) or {}
        stock = q.get("Amount", 0)
        precio = None
        for t in q.get("PriceList") or []:
            if t["Amount"] <= max(cant, x.get("MinAmount", 1)):
                precio = t["PriceValue"]
        r = {"mpn": x.get("OriginalSymbol"), "tme": x["Symbol"], "fab": x.get("Producer"), "stock": stock,
             "min": x.get("MinAmount"), "mult": x.get("Multiples"), "precio": precio}
        if mejor is None or (stock >= cant) > (mejor["stock"] >= cant):
            mejor = r
    return mejor


def linea(r, cant=None):
    if r.get("error"):
        return "   %-28s  %s" % (r["mpn"], r["error"])
    ok = "OK " if r["stock"] and (cant is None or r["stock"] >= cant) else "-- "
    return "%s%-26s TME %-24s %-16s stock %7s  mín %s x%s  %s €/ud (sin IVA)" % (
        ok, r["mpn"], r["tme"], (r["fab"] or "")[:16], r["stock"], r["min"], r["mult"], r["precio"])


def main():
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    if a[0] == "--buscar":
        lista = buscar(" ".join(a[1:]), solo_stock=True)[:15]
        pr = precios([x["Symbol"] for x in lista]) if lista else {}
        for x in lista:
            q = pr.get(x["Symbol"]) or {}
            print("%-26s TME %-24s %-16s stock %7s  %s" % (x.get("OriginalSymbol"), x["Symbol"], x.get("Producer", "")[:16],
                  q.get("Amount"), x.get("Description")))
    elif a[0] == "--bom":
        f = a[1] if len(a) > 1 else os.path.join(AQUI, "..", "WanptekWifiBridge", "fabricacion", "BOM_DigiKey_todo.csv")
        with open(f, encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                n = int(row["Quantity"])
                print(linea(resumen(row["Manufacturer Part Number"], n), n), "x%d" % n, row["Customer Reference"])
                time.sleep(0.5)
    else:
        for m in a:
            print(linea(resumen(m)))


if __name__ == "__main__":
    main()
