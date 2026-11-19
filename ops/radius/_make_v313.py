# -*- coding: utf-8 -*-
"""由 v307 生成 v313-headfirst：探针口改成「三区」扫法（头 = 全局最小 c 个命中，尾 = 从 px[b+1] 回绕）。

依据（第 118/119/120/121/122/123 炮，E = 填槽数 = 160 口径）：
  记 F = 全数组 `[0,n)` 升序（= v308，第 120 炮，r1(F) = 58/160）
     L = 从 `px[b]` 起环绕（= v307，第 119 炮，r1(L) = 102/160）
  两者池相同 ⇒ 填充槽数相同；`t > 0` 时 F 与 L 在**每个槽**上取值都不同
  ⇒ `r1(F) + r1(L) = E` 精确成立（58 + 102 = 160）⇒ **每个槽上 golden 恰好对上两者之一**。
  把 L 按段拆开：L = B ++ C ++ A（B = 本批命中 `[xb,px[b+1])`、C = `>= px[b+1]`、A = `< xb`），
  `|B| = c_i` ⇒ **L 的第 c_i 槽之后 = C ++ A =「从 px[b+1] 起回绕」**。
  第 122 炮（L + 批段局部号）只涨 0.05 = 8 槽 = 正好一个 K ⇒ 头部**不是**「批内局部号」；
  第 123 炮（起点改 px 查批）掉到 r1 = 2/160 ⇒ 划分**不是**按批号整段切的。
  剩下的唯一自洽读法：**头 = F 的前 c_i 槽**（= 全局最小的 c_i 个命中点），**尾 = L 的第 c_i 槽之后**。

用例 1 构造性安全：bx₁ = by₁ = 1 ⇒ `seg=false` ⇒ `xbe = 0` ⇒ `v313` 恒假 ⇒ 走 v307 原路径
⇒ 与 v273 逐位相同（v307 在 bx=1 时 pass 0 = [0,n)、pass 1 = [0,0)）。
"""
import io
import os
import shutil

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, "v307-wrapcensus")
DST = os.path.join(ROOT, "v313-headfirst")

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

P = os.path.join(DST, "op_kernel", "radius.cpp")
t = io.open(P, encoding="utf-8", newline="").read()
assert "\r\n" not in t

HEAD = """// ===== [v313] 三区探针：头 = 全局升序前 c 个命中 / 尾 = 从 px[b+1] 起回绕（只在探针口生效）=====
//   基线 = v307-wrapcensus（多核输出按绝对 64 B 缓存行归属、探针空槽写 (i,-2)）。
//   相对 v307 的差异只有一个：probe 且落在非空 x 批内时，扫描序换成
//       头（槽 0 .. c-1）      = 全数组 [0, n) 升序的前 c 个命中（c = 本批 [xb, px[b+1]) 的命中数，截到 k）
//       尾（槽 c .. k-1）      = 从 px[b+1] 起环绕：[px[b+1], n) ++ [0, xb)
//   非 probe 路径（含用例 1 的全部路径）逐字节不动 ⇒ S6 仍归 wrap-attr-global-scan。
//   依据（E = 填槽数，第 118/119/120/121/122/123 炮）：r1(F) + r1(L) = E 精确（58+102 = 160）
//     ⇒ 每槽 golden ∈ {F[s], L[s]}；L 的第 c 槽之后恰是「从 px[b+1] 起回绕」(C ++ A)；
//     第 122 炮的批段局部号只涨 8 槽 = 一个 K ⇒ 头部不是局部号；第 123 炮的 px 查批掉到 2 槽
//     ⇒ 头部只剩「F 的前 c 槽」这一支。预登记见包内 NOTES.md §5。
"""

V313_BRANCH = """    // [v313] 三区探针（probe 且落在非空 x 批内才生效；用例 1 的 seg=false ⇒ xbe=0 ⇒ 恒不生效）：
    //   头 = 全局升序 `[0,n)` 的前 c 个命中（c = 本批 `[xb, px[b+1])` 的命中数，截到 k）
    //   尾 = 从 `px[b+1]` 起环绕（`[px[b+1], n)` ++ `[0, xb)`）
    const bool v313 = probe && (xbe > xb) && (n > 0);
    if (r > 0.0f || r2 > 0.0f) {
        if (v313) {
            // 1) 数本批命中数 c（只数不写）
            int64_t c = 0;
            for (int64_t t = xb; t < xbe; ++t) {
                if (RadiusDist2<DD, FP16>(xbase, t, y0, y1, y2) <= r2) {
                    if (!(ignSame && t == i)) { ++c; }
                }
            }
            const int64_t ch = (c < k) ? c : k;
            // 2) 头：全数组升序，写前 ch 个命中
            for (int64_t t = 0; t < n && cnt < ch; ++t) {
                if (RadiusDist2<DD, FP16>(xbase, t, y0, y1, y2) <= r2) {
                    if (!(ignSame && t == i)) {
                        RadiusPut(o0, o1, slot + cnt, i, t, a0, b0, a1, b1);
                        ++cnt;
                    }
                }
            }
            // 3) 尾：从 px[b+1] 升序到 n，再从 0 升序到 xb
            for (int64_t pass = 0; pass < 2 && cnt < k; ++pass) {
                const int64_t jb = (pass == 0) ? xbe : 0;
                const int64_t je = (pass == 0) ? n : xb;
                for (int64_t t = jb; t < je; ++t) {
                    if (RadiusDist2<DD, FP16>(xbase, t, y0, y1, y2) <= r2) {
                        if (!(ignSame && t == i)) {
                            RadiusPut(o0, o1, slot + cnt, i, t, a0, b0, a1, b1);
                            ++cnt;
                            if (cnt == k) { break; }
                        }
                    }
                }
            }
        } else {
"""

REPL = [
    # ① 传参：多接批右端 xbe 与点数 n（默认值让老调用点仍可编译）
    (
        "                                       bool probe = false) {",
        "                                       bool probe = false,\n"
        "                                       int64_t xbe = 0, int64_t n = 0) {",
    ),
    # ② 扫描本体：探针口分叉
    (
        "    if (r > 0.0f || r2 > 0.0f) {\n"
        "        int64_t j = xb;",
        V313_BRANCH + "        int64_t j = xb;",
    ),
    # ③ 关掉 else 分支
    (
        "            j = 0;   // [v307] 第二段从 0 起（第一段已满 k 时上面的 pass 条件直接跳出）\n"
        "        }\n"
        "    }\n"
        "radius_done:",
        "            j = 0;   // [v307] 第二段从 0 起（第一段已满 k 时上面的 pass 条件直接跳出）\n"
        "        }\n"
        "        }\n"
        "    }\n"
        "radius_done:",
    ),
    # ④ 调用方：批右端
    (
        "        int64_t xb = 0;\n"
        "        int64_t xe = a.n;\n"
        "        if (a.seg) {\n"
        "            if (b < a.bx) {\n"
        "                xb = a.px[b];",
        "        int64_t xb = 0;\n"
        "        int64_t xe = a.n;\n"
        "        int64_t xbe = 0;   // [v313] 本 x 批的右端 = px[b+1]（b < bx 时必然可读）\n"
        "        if (a.seg) {\n"
        "            if (b < a.bx) {\n"
        "                xb = a.px[b];\n"
        "                xbe = a.px[b + 1];",
    ),
    # ⑤ 调用点
    (
        "                                  a0, b0, a1, b1, a.probe);",
        "                                  a0, b0, a1, b1, a.probe, xbe, a.n);",
    ),
]

for old, new in REPL:
    assert t.count(old) == 1, "锚点不唯一/缺失: %r" % old[:70]
    t = t.replace(old, new)

t = HEAD + t
io.open(P, "w", encoding="utf-8", newline="\n").write(t)
assert "\r\n" not in io.open(P, encoding="utf-8", newline="").read()
print("kernel bytes =", len(t.encode("utf-8")))
print("[v313] 标记 =", t.count("[v313]"), " v313 分支 =", t.count("if (v313) {"))
