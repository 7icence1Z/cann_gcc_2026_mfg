# -*- coding: utf-8 -*-
"""补登 v857-nb256（06:29:45）+ FACTS §12.16（c6 的 NB 曲线是 V 形，512 是谷底）。"""
import math
import pathlib

TB = [5.130, 4.527, 32.367, 85.356, 67.390, 38.860, 5.197, 4.660]
L = math.log(1.5)
V = [9.380, 7.430, 76.543, 651.923, 305.863, 500.417, 9.727, 8.273]
s = [100.0 / (1.0 + math.log(a / b) / L) for a, b in zip(V, TB)]
print("v857 mean %.2f" % (sum(s) / 8), " ".join("%.2f" % x for x in s))

ROW = "\t".join([
    "2026-11-25 06:29",
    "v857-nb256",
    "6b060fda85ad43bbe007ca6a",
    "9.380 / 7.430 / 76.543 / 651.923 / 305.863 / 500.417 / 9.727 / 8.273",
    "**8/8 Pass prec 1**；仪器兑现，方向明确：c6 **395.771 → 500.417（+26.4%）** ⇒ NB=256 让 c6 崩 26%。"
    "合并 v381（512 vs 2048：c6 469 → 395）⇒ **c6 的 NB 曲线是 V 形：256=500 / 512=395 / 2048=469，谷底就是 512**，"
    "这条常量维度关死（不许再测 1024/别调）。其余七格与 v854 R2 同位（c3 76.5 / c4 651.9 / c5 305.9 ⇒ 本发窗口偏慢），"
    "c6 是唯一机制格。均分 31.18。",
    "",
])
p = pathlib.Path("build/shotlog.tsv")
t = p.read_text(encoding="utf-8")
while t.endswith("\n\n"):
    t = t[:-1]
assert t.endswith("\n") and "6b060fda85ad43bbe007ca6a" not in t
assert len(ROW.split("\t")) == 6
p.write_text(t + ROW + "\n", encoding="utf-8", newline="")
print("rows", len(p.read_text(encoding="utf-8").strip().split("\n")) - 1)

ADD = f"""
### 12.16 2026-11-25 06:29：`v857-nb256` —— **c6 的 NB 曲线是 V 形，512 是谷底（维度关死）**

`v857-nb256` = `v854-gateA` ＋ 唯一常量 `NB: 512 → 256`（判据 `(DD==2) && (!FP16) && (a.k<64)`，真机只命中 c6；
与血统**字节等长** ⇒ 布局零差异）。sid `6b060fda85ad43bbe007ca6a`，8/8 Pass、prec 全 1。

| NB | c6 µs | 来源 |
|---|---|---|
| 256 | **500.417** | `v857-nb256`（本发） |
| **512** | **395.771 / 395.827 / 393.001 / 395.271** | `v854` R1/R2、`v852`、`v848`（四发，sd 0.4%） |
| 2048 | 469.0 | `v381-nb512`（第 169 炮，同一格的 2048 分支） |

⇒ **V 形，谷底 = 512**。NB 变小 ⇒ 块数翻倍 ⇒ 每块固定开销（DataCopy + 2~3 次 `Gather` + 两对 flag）压垮收益；
NB 变大 ⇒ UB 占用/掩码长度/`CompareScalar` 的 64 对齐段数变多。
**这条常量维度正式关死**：不许再测 1024，也不许按"更小更好"的直觉动它。

副产物：本发七格（c3 76.543 / c4 651.923 / c5 305.863）与 `v854` R2 同位 ⇒ **06:2x 这个窗口整体偏慢**
（c6 之外的格子在同窗口下普遍 +0.5~2%），再次说明跨发比较必须靠 c6 这类"未改代码格"当窗口计。
"""

f = pathlib.Path("FACTS.md")
ft = f.read_text(encoding="utf-8")
assert "### 12.16" not in ft
if not ft.endswith("\n"):
    ft += "\n"
f.write_text(ft + ADD, encoding="utf-8", newline="\n")
print("FACTS", len(f.read_text(encoding="utf-8").encode("utf-8")))
