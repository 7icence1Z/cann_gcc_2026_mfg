# -*- coding: utf-8 -*-
"""Log v982-tabpair into build/shotlog.tsv and print the paired A/B table."""
import io
import math

LN15 = 0.405465
TB = [5.130, 4.527, 32.367, 85.356, 67.390, 38.860, 5.197, 4.660]
BASE = [8.850, 7.240, 69.754, 584.988, 266.638, 385.774, 8.983, 7.297]   # v940-c2vec (banked 33.59)
NEW = [8.730, 7.627, 68.591, 585.741, 262.725, 392.158, 9.123, 7.510]    # v982-tabpair
V870 = [8.997, 7.430, 75.121, 600.029, 260.158, 382.410, 9.450, 7.683]


def score(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / LN15)


def mean(xs):
    return sum(score(t, tb) for t, tb in zip(xs, TB)) / 8.0


print("| 格 | v940 µs | v982 µs | Δµs | Δ% | t/tbest(v982) | 逐格分 v940 | 逐格分 v982 | Δ分 |")
print("|---|---|---|---|---|---|---|---|---|")
for i in range(8):
    b, n, tb = BASE[i], NEW[i], TB[i]
    d = n - b
    print("| c%d | %.3f | %.3f | **%+.3f** | %+.2f%% | %.2f× | %.2f | %.2f | %+.2f |"
          % (i + 1, b, n, d, 100.0 * d / b, n / tb, score(b, tb), score(n, tb), score(n, tb) - score(b, tb)))
print()
for name, xs in (("v870-slim-mech", V870), ("v940-c2vec (在榜)", BASE), ("v982-tabpair (本发)", NEW)):
    print("%-22s 衍生均分 = %.2f" % (name, mean(xs)))
print()
print("Δ(均分) = %+.2f   （<0 ⇒ 本发没有超过在榜分，榜位不变）" % (mean(NEW) - mean(BASE)))

ROW = ("2026-11-25 14:19\tv982-tabpair\t6b067d3085ad43bbe0f1b5de\t"
       "8.730 / 7.627 / 68.591 / 585.741 / 262.725 / 392.158 / 9.123 / 7.510\t"
       "[已验证正交的复合：造表 float 向量化(v981) ⊗ RadiusCellExact 双链交错(v887)] "
       "8/8 Pass prec=1，衍生均分 **33.14 < 在榜 33.59（-0.45）** ⇒ **两条机制都没兑现，这一发等于零/微负**。"
       "① 造表线（A）：预登记要 c1/c8 ≥0.25 ∧ c7 ≥0.30 ∧ c2 ≥0.30 µs 全降，实测 c1 -0.120（勉强）、"
       "c7 +0.140、c8 +0.213、c2 +0.387（最差）⇒ **造表 float 化在判题机上零价值**，与 AGENTS §0.5「造表向量化 4/4 RE、那个位置有毒」一致；"
       "free-small 的「c2 是第二受益格」被反证。⇒ **v981/v971/v980 全族不必再单独发（省一发）**。"
       "② 交错线（B）：预登记 c4 ≤570 ∧ c5 ≤260，实测 c4 585.741（+0.13%，零）、c5 262.725（-1.47%，方向对但不到 2.5%）⇒ "
       "**该算术段是吞吐受限（指令发射），不是依赖延迟受限**；对照 v886 把该段多跑一遍 c4 +20.4% ⇒ 段本身占 c4 约 20.5%，"
       "而 2 链交错只吃到 1.5% ⇒ **「多链交错」整族关闭，v887 不必再发（省一发）**。"
       "③ 附带正读数：c3 -1.163 µs(-1.7%)、c5 -3.913 µs(-1.5%) ⇒ 又是 **+5 032 B 布局搬动** 带来的正效应（v940 同类）；"
       "负读数：c2 +0.387、c6 +6.384(+1.7%)、c7 +0.140、c8 +0.213 ⇒ 字节税在 µs 格与 c6 上仍为负。"
       "净字节 +2 137 vs v981 / +5 032 vs v870，md5 0D4312D48AC29782C3A1D51BC3DD1B5A，136 348 B。"
       "**派生结论：五门 + 对称拼接校验全绿仍可能是零收益 —— 语义正确与性能无关，这一发再次证明。**")

p = "build/shotlog.tsv"
s = io.open(p, encoding="utf-8", newline="").read()
if "6b067d3085ad43bbe0f1b5de" in s:
    print("\n[shotlog] already contains this sid, not appending twice")
else:
    if not s.endswith("\n"):
        s += "\n"
    with io.open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(s + ROW + "\n")
    print("\n[shotlog] row appended")
    s2 = io.open(p, encoding="utf-8", newline="").read()
    print("[shotlog] %d B  CRLF=%d  rows=%d" % (len(s2.encode()), s2.count("\r\n"),
                                                len([x for x in s2.split("\n") if x.strip()])))
