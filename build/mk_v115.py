import io, os, shutil
from pathlib import Path

# ---- v115 = v84 + 批内号剔除（v84 的剔除点本来就是局部形式，只把开关打开）----
src, dst = Path("ops/radius/v84-suffixwin"), Path("ops/radius/v115-suffixlocal")
if dst.exists(): shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
t = io.open(k, encoding="utf-8").read()
old = "        args_.ignSame = false;"
assert t.count(old) == 1
t = t.replace(old, "        args_.ignSame = (td.ignoreSame != 0u);   // [v115] \u6253\u5f00 v84 \u5df2\u6709\u7684\u300c\u6279\u5185\u53f7\u5254\u9664\u300d\u5f00\u5173", 1)
io.open(k, "w", encoding="utf-8", newline="\n").write(t)
print("v115 kernel bytes:", os.path.getsize(k))

# ---- hostsim: policy 16 = [px[b],N) + 批内号剔除 ----
p = "tools/radius_hostsim.py"
s = io.open(p, encoding="utf-8").read()
old = "    bool selfpair = false;"
assert s.count(old) == 1
s = s.replace(old, "    bool selfpair = false;\n    bool rmlocal = false;                          // [v115] \u5254\u9664\u7528\u6279\u5185\u53f7", 1)
old = "        case 15: win = 1; rm = c.ign; openr = true;"
assert s.count(old) == 1
i = s.index(old); j = s.index("\n", i)
s = s[:j] + "\n        case 16: win = 1; rm = c.ign; openr = true; rmlocal = true; break;  // [v115] [px[b], N) + \u6279\u5185\u53f7\u5254\u9664" + s[j:]
old = "if (rm && j == i && (!selfpair || d2 == 0.0f)) continue;"
assert s.count(old) == 1
s = s.replace(old, "if (rm && (rmlocal ? ((j - xb) == (i - yb)) : (j == i)) && (!selfpair || d2 == 0.0f)) continue;", 1)
old = "G_POLICY == 14 || G_POLICY == 15"
assert s.count(old) == 1
s = s.replace(old, "G_POLICY == 14 || G_POLICY == 15 || G_POLICY == 16", 1)
i = s.index("choices=['spec'"); j = s.index("]", i)
s = s[:j] + ", 'suffixlocal'" + s[j:]
import re
m = re.search(r"pol_val\s*=\s*\{([^}]*)\}", s)
s = s[:m.end()-1] + ", 'suffixlocal': 16" + s[m.end()-1:]
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("hostsim patched:", len(s), "B")
