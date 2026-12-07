import io, os, hashlib, difflib
D = r"ops\radius\v2373-c3fma"; B = r"ops\radius\v2335-us4-fma"
print("=== files ===")
for r, _, fs in os.walk(D):
    for f in sorted(fs):
        p = os.path.join(r, f); rel = os.path.relpath(p, D)
        b = io.open(p, "rb").read()
        print("  %-28s %8d  %s" % (rel, len(b), hashlib.md5(b).hexdigest()))
print("=== companions byte-identical to v2335? ===")
for rel in ["op_host/radius.cpp", "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"]:
    print("  %-28s SAME=%s" % (rel, io.open(os.path.join(B,rel),"rb").read() == io.open(os.path.join(D,rel),"rb").read()))
print("=== kernel diff hunks vs v2335 ===")
a = io.open(os.path.join(B,"op_kernel","radius.cpp"), encoding="utf-8", newline="").read().split("\n")
c = io.open(os.path.join(D,"op_kernel","radius.cpp"), encoding="utf-8", newline="").read().split("\n")
sm = difflib.SequenceMatcher(None, a, c, autojunk=False)
n = 0; tot = 0
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == "equal": continue
    n += 1; tot += (j2-j1)
    print("--- HUNK %d %s base[%d:%d] new[%d:%d]" % (n, tag, i1+1, i2, j1+1, j2))
    for l in a[i1:i2][:6]: print("   - " + l)
    if i2-i1 > 6: print("   - ... (%d more)" % (i2-i1-6))
    for l in c[j1:j2][:10]: print("   + " + l)
    if j2-j1 > 10: print("   + ... (%d more)" % (j2-j1-10))
print("TOTAL HUNKS %d  net +%d lines  base %d -> %d" % (n, len(c)-len(a), len(a), len(c)))
print("=== MulAddDst occurrences in kernel ===")
for i, l in enumerate(c, 1):
    if "MulAddDst" in l: print("  L%-5d %s" % (i, l.strip()[:120]))
print("=== 374KB check ===")
sz = sum(os.path.getsize(os.path.join(r,f)) for r,_,fs in os.walk(D) for f in fs)
print("  total %d B  (limit 390*1024=399360)  ok=%s" % (sz, sz < 399360))
nt = io.open(os.path.join(D,"NOTES.md"), "rb").read(); t = nt.decode("utf-8")
print("=== NOTES ===")
print("  bytes=%d lines=%d CRLF=%d BOM=%s FFFD=%d CTRL=%d" % (len(nt), t.count("\n"), t.count("\r\n"), t.startswith("\ufeff"), t.count("\ufffd"), len([x for x in t if ord(x)<32 and x not in "\n\t"])))
for l in t.split("\n"):
    if l.startswith("## ") or "sid" in l.lower(): print("   ", l[:100])
