#!/usr/bin/env python3
"""Control de la APS3010 con el firmware parcheado (Modbus-RTU por UART1, protocolo Wanptek).

Uso:  python wanptek_ctl.py PUERTO [--baud 2400] [--id 0] ORDEN ...
  leer                              estado, medidas, consignas y máximos
  bobinas                           estado de las 6 bobinas
  on | off                          salida
  v 5.00                            tensión configurada (V)
  i 1.500                           corriente configurada (A)
  set 12.00 2.000 [--on]            tensión y corriente a la vez (y opcionalmente encender)
  monitor [-t 1] [-n 0] [--csv f]   lectura periódica (Ctrl+C para parar), opcionalmente a CSV
  rampa 0 12 0.5 [-t 1] [--csv f]   rampa de tensión: desde, hasta, paso (V), espera por paso (s)

El orden de bytes (opción 6 del menú) se detecta solo con el bit 11 del registro de estado.
Requiere pyserial.
"""
import argparse, csv, struct, sys, time
from datetime import datetime
import serial


def crc16(d: bytes) -> bytes:
    c = 0xFFFF
    for b in d:
        c ^= b
        for _ in range(8):
            c = (c >> 1) ^ 0xA001 if c & 1 else c >> 1
    return bytes([c & 0xFF, c >> 8])


class ModbusError(Exception):
    pass


class Fuente:
    COILS = ["salida", "OCP", "bloqueo", "big-endian", "CC", "alarma"]

    def __init__(self, port, baud=2400, sid=0, retries=2):
        self.s = serial.Serial(port, baud, bytesize=8, parity="N", stopbits=1, timeout=0.5)
        self.sid, self.retries = sid, retries
        self.big = None                       # se detecta en la primera lectura

    def close(self):
        self.s.close()

    # ---- transporte ----
    def _xfer(self, pdu: bytes, n: int) -> bytes:
        req = bytes([self.sid]) + pdu
        req += crc16(req)
        last = None
        for _ in range(self.retries + 1):
            self.s.reset_input_buffer()
            self.s.write(req)
            r = self.s.read(n)
            if len(r) >= 5 and r[1] & 0x80 and crc16(r[:3]) == r[3:5]:
                raise ModbusError(f"excepción Modbus {r[2]:#04x} en la función {r[1] & 0x7F:#04x}"
                                  + (" (¿estás en el menú de la fuente?)" if r[2] == 6 else ""))
            if len(r) == n and crc16(r[:-2]) == r[-2:] and r[0] == self.sid:
                return r
            last = r
            time.sleep(0.05)
        raise ModbusError(f"sin respuesta válida ({last.hex(' ') if last else 'nada'})")

    def _detect_order(self):
        if self.big is None:
            r = self._xfer(bytes([3, 0, 0, 0, 1]), 7)
            self.big = bool(r[3] & 0x08)

    def _u16(self, v):
        return struct.pack(">H" if self.big else "<H", v)

    def _g16(self, b):
        return struct.unpack(">H" if self.big else "<H", b)[0]

    # ---- operaciones ----
    def leer(self) -> dict:
        r = self._xfer(bytes([3, 0, 0, 0, 8]), 21)
        d = r[3:19]
        st0 = d[0] << 8 | d[1]
        self.big = bool(st0 & 0x0800)
        v = [self._g16(d[i:i + 2]) for i in range(4, 16, 2)]
        vdiv = 10 if st0 & 0x10 else 100
        idiv = 100 if d[3] & 0x10 else 1000
        return dict(salida=bool(st0 & 0x100), cc=bool(st0 & 0x1000), alarma=bool(st0 & 0x2000),
                    v=v[0] / vdiv, i=v[1] / idiv, v_set=v[2] / vdiv, i_set=v[3] / idiv,
                    v_max=v[4] / vdiv, i_max=v[5] / idiv)

    def bobinas(self) -> dict:
        r = self._xfer(bytes([1, 0, 0, 0, 6]), 6)
        return {n: bool(r[3] >> k & 1) for k, n in enumerate(self.COILS)}

    def salida(self, on: bool):
        self._xfer(bytes([5, 0, 0, 0xFF if on else 0, 0]), 8)

    def _write_regs(self, start, raw_values):
        self._detect_order()
        data = b"".join(self._u16(x) for x in raw_values)
        pdu = bytes([0x10, 0, start, 0, len(raw_values), 2 * len(raw_values)]) + data
        self._xfer(pdu, 8)

    def set_v(self, volts):
        self._write_regs(1, [round(volts * 100)])

    def set_i(self, amps):
        self._write_regs(2, [round(amps * 1000)])

    def set_vi(self, volts, amps):
        self._write_regs(1, [round(volts * 100), round(amps * 1000)])


# ---------------------------------------------------------------------------
def fmt(m):
    modo = "CC" if m["cc"] else "CV"
    return (f"{'ON ' if m['salida'] else 'OFF'} {modo}{' ALARMA' if m['alarma'] else ''}  "
            f"{m['v']:6.2f} V {m['i']:6.3f} A {m['v'] * m['i']:7.2f} W   "
            f"(consigna {m['v_set']:.2f} V / {m['i_set']:.3f} A)")


def muestreo(f, intervalo, n, csv_path, accion=None):
    """Lee cada `intervalo` s; si `accion(k)` existe se ejecuta antes de cada lectura."""
    w = fh = None
    if csv_path:
        fh = open(csv_path, "w", newline="", encoding="utf-8")
        w = csv.writer(fh, delimiter=";")
        w.writerow(["fecha_hora", "t_s", "salida", "modo", "V", "A", "W", "V_set", "A_set"])
    t0, k = time.monotonic(), 0
    try:
        while n == 0 or k < n:
            if accion and accion(k) is False:
                break
            m = f.leer()
            t = time.monotonic() - t0
            print(f"{t:8.1f} s  {fmt(m)}")
            if w:
                w.writerow([datetime.now().isoformat(timespec="seconds"), f"{t:.2f}",
                            int(m["salida"]), "CC" if m["cc"] else "CV",
                            f"{m['v']:.2f}", f"{m['i']:.3f}", f"{m['v'] * m['i']:.3f}",
                            f"{m['v_set']:.2f}", f"{m['i_set']:.3f}"])
                fh.flush()
            k += 1
            time.sleep(max(0.0, t0 + k * intervalo - time.monotonic()))
    except KeyboardInterrupt:
        print("\nDetenido.")
    finally:
        if fh:
            fh.close()
            print("CSV guardado en", csv_path)


def main():
    p = argparse.ArgumentParser(description="Control de la APS3010 por Modbus")
    p.add_argument("port")
    p.add_argument("--baud", type=int, default=2400)
    p.add_argument("--id", type=int, default=0)
    sp = p.add_subparsers(dest="cmd", required=True)
    sp.add_parser("leer"); sp.add_parser("bobinas"); sp.add_parser("on"); sp.add_parser("off")
    sp.add_parser("v").add_argument("voltios", type=float)
    sp.add_parser("i").add_argument("amperios", type=float)
    s = sp.add_parser("set"); s.add_argument("voltios", type=float); s.add_argument("amperios", type=float)
    s.add_argument("--on", action="store_true", help="encender la salida después")
    m = sp.add_parser("monitor")
    m.add_argument("-t", type=float, default=1.0, help="intervalo en s")
    m.add_argument("-n", type=int, default=0, help="nº de lecturas (0 = sin fin)")
    m.add_argument("--csv")
    r = sp.add_parser("rampa")
    r.add_argument("desde", type=float); r.add_argument("hasta", type=float); r.add_argument("paso", type=float)
    r.add_argument("-t", type=float, default=1.0, help="espera por paso en s")
    r.add_argument("--csv")
    r.add_argument("--off-al-final", action="store_true")
    a = p.parse_args()

    f = Fuente(a.port, a.baud, a.id)
    try:
        if a.cmd == "leer":
            m = f.leer()
            print(fmt(m))
            print(f"Máximos: {m['v_max']:.2f} V / {m['i_max']:.3f} A   "
                  f"orden de bytes: {'big' if f.big else 'little'}-endian")
        elif a.cmd == "bobinas":
            for n, v in f.bobinas().items():
                print(f"  {n:11s} {'1' if v else '0'}")
        elif a.cmd in ("on", "off"):
            f.salida(a.cmd == "on"); print("Salida", a.cmd.upper())
        elif a.cmd == "v":
            f.set_v(a.voltios); print(fmt(f.leer()))
        elif a.cmd == "i":
            f.set_i(a.amperios); print(fmt(f.leer()))
        elif a.cmd == "set":
            f.set_vi(a.voltios, a.amperios)
            if a.on:
                f.salida(True)
            print(fmt(f.leer()))
        elif a.cmd == "monitor":
            muestreo(f, a.t, a.n, a.csv)
        elif a.cmd == "rampa":
            if a.paso <= 0:
                sys.exit("El paso debe ser positivo")
            sentido = 1 if a.hasta >= a.desde else -1
            pasos = int(abs(a.hasta - a.desde) / a.paso + 1e-9) + 1
            valores = [round(a.desde + sentido * k * a.paso, 2) for k in range(pasos)]

            def accion(k):
                if k >= len(valores):
                    return False
                f.set_v(valores[k])
                time.sleep(min(0.3, a.t / 2))      # deja estabilizar antes de medir
            print(f"Rampa: {len(valores)} pasos de {valores[0]} a {valores[-1]} V")
            muestreo(f, a.t, len(valores), a.csv, accion)
            if a.off_al_final:
                f.salida(False); print("Salida OFF")
    except ModbusError as e:
        sys.exit(f"Error: {e}")
    finally:
        f.close()


if __name__ == "__main__":
    main()
