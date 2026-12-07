import io, pathlib
ROOT = pathlib.Path(r"D:\cann_gcc_2026_mfg")
ops = ROOT/"ops"/"radius"
def rd(p): return io.open(str(p), encoding="utf-8", newline="").read()
base = rd(ops/"v2058-t8-halo2d-ycast"/"op_kernel"/"radius.cpp").split("\n")
tgt  = rd(ops/"v2066-c6-2dgrid"/"op_kernel"/"radius.cpp").split("\n")
def dump(tag,a,b,c,d):
    print("### %s base[%d:%d) -> tgt[%d:%d)" % (tag,a+1,b,c+1,d))
    print("--- BASE ---")
    for i in range(a,b): print("  %5d| %s" % (i+1, base[i]))
    print("--- TGT ---")
    for i in range(c,d): print("  %5d| %s" % (i+1, tgt[i]))
    print()
for h in [(2642,2649,2642,2642),(2651,2658,2644,2644),(3442,3452,3428,3428),
          (3836,3837,3812,3816),(5445,5445,5624,5634),(5446,5454,5635,5635)]:
    dump("H",*h)
print("=== anchors P1 base ===")
for i,l in enumerate(base):
    if l.startswith("// ===================== [v2007") or l.startswith("// 一个核负责的查询区间 [q0, q1)"):
        print(i+1, l[:70])
print("=== anchors P3 base ===")
for i,l in enumerate(base):
    if l.startswith("// ============ [v2023]") or l.startswith("// ======== [CORE-END] ========"):
        print(i+1, l[:70])
