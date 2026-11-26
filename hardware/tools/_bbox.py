import pcbnew, sys
from gen_pcb import PCB
b = pcbnew.LoadBoard(PCB)
ymin = float(sys.argv[1]) if len(sys.argv) > 1 else 0
for fp in sorted(b.GetFootprints(), key=lambda f: f.GetPosition().y):
    c = fp.GetCourtyard(pcbnew.B_CrtYd if fp.IsFlipped() else pcbnew.F_CrtYd)
    bb = c.BBox() if c.OutlineCount() else fp.GetBoundingBox(False)
    m = lambda v: pcbnew.ToMM(v) - 100
    if m(bb.GetBottom()) >= ymin:
        print('%-5s x %6.2f-%6.2f  y %6.2f-%6.2f  %s' % (fp.GetReference(), m(bb.GetLeft()), m(bb.GetRight()),
              m(bb.GetTop()), m(bb.GetBottom()), fp.GetValue()))
