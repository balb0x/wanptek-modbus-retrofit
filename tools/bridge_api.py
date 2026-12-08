#!/usr/bin/env python3
"""HTTP API client of the Wi-Fi bridge (firmware/esp32-bridge, layer 2).

The token is WANPTEK_API_TOKEN from the environment or from firmware/esp32-bridge/.env.

    python tools/bridge_api.py status
    python tools/bridge_api.py set --v 5 --i 1
    python tools/bridge_api.py on | off | arm | disarm | rearm
    python tools/bridge_api.py limits [--trip 3] [--vlimit 12] [--ilimit 2] [--autoarm 0|1]
    python tools/bridge_api.py events [--after N]
    python tools/bridge_api.py install-token     stores the token on the board (through the console, port 23)
Options: --host wanptek.local (or the IP).
"""
import argparse
import json
import os
import socket
import sys
import urllib.error
import urllib.parse
import urllib.request

ENV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "firmware", "esp32-bridge", ".env")


def env_value(key):
    v = os.environ.get(key, "")
    if not v and os.path.isfile(ENV):
        with open(ENV, encoding="utf-8") as f:
            for line in f:
                k, _, value = line.strip().partition("=")
                if k == key:
                    v = value.strip()
    if not v:
        sys.exit(f"no {key}: set it in the environment or in firmware/esp32-bridge/.env")
    return v


def call(host, method, path, body=None, auth=True, timeout=30):
    url = f"http://{host}{path}"
    data = json.dumps(body).encode() if body is not None else (b"" if method == "POST" else None)
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if auth:
        req.add_header("Authorization", "Bearer " + env_value("WANPTEK_API_TOKEN"))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except ValueError:
            return e.code, {"error": e.reason}
    except (urllib.error.URLError, socket.timeout) as e:
        sys.exit(f"cannot reach {host}: {e}")


def show_status(s):
    p = s["supply"]
    if p["link"]:
        mode = ("ON " + ("CC" if p["cc"] else "CV")) if p["on"] else "off"
        print(f"supply  {mode:7} {p['v']:6.2f} V {p['i']:6.3f} A | set {p['vset']:.2f} V {p['iset']:.3f} A"
              f" | max {p['vmax']:.2f} V {p['imax']:.3f} A")
    else:
        print(f"supply  no Modbus link ({p['errors']} errors)")
    n = s["ina"]
    print(f"bridge  {s['arm']:9} INA {n['vbus']:.3f} V {n['i']:.3f} A (peak {n['peak']:.3f} A)"
          f" | trip {s['trip']:.2f} A | Wi-Fi {s['rssi']} dBm | up {s['uptime']:.0f} s")


def install_token(host):
    tok, pw = env_value("WANPTEK_API_TOKEN"), env_value("WANPTEK_OTA_PASS")
    s = socket.create_connection((host, 23), timeout=10)
    s.settimeout(3)
    s.recv(4096)
    s.sendall((pw + "\n").encode())
    if b"ok" not in s.recv(4096):
        sys.exit("console login failed")
    s.sendall(("apitoken " + tok + "\n").encode())
    out = b""
    try:
        while b"stored" not in out and b"use at least" not in out:
            out += s.recv(4096)
    except socket.timeout:
        pass
    s.sendall(b"bye\n")
    s.close()
    print("API token stored on the board" if b"stored" in out else "the board did not confirm the token")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["status", "set", "on", "off", "arm", "disarm", "rearm", "limits", "events",
                                    "install-token"])
    ap.add_argument("--host", default="wanptek.local")
    ap.add_argument("--v", type=float)
    ap.add_argument("--i", type=float)
    ap.add_argument("--trip", type=float)
    ap.add_argument("--vlimit", type=float)
    ap.add_argument("--ilimit", type=float)
    ap.add_argument("--autoarm", type=int, choices=[0, 1])
    ap.add_argument("--after", type=int, default=0)
    ap.add_argument("--json", action="store_true", help="print the raw JSON")
    a = ap.parse_args()

    if a.cmd == "install-token":
        install_token(a.host)
        return
    if a.cmd == "status":
        code, r = call(a.host, "GET", "/api/status", auth=False)
    elif a.cmd == "events":
        code, r = call(a.host, "GET", f"/api/events?after={a.after}", auth=False)
        if code == 200 and not a.json:
            for e in r["events"]:
                print(f"[{e['ms'] / 1000:8.1f}] {e['text']}")
            return
    elif a.cmd == "set":
        body = {k: v for k, v in (("v", a.v), ("i", a.i)) if v is not None}
        if not body:
            sys.exit("give --v and/or --i")
        code, r = call(a.host, "POST", "/api/set", body)
    elif a.cmd in ("on", "off"):
        code, r = call(a.host, "POST", "/api/output", {"on": a.cmd == "on"})
    elif a.cmd in ("arm", "disarm", "rearm"):
        code, r = call(a.host, "POST", f"/api/{a.cmd}")
    else:  # limits
        body = {k: v for k, v in (("trip", a.trip), ("vlimit", a.vlimit), ("ilimit", a.ilimit),
                                  ("autoarm", a.autoarm)) if v is not None}
        code, r = call(a.host, "POST", "/api/limits", body) if body else call(a.host, "GET", "/api/limits", auth=False)

    if code != 200:
        sys.exit(f"HTTP {code}: {r.get('error', r)}")
    if a.json or "supply" not in r:
        print(json.dumps(r, indent=2))
    else:
        show_status(r)


if __name__ == "__main__":
    main()
