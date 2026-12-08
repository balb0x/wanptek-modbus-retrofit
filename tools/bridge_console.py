#!/usr/bin/env python3
"""Network console of the Wi-Fi bridge (firmware/esp32-bridge), TCP port 23.

The password is the OTA one: WANPTEK_OTA_PASS from the environment or from firmware/esp32-bridge/.env.

    python tools/bridge_console.py                 interactive (Ctrl+C or "bye" to leave)
    python tools/bridge_console.py st              run commands and print what comes back
    python tools/bridge_console.py "v 5" "i 1" st
    python tools/bridge_console.py --host 192.168.1.50 st
"""
import argparse
import os
import socket
import sys
import threading
import time

ENV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "firmware", "esp32-bridge", ".env")


def password():
    pw = os.environ.get("WANPTEK_OTA_PASS", "")
    if not pw and os.path.isfile(ENV):
        with open(ENV, encoding="utf-8") as f:
            for line in f:
                key, _, value = line.strip().partition("=")
                if key == "WANPTEK_OTA_PASS":
                    pw = value.strip()
    if not pw:
        sys.exit("no password: set WANPTEK_OTA_PASS or create firmware/esp32-bridge/.env")
    return pw


def read_until_quiet(s, quiet=0.6, limit=30.0):
    """Reads until nothing arrives for `quiet` seconds (or `limit`), returns the text."""
    s.settimeout(quiet)
    out, t0 = b"", time.time()
    while time.time() - t0 < limit:
        try:
            chunk = s.recv(4096)
        except socket.timeout:
            break
        if not chunk:
            break
        out += chunk
    return out.decode("utf-8", "replace")


PROMPT = b"> \r\n"


def read_until_prompt(s, limit=120.0):
    """Reads one command's output: the firmware ends every command with a "> " line."""
    s.settimeout(limit)
    out = b""
    while not out.endswith(PROMPT):
        try:
            chunk = s.recv(4096)
        except socket.timeout:
            break
        if not chunk:
            break
        out += chunk
    return out[: -len(PROMPT)] if out.endswith(PROMPT) else out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("commands", nargs="*")
    ap.add_argument("--host", default="wanptek.local")
    ap.add_argument("--port", type=int, default=23)
    a = ap.parse_args()

    try:
        s = socket.create_connection((a.host, a.port), timeout=10)
    except ConnectionRefusedError:
        sys.exit(f"{a.host} answered but port {a.port} is closed: is the board running firmware/esp32-bridge "
                 "(not the bring-up firmware)?")
    except OSError as e:
        sys.exit(f"cannot reach {a.host}:{a.port}: {e} (try --host <IP>)")
    read_until_quiet(s, 0.5)  # banner
    s.sendall((password() + "\n").encode())
    reply = read_until_quiet(s, 0.5)
    if not reply.lstrip().startswith("ok"):
        sys.exit(reply.strip() or "no answer")

    if a.commands:
        for cmd in a.commands:
            s.sendall((cmd + "\n").encode())
            text = read_until_prompt(s).decode("utf-8", "replace")
            print(text.rstrip())
        s.sendall(b"bye\n")
        s.close()
        return

    print(reply.rstrip())

    def reader():
        s.settimeout(None)
        while True:
            try:
                chunk = s.recv(4096)
            except OSError:
                break
            if not chunk:
                print("\n(connection closed)")
                os._exit(0)
            sys.stdout.write(chunk.decode("utf-8", "replace"))
            sys.stdout.flush()

    threading.Thread(target=reader, daemon=True).start()
    try:
        for line in sys.stdin:
            s.sendall(line.encode())
    except KeyboardInterrupt:
        pass
    s.close()


if __name__ == "__main__":
    main()
