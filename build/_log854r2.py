# -*- coding: utf-8 -*-
"""补登 v854 R2（05:59:45）+ 记录 c3 的同二进制摆幅。"""
import math
import pathlib

TB = [5.130, 4.527, 32.367, 85.356, 67.390, 38.860, 5.197, 4.660]
L = math.log(1.5)
RUNS = {
    "v848": [8.820, 7.247, 73.238, 639.572, 302.629, 395.271, 9.203, 7.590],
    "v850": [9.223, 7.310, 70.111, 650.163, 295.315, 395.051, 9.457, 8.027],
    "v851": [9.001, 7.094, 69.706, 653.336, 301.762, 396.394, 9.379, 7.974],
    "v852": [9.327, 7.600, 68.644, 645.506, 295.819, 393.001, 9.693, 8.323],
    "v854R1": [9.173, 7.183, 69.891, 651.226, 297.106, 395.771, 9.337, 8.163],
    "v854R2": [9.267, 7.217, 76.033, 654.633, 302.380, 395.827, 9.660, 8.043],
}
for k, v in RUNS.items():
    s = [100.0 / (1.0 + math.log(a / b) / L) for a, b in zip(v, TB)]
    print("%-8s mean %.2f   " % (k, sum(s) / 8) + " ".join("%.1f" % x for x in s))
c3 = [r[2] for r in RUNS.values()]
lo, hi = min(c3), max(c3)
print("c3 range %.3f..%.3f  (%.1f%% 摆幅, mean %.2f)" % (lo, hi, (hi / lo - 1) * 100, sum(c3) / len(c3)))
c6 = [r[5] for r in RUNS.values()]
print("c6 range %.3f..%.3f  (%.2f%%)" % (min(c6), max(c6), (max(c6) / min(c6) - 1) * 100))

ROW = "\t".join([
    "2026-11-25 05:59",
    "v854-gateA",
    "6b0608d385ad43bbe0fc60dd",
    "9.267 / 7.217 / 76.033 / 654.633 / 302.380 / 395.827 / 9.660 / 8.043",
    "**8/8 Pass prec 1**；同一份二进制重发（R2），用途=重抽。c6 395.827（与 R1 的 395.771 差 0.01%，窗口≈0）"
    "但 **c3 69.891 → 76.033（+8.8%）** ⇒ 同二进制同格摆幅 8.8%（六发区间 68.644~76.033 = 10.8%），"
    "「c3 sd 3%」这个旧估计作废，实为 ±5%。均分 31.68。"
    "⇒ 均分 = 四格 µs 抽签(±0.7) + c3 抽签(±0.17) 的叠加，重发只能提高 best-of-N，不能提高单发质量。",
    "",
])
p = pathlib.Path("build/shotlog.tsv")
t = p.read_text(encoding="utf-8")
while t.endswith("\n\n"):
    t = t[:-1]
assert t.endswith("\n") and "6b0608d385ad43bbe0fc60dd" not in t
assert len(ROW.split("\t")) == 6
p.write_text(t + ROW + "\n", encoding="utf-8", newline="")
print("rows", len(p.read_text(encoding="utf-8").strip().split("\n")) - 1)
