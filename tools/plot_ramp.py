#!/usr/bin/env python3
"""Plot a ramp log written by `wanptek_ctl.py rampa ... --csv` as a standalone SVG (no dependencies).

Usage: python plot_ramp.py example_ramp.csv ../docs/assets/img/ramp.svg
"""
import csv
import sys

src, dst = sys.argv[1], sys.argv[2]
rows = list(csv.DictReader(open(src, encoding="utf-8"), delimiter=";"))
t = [float(r["t_s"]) for r in rows]
vset = [float(r["V_set"]) for r in rows]
vmeas = [float(r["V"]) for r in rows]

W, H = 760, 400
L, R, T, B = 60, 20, 20, 50
tmax = max(t) + 2
vmax = 13.0
X = lambda x: L + (W - L - R) * x / tmax
Y = lambda y: H - B - (H - T - B) * y / vmax

out = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" font-family="system-ui,sans-serif" '
       'font-size="13">' % (W, H),
       '<rect width="100%" height="100%" fill="#ffffff"/>']
for v in range(0, 14, 2):                                     # grid + Y labels
    out.append('<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="#e5e7eb"/>' % (L, Y(v), W - R, Y(v)))
    out.append('<text x="%d" y="%.1f" text-anchor="end" fill="#4b5563">%d</text>' % (L - 8, Y(v) + 4, v))
for s in range(0, int(tmax) + 1, 10):                          # X labels
    out.append('<text x="%.1f" y="%d" text-anchor="middle" fill="#4b5563">%d</text>' % (X(s), H - B + 20, s))
out.append('<text x="%d" y="%d" text-anchor="middle" fill="#111827">time (s)</text>' % ((L + W - R) // 2, H - 8))
out.append('<text transform="translate(16 %d) rotate(-90)" text-anchor="middle" fill="#111827">volts</text>'
           % ((T + H - B) // 2))
out.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#9ca3af"/>' % (L, H - B, W - R, H - B))

# setpoint as a staircase, measurement as points joined by a thin line
step = []
for i, (x, y) in enumerate(zip(t, vset)):
    nx = t[i + 1] if i + 1 < len(t) else tmax
    step += ["%.1f,%.1f" % (X(x), Y(y)), "%.1f,%.1f" % (X(nx), Y(y))]
out.append('<polyline points="%s" fill="none" stroke="#2563eb" stroke-width="2"/>' % " ".join(step))
out.append('<polyline points="%s" fill="none" stroke="#f97316" stroke-width="1" stroke-dasharray="3 3"/>'
           % " ".join("%.1f,%.1f" % (X(x), Y(y)) for x, y in zip(t, vmeas)))
for x, y in zip(t, vmeas):
    out.append('<circle cx="%.1f" cy="%.1f" r="3.5" fill="#f97316"/>' % (X(x), Y(y)))

lx, ly = L + 16, T + 14                                        # legend
out.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#2563eb" stroke-width="2"/>' % (lx, ly, lx + 24, ly))
out.append('<text x="%d" y="%d" fill="#111827">setpoint written over Modbus (0x10)</text>' % (lx + 32, ly + 4))
out.append('<circle cx="%d" cy="%d" r="3.5" fill="#f97316"/>' % (lx + 12, ly + 22))
out.append('<text x="%d" y="%d" fill="#111827">voltage read back over Modbus (0x03)</text>' % (lx + 32, ly + 26))
out.append("</svg>")
open(dst, "w", encoding="utf-8").write("\n".join(out))
print("written", dst)
