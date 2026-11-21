import io
p = r"ops\radius\v504-f2bucket\op_kernel\radius.cpp"
s = io.open(p, encoding="utf-8", newline="").read()

# ---------- 1. 常量 ----------
subs = []
subs.append((
"constexpr int64_t F2_WSLOT = 2048;   // 攒批槽数（复用建表期平面，故恒放得下，不需要静态闸）",
"""constexpr int64_t F2_WSLOT = 2048;   // 攒批槽数（复用建表期平面，故恒放得下，不需要静态闸）
// 建表单块宽（= 既有 `NB`，一块塞进 `oRAW`/`oB0`/`oCID` 的 2048 槽）。**注意它和 `F2_LIM` 数值相同但含义不同**：
//   `F2_LIM` = 单桶点数上限（= 掩码面位宽）；`NB` = 一次 DMA 的点数上限。
constexpr int64_t F2_NBLKMAX = 6;    // 建表最多分几块（6×2048 = 12288 ≥ 实际能进口的 n ⇒ 恒够）
constexpr int64_t F2_NBLKCAP = (int64_t)F2_NBLKMAX * 2048;"""))

# ---------- 2. UB 布局：加 cnt2 平面 ----------
subs.append((
"const uint32_t oPOS = cur; cur = ((cur + (uint32_t)((3 * F2_NCMAX + 2) * 4) + 63u) & ~63u);  // start[]/cnt[]/散列对数",
"""const uint32_t oPOS = cur; cur = ((cur + (uint32_t)((2 * F2_NCMAX + 2) * 4) + 63u) & ~63u);  // start[]/len[]
    const uint32_t oCN2 = cur; cur = ((cur + (uint32_t)(F2_NCMAX * F2_NBLKMAX * 4) + 63u) & ~63u);  // 每 (桶,块) 计数"""))
io.open(p, "w", encoding="utf-8", newline="").write(s)
for a, b in subs:
    assert s.count(a) == 1, (s.count(a), a[:50])
    s = s.replace(a, b)
io.open(p, "w", encoding="utf-8", newline="").write(s)
print("part1 ok")
