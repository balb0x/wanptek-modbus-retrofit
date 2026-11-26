import pcbnew, sys
b = pcbnew.LoadBoard(__import__("os").path.dirname(__file__)+r"/../WanptekWifiBridge/WanptekWifiBridge.kicad_pcb")
want = sys.argv[1].split(",") if len(sys.argv) > 1 else None
for fp in sorted(b.GetFootprints(), key=lambda f: f.GetReference()):
    r = fp.GetReference()
    if want and r not in want: continue
    p = fp.GetPosition()
    print(f"{r} {fp.GetFPIDAsString()} at ({pcbnew.ToMM(p.x)-100:.2f},{pcbnew.ToMM(p.y)-100:.2f}) rot {fp.GetOrientationDegrees():.0f} {'B' if fp.IsFlipped() else 'F'}")
    for pd in fp.Pads():
        q = pd.GetPosition(); s = pd.GetBoundingBox()
        print(f"   {pd.GetNumber():>3} ({pcbnew.ToMM(q.x)-100:.2f},{pcbnew.ToMM(q.y)-100:.2f}) bb {pcbnew.ToMM(s.GetWidth()):.2f}x{pcbnew.ToMM(s.GetHeight()):.2f} {'TH' if pd.GetAttribute()==pcbnew.PAD_ATTRIB_PTH else 'SMD'} {pd.GetNetname()}")
