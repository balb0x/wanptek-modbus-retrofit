#!/usr/bin/env python3
"""
Barrido ampliado: busca CUALQUIER actividad en TXD_1 (pin D), no solo Modbus válido.
Por cada velocidad y paridad:
  1) escucha pasiva (por si la fuente emite sola; mueve los mandos mientras tanto)
  2) envía lecturas Modbus 0x03 a los IDs 0, 1 y 2, y una trama ASCII genérica
Muestra todo byte recibido, aunque sea basura (basura = hay señal a otra velocidad).
Uso: python wanptek_scan2.py COMx      (requiere pyserial)
"""
import sys, time, serial

BAUDS = [1200, 2400, 4800, 9600, 14400, 19200, 38400, 57600, 115200]
PARITIES = [serial.PARITY_NONE, serial.PARITY_EVEN]

def crc16(d):
    c = 0xFFFF
    for b in d:
        c ^= b
        for _ in range(8):
            c = (c >> 1) ^ 0xA001 if c & 1 else c >> 1
    return bytes([c & 0xFF, c >> 8])

def modbus_read(sid):
    d = bytes([sid, 0x03, 0, 0, 0, 8])
    return d + crc16(d)

PROBES = [("Modbus ID0", modbus_read(0)),
          ("Modbus ID1", modbus_read(1)),
          ("Modbus ID2", modbus_read(2)),
          ("ASCII *IDN?", b"*IDN?\r\n")]

def main():
    port = sys.argv[1] if len(sys.argv) > 1 else "COM3"
    listen = float(sys.argv[2]) if len(sys.argv) > 2 else 1.5
    hits = 0
    for baud in BAUDS:
        for par in PARITIES:
            tag = f"{baud:>6} 8{par}1"
            with serial.Serial(port, baud, bytesize=8, parity=par, stopbits=1, timeout=0.3) as s:
                s.reset_input_buffer()
                time.sleep(listen)
                r = s.read(s.in_waiting or 1)
                if r:
                    hits += 1
                    print(f"[{tag}] ESCUCHA PASIVA: {r.hex(' ').upper()}")
                for name, req in PROBES:
                    s.reset_input_buffer()
                    s.write(req)
                    s.flush()
                    r = s.read(64)
                    if r:
                        hits += 1
                        print(f"[{tag}] {name}: {r.hex(' ').upper()}")
                    time.sleep(0.05)
            print(f"[{tag}] hecho")
    print(f"\nRespuestas con datos: {hits}" if hits else
          "\nNinguna actividad en el pin D a ninguna velocidad/paridad.")

if __name__ == "__main__":
    main()
