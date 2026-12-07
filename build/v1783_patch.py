# -*- coding: utf-8 -*-
"""[v1783] 把 v1783-ub-finegrid32 的 c6 细网格臂从 16×16 / 256 格放大到 32×32 / 1024 格，
并把 `cellOff` / `cellCur` 两张表从标量栈搬进 UB（112K..116.5K / 116.5K..121K）。

一次性脚本：只作用于 ops/radius/v1783-ub-finegrid32/op_kernel/radius.cpp，
每处替换都断言命中次数 == 1（锚点漂了就立刻炸，不会静默改错）。
"""
import io
import sys

P = r"ops/radius/v1783-ub-finegrid32/op_kernel/radius.cpp"

REPS = []


def rep(old, new, tag):
    REPS.append((old, new, tag))


# ---------------------------------------------------------------- ① 块头注释
rep(
    "// ===================== [v1782 · 本包唯一机制] c6 专用臂：UB 常驻 16×16 细网格计数排序 CSR =====================",
    "// ================ [v1783 · 本包唯一机制] c6 专用臂：UB 常驻 32×32 细网格计数排序 CSR ================\n"
    "// 血缘 = `v1782-ub-finegrid`（16×16 / 256 格 / `cellOff`+`cellCur` 在标量栈）。\n"
    "// **本包唯一变量**（两件事必须一起改，见 NOTES §1）：\n"
    "//   ① 细网格 16×16 → **32×32 = 1024 格**（`invX = 32/(xmax-xmin)`，格号 `by*32+bx`）\n"
    "//      ⇒ 每查询候选点数直接 ÷4（细格边长为原来的 1/2，覆盖面积 ÷4）；\n"
    "//   ② `cellOff`（1088 int32, UB 112K..116.5K）与 `cellCur`（1088 int32, UB 116.5K..121K）\n"
    "//      从标量栈搬到 UB ⇒ 栈占用 2 052 B → < 300 B（栈上只剩 `hits[64]`）。",
    "hdr",
)
rep(
    "//   本臂把它整段换掉：点集**一次性**按空间重排成 256 个细格的紧凑 CSR（`sx`/`sy`/`sid` 全常驻 UB），",
    "//   本臂把它整段换掉：点集**一次性**按空间重排成 1024 个细格的紧凑 CSR（`sx`/`sy`/`sid` 全常驻 UB），",
    "hdr2",
)
rep(
    '//   "**标量** qgrid 内层"。本臂与三者都不同：**二维定长 16×16 细格 + 计数排序（非比较排序）建 CSR**，',
    '//   "**标量** qgrid 内层"。本臂与三者都不同：**二维定长 32×32 细格 + 计数排序（非比较排序）建 CSR**，',
    "hdr3",
)
rep(
    "// UB 布局（静态偏移，0 workspace；峰值 114 688 B，闸 188 KB = 192 512 B）见函数体 ② 段。",
    "// UB 布局（静态偏移，0 workspace；峰值 121 KB = 123 904 B，闸 188 KB = 192 512 B）见函数体 ② 段。",
    "hdr4",
)

# ---------------------------------------------------------------- ② 细格号
rep(
    "// [v1782] 细格号（0..15）：按 [vmin, vmax] 归一化。`v >= vmin` 恒成立 ⇒ 截断即 floor。",
    "// [v1783] 细格号（0..31）：按 [vmin, vmax] 归一化。`v >= vmin` 恒成立 ⇒ 截断即 floor。",
    "cellof_doc",
)
rep(
    "    if (c > 15) { c = 15; }",
    "    if (c > 31) { c = 31; }",
    "cellof_clamp",
)

# ---------------------------------------------------------------- ③ 计数 / 散射（表改 UB LocalTensor）
rep(
    "__aicore__ inline void RadiusC6Count(int32_t *cellCur, float px, float py,\n"
    "                                     float xmin, float ymin, float invX, float invY) {\n"
    "    const int c = (RadiusC6CellOf(py, ymin, invY) << 4) + RadiusC6CellOf(px, xmin, invX);\n"
    "    ++cellCur[c];\n"
    "}",
    "__aicore__ inline void RadiusC6Count(LocalTensor<int32_t> cellCur, float px, float py,\n"
    "                                     float xmin, float ymin, float invX, float invY) {\n"
    "    const int c = (RadiusC6CellOf(py, ymin, invY) << 5) + RadiusC6CellOf(px, xmin, invX);\n"
    "    cellCur.SetValue((uint32_t)c, cellCur.GetValue((uint32_t)c) + 1);\n"
    "}",
    "count",
)
rep(
    "__aicore__ inline void RadiusC6Scatter(LocalTensor<float> sx, LocalTensor<float> sy,\n"
    "                                       LocalTensor<int32_t> sid, int32_t *cellCur,\n"
    "                                       float px, float py, int32_t id,\n"
    "                                       float xmin, float ymin, float invX, float invY) {\n"
    "    const int c = (RadiusC6CellOf(py, ymin, invY) << 4) + RadiusC6CellOf(px, xmin, invX);\n"
    "    const int32_t pos = cellCur[c]++;",
    "__aicore__ inline void RadiusC6Scatter(LocalTensor<float> sx, LocalTensor<float> sy,\n"
    "                                       LocalTensor<int32_t> sid, LocalTensor<int32_t> cellCur,\n"
    "                                       float px, float py, int32_t id,\n"
    "                                       float xmin, float ymin, float invX, float invY) {\n"
    "    const int c = (RadiusC6CellOf(py, ymin, invY) << 5) + RadiusC6CellOf(px, xmin, invX);\n"
    "    const int32_t pos = cellCur.GetValue((uint32_t)c);\n"
    "    cellCur.SetValue((uint32_t)c, pos + 1);",
    "scatter",
)

# ---------------------------------------------------------------- ④ UB 布局 + static_assert
rep(
    "    // ---- ② UB 静态布局（0 workspace）----\n"
    "    //   raw   0 .. 16 384 B   (4 096 float)  2048 点的 DMA 缓冲；查询阶段同址复用为查询坐标缓冲\n"
    "    //   sx   16 384 .. 49 152 B  (8 192 float)  细格重排后的 x 平面\n"
    "    //   sy   49 152 .. 81 920 B  (8 192 float)  细格重排后的 y 平面\n"
    "    //   sid  81 920 .. 114 688 B (8 192 int32)  细格重排后的全局点号（格内严格升序）\n"
    "    //   另加栈上 `cellOff[257]` + `cellCur[256]` = 2 052 B（不进 UB）。\n"
    '    static_assert(112 * 1024 == 114688, "[v1782] UB 布局结束地址必须 == 114688 B");\n'
    '    static_assert(112 * 1024 <= 188 * 1024, "[v1782] UB 峰值必须 <= 188 KB = 192512 B");',
    "    // ---- ② UB 静态布局（0 workspace；标量栈 < 300 B）----\n"
    "    //   raw      0 .. 16 384 B    (4 096 float)  2048 点的 DMA 缓冲；查询阶段同址复用为查询坐标缓冲\n"
    "    //   sx      16 384 .. 49 152 B  (8 192 float)  细格重排后的 x 平面\n"
    "    //   sy      49 152 .. 81 920 B  (8 192 float)  细格重排后的 y 平面\n"
    "    //   sid     81 920 .. 114 688 B (8 192 int32)  细格重排后的全局点号（格内严格升序）\n"
    "    //   cellOff 114 688 .. 119 040 B (1 088 int32) 每细格 CSR 起点（1024 格 + 尾哨兵；1088 槽）\n"
    "    //   cellCur 119 296 .. 123 648 B (1 088 int32) 计数 → 写游标（复用；1088 槽）\n"
    "    //   ⇒ 峰值 121*1024 = 123 904 B（≈ 121 KB，闸 188 KB）；栈上只剩 `hits[64]` = 256 B。\n"
    '    static_assert(121 * 1024 == 123904, "[v1783] UB 布局结束地址必须 == 123904 B");\n'
    '    static_assert(121 * 1024 <= 188 * 1024, "[v1783] UB 峰值必须 <= 188 KB = 192512 B");',
    "layout",
)
rep(
    "    int32_t cellOff[257];                                     // 每细格在 CSR 里的起点（256 格 + 尾哨兵）\n"
    "    int32_t cellCur[256];                                     // 计数 → 写游标（复用）",
    "    LocalTensor<int32_t> cellOff(TPosition::VECCALC, 112u * 1024u, 1088u);        // 1024 格 + 尾哨兵\n"
    "    LocalTensor<int32_t> cellCur(TPosition::VECCALC, 116u * 1024u + 512u, 1088u); // 计数 → 写游标（复用）",
    "decls",
)

# ---------------------------------------------------------------- ⑤ invX/invY + 剪枝自检
rep(
    "    const float invX = 16.0f / (xmax - xmin);\n"
    "    const float invY = 16.0f / (ymax - ymin);",
    "    const float invX = 32.0f / (xmax - xmin);\n"
    "    const float invY = 32.0f / (ymax - ymin);",
    "inv",
)
rep(
    "    // ---- ④ 剪枝有效性自检：半径覆盖的格数 > 7×7 说明细格剪不动（半径过大）⇒ 交回原路 ----",
    "    // ---- ④ 剪枝有效性自检：半径覆盖的格数 > 11×11 说明细格剪不动（半径过大）⇒ 交回原路 ----",
    "prune_doc",
)
rep(
    "    if ((2 * radX + 1) * (2 * radY + 1) > 49) { return false; }",
    "    if ((2 * radX + 1) * (2 * radY + 1) > 121) { return false; }",
    "prune",
)

# ---------------------------------------------------------------- ⑥ 计数清零 / 前缀和
rep(
    "    for (int c = 0; c < 256; ++c) { cellCur[c] = 0; }",
    "    for (int c = 0; c < 1024; ++c) { cellCur.SetValue((uint32_t)c, 0); }",
    "zero",
)
rep(
    "    {\n"
    "        int32_t acc = 0;\n"
    "        for (int c = 0; c < 256; ++c) {\n"
    "            cellOff[c] = acc;\n"
    "            acc += cellCur[c];\n"
    "            cellCur[c] = cellOff[c];                          // 复用成写游标\n"
    "        }\n"
    "        cellOff[256] = acc;                                   // == n（哨兵）\n"
    "    }",
    "    {\n"
    "        int32_t acc = 0;\n"
    "        for (int c = 0; c < 1024; ++c) {\n"
    "            cellOff.SetValue((uint32_t)c, acc);\n"
    "            const int32_t cntc = cellCur.GetValue((uint32_t)c);\n"
    "            acc += cntc;\n"
    "            cellCur.SetValue((uint32_t)c, acc - cntc);        // == 旧 acc（复用成写游标）\n"
    "        }\n"
    "        cellOff.SetValue(1024u, acc);                         // == n（哨兵）\n"
    "    }",
    "prefix",
)

# ---------------------------------------------------------------- ⑦ 逐查询覆盖格
rep(
    "                // 覆盖格区间：`±rad` 外扩后钳到 [0,15]。余量 = 1e-4 绝对 + 2e-6·Σ|坐标| 相对",
    "                // 覆盖格区间：`±rad` 外扩后钳到 [0,31]。余量 = 1e-4 绝对 + 2e-6·Σ|坐标| 相对",
    "cov_doc",
)
rep(
    "                bx0 = (bx0 < 0) ? 0 : ((bx0 > 15) ? 15 : bx0);\n"
    "                bx1 = (bx1 < 0) ? 0 : ((bx1 > 15) ? 15 : bx1);\n"
    "                by0 = (by0 < 0) ? 0 : ((by0 > 15) ? 15 : by0);\n"
    "                by1 = (by1 < 0) ? 0 : ((by1 > 15) ? 15 : by1);",
    "                bx0 = (bx0 < 0) ? 0 : ((bx0 > 31) ? 31 : bx0);\n"
    "                bx1 = (bx1 < 0) ? 0 : ((bx1 > 31) ? 31 : bx1);\n"
    "                by0 = (by0 < 0) ? 0 : ((by0 > 31) ? 31 : by0);\n"
    "                by1 = (by1 < 0) ? 0 : ((by1 > 31) ? 31 : by1);",
    "cov_clamp",
)
rep(
    "                        const int c = (by << 4) + bx;\n"
    "                        const int32_t e = cellOff[c + 1];\n"
    "                        for (int32_t p = cellOff[c]; p < e; ++p) {",
    "                        const int c = (by << 5) + bx;          // 32 格/行 ⇒ 格号 = by*32 + bx\n"
    "                        const int32_t e = cellOff.GetValue((uint32_t)(c + 1));\n"
    "                        for (int32_t p = cellOff.GetValue((uint32_t)c); p < e; ++p) {",
    "cov_cell",
)

# ---------------------------------------------------------------- ⑧ 进臂处注释
rep(
    "    // ===== [v1782 · 本包唯一变量] c6 专用臂：UB 常驻 16×16 细网格计数排序 CSR =====",
    "    // ===== [v1783 · 本包唯一变量] c6 专用臂：UB 常驻 32×32 细网格计数排序 CSR =====",
    "gate_hdr",
)


def main():
    src = io.open(P, encoding="utf-8", newline="").read()
    assert "\r" not in src, "父包不是 LF-only"
    for old, new, tag in REPS:
        n = src.count(old)
        assert n == 1, "锚点 %s 命中 %d 次（应为 1）" % (tag, n)
        src = src.replace(old, new, 1)
    # 臂区内部仍未改的 `[v1782]` 标签统一升格为 `[v1783]`（血缘见块头注释）
    n1782 = src.count("[v1782]")
    assert n1782 == 4, "残留 [v1782] 标签 %d 个（应为 4：LoadBlock/Acc/Count/Scatter 的血缘注释）" % n1782
    src = src.replace("[v1782]", "[v1783]")
    io.open(P, "w", encoding="utf-8", newline="\n").write(src)
    b = io.open(P, "rb").read()
    print("OK  %s  %d B  CRLF=%d  裸CR=%d" % (P, len(b), b.count(b"\r\n"), b.count(b"\r")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
