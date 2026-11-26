#!/usr/bin/env python3
"""Genera la imagen parcheada: original + modbus_patch.ihx + 4 saltos.
Uso: python build_image.py ../dumps/volcado_original.bin firmware_modbus.bin
"""
import re, sys, hashlib

ORIG, OUT = sys.argv[1], sys.argv[2]
FREE_START, FREE_END = 0x20A0, 0x3800

img = bytearray(open(ORIG, 'rb').read())
assert len(img) == 16384, "el volcado debe tener 16 kB"
orig = bytes(img)

# --- símbolos ---
sym = {}   # del .map de sdld (trunca los nombres a 9 caracteres)
for m in re.finditer(r'\b([0-9A-F]{8})\s+(isr_patch|init_patc|main_patc|patch_end)',
                     open('modbus_patch.map').read()):
    name = {'init_patc': 'init_patch', 'main_patc': 'main_patch'}.get(m.group(2), m.group(2))
    sym[name] = int(m.group(1), 16)
for k in ('isr_patch', 'init_patch', 'main_patch', 'patch_end'):
    assert k in sym, f"símbolo {k} no encontrado"

# --- código del parche ---
lo, hi = 0xFFFF, 0
for line in open('modbus_patch.ihx'):
    line = line.strip()
    n, addr, typ = int(line[1:3], 16), int(line[3:7], 16), int(line[7:9], 16)
    if typ != 0: continue
    data = bytes.fromhex(line[9:9 + 2 * n])
    assert FREE_START <= addr and addr + n <= FREE_END, f"fuera de zona libre: {addr:#x}"
    for i, b in enumerate(data):
        assert img[addr + i] == 0xFF, f"{addr+i:#06x} no está vacío"
        img[addr + i] = b
    lo, hi = min(lo, addr), max(hi, addr + n)

# --- saltos (dirección, bytes originales esperados, bytes nuevos) ---
def j(op, t): return bytes([op, t >> 8, t & 0xFF])
hooks = [
    (0x002B, bytes.fromhex('0203c3'), j(0x02, sym['isr_patch'])),
    (0x002E, bytes.fromhex('122012'), j(0x12, sym['init_patch'])),
    (0x0109, bytes.fromhex('020034'), j(0x02, sym['main_patch'])),
    (0x0500, bytes.fromhex('308271'), j(0x02, 0x0580)),
]
for a, old, new in hooks:
    assert img[a:a + 3] == old, f"{a:#06x}: esperado {old.hex()} hay {img[a:a+3].hex()}"
    img[a:a + 3] = new

open(OUT, 'wb').write(img)
diff = [i for i in range(len(img)) if img[i] != orig[i]]
outside = [i for i in diff if not (lo <= i < hi) and i not in
           {a + k for a, _, _ in hooks for k in range(3)}]
assert not outside, f"cambios inesperados: {[hex(i) for i in outside]}"
print(f"Parche: {lo:#06x}-{hi - 1:#06x} ({hi - lo} bytes)  símbolos: " +
      ", ".join(f"{k}={v:#06x}" for k, v in sym.items()))
for a, old, new in hooks:
    print(f"  {a:#06x}: {old.hex(' ')} -> {new.hex(' ')}")
print(f"Bytes cambiados en total: {len(diff)} (12 de enganche + código nuevo)")
print(f"SHA-256 {OUT}: {hashlib.sha256(img).hexdigest()}")
