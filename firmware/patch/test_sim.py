#!/usr/bin/env python3
"""Pruebas del parche Modbus en el simulador uCsim (s51) de SDCC.
Carga firmware_modbus.ihx, prepara la RAM como la tendría el firmware, mete una trama
en el buffer de recepción, ejecuta main_patch y compara la respuesta con la esperada.
"""
import os, re, subprocess, sys

S51 = r"C:\Program Files\SDCC\bin\s51.exe"
MAIN_PATCH = int(re.search(r"([0-9A-F]{8})\s+main_patc",
                 open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "modbus_patch.map")).read()).group(1), 16)

def crc(d):
    c = 0xFFFF
    for b in d:
        c ^= b
        for _ in range(8):
            c = (c >> 1) ^ 0xA001 if c & 1 else c >> 1
    return bytes([c & 0xFF, c >> 8])

def fr(*b):
    d = bytes(b); return d + crc(d)

def run(frame, ram):
    cmds = [f"set memory iram 0x{a:02x} " + " ".join(f"0x{v:02x}" for v in vals)
            for a, vals in ram.items()]
    cmds += ["set memory xram 0x200 0 255 0 0 80 0",
             "set memory xram 0x210 " + " ".join(f"0x{b:02x}" for b in frame),
             f"set memory xram 0x200 {len(frame)}",
             "set memory sfr 0x81 0x83", f"pc 0x{MAIN_PATCH:04x}", "break 0x0034", "run",
             "dump xram 0x200 0x207", "dump xram 0x240 0x26f", "dump iram 0x08 0x0b",
             "dump iram 0x20 0x20", "quit"]
    out = subprocess.run([S51, "-t", "8052", "firmware_modbus.ihx"], input="\n".join(cmds) + "\n",
                         capture_output=True, text=True, timeout=60).stdout
    if "Breakpoint" not in out:
        raise RuntimeError("no llegó al breakpoint:\n" + out[-800:])
    mem = {}
    for m in re.finditer(r"^0x([0-9a-f]{2,4})\s+((?:[0-9a-f]{2} ?)+)", out, re.M):
        base = int(m.group(1), 16)
        for i, h in enumerate(m.group(2).split()):
            mem[base + i] = int(h, 16)
    return mem, out

BASE_RAM = {0x08: [0x04, 0xB0, 0x07, 0xD0],   # Vset 12.00 V, Iset 2.000 A
            0x0D: [0x00], 0x10: [0x00, 0x00], # ID 0, modo normal, baudios 0
            0x20: [0x40],                     # salida ON
            0x6A: [0x04, 0xAF], 0x6E: [0x01, 0x23]}

def ram(**kw):
    r = {k: list(v) for k, v in BASE_RAM.items()}
    if 'id' in kw: r[0x0D] = [kw['id']]
    if 'mode' in kw: r[0x10][0] = kw['mode']
    if 'bits' in kw: r[0x20] = [kw['bits']]
    return r

def regs_le(vals):   # registros de datos en little-endian
    return b"".join(bytes([v & 0xFF, v >> 8]) for v in vals)

CASES = []
def case(name, frame, r, expect, check=None):
    CASES.append((name, frame, r, expect, check))

# --- lecturas ---
case("0x03 leer 8 registros (ID 0)", fr(0, 3, 0, 0, 0, 8), ram(),
     fr(0, 3, 16, 0x01, 0x00, 0, 0, *regs_le([0x04AF, 0x0123, 1200, 2000, 3100, 10200])))
case("0x03 leer V/I reales (reg 2..3)", fr(0, 3, 0, 2, 0, 2), ram(),
     fr(0, 3, 4, *regs_le([0x04AF, 0x0123])))
case("0x03 big-endian (bit 0x20.4)", fr(0, 3, 0, 2, 0, 1), ram(bits=0x50),
     fr(0, 3, 2, 0x04, 0xAF))
case("0x03 estado0 con salida OFF + big-endian", fr(0, 3, 0, 0, 0, 1), ram(bits=0x10),
     fr(0, 3, 2, 0x08, 0x00))
case("0x03 con ID 1", fr(1, 3, 0, 4, 0, 2), ram(id=1),
     fr(1, 3, 4, *regs_le([1200, 2000])))
case("0x03 ID distinto -> sin respuesta", fr(5, 3, 0, 0, 0, 8), ram(), None)
case("CRC erróneo -> sin respuesta", bytes([0, 3, 0, 0, 0, 8, 0x45, 0xDE]), ram(), None)
case("0x03 fuera de rango -> excepción 02", fr(0, 3, 0, 6, 0, 3), ram(), fr(0, 0x83, 2))
case("0x03 cantidad 0 -> excepción 03", fr(0, 3, 0, 0, 0, 0), ram(), fr(0, 0x83, 3))
case("función 0x04 -> excepción 01", fr(0, 4, 0, 0, 0, 1), ram(), fr(0, 0x84, 1))
# --- bobinas ---
case("0x01 leer bobina de salida", fr(0, 1, 0, 0, 0, 1), ram(), fr(0, 1, 1, 1))
case("0x01 leer 6 bobinas (ON, big, CC)", fr(0, 1, 0, 0, 0, 6), ram(bits=0x51),
     fr(0, 1, 1, 0b011001))
case("0x05 salida OFF", fr(0, 5, 0, 0, 0, 0), ram(), fr(0, 5, 0, 0, 0, 0),
     lambda m: m[0x20] & 0x40 == 0)
case("0x05 salida ON (estaba OFF)", fr(0, 5, 0, 0, 0xFF, 0), ram(bits=0x00),
     fr(0, 5, 0, 0, 0xFF, 0), lambda m: m[0x20] & 0x40 == 0x40)
case("0x05 valor inválido -> excepción 03", fr(0, 5, 0, 0, 0x12, 0x34), ram(), fr(0, 0x85, 3))
case("0x05 en el menú -> excepción 06", fr(0, 5, 0, 0, 0, 0), ram(mode=4), fr(0, 0x85, 6),
     lambda m: m[0x20] & 0x40 == 0x40)
# --- escritura de registros ---
case("0x10 V=5,00 V e I=1,500 A (little-endian)",
     fr(0, 0x10, 0, 1, 0, 2, 4, 0xF4, 0x01, 0xDC, 0x05), ram(), fr(0, 0x10, 0, 1, 0, 2),
     lambda m: (m[8], m[9], m[10], m[11]) == (0x01, 0xF4, 0x05, 0xDC))
case("0x10 V=40,00 V se limita a 31,00 V",
     fr(0, 0x10, 0, 1, 0, 1, 2, 0xA0, 0x0F), ram(), fr(0, 0x10, 0, 1, 0, 1),
     lambda m: (m[8], m[9]) == (0x0C, 0x1C))
case("0x10 control: salida OFF",
     fr(0, 0x10, 0, 0, 0, 1, 2, 0x00, 0x00), ram(), fr(0, 0x10, 0, 0, 0, 1),
     lambda m: m[0x20] & 0x40 == 0)
case("0x10 control+V+I a la vez",
     fr(0, 0x10, 0, 0, 0, 3, 6, 0x01, 0x00, 0xE8, 0x03, 0x64, 0x00), ram(bits=0x00),
     fr(0, 0x10, 0, 0, 0, 3),
     lambda m: m[0x20] & 0x40 == 0x40 and (m[8], m[9], m[10], m[11]) == (0x03, 0xE8, 0x00, 0x64))
case("0x10 byte count incorrecto -> excepción 03",
     fr(0, 0x10, 0, 1, 0, 1, 4, 0xF4, 0x01, 0, 0), ram(), fr(0, 0x90, 3))
case("0x10 registro 3 -> excepción 02",
     fr(0, 0x10, 0, 3, 0, 1, 2, 0, 0), ram(), fr(0, 0x90, 2))

os.chdir(os.path.dirname(os.path.abspath(__file__)))
fails = 0
for name, frame, r, expect, check in CASES:
    mem, out = run(frame, r)
    txlen = mem[0x202]
    got = bytes(mem[0x240 + i] for i in range(txlen)) if txlen else None
    if txlen and mem[0x203] != 1: got = b"?" + (got or b"")
    ok = got == expect and (check is None or check(mem))
    fails += not ok
    print(f"{'OK  ' if ok else 'FALLO'} {name}")
    if not ok:
        print("     esperado:", expect.hex(" ") if expect else None)
        print("     obtenido:", got.hex(" ") if got else None,
              " RAM 08-0B:", " ".join(f"{mem[a]:02x}" for a in range(8, 12)), " 0x20:", hex(mem[0x20]))
print(f"\n{len(CASES) - fails}/{len(CASES)} pruebas correctas")
sys.exit(1 if fails else 0)
