import io, shutil
from pathlib import Path

# v102-nobatch = v101（v97 语义 + 整段刷 -1）再删掉全程恒假的"批次机件"：
#   · 每查询一次的 ptr_y 二分（log2(by) 次**依赖**的 GM 读）
#   · 批边界单调推进 while
#   · if (a.seg) 的批内窗口分支
# 这些结果在 seg == false 下无人使用（yb 恒 0、xb 恒 0、xe 恒 n），但编译器看不到
# （a.seg 是 GM 里的结构体字段，不是常量），所以每查询都在真执行。
src, dst = Path("ops/radius/v101-regfill"), Path("ops/radius/v102-nobatch")
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
t = io.open(k, encoding="utf-8").read()

# ---- A. 删掉 RadiusRunRange 里的批次机件（行切片）----
lines = t.split("\n")
start = next(n for n, l in enumerate(lines) if l.strip() == "int64_t b = 0;")
end = next(n for n, l in enumerate(lines) if "查询行 y[i, :]" in l)
assert 0 < start < end, (start, end)
inject = [
    "    // [v102] seg 恒为 false（SetTiling 硬写）：批次二分、批边界推进、批内窗口全部删除。",
    "    //   原实现每查询要付 log2(by) 次**依赖的** GM 读，而这些结果无人使用。",
    "    for (int64_t i = a.q0; i < a.q1; ++i) {",
]
lines = lines[:start] + inject + lines[end:]
t = "\n".join(lines)

# ---- B. 扫描函数只吃 n，剔除判据直接写 j == i ----
reps = [
    ("int64_t i, int64_t xb, int64_t xe, int64_t yb,", "int64_t i, int64_t n,"),
    ("        int64_t j = xb;", "        int64_t j = 0;"),
    ("for (; j + 4 <= xe; j += 4)", "for (; j + 4 <= n; j += 4)"),
    ("for (; j < xe; ++j)", "for (; j < n; ++j)"),
    ("!(ignSame && ((j + 0) - xb) == (i - yb))", "!(ignSame && (j + 0) == i)"),
    ("!(ignSame && ((j + 1) - xb) == (i - yb))", "!(ignSame && (j + 1) == i)"),
    ("!(ignSame && ((j + 2) - xb) == (i - yb))", "!(ignSame && (j + 2) == i)"),
    ("!(ignSame && ((j + 3) - xb) == (i - yb))", "!(ignSame && (j + 3) == i)"),
    ("if (!(ignSame && (j - xb) == (i - yb))) {", "if (!(ignSame && j == i)) {"),
    ("RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x,", "RadiusScanQuery<DD, FP16>(i, a.n, a.x,"),
    ("//   全量窗下 xb == yb == 0，ScanQuery 里 (j - xb) == (i - yb) 就是全局比较，等价 j == i。",
     "//   [v102] 全量窗 + 全局比较 ⇒ 直接写 j == i。"),
]
for old, new in reps:
    assert t.count(old) == 1, (old[:50], t.count(old))
    t = t.replace(old, new, 1)

io.open(k, "w", encoding="utf-8", newline="\n").write(t)
print("v102 kernel", len(t.encode("utf-8")), "B")
bad = [(n, l) for n, l in enumerate(t.splitlines(), 1)
       if any(s in l for s in ("xb", "yb", "a.seg", "a.py", "a.by", "a.px"))]
for n, l in bad:
    print("LEFTOVER", n, l)
print("leftovers:", len(bad))
