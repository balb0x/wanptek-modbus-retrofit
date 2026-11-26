#!/usr/bin/env python3
"""
Sondeo de fuente Wanptek/APS3010 por Modbus-RTU (protocolo Wanptek v4.1).
Uso:  python wanptek_probe.py /dev/ttyUSB0        (o COM3 en Windows)
      python wanptek_probe.py /dev/ttyUSB0 2400 0  (puerto, baudios, ID)
Requiere: pip install pyserial
"""
import sys, time, serial

def crc16(data: bytes) -> bytes:
    c = 0xFFFF
    for b in data:
        c ^= b
        for _ in range(8):
            c = (c >> 1) ^ 0xA001 if c & 1 else c >> 1
    return bytes([c & 0xFF, c >> 8])          # CRCL, CRCH

def frame(*b) -> bytes:
    d = bytes(b)
    return d + crc16(d)

def xfer(s, req, n_resp):
    s.reset_input_buffer()
    s.write(req)
    r = s.read(n_resp)
    ok = len(r) >= 4 and crc16(r[:-2]) == r[-2:]
    return r, ok

def read_regs(s, sid):
    # Lee los 8 registros: 0x0000..0x0007
    r, ok = xfer(s, frame(sid, 0x03, 0, 0, 0, 8), 5 + 16)
    return (r, ok)

def decode(r, big_endian_data=None):
    d = r[3:3 + 16]
    st0 = (d[0] << 8) | d[1]                 # status siempre big-endian
    st1 = (d[2] << 8) | d[3]
    be = bool(st0 & (1 << 11)) if big_endian_data is None else big_endian_data
    def u16(i):
        hi, lo = (d[i], d[i+1]) if be else (d[i+1], d[i])
        return (hi << 8) | lo
    vdiv = 10 if st0 & (1 << 4) else 100
    idiv = 100 if st1 & (1 << 4) else 1000
    print(f"  status0=0x{st0:04X}  status1=0x{st1:04X}  ({'big' if be else 'little'}-endian)")
    print(f"  Salida ON:  {bool(st0 & (1<<8))}   OCP: {bool(st0 & (1<<9))}   "
          f"Lock: {bool(st0 & (1<<10))}   CC: {bool(st0 & (1<<12))}   Alarma: {bool(st0 & (1<<13))}")
    print(f"  V real {u16(4)/vdiv:.2f} V   I real {u16(6)/idiv:.3f} A")
    print(f"  V set  {u16(8)/vdiv:.2f} V   I set  {u16(10)/idiv:.3f} A")
    print(f"  V max  {u16(12)/vdiv:.2f} V   I max  {u16(14)/idiv:.3f} A")

def main():
    port = sys.argv[1] if len(sys.argv) > 1 else "/dev/ttyUSB0"
    bauds = [int(sys.argv[2])] if len(sys.argv) > 2 else [2400, 4800, 9600, 19200]
    ids = [int(sys.argv[3])] if len(sys.argv) > 3 else range(0, 32)
    for baud in bauds:
        with serial.Serial(port, baud, bytesize=8, parity="N", stopbits=1, timeout=0.3) as s:
            for sid in ids:
                r, ok = read_regs(s, sid)
                if r:
                    print(f"[{baud} bps, ID {sid}] {r.hex(' ').upper()}  CRC {'OK' if ok else 'MAL'}")
                    if ok and len(r) >= 21:
                        decode(r)
                        return
                time.sleep(0.05)
    print("Sin respuesta. Revisa TX/RX cruzados, GND común y nivel de tensión.")

if __name__ == "__main__":
    main()
