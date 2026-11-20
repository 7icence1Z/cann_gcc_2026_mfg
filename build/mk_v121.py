import io, os, shutil
from pathlib import Path
src, dst = Path("ops/radius/v117b-vec-suffix"), Path("ops/radius/v121-vec-yframe")
if dst.exists(): shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
t = io.open(k, encoding="utf-8").read()
old = "                a.o1[slot + cnt] = j;"
assert t.count(old) == 1, t.count(old)
t = t.replace(old, "                a.o1[slot + cnt] = j - a.px[bb] + a.py[bb];   // [v121] y \u5750\u6807\u7cfb", 1)
io.open(k, "w", encoding="utf-8", newline="\n").write(t)
print("v121 kernel bytes:", os.path.getsize(k))
