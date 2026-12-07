# -*- coding: utf-8 -*-
"""补登 v837 / v849 两发彩票。"""
import math
import pathlib

TB = [5.130, 4.527, 32.367, 85.356, 67.390, 38.860, 5.197, 4.660]
L = math.log(1.5)
LOTS = [
    ("2026-11-25 08:14", "v837-probe-barvec", "6b06285d85ad43bbe0303655",
     [9.023, 7.240, 68.411, 656.116, 300.513, 421.055, 9.397, 8.117],
     "**8/8 Pass prec 1**（bit-exact 仪器票，血统一 v810，机制中性只换布局）。"
     "c3 68.411 是今晚最好的一格（摊到 35.15 分），但 c8 8.117 拖后腿 ⇒ 均分 32.33，没过榜上 32.89。"),
    ("2026-11-25 08:24", "v849-probe-deint2", "6b062ab585ad43bbe034630c",
     [9.227, 6.843, 72.494, 677.710, 329.283, 423.821, 9.653, 7.540],
     "**8/8 Pass prec 1**（去解交错实验票）。c2 6.843 / c8 7.540 两格好，但 c4 677.7（+3.3%）、"
     "c5 329.3（+9.5%）被拖慢 ⇒ 均分 32.55，没过 32.89。c5 的 +9.5% 复现了「解交错是 21% 的桶」这条账单："
     "动了它就掉，说明现在这两道 `Gather` 的解交错已经是较优形态。"),
]
p = pathlib.Path("build/shotlog.tsv")
t = p.read_text(encoding="utf-8")
while t.endswith("\n\n"):
    t = t[:-1]
for when, name, sid, v, note in LOTS:
    s = [100.0 / (1.0 + math.log(a / b) / L) for a, b in zip(v, TB)]
    m = sum(s) / 8
    print("%-22s mean %.2f  %s" % (name, m, " ".join("%.2f" % x for x in s)))
    row = "\t".join([when, name, sid, " / ".join("%.3f" % x for x in v),
                     note + "均分 %.2f。" % m, ""])
    assert len(row.split("\t")) == 6 and sid not in t
    t = t + row + "\n"
p.write_text(t, encoding="utf-8", newline="")
print("rows", len(p.read_text(encoding="utf-8").strip().split("\n")) - 1)
