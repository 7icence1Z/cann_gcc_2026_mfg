# -*- coding: utf-8 -*-
"""补登 v845-yscache 彩票。"""
import math
import pathlib

TB = [5.130, 4.527, 32.367, 85.356, 67.390, 38.860, 5.197, 4.660]
L = math.log(1.5)
V = [9.097, 7.393, 69.806, 607.504, 301.019, 423.033, 9.480, 7.983]
s = [100.0 / (1.0 + math.log(a / b) / L) for a, b in zip(V, TB)]
m = sum(s) / 8
print("v845 mean %.2f" % m, " ".join("%.2f" % x for x in s))

ROW = "\t".join([
    "2026-11-25 08:34",
    "v845-yscache",
    "6b062d0d85ad43bbe0386f0d",
    " / ".join("%.3f" % x for x in V),
    "**8/8 Pass prec 1**（`y` 缓存彩票票）。**c4 607.504 是今晚全部读数里最快的 c4**（比冠军包 v848 的 650.216 快 6.6%，"
    "也是整个 380 发台账里最好的一次），c5 301.019 同样在最好档；但 µs 四格窗口差（c7 9.480 / c8 7.983）⇒ 均分 32.18。"
    "⚠️ c4 这 −6.6% 判不出是机制还是布局：同一发里 c5 只 −0.8%、c6 反而 +6.4%（423.033），三格没有一致方向 ⇒ 按 §12.18 记作布局。",
    "",
])
p = pathlib.Path("build/shotlog.tsv")
t = p.read_text(encoding="utf-8")
while t.endswith("\n\n"):
    t = t[:-1]
assert t.endswith("\n") and "6b062d0d85ad43bbe0386f0d" not in t
assert len(ROW.split("\t")) == 6
p.write_text(t + ROW + "\n", encoding="utf-8", newline="")
print("rows", len(p.read_text(encoding="utf-8").strip().split("\n")) - 1)
