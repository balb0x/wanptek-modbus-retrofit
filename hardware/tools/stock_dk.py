"""Stock y precio en DigiKey con la API oficial (Product Information v4).

Credenciales: variables de entorno DIGIKEY_CLIENT_ID y DIGIKEY_CLIENT_SECRET (si el proceso no las ve porque se
crearon con setx después de abrir la consola, se leen del registro de usuario de Windows).

Uso:
  python stock_dk.py MPN [MPN...]          -> stock, precio y fecha prevista de cada referencia
  python stock_dk.py --bom [fichero.csv]   -> todas las líneas del BOM (por defecto BOM_DigiKey_todo.csv)
  python stock_dk.py --sust MPN            -> sustitutos que da DigiKey para esa referencia
  python stock_dk.py --buscar PALABRAS     -> búsqueda por palabras clave, solo con stock
  python stock_dk.py --raw MPN             -> respuesta JSON completa (depuración)
"""
import csv
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")
API = "https://api.digikey.com"
AQUI = os.path.dirname(os.path.abspath(__file__))
_token = None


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


def _pedir(req):
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        cuerpo = e.read().decode("utf-8", "replace")[:300]
        if e.code == 404:
            return None
        raise RuntimeError("HTTP %d %s: %s" % (e.code, req.full_url, cuerpo)) from None


def token():
    global _token
    if _token is None:
        datos = urllib.parse.urlencode({"client_id": credencial("DIGIKEY_CLIENT_ID"),
                                        "client_secret": credencial("DIGIKEY_CLIENT_SECRET"),
                                        "grant_type": "client_credentials"}).encode()
        _token = _pedir(urllib.request.Request(API + "/v1/oauth2/token", data=datos))["access_token"]
    return _token


def api(ruta, cuerpo=None):
    h = {"Authorization": "Bearer " + token(), "X-DIGIKEY-Client-Id": credencial("DIGIKEY_CLIENT_ID"),
         "X-DIGIKEY-Locale-Site": "ES", "X-DIGIKEY-Locale-Language": "es", "X-DIGIKEY-Locale-Currency": "EUR",
         "Accept": "application/json"}
    data = None
    if cuerpo is not None:
        data = json.dumps(cuerpo).encode()
        h["Content-Type"] = "application/json"
    return _pedir(urllib.request.Request(API + ruta, data=data, headers=h))


def detalle(mpn):
    return api("/products/v4/search/%s/productdetails" % urllib.parse.quote(mpn, safe=""))


def resumen(mpn, cant=1):
    """dict con stock total, variante en cinta cortada (o la primera), precio para 'cant' y aviso de plazo."""
    d = detalle(mpn)
    if not d or not d.get("Product"):
        return {"mpn": mpn, "error": "no encontrado"}
    p = d["Product"]
    vars_ = p.get("ProductVariations") or []
    v = next((x for x in vars_ if "Cut Tape" in (x.get("PackageType") or {}).get("Name", "")
              or "CT" in (x.get("PackageType") or {}).get("Name", "")), vars_[0] if vars_ else {})
    precio = None
    for t in v.get("StandardPricing") or []:
        if t["BreakQuantity"] <= cant:
            precio = t["UnitPrice"]
    return {"mpn": p.get("ManufacturerProductNumber"), "fab": (p.get("Manufacturer") or {}).get("Name"),
            "dk": v.get("DigiKeyProductNumber"), "stock": p.get("QuantityAvailable", 0),
            "estado": (p.get("ProductStatus") or {}).get("Status"), "precio": precio,
            "semanas": p.get("ManufacturerLeadWeeks"), "desc": (p.get("Description") or {}).get("ProductDescription")}


def linea(r, cant=None):
    if r.get("error"):
        return "%-28s  %s" % (r["mpn"], r["error"])
    ok = "OK " if r["stock"] and (cant is None or r["stock"] >= cant) else "-- "
    return "%s%-28s %-22s stock %7s  %s €/ud  plazo fab. %s sem  %s" % (
        ok, r["mpn"], (r["fab"] or "")[:22], r["stock"], r["precio"], r["semanas"], r["estado"] or "")


def main():
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    if a[0] == "--raw":
        print(json.dumps(detalle(a[1]), indent=1, ensure_ascii=False))
    elif a[0] == "--sust":
        s = api("/products/v4/search/%s/substitutions" % urllib.parse.quote(a[1], safe="")) or {}
        for x in s.get("ProductSubstitutes") or []:
            print("%-28s %-22s stock %7s  %s  %s" % (x.get("ManufacturerProductNumber"),
                  (x.get("Manufacturer") or {}).get("Name", "")[:22], x.get("QuantityAvailable"),
                  x.get("SubstituteType"), x.get("Description")))
    elif a[0] == "--buscar":
        cuerpo = {"Keywords": " ".join(a[1:]), "Limit": 15, "Offset": 0,
                  "FilterOptionsRequest": {"SearchOptions": ["InStock"]},
                  "SortOptions": {"Field": "QuantityAvailable", "SortOrder": "Descending"}}
        r = api("/products/v4/search/keyword", cuerpo) or {}
        for x in r.get("Products") or []:
            print("%-28s %-22s stock %8s  %s €  %s" % (x.get("ManufacturerProductNumber"),
                  (x.get("Manufacturer") or {}).get("Name", "")[:22], x.get("QuantityAvailable"), x.get("UnitPrice"),
                  (x.get("Description") or {}).get("ProductDescription")))
    elif a[0] == "--bom":
        f = a[1] if len(a) > 1 else os.path.join(AQUI, "..", "WanptekWifiBridge", "fabricacion", "BOM_DigiKey_todo.csv")
        with open(f, encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                n = int(row["Quantity"])
                print(linea(resumen(row["Manufacturer Part Number"], n), n), "x%d" % n, row["Customer Reference"])
                time.sleep(0.3)
    else:
        for m in a:
            print(linea(resumen(m)))


if __name__ == "__main__":
    main()
