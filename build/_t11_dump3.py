import io, pathlib
ROOT = pathlib.Path(r"D:\cann_gcc_2026_mfg")
ops = ROOT/"ops"/"radius"
def rd(p): return io.open(str(p), encoding="utf-8", newline="").read()
base = rd(ops/"v2058-t8-halo2d-ycast"/"op_kernel"/"radius.cpp").split("\n")
v66  = rd(ops/"v2066-c6-2dgrid"/"op_kernel"/"radius.cpp").split("\n")
def cnt(ls): return sum(1 for l in ls if l.lstrip().startswith("//"))
print("base lines=%d comments=%d ; v66 lines=%d comments=%d" % (len(base),cnt(base),len(v66),cnt(v66)))
print("=== base 5326..5344 ===")
for i in range(5325,5344): print("%5d| %s" % (i+1, base[i]))
print("=== v66 5506..5522 ===")
for i in range(5505,5522): print("%5d| %s" % (i+1, v66[i]))
