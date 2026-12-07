# -*- coding: utf-8 -*-
"""v2158 刀 2 修正：segA 发布加 32 B 对齐门（真机 507035 风险）+ 标量兜底。

只改 ops/radius/v2158-us4-deep/op_kernel/radius.cpp 里 segA 发布那一段。
断言：① 该段唯一定位；② 无 CRLF；③ 改完总字节仍 < 390000。
"""
import io
import os
import sys

P = os.path.join("ops", "radius", "v2158-us4-deep", "op_kernel", "radius.cpp")

raw = io.open(P, "rb").read()
assert b"\r" not in raw, "源文件含 CR"
src = raw.decode("utf-8")
L = src.split("\n")

# ---- 定位：从「[v2158 · 深 2] 发布」那条注释行起，到 `Duplicate(o1i[rowOff + ...tot2]...` 收尾 ----
i0 = None
for i, s in enumerate(L):
    if "[v2158 · 深 2] 发布" in s:
        i0 = i
        break
assert i0 is not None, "找不到深 2 发布注释行"
assert "=====" in L[i0], L[i0]

i1 = None
for i in range(i0, i0 + 60):
    if "Duplicate(o1i[rowOff + (uint32_t)tot2]" in L[i]:
        i1 = i + 2          # 该行 + 后面的 `}` （`if (tot2 < kk8) {` 的闭合）
        assert L[i + 1].strip() == "}", L[i + 1]
        break
assert i1 is not None, "找不到尾补 Duplicate"
print("定位: L%d .. L%d（共 %d 行）" % (i0 + 1, i1, i1 - i0))
for k in range(i0, i1):
    print("  OLD %4d | %s" % (k + 1, L[k]))

NEW = u"""            //   ===== [v2158 · 深 2] 发布：向量块搬（**32 B 对齐门**）+ 标量兜底 =====
            //   旧（v2154）：三个区段**逐槽** `o1i.SetValue(...)`，每查询最多 `2K` 次 UB 标量写
            //   （`K <= 64`，每次 7.4 cycle，源端还要一条 `d2.GetValue`）⇒ `segA` 的 `scalar_time`
            //   就是被这一段吃掉的（c2 在 v2154 上 +3%~+6% 的**唯一** c2 专属来源）。
            //   ⚠️ 真机红线（AGENTS §4.1）：向量写按 **32 B 粒度**落盘 ⇒ `Adds`/`Duplicate` 的
            //   **基址与长度都必须是 8 的倍数**（int32），否则 `ACL error 507035`（c2 = RE = 0 分），
            //   而本地 shim 不查对齐 ⇒ 必然 100% 全绿。
            //   ⚠️ 上一版（本包第一稿）直接按 `ch`/`s0`/`nb`/`nc` 落 `Adds` 是**错的**：这三个量
            //   全是数据相关的任意整数；更糟的是段起点不对齐时会**覆写上一段已写对的槽**
            //   （不只是行尾脏值），"行尾由尾补覆盖"的论证只覆盖行尾、不覆盖段首。
            //   故本段带**显式对齐门** `alOK`：
            //     ① 结构对齐恒成立：`rowOff = (q0+t)*kk8`（`kk8 = ceil8(kk)`）、`base = t*asw`
            //        （`as = ceil256(al)`）、`kk8` 自身 —— 三者恒为 8 的倍数；
            //     ② 数据相关量 `ch` / `s0` / `nb` / `nc` **各自都是 8 的倍数**时才发向量；
            //     ③ 否则退回父包的逐槽标量（含空槽补 `-1`，与 v2154 的 `while` 计数逐位等价）
            //        —— c2 崩一次就是 0 分，快 0.2 µs 不值得赌。
            //   命中档心法：`ch == kk`（窗内已填满）⇒ `nb = nc = 0` ⇒ 一条 `Adds` 整行搬完、零标量。
            int64_t ch = 0;
            if (xbe > xb) {                          // 三区序（golden 的 probe 支）
                const int64_t cW = nAC - nA;         // c = 窗内命中数
                ch = (cW < kk) ? cW : kk;            // head = F[0, min(c,K))
            }
            // tail：窗内从第 nAC 个（= xbe 之后）起；空窗（`xbe <= xb`，v313 不成立）从第 nA 个（= xb）起环绕
            const int64_t s0 = (xbe > xb) ? nAC : nA;
            int64_t nb = H - s0;
            if (nb < 0) { nb = 0; }
            if (nb > (kk - ch)) { nb = kk - ch; }
            int64_t nc = nA;                         // tail 第二段 = [0, xb) 升序 = F[0, nA)
            if (nc > (kk - ch - nb)) { nc = kk - ch - nb; }
            const int64_t tot2 = ch + nb + nc;
            const bool alOK = (((ch & 7) == 0) && ((nb & 7) == 0) && ((nc & 7) == 0) &&
                               ((nb == 0) || ((s0 & 7) == 0)));
            if (alOK) {
                if (ch > 0) {
                    Adds(o1i[rowOff], d2i[base], (int32_t)0, (int32_t)ch);
                }
                if (nb > 0) {
                    Adds(o1i[rowOff + (uint32_t)ch], d2i[base + (uint32_t)s0], (int32_t)0, (int32_t)nb);
                }
                if (nc > 0) {
                    Adds(o1i[rowOff + (uint32_t)(ch + nb)], d2i[base], (int32_t)0, (int32_t)nc);
                }
                if (tot2 < kk8) {
                    Duplicate(o1i[rowOff + (uint32_t)tot2], (int32_t)-1, (uint32_t)(kk8 - tot2));
                }
            } else {                                 // 兜底：父包 v2154 的逐槽标量落槽（对齐风险 = 0）
                int64_t nSl = 0;
                for (int64_t s = 0; s < ch; ++s) {
                    o1i.SetValue(rowOff + (uint32_t)nSl, d2i.GetValue(base + (uint32_t)s));
                    ++nSl;
                }
                for (int64_t s = s0; s < s0 + nb; ++s) {
                    o1i.SetValue(rowOff + (uint32_t)nSl, d2i.GetValue(base + (uint32_t)s));
                    ++nSl;
                }
                for (int64_t s = 0; s < nc; ++s) {
                    o1i.SetValue(rowOff + (uint32_t)nSl, d2i.GetValue(base + (uint32_t)s));
                    ++nSl;
                }
                for (int64_t s = nSl; s < kk8; ++s) {     // 空槽：父包同样逐槽写 -1
                    o1i.SetValue(rowOff + (uint32_t)s, (int32_t)-1);
                }
            }"""

L2 = L[:i0] + NEW.split("\n") + L[i1:]
out = u"\n".join(L2)
assert b"\r" not in out.encode("utf-8")
io.open(P, "w", encoding="utf-8", newline="\n").write(out)

n = len(io.open(P, "rb").read())
print("新字节 = %d / 行数 = %d" % (n, len(L2)))
assert n < 390000
sys.exit(0)
