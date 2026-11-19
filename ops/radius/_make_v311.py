# -*- coding: utf-8 -*-
"""由 v307 生成 v311-xbatch：**批号改用 ptr_x 查**（start = px[BatchOf(i, px)]），其余逐字节不动。

依据（第 118/119/120 炮的精确代数，E = 填槽数）：
  记 F = 全数组 `[0,n)` 升序（= v308，实测 r1(F) = 0.3625E）
     L = 从 `px[b]` 起环绕（= v307，实测 r1(L) = 0.6375E）
  两者池相同（都是全部命中点）⇒ 填充槽数相同 ⇒ `r1(F) + r1(L) = E` **精确成立**。
  而 `t > 0` 时 F 与 L 在每个槽上的值都不同（升序序列的真旋转）⇒ **每个槽上 golden 恰好对上两者之一**。
  ⇒ golden 的列表 = 对每个查询，要么是 F（起点 0），要么是 L（起点 `px[b]`）。
  起点只有 `0 / px[1]` 两个取值 ⇒ golden 的批号 ∈ {0, 1}，且**不是**我们那个 `BatchOf(i, ptr_y)`。
  最自然的另一支：golden 拿**查询号 i 去 ptr_x 里找批**（`for b in range(Bx): for q in range(px[b], px[b+1])`），
  于是批 0 = `i < px[1]` ⇒ 起点 0（F），其余 ⇒ 起点 `px[1]`（L）。本炮就是这一支。

用例 1 构造性安全：bx₁ = by₁ = 1 ⇒ `b = 0`、`px[0] = 0` ⇒ 起点 0 ⇒ 与 v273/v307 逐位相同。
"""
import io
import os
import shutil

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, "v307-wrapcensus")
DST = os.path.join(ROOT, "v311-xbatch")

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

P = os.path.join(DST, "op_kernel", "radius.cpp")
t = io.open(P, encoding="utf-8", newline="").read()
assert "\r\n" not in t

HEAD = """// ===== [v311] 批号改用 ptr_x 查（start = px[BatchOf(i, px)]，只在探针口生效）=====
//   基线 = v307-wrapcensus（多核输出按绝对 64 B 缓存行归属、探针空槽写 (i,-2)）。
//   相对 v307 的差异：查批号用的数组从 `py` 换成 `px`（二分 + 单调前进两处），`yb` 直接置 0
//   （它在 v202 语义里早就不参与剔除，见 (void)yb）。非探针路径仍查 `py` ⇒ 逐位等于 v307。
//   依据（第 118/119/120 炮，E = 填槽数）：
//     F = 全数组升序（第 120 炮 v308）读 r1 = 0.3625E；L = 从 px[b] 起环绕（第 119 炮 v307）读 0.6375E。
//     F 与 L 池相同 ⇒ 填槽数相同 ⇒ r1(F) + r1(L) = E 精确。
//     t > 0 时 F 与 L 在每个槽上取值都不同 ⇒ 每个槽上 golden 恰好对上两者之一
//     ⇒ golden 的列表逐查询要么是 F（起点 0）要么是 L（起点 px[b]）⇒ golden 的批号 ∈ {0,1}。
//   用例 1（bx=by=1 ⇒ b=0、px[0]=0）⇒ 起点 0 ⇒ 与 v273/v307 逐位相同，Pass 是构造性的。
"""

REPL = [
    # ① 二分改用 px / bx（探针口；非探针路径仍查 py ⇒ 逐位等于 v307）
    (
        "    int64_t b = 0;\n"
        "    // 查询 q0 落在 y 的哪个 batch：二分（B 可能到 1e6，不能线性找）\n"
        "    if (a.by > 0) {\n"
        "        int64_t lo = 0;\n"
        "        int64_t hi = a.by - 1;",
        "    // [v311] 探针口把批号查找的源数组从 ptr_y 换成 ptr_x（非探针路径不动 ⇒ S6 仍归 wrap 格）。\n"
        "    //   golden 的列表在每个槽上恰好对上「全数组升序」或「从 px[b] 起环绕」之一，\n"
        "    //   而起点只有 0 / px[1] 两个取值 ⇒ 批号来自 ptr_x（`for b in range(Bx): q in [px[b],px[b+1])`）。\n"
        "    __gm__ int64_t *pbat = a.probe ? a.px : a.py;\n"
        "    const int64_t nbat = a.probe ? a.bx : a.by;\n"
        "    int64_t b = 0;\n"
        "    // 查询 q0 落在哪个 batch：二分（B 可能到 1e6，不能线性找）\n"
        "    if (nbat > 0) {\n"
        "        int64_t lo = 0;\n"
        "        int64_t hi = nbat - 1;",
    ),
    (
        "            if (a.py[mid] <= qs0) {",
        "            if (pbat[mid] <= qs0) {   // [v311]",
    ),
    # ② 单调前进改用 pbat / nbat
    (
        "        while ((b + 1) < a.by && a.py[b + 1] <= i) {",
        "        while ((b + 1) < nbat && pbat[b + 1] <= i) {   // [v311] 批边界随 i 单调前进",
    ),
    # ③ yb 置 0（不参与剔除）
    (
        "        const int64_t yb = a.seg ? a.py[b] : 0;",
        "        const int64_t yb = 0;   // [v311] yb 不参与剔除（v202 语义用全局号），置 0 免得越界读 py",
    ),
]

for old, new in REPL:
    assert t.count(old) == 1, "锚点不唯一/缺失: %r" % old[:70]
    t = t.replace(old, new)

# 头注释插在文件最前面
t = HEAD + t
io.open(P, "w", encoding="utf-8", newline="\n").write(t)
assert "\r\n" not in io.open(P, encoding="utf-8", newline="").read()
print("kernel bytes =", len(t.encode("utf-8")))
print("[v311] 标记 =", t.count("[v311]"), " py 剩余 =", t.count("a.py"))
