import io, os, shutil, re
from pathlib import Path

src, dst = Path("ops/radius/v84-suffixwin"), Path("ops/radius/v120-yframej")
if dst.exists(): shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
t = io.open(k, encoding="utf-8").read()
n = 0
for d in ("0", "1", "2", "3"):
    old = "o1[slot + cnt] = j + %s;" % d
    assert t.count(old) == 1, (d, t.count(old))
    t = t.replace(old, "o1[slot + cnt] = (j + %s) - xb + yb;   // [v120] \u642c\u8fdb y \u6279\u5750\u6807\u7cfb" % d, 1); n += 1
old = "o1[slot + cnt] = j;"
assert t.count(old) == 1
t = t.replace(old, "o1[slot + cnt] = j - xb + yb;   // [v120]", 1); n += 1
io.open(k, "w", encoding="utf-8", newline="\n").write(t)
print("v120 \u5199\u51fa\u70b9:", n, " kernel bytes:", os.path.getsize(k))

# hostsim policy 19
p = "tools/radius_hostsim.py"
s = io.open(p, encoding="utf-8").read()
assert s.count("    bool ring = false;") == 1
s = s.replace("    bool ring = false;", "    bool ring = false;\n    bool ljy = false;                             // [v120] out[1] = j - xb + yb", 1)
old = "        case 18: win = 1; rm = false; openr = true; ring = true; break;"
assert s.count(old) == 1
i = s.index(old); j2 = s.index("\n", i)
s = s[:j2] + "\n        case 19: win = 1; rm = false; openr = true; ljy = true; break;  // [v120] y \u5750\u6807\u7cfb j" + s[j2:]
old = "out[E + i * c.K + cnt] = lj ? (j - (ljpx ? ((bx > 1 && b >= 0 && b < bx) ? c.px[b] : 0) : xb)) : j;"
assert s.count(old) == 1, s.count(old)
s = s.replace(old, "out[E + i * c.K + cnt] = ljy ? (j - xb + yb) : (lj ? (j - (ljpx ? ((bx > 1 && b >= 0 && b < bx) ? c.px[b] : 0) : xb)) : j);", 1)
i = s.index("choices=['spec'"); j2 = s.index("]", i)
s = s[:j2] + ", 'yframe'" + s[j2:]
m = re.search(r"pol_val\s*=\s*\{([^}]*)\}", s)
s = s[:m.end()-1] + ", 'yframe': 19" + s[m.end()-1:]
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("hostsim patched:", len(s), "B")
