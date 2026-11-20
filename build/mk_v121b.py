import io, os, shutil
from pathlib import Path
src, dst = Path("ops/radius/v117b-vec-suffix"), Path("ops/radius/v121-vec-yframe")
if dst.exists(): shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
t = io.open(k, encoding="utf-8").read()
n = 0
for d in ("0", "1", "2", "3"):
    old = "o1[slot + cnt] = j + %s;" % d
    assert t.count(old) == 1, (d, t.count(old))
    t = t.replace(old, "o1[slot + cnt] = (j + %s) - xb + yb;   // [v121]" % d, 1); n += 1
old = "o1[slot + cnt] = j;"
assert t.count(old) == 1, t.count(old)
t = t.replace(old, "o1[slot + cnt] = j - xb + yb;   // [v121]", 1); n += 1
old = "                a.o1[slot + cnt] = j;"
assert t.count(old) == 1, t.count(old)
t = t.replace(old, "                a.o1[slot + cnt] = j - a.px[bb] + a.py[bb];   // [v121]", 1); n += 1
io.open(k, "w", encoding="utf-8", newline="\n").write(t)
print("v121 \u5199\u51fa\u70b9:", n, " bytes:", os.path.getsize(k))
