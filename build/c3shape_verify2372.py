import hashlib, pathlib

ROOT = pathlib.Path(r"D:\cann_gcc_2026_mfg")
SRC = ROOT / "ops/radius/v2335-us4-fma"
DST = ROOT / "ops/radius/v2372-nkprobe"
WANT = "6c4387b2b496c7750af718932ce9b9d9"

def md5(p):
    return hashlib.md5(p.read_bytes()).hexdigest()

assert DST.exists(), "package missing"
rel = ["op_host/radius.cpp", "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h", "NOTES.md"]
for r in rel:
    s, d = SRC / r, DST / r
    if s.exists():
        a, b = md5(s), md5(d)
        print(("SAME  " if a == b else "DIFF  ") + r, a, b)
        assert a == b or r == "NOTES.md", ("head changed!", r)

k = DST / "op_kernel/radius.cpp"
raw = k.read_bytes()
print("CR:", b"\r" in raw, "BOM:", raw[:3] == b"\xef\xbb\xbf", "bytes:", len(raw))
t = raw.decode("utf-8")
print("insert count:", t.count("rl_c = 65536"))
print("kernel lines:", t.count("\n"), "parent:", (SRC / "op_kernel/radius.cpp").read_bytes().count(b"\n"))
print("new md5:", md5(k), "parent md5:", WANT)
print("ctrl chars:", [hex(ord(c)) for c in t if ord(c) < 0x20 and c not in "\n\t"])
