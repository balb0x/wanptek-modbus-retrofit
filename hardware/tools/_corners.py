"""Lista las esquinas de pista <= 134 grados (dos tramos de la misma red/capa) que no caen en un pad o vía."""
import math, os
from collections import defaultdict
import pcbnew
b = pcbnew.LoadBoard(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "WanptekWifiBridge", "WanptekWifiBridge.kicad_pcb"))
v = defaultdict(list)
vias = set()
for t in b.GetTracks():
    if t.GetClass() == "PCB_VIA":
        vias.add((t.GetNetname(), t.GetPosition().x, t.GetPosition().y)); continue
    for p, o in ((t.GetStart(), t.GetEnd()), (t.GetEnd(), t.GetStart())):
        v[(t.GetNetname(), t.GetLayer(), p.x, p.y)].append(o)
pads = [pd for fp in b.GetFootprints() for pd in fp.Pads()]
n = 0
for (net, ly, x, y), os_ in v.items():
    if len(os_) != 2 or (net, x, y) in vias:
        continue
    if any(pd.GetNetname() == net and pd.IsOnLayer(ly) and pd.HitTest(pcbnew.VECTOR2I(x, y)) for pd in pads):
        continue
    u = [(o.x - x, o.y - y) for o in os_]
    c = (u[0][0]*u[1][0] + u[0][1]*u[1][1]) / math.hypot(*u[0]) / math.hypot(*u[1])
    if c > math.cos(math.radians(134)):
        n += 1
        print("esquina %.0f° en %s (%.2f; %.2f)" % (math.degrees(math.acos(max(-1, min(1, c)))), net, pcbnew.ToMM(x) - 100, pcbnew.ToMM(y) - 100))
print(n, "esquinas <= 134°")
