# -*- coding: utf-8 -*-
"""把 v852-composite4（04:59:39）补登进 build/shotlog.tsv。"""
import pathlib

ROW = "\t".join([
    "2026-11-25 04:59",
    "v852-composite4",
    "6b05fabd85ad43bbe0e47be3",
    "9.327 / 7.600 / 68.644 / 645.506 / 295.819 / 393.001 / 9.693 / 8.323",
    "",
    "**8/8 Pass prec 1**；= v848 ＋ taildup ＋ cells-pair（四机制落点互不相交）。"
    "c6 是本发唯一干净的窗口对照（v852 与 v848 里 c6 走的 RadiusGridScan 代码逐字节相同）"
    "⇒ 393.001 vs 395.271 = 窗口 −0.57%；据此归一 c3 −5.7%（+1.86 分，今晚最好 68.644）/"
    "c5 −1.7%（+0.25）/ c4 +1.5%（噪声内）。"
    "**但 µs 四格 +5.75/+4.87/+5.32/+9.66% = −11.12 分（−1.39 均分）⇒ 净 −1.13 均分**；"
    "与体积单调（v851 +390 B ⇒ 中位 +2.5%；v852 +1050 B ⇒ +5.5%），"
    "且 c1 执行的指令一条没变（走 RadiusGridScan，本包没动它）⇒ 归因体积/布局税，不是窗口。"
    "详见 FACTS.md §12.14。",
    "",
])
p = pathlib.Path("build/shotlog.tsv")
raw = p.read_bytes()
assert b"\r\n" not in raw
t = raw.decode("utf-8")
assert t.endswith("\n") and not t.endswith("\n\n")
assert "v852-composite4" not in t
p.write_bytes((t + ROW + "\n").encode("utf-8"))
t2 = p.read_text(encoding="utf-8")
bad = [c for c in t2 if ord(c) < 0x20 and c not in "\n\t"]
print("rows:", len(t2.strip().split("\n")) - 1, "ctrl:", bad)
