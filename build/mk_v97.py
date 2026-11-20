import io, shutil
from pathlib import Path

# v97 = 题面最朴素读法：完全不按 ptr 切窗（全量升序扫） + 真的按 ignore_same_index 剔除全局 j==i
src, dst = Path("ops/radius/v22"), Path("ops/radius/v97-ignsame")
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
t = io.open(k, encoding="utf-8").read()

# 1) 关掉按 ptr 切窗
OLD_SEG = "    args_.seg = (td.ignoreSame != 0u);"
assert t.count(OLD_SEG) == 1
t = t.replace(OLD_SEG, "    args_.seg = false;   // [v97] golden 不用 ptr_x 定窗口（平台已证）", 1)

# 2) 真正按 attr 剔除对角线
OLD_IGN = "    args_.ignSame = false;"
assert t.count(OLD_IGN) == 1
NEW_IGN = ("    // [v97] 真正按 attr 剔除：契约 C4 —— 剔除 x 的**全局**序号 == 查询全局序号。\n"
           "    //   全量窗下 xb == yb == 0，ScanQuery 里 (j - xb) == (i - yb) 就是全局比较，等价 j == i。\n"
           "    args_.ignSame = (td.ignoreSame != 0u);")
t = t.replace(OLD_IGN, NEW_IGN, 1)

io.open(k, "w", encoding="utf-8", newline="\n").write(t)
print("v97 kernel", len(t.encode("utf-8")), "B")
for n, l in enumerate(t.splitlines(), 1):
    if "args_.seg" in l or "args_.ignSame" in l:
        print(n, l)
