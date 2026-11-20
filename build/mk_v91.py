import io, shutil
from pathlib import Path

src, dst = Path("ops/radius/v22"), Path("ops/radius/v91-specwin")
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
t = io.open(k, encoding="utf-8").read()

OLD = "    args_.seg = (td.ignoreSame != 0u);"
assert t.count(OLD) == 1, t.count(OLD)
NEW = """    // [v91] 批次窗永远开：每条查询只和**同一 batch** 的 x 点配对（题面「禁止跨 batch 配对」的直白读法）。
    //   bx == 1 时 [px[0], px[1]) 就是整个数组 ⇒ 用例 1 逐位不变（已 Pass 数次）。
    //   v22 把这条绑在 ignoreSame 上：用例 2 的 ignoreSame = 0 ⇒ 窗被关掉 ⇒ 扫全量数组 ⇒ WA 0.56875。
    //   前几名 8/8 微秒级通过，说明规则必须与 shape/attr 无关 ⇒ 只在 xb/xe 上体现，不做任何 attr 门控。
    args_.seg = true;"""
t = t.replace(OLD, NEW, 1)
io.open(k, "w", encoding="utf-8", newline="\n").write(t)
print("v91 kernel", len(t.encode("utf-8")), "B")

# 打印窗口段，确认 xb/xe 的来源
for n, l in enumerate(t.splitlines(), 1):
    if 210 <= n <= 235:
        print(n, l)
