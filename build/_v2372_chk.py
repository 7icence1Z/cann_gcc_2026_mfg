import io, os, hashlib
D = r"ops\radius\v2372-nkprobe"
B = r"ops\radius\v2335-us4-fma"
print("=== v2372 files ===")
for r, _, fs in os.walk(D):
    for f in sorted(fs):
        p = os.path.join(r, f)
        rel = os.path.relpath(p, D)
        b = io.open(p, "rb").read()
        print("  %-28s %8d  %s" % (rel, len(b), hashlib.md5(b).hexdigest()))
print("=== diff vs parent (kernel) ===")
a = io.open(os.path.join(B, "op_kernel", "radius.cpp"), encoding="utf-8", newline="").read().split("\n")
c = io.open(os.path.join(D, "op_kernel", "radius.cpp"), encoding="utf-8", newline="").read().split("\n")
import difflib
sm = difflib.SequenceMatcher(None, a, c, autojunk=False)
n = 0
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == "equal":
        continue
    n += 1
    print("--- HUNK %d  %s  base[%d:%d] new[%d:%d]  (+%d/+%d lines)"
          % (n, tag, i1, i2, j1, j2, i2 - i1, j2 - j1))
    for l in a[i1:i2]:
        print("   - " + l)
    for l in c[j1:j2]:
        print("   + " + l)
print("TOTAL HUNKS", n, "| base", len(a), "->", len(c), "lines")
print("=== other three files byte-identical? ===")
for rel in ["op_host/radius.cpp", "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"]:
    pa, pc = os.path.join(B, rel), os.path.join(D, rel)
    ba = io.open(pa, "rb").read(); bc = io.open(pc, "rb").read()
    print("  %-28s SAME=%s" % (rel, ba == bc))
nt = io.open(os.path.join(D, "NOTES.md"), "rb").read()
t = nt.decode("utf-8")
print("=== NOTES ===")
print("  bytes=%d lines=%d CRLF=%d BOM=%s FFFD=%d CTRL=%d"
      % (len(nt), t.count("\n"), t.count("\r\n"), t.startswith("\ufeff"),
         t.count("\ufffd"), len([x for x in t if ord(x) < 32 and x not in "\n\t"])))
for l in t.split("\n"):
    if l.startswith("## ") or "sid" in l.lower():
        print("   ", l[:110])
