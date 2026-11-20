import io, shutil
from pathlib import Path
src, dst = Path("ops/radius/v110-vec"), Path("build/v110_broken")
if dst.exists(): shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
t = io.open(k, encoding="utf-8").read()
old = "        Mins(tt, tt, 1.0f, cntAll);"
assert t.count(old) == 1
t = t.replace(old, "        Mins(tt, tt, 0.0f, cntAll);   // watch", 1)
io.open(k, "w", encoding="utf-8", newline="\n").write(t)
print("broken pkg ready")
