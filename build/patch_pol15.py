import io
p = "tools/radius_hostsim.py"
s = io.open(p, encoding="utf-8").read()
# 1) 新增 policy 15
old = "        case 6: win = 1; rm = false; openr = true; break;  // [v84] [px[b], N) + \u5168\u5c40 j"
assert s.count(old) == 1
new = old + "\n        case 15: win = 1; rm = true; openr = true; break;   // [v114] [px[b], N) + \u5168\u5c40 j==i \u5254\u9664"
s = s.replace(old, new, 1)
# 2) ignSame \u767d\u540d\u5355\u52a0 15
old = "a.ignSame = G_SEG ? (c.ign && (G_POLICY == 0 || G_POLICY == 1 || G_POLICY == 14)) : c.ign;"
assert s.count(old) == 1
s = s.replace(old, "a.ignSame = G_SEG ? (c.ign && (G_POLICY == 0 || G_POLICY == 1 || G_POLICY == 14 || G_POLICY == 15)) : c.ign;", 1)
# 3) \u5b57\u7b26\u4e32\u53c2\u6570\u52a0\u4e0a suffixskip
i = s.index("choices=['spec'")
j = s.index("]", i)
seg = s[i:j]
assert "suffixcap" in seg, seg[:200]
s = s[:j] + ", 'suffixskip'" + s[j:]
# 4) pol_val \u6620\u5c04
import re
m = re.search(r"pol_val\s*=\s*\{([^}]*)\}", s)
assert m, "\u6ca1\u627e\u5230 pol_val"
s = s[:m.end()-1] + ", 'suffixskip': 15" + s[m.end()-1:]
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("patched:", len(s), "B")
