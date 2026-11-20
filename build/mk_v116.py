import io, os, shutil, re
from pathlib import Path

# ---- v116 = v84 + out[1] 写「x 批内号」j - px[b]（窗口/剔除/扫描序全不动）----
src, dst = Path("ops/radius/v84-suffixwin"), Path("ops/radius/v116-suffixlocalj")
if dst.exists(): shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
t = io.open(k, encoding="utf-8").read()
n = 0
for d in ("0", "1", "2", "3"):
    old = "o1[slot + cnt] = j + %s;" % d
    assert t.count(old) == 1, (d, t.count(old))
    t = t.replace(old, "o1[slot + cnt] = (j + %s) - xb;   // [v116] \u6279\u5185\u53f7" % d, 1); n += 1
old = "o1[slot + cnt] = j;"
assert t.count(old) == 1
t = t.replace(old, "o1[slot + cnt] = j - xb;   // [v116] \u6279\u5185\u53f7", 1); n += 1
io.open(k, "w", encoding="utf-8", newline="\n").write(t)
print("v116 \u5199\u51fa\u70b9\u6539\u5199:", n, " kernel bytes:", os.path.getsize(k))

# ---- hostsim: policy 17 = [px[b],N) + 批内号 j（不剔除）----
p = "tools/radius_hostsim.py"
s = io.open(p, encoding="utf-8").read()
old = "        case 16: win = 1; rm = c.ign; openr = true; rmlocal = true; break;"
assert s.count(old) == 1
i = s.index(old); j2 = s.index("\n", i)
s = s[:j2] + "\n        case 17: win = 1; rm = false; openr = true; lj = true; break;  // [v116] [px[b], N) + \u6279\u5185\u53f7 j" + s[j2:]
i = s.index("choices=['spec'"); j2 = s.index("]", i)
s = s[:j2] + ", 'suffixlj'" + s[j2:]
m = re.search(r"pol_val\s*=\s*\{([^}]*)\}", s)
s = s[:m.end()-1] + ", 'suffixlj': 17" + s[m.end()-1:]
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("hostsim patched:", len(s), "B")
