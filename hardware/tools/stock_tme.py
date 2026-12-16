"""Stock y precio en TME con la API oficial v2 (api.tme.eu, OAuth 2.0 client credentials).

Credenciales: variables de entorno de usuario TME_TOKEN (50 caracteres) y TME_SECRET (20), las "private keys" de la
aplicación en developers.tme.eu. En Windows se leen primero del registro de usuario (HKCU\\Environment), así un
secreto regenerado con setx vale sin abrir otra consola; si no están allí, del entorno del proceso.
Los tokens creados después del 14-5-2026 solo funcionan con la v2: la firma HMAC de la v1 da 403 E_AUTHORIZATION_FAILED.
TME usa SUS símbolos (no siempre la referencia del fabricante): cada MPN se busca primero por mpns[] y, si no, por texto.
Hay que pasar country en cada consulta (con la cabecera request-context: anonymous, sin él da 400 E_SEARCH_ERROR).

Uso:
  python stock_tme.py MPN [MPN...]          -> símbolo TME, stock y precio de cada referencia
  python stock_tme.py --bom [fichero.csv]   -> todas las líneas (por defecto fabricacion/BOM_DigiKey_todo.csv)
  python stock_tme.py --buscar PALABRAS     -> búsqueda libre (primeros resultados con stock)
"""
import base64
import csv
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
PAIS, MONEDA, IDIOMA = "ES", "EUR", "es"
_token = {"valor": None, "caduca": 0.0}


def credencial(n):
    v = None
    if os.name == "nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                v = winreg.QueryValueEx(k, n)[0]
        except OSError:
            v = None
    v = v or os.environ.get(n)
    if not v:
        sys.exit("falta la variable de entorno " + n)
    return v.strip()


def _abrir(req):
    for intento in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            cuerpo = e.read().decode("utf-8", "replace")[:300]
            if e.code == 429 and intento < 3:
                time.sleep(1.5 * (intento + 1))
                continue
            raise RuntimeError("HTTP %d %s: %s" % (e.code, req.full_url.split("?")[0], cuerpo)) from None


def token():
    """Access token (Bearer) de /auth/token; dura 300 s, se renueva con margen."""
    if _token["valor"] and time.time() < _token["caduca"]:
        return _token["valor"]
    basic = base64.b64encode(("%s:%s" % (credencial("TME_TOKEN"), credencial("TME_SECRET"))).encode()).decode()
    req = urllib.request.Request(API + "auth/token", data=b"grant_type=client_credentials",
                                 headers={"Authorization": "Basic " + basic,
                                          "Content-Type": "application/x-www-form-urlencoded"})
    d = _abrir(req)
    _token["valor"] = d["access_token"]
    _token["caduca"] = time.time() + int(d.get("expires_in", 300)) - 30
    return _token["valor"]


def api(ruta, params):
    """GET firmado con Bearer. params: lista de pares (clave, valor); las listas van como clave[]=v repetida."""
    url = API + ruta + "?" + urllib.parse.urlencode([("country", PAIS)] + list(params), safe="[]")
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + token(), "Accept-Language": IDIOMA,
                                               "request-context": "anonymous", "Accept": "application/json"})
    d = _abrir(req)
    if d.get("status") != "OK":
        raise RuntimeError("%s: %s" % (ruta, json.dumps(d)[:300]))
    return d["data"]


def _lista(clave, valores):
    return [(clave + "[]", v) for v in valores]


def buscar(texto, solo_stock=False, limite=20):
    p = [("scope[]", "products"), ("phrase", texto[:40]), ("limit", limite)]
    if solo_stock:
        p.append(("filter[in_stock]", "true"))
    return api("products/search", p)["products"]["elements"] or []


def por_mpn(mpn):
    return api("products", _lista("mpns", [mpn]))["elements"] or []


def precios(simbolos):
    """{símbolo: {"stock": n, "tramos": [(cantidad, precio sin IVA), ...]}}, de 50 en 50."""
    r = {}
    for i in range(0, len(simbolos), 50):
        p = [("currency", MONEDA), ("scope[]", "prices"), ("scope[]", "stock")] + _lista("symbols", simbolos[i:i + 50])
        for x in api("products/data", p)["elements"] or []:
            pr = x.get("prices") or {}
            tramos = [(t["amount"], t["price"]) for t in pr.get("elements") or []]
            if pr.get("type") == "GROSS":
                iva = 1 + (pr.get("tax") or {}).get("rate", 0) / 100
                tramos = [(a, round(v / iva, 4)) for a, v in tramos]
            r[x["symbol"]] = {"stock": x.get("stock_quantity") or 0, "tramos": tramos}
    return r


def norm(s):
    return re.sub(r"[^A-Z0-9]", "", (s or "").upper())


def _mpn(x):
    return (x.get("manufacturer_symbols") or [x["symbol"]])[0]


def resumen(mpn, cant=1):
    lista = por_mpn(mpn)
    if not lista:
        lista = buscar(mpn)
    # prioridad: referencia del fabricante idéntica; si no, que empiece igual (TME añade sufijos de embalaje)
    def refs(x):
        return [norm(s) for s in (x.get("manufacturer_symbols") or [])] + [norm(x["symbol"])]
    exactos = [x for x in lista if norm(mpn) in refs(x)]
    cand = exactos or [x for x in lista if any(r.startswith(norm(mpn)) for r in refs(x))]
    if not cand:
        return {"mpn": mpn, "error": "no encontrado (%d resultados de búsqueda)" % len(lista)}
    pr = precios([x["symbol"] for x in cand[:10]])
    mejor = None
    for x in cand[:10]:
        q = pr.get(x["symbol"]) or {}
        stock = q.get("stock", 0)
        precio = None
        for a, v in q.get("tramos") or []:
            if a <= max(cant, x.get("minimal_amount") or 1):
                precio = v
        r = {"mpn": _mpn(x), "tme": x["symbol"], "fab": (x.get("manufacturer") or {}).get("name"), "stock": stock,
             "min": x.get("minimal_amount"), "mult": x.get("multiples"), "precio": precio}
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
        lista = buscar(" ".join(a[1:]), solo_stock=True, limite=15)
        pr = precios([x["symbol"] for x in lista]) if lista else {}
        for x in lista:
            q = pr.get(x["symbol"]) or {}
            print("%-26s TME %-24s %-16s stock %7s  %s" % (_mpn(x), x["symbol"],
                  ((x.get("manufacturer") or {}).get("name") or "")[:16], q.get("stock"), x.get("description")))
    elif a[0] == "--bom":
        f = a[1] if len(a) > 1 else os.path.join(AQUI, "..", "WanptekWifiBridge", "fabricacion", "BOM_DigiKey_todo.csv")
        with open(f, encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                n = int(row["Quantity"])
                print(linea(resumen(row["Manufacturer Part Number"], n), n), "x%d" % n, row["Customer Reference"])
                time.sleep(0.6)
    else:
        for m in a:
            print(linea(resumen(m)))


if __name__ == "__main__":
    main()
