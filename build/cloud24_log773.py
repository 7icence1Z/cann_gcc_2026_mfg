# -*- coding: utf-8 -*-
"""Append the v773-gridhoist judge fire to build/shotlog.tsv."""
import pathlib

ROW = "\t".join([
    "2026-11-24 15:34:32",
    "v773-gridhoist",
    "6b053e0a85ad43bbe0075dad",
    "9.333 / 7.317 / 73.344 / 678.586 / 313.436 / 411.448 / 9.450 / 7.893",
    "**8/8 Pass，precision 全 1，衍生 31.95**（比 v772 的 32.32 低 0.37，但**逐格用窗口归一后两包等价**："
    "c2 这就是窗口计 7.170→7.317（+2.1%）⇒ 归一后 c3 71.9 / c4 664.7 / c5 307.1 / c6 403.2 / c7 9.26 / c8 7.73，"
    "与 v772 的 70.8 / 660.2 / 313.1 / 400.9 / 9.53 / 7.93 全在 ±1.5% 内）。"
    "唯一变量 = v772 的 grid 臂那一半（cells 臂逐字回 v735）。"
    "**结论 A（c6 机制：真但小）**：v735 423.5/425.4 → v772 400.9 → v773 411.4（窗口归一 403）"
    "⇒ 每命中重算 `(qbase+q)*kk` 与 `ignSame` 判据的删除，在 grid 臂上兑现 **−3~5%**（不是 v772 单发看起来的 −5.8%）。"
    "**结论 B（c4 是平台在漂，不是我们）**：c4 三连发 632.7/636.3 → 660.2 → 678.6 单调变慢，"
    "而 v773 的 cells 臂与 v735 **逐字节相同** ⇒ c4/c5 的绝对读数在 15:2x 后整体变慢约 6%（跨小时比较作废，只能同窗口 A/B）。"
    "**结论 C（字节税再次不成立）**：v773 只 +870 B、v772 +1507 B，两包 µs 四格都在噪声内 ⇒ 源码字节数不构成税。",
    "v772同机制拆分 / c4 漂移标定",
])

p = pathlib.Path("build/shotlog.tsv")
text = p.read_text(encoding="utf-8")
if "6b053e0a85ad43bbe0075dad" in text:
    print("already logged")
else:
    if not text.endswith("\n"):
        text += "\n"
    p.write_text(text + ROW + "\n", encoding="utf-8", newline="")
    print("appended")
print("rows:", len([x for x in p.read_text(encoding="utf-8").split("\n") if x.strip()]))
