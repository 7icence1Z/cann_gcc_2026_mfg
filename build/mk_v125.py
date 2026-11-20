import io, os, re, shutil
from pathlib import Path
h = Path("tools/radius_hostsim.py")
t = io.open(h, encoding="utf-8").read()
if "G_POLICY == 21" not in t and "case 21:" not in t:
    old = "'localgate': 20,"
    assert t.count(old) == 1
    t = t.replace(old, "'localgate': 20, 'closedg': 21,", 1)
    m = re.search(r"choices=\[[^\]]*\]", t)
    s = m.group(0)
    assert "'localgate'" in s
    t = t.replace(s, s.replace("'localgate'", "'localgate', 'closedg'"), 1)
    old = "    case 20: win = 1; rm = c.ign; openr = true; rmlocal = true; break;"
    i = t.index(old)
    j = t.index("\n", i)
    line20 = t[i:j]
    t = t[:j] + "\n    case 21: win = c.ign ? 1 : 0; rm = c.ign; break;  // [v125] \u5951\u7ea6\u5b57\u9762\uff1a\u95ed\u5408\u6279\u7a97 + \u5168\u5c40 j==i \u5254\u9664" + t[j:]
    old2 = "G_POLICY == 16 || G_POLICY == 20)"
    assert t.count(old2) == 1, "whitelist"
    t = t.replace(old2, "G_POLICY == 16 || G_POLICY == 20 || G_POLICY == 21)", 1)
    io.open(h, "w", encoding="utf-8", newline="\n").write(t)
    print("policy 21 OK", os.path.getsize(h))
else:
    print("policy 21 \u5df2\u5728")
# ---- v125 = v22 + \u5168\u5c40\u5254\u9664 ----
src, dst = Path("ops/radius/v22"), Path("ops/radius/v125-closedglobal")
if dst.exists(): shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
t = io.open(k, encoding="utf-8").read()
old = "    args_.ignSame = false;"
assert t.count(old) == 1
t = t.replace(old, "    args_.ignSame = (td.ignoreSame != 0u);   // [v125] \u5951\u7ea6\u5b57\u9762\uff1a\u6253\u5f00\u5254\u9664", 1)
n = 0
for d in ("0", "1", "2", "3"):
    o = "((j + %s) - xb) == (i - yb)" % d
    assert t.count(o) == 1, (d, t.count(o))
    t = t.replace(o, "(j + %s) == i" % d, 1); n += 1
o = "(j - xb) == (i - yb)"
assert t.count(o) == 1
t = t.replace(o, "j == i", 1); n += 1
io.open(k, "w", encoding="utf-8", newline="\n").write(t)
print("v125 \u6539\u5199\u70b9:", n, " bytes:", os.path.getsize(k))
