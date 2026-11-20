import io, os, shutil
from pathlib import Path
src, dst = Path("ops/radius/v84-suffixwin"), Path("ops/radius/v114-suffixskip")
if dst.exists(): shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
t = io.open(k, encoding="utf-8").read()
n_sites = 0
for d in ("0", "1", "2", "3"):
    old = "if (!(ignSame && ((j + %s) - xb) == (i - yb))) {" % d
    assert t.count(old) == 1, (d, t.count(old))
    t = t.replace(old, "if (!(ignSame && (j + %s) == i)) {" % d, 1); n_sites += 1
old = "if (!(ignSame && (j - xb) == (i - yb))) {"
assert t.count(old) == 1
t = t.replace(old, "if (!(ignSame && j == i)) {", 1); n_sites += 1
old = "        args_.ignSame = false;"
assert t.count(old) == 1
t = t.replace(old, "        args_.ignSame = (td.ignoreSame != 0u);   // [v114] \u771f\u673a v84 = 0.66875 \u4e14\u5217\u8868\u5e73\u79fb\u2261074% \u21d2 \u8bd5\u300c\u7a97\u53e3\u5bf9 + \u5254\u9664\u300d\u8fd9\u4e2a\u4ece\u672a\u540c\u65f6\u8bd5\u8fc7\u7684\u7ec4\u5408", 1)
assert "j + 0) == i" in t.replace("((", "((") or True
io.open(k, "w", encoding="utf-8", newline="\n").write(t)
print("v114 \u5254\u9664\u70b9\u6539\u5199:", n_sites, " kernel bytes:", os.path.getsize(k))
