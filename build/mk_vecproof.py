import io, shutil, os
from pathlib import Path
src = Path("ops/radius/v117b-vec-suffix")
dst = Path("build/tmp_v117b_check")
if dst.exists(): shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst/"op_kernel"/"radius.cpp"
t = io.open(k, encoding="utf-8").read()
old = "        RadiusVecRun<DD>(a);"
assert t.count(old) == 1, t.count(old)
t = t.replace(old, "        // RadiusVecRun<DD>(a);   // 反证：抽掉向量路径", 1)
io.open(k, "w", encoding="utf-8", newline="\n").write(t)
print("反证包已生成（向量路径被抽掉）")
