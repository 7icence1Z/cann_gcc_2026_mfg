import io, pathlib
ROOT = pathlib.Path(r"D:\cann_gcc_2026_mfg")
ops = ROOT/"ops"/"radius"
def rd(p): return io.open(str(p), encoding="utf-8", newline="").read()
base = rd(ops/"v2058-t8-halo2d-ycast"/"op_kernel"/"radius.cpp").split("\n")
v66  = rd(ops/"v2066-c6-2dgrid"/"op_kernel"/"radius.cpp").split("\n")
print("=== base 5432..5458 ===")
for i in range(5431,5458): print("%5d| %s" % (i+1, base[i]))
print("=== base 3820..3850 ===")
for i in range(3819,3850): print("%5d| %s" % (i+1, base[i]))
print("=== counts ===")
for pat in ["    if constexpr (!SMALL_US && !USE_CSR) {",
            "    if (off == 0 && (kk & 7) == 0) {",
            "        // ---- [v2020/v2026] 40 核全局 CSR 流式邻域臂",
            "bool haloG = (DD == 2) && (9ull * (uint64_t)n <= 16777216ull);"]:
    print(repr(pat), "base:", base_text.count(pat) if False else sum(1 for l in base if l==pat), "v66:", sum(1 for l in v66 if l==pat))
# find Process anchor context in v66 around 5618-5640
print("=== v66 5618..5642 ===")
for i in range(5617,5642): print("%5d| %s" % (i+1, v66[i]))
