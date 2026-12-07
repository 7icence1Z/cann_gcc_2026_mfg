import io, difflib, pathlib
ROOT = pathlib.Path(r"D:\cann_gcc_2026_mfg")
ops = ROOT/"ops"/"radius"
def rd(p): return io.open(str(p), encoding="utf-8", newline="").read()
base = rd(ops/"v2058-t8-halo2d-ycast"/"op_kernel"/"radius.cpp")
for nm in ["v2063-c3-fast","v2066-c6-2dgrid","v2067-c4c5-2x"]:
    t = rd(ops/nm/"op_kernel"/"radius.cpp")
    bl = base.split("\n"); tl = t.split("\n")
    sm = difflib.SequenceMatcher(None, bl, tl, autojunk=False)
    print("==== %s : %d lines vs base %d ====" % (nm, len(tl), len(bl)))
    nops = 0
    for tag,i1,i2,j1,j2 in sm.get_opcodes():
        if tag == "equal": continue
        nops += 1
        print("  %-8s base[%d:%d] -> tgt[%d:%d]  (b=%d t=%d lines)" % (tag,i1+1,i2,j1+1,j2,i2-i1, j2-j1))
    print("  total hunks: %d" % nops)
