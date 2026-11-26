import subprocess, re
S51 = r"C:\Program Files\SDCC\bin\s51.exe"
def run(xram, scon, sbuf, sfrs=0):
    cmds = ["set memory xram 0x200 " + " ".join(str(v) for v in xram[:6]),
            "set memory xram 0x241 0x77",
            f"set memory sfr 0xf8 0x{scon:02x}", f"set memory sfr 0x9a 0x{sbuf:02x}",
            f"set memory sfr 0x91 0x{sfrs:02x}",
            "set memory sfr 0x81 0x90", "set memory sfr 0xe0 0x5a", "set memory sfr 0xf0 0xa5",
            "set memory sfr 0x82 0x34", "set memory sfr 0x83 0x12", "set memory sfr 0xd0 0x00",
            "pc 0x2100", "break 0x03c3", "run",
            "dump xram 0x200 0x205", "dump xram 0x210 0x215", "dump sfr 0xf8 0xf8", "dump sfr 0x9a 0x9a",
            "dump sfr 0x81 0x83", "dump sfr 0xe0 0xe0", "dump sfr 0xf0 0xf0", "quit"]
    out = subprocess.run([S51, "-t", "8052", "firmware_modbus.ihx"], input="\n".join(cmds)+"\n",
                         capture_output=True, text=True, timeout=60).stdout
    mem = {}
    for m in re.finditer(r"^0x([0-9a-f]{2,4})\s+((?:[0-9a-f]{2} ?)+)", out, re.M):
        for i, h in enumerate(m.group(2).split()): mem[int(m.group(1),16)+i] = int(h,16)
    for m in re.finditer(r"^0x([0-9a-f]+) \w+:\s+0b[01]+ 0x([0-9a-f]{2})", out, re.M):
        mem[int(m.group(1),16)] = int(m.group(2),16)
    return mem
def show(t, m, ok):
    print(("OK   " if ok else "FALLO"), t, "| RXLEN", m[0x200], "SIL", m[0x201], "TXIDX", m[0x203],
          "RXBUF", [hex(m[0x210+i]) for i in range(4)], "SCON1", hex(m[0xf8]), "SBUF1", hex(m[0x9a]),
          "SP", hex(m[0x81]), "DPTR", hex(m[0x83]<<8|m[0x82]), "A", hex(m[0xe0]), "B", hex(m[0xf0]))
    return ok
regs_ok = lambda m: m[0x81]==0x90 and m[0xe0]==0x5a and m[0xf0]==0xa5 and m[0x82]==0x34 and m[0x83]==0x12
r = []
m = run([0,255,0,0,80,0], 0x51, 0xAB); r.append(show("RX primer byte", m, m[0x200]==1 and m[0x210]==0xAB and m[0x201]==0 and m[0xf8]==0x50 and regs_ok(m)))
m = run([3,5,0,0,80,0], 0x51, 0xCD);   r.append(show("RX dentro de trama", m, m[0x200]==4 and m[0x213]==0xCD and regs_ok(m)))
m = run([3,100,0,0,80,0], 0x51, 0xEF); r.append(show("RX tras silencio -> trama nueva", m, m[0x200]==1 and m[0x210]==0xEF and regs_ok(m)))
m = run([48,5,0,0,80,0], 0x51, 0x11);  r.append(show("RX buffer lleno -> descarta", m, m[0x200]==48 and m[0xf8]==0x50 and regs_ok(m)))
m = run([0,7,5,1,80,0], 0x52, 0x00);   r.append(show("TX siguiente byte", m, m[0x203]==2 and m[0x9a]==0x77 and m[0xf8]==0x50 and m[0x201]==8 and regs_ok(m)))
m = run([0,7,5,5,80,0], 0x52, 0x00);   r.append(show("TX terminado", m, m[0x203]==5 and m[0x9a]==0x00 and m[0xf8]==0x50 and regs_ok(m)))
m = run([0,255,0,0,80,0], 0x51, 0xAB, sfrs=1); r.append(show("SFRS=1 -> no toca nada", m, m[0x200]==0 and m[0xf8]==0x51 and regs_ok(m)))
print(f"{sum(r)}/{len(r)} pruebas de ISR correctas")
