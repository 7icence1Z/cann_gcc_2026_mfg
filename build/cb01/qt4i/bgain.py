# -*- coding: utf-8 -*-
"""v1371-us4qtb · `B` 20→19 的**期望增益**逐格算账（严格四步，`AGENTS.md` §0.7 第 9(b) 条）。

四步：比值 → ÷ `ln1.5 = 0.405465` → `+1` → `100 ÷`。跳一步就偏 15%。

`t0` 两种形态都算（`altarch` 的 `B_TMODEL.md` §(b) 说线性式在 `B<20` 高估 `t0`）：
  · 线性  `t0 = 3.466 + 0.0812·B`          ⇒ `t0(20)=5.090  t0(19)=5.009  Δ=0.081`
  · 二次  `t0 = 3.495 + 0.0511·B + 0.001433·B²`（过 1/20/48 三锚点）⇒ `t0(19)=4.983  Δ=0.107`
两式在 `B=20` 上都恰好过实测锚点 `5.090` ⇒ 差别只在 `B=19` 端点。

用法: python -X utf8 -B build/cb01/qt4i/bgain.py
产出: build/cb01/qt4i/_out/bgain.txt
"""
import io
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUTD = os.path.join(HERE, "_out")
LN15 = math.log(1.5)

# 判题格：当前 µs = lead 的 `v1460-gmask` 那一发读数；`tbest` = 2026-11-23 那套（⚠️ 会漂，只做量级）
CELLS = [
    ("c1", 9.30, 5.130),
    ("c7", 9.81, 5.197),
]
# 重复性（`AGENTS.md` §0.6：c1 ±0.05 / c7 ±0.15 µs）
NOISE = {"c1": 0.05, "c7": 0.15}

T0 = {
    "linear": lambda b: 3.466 + 0.0812 * b,
    "quad":   lambda b: 3.495 + 0.0511 * b + 0.001433 * b * b,
}


def score(t, tbest):
    r = t / tbest
    x = math.log(r) / LN15
    return 100.0 / (1.0 + x), r, x


def main():
    L = []
    L.append("== v1371-us4qtb · `B` 20→19 期望增益（四步账）==")
    L.append("")
    L.append("t0 锚点核对（必须与判题机实测 5.090 对上）：")
    for nm, f in T0.items():
        L.append("  %-7s t0(20)=%.4f  t0(19)=%.4f  Δ=%.4f µs   [B=1: %.4f]"
                 % (nm, f(20), f(19), f(20) - f(19), f(1)))
    L.append("")
    hdr = "%-4s %7s %7s | %-7s %8s %8s %8s %8s" % (
        "格", "t_now", "tbest", "Δt0", "分_now", "分_new", "Δ分", "vs 噪声")
    L.append(hdr)
    L.append("-" * len(hdr))
    tot = {}
    for nm, f in T0.items():
        tot[nm] = 0.0
        for cell, t_now, tb in CELLS:
            d = f(20) - f(19)
            s0, r0, _ = score(t_now, tb)
            s1, r1, _ = score(t_now - d, tb)
            tot[nm] += s1 - s0
            L.append("%-4s %7.3f %7.3f | %-7.3f %8.2f %8.2f %8.2f  Δ=%.2f µs %s"
                     % (cell, t_now, tb, d, s0, s1, s1 - s0, NOISE[cell],
                        "单发可见" if d > NOISE[cell] else "**单发读不出**"))
            L.append("     ↳ 四步：比值 %.4f → /0.405465 = %.4f → +1 = %.4f → 100÷ = %.2f"
                     % (r0, r0 and (math.log(r0) / LN15), math.log(r0) / LN15 + 1, s0))
            L.append("           比值 %.4f → /0.405465 = %.4f → +1 = %.4f → 100÷ = %.2f"
                     % (r1, math.log(r1) / LN15, math.log(r1) / LN15 + 1, s1))
    L.append("-" * len(hdr))
    for nm in T0:
        L.append("两格合计 Δ分（%s）= %+.2f  ⇒ **均分 %+.3f**" % (nm, tot[nm], tot[nm] / 8.0))
    L.append("")
    L.append("判据：`AGENTS.md` §0.6「发炮判据 = 预期均分增益 > +0.5」")
    L.append("⇒ **%s**" % ("建议发" if max(tot.values()) / 8.0 > 0.5 else "**不建议发**（低于阈值，且 Δt0 小于 c7 的重复性 ±0.15 µs）"))
    L.append("")
    L.append("结论一句话：`B` 已经被 `T` 钉死 —— `al=448 ⇒ qtT=4 ⇒ nq 必须 =4 ⇒ B*=⌈75/4⌉=19`，")
    L.append("        而父包的 `B=20` 同样给 `nq=4`（同一组数）⇒ 两者机制完全相同，只差 `t0` 的 0.1 µs。")
    L.append("        所以「机身改写后重标定 B」（`AGENTS.md` §0.8 第 3 条）在本格上**已经满足**，")
    L.append("        残余空间 = 4% 的块税项 = 全局 1.2% ⇒ 值 0.14 均分。")
    txt = "\n".join(L)
    io.open(os.path.join(OUTD, "bgain.txt"), "w", encoding="utf-8", newline="\n").write(txt + "\n")
    print(txt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
