import io, shutil
from pathlib import Path
# v99 = v97（全量窗 + 按 attr 剔除全局 j==i）再加一道同一性守卫：
#   剔除条件追加 d2 == 0 —— 只有 x[i] 与 y[i] 真的重合才剔。
#   · 同一点集 ⇒ 必然 d2==0，剔除照旧，等价于 v97；
#   · 不同点集 ⇒ d2>0，不剔，等价于 v22（用例 1 已 Pass 的路径）。
#   依据：题面 271 行「ignore_same_index 用于 x 与 y 为同一点集时剔除自身配对」、AGENTS.md §6。
# 注：r=0 ⇒ 无命中 已由内核原有的 `if (r2 > 0.0f)`（C3）保证，此处不再重复。
src, dst = Path("ops/radius/v97-ignsame"), Path("ops/radius/v99-selfpair")
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
t = io.open(k, encoding="utf-8").read()
for q, je in (("q0", "j + 0"), ("q1", "j + 1"), ("q2", "j + 2"), ("q3", "j + 3")):
    old = "if (!(ignSame && ((%s) - xb) == (i - yb))) {" % je
    assert t.count(old) == 1, old
    t = t.replace(old, "if (!(ignSame && ((%s) - xb) == (i - yb) && %s == 0.0f)) {" % (je, q), 1)
old = "if (!(ignSame && (j - xb) == (i - yb))) {"
assert t.count(old) == 1
t = t.replace(old, "if (!(ignSame && (j - xb) == (i - yb) && d2 == 0.0f)) {", 1)
io.open(k, "w", encoding="utf-8", newline="\n").write(t)
print("v99 kernel", len(t.encode("utf-8")), "B")
