# -*- coding: utf-8 -*-
"""记录 v715-phase3 一发，并从 shots_pending 移除。"""
import io

LOG = "build/shotlog.tsv"
PEND = "build/shots_pending.tsv"

NOTE = (
    "衍生均分 31.67（−0.94 对 v648）。预登记机制反向：c1 8.670->9.490(+9.5%)、c7 9.107->9.943(+9.2%)"
    " —— 每坐标 3n lane 长 GatherMask（压实输入 33525->80460，+2.4x）输给了它省下的 3880 次标量造表写；"
    "同窗 c2=6.787（v713 时 7.380）⇒ 窗口良好、亏损为真；c8 7.690->7.330(−4.7%) 归窗口/布局噪声（门未开）。"
    "结论：c1/c7 剩余 3.5us 不在造表上，§0.1『造表 1.1us 是硬地板』再证；拆标量写换长压实的路数全负"
)

ROWS = [
    ("2026-11-23 23:47:00", "v715-phase3", "6b04602085ad43bbe0447851",
     "9.490 / 6.787 / 70.744 / 1333.189 / 929.458 / 418.645 / 9.943 / 7.330",
     NOTE,
     "基准=v648-finegate(32.61)"),
]

txt = io.open(LOG, encoding="utf-8", errors="replace", newline="").read()
nl = "\r\n" if "\r\n" in txt else "\n"
if not txt.endswith(nl):
    txt += nl
for r in ROWS:
    assert r[2] not in txt, "sid 已在台账: " + r[2]
    txt += "\t".join(r) + nl
io.open(LOG, "w", encoding="utf-8", newline="").write(txt)
print("shotlog 追加 %d 行" % len(ROWS))

gone = set(r[1] for r in ROWS)
lines = io.open(PEND, encoding="utf-8", errors="replace", newline="").read().split("\n")
keep = [ln for ln in lines if not any(ln.startswith(g + "\t") or ("\t" + g + "\t") in ln for g in gone)]
dropped = len(lines) - len(keep)
out = "\n".join(keep)
if lines and lines[-1] == "" and not out.endswith("\n"):
    out += "\n"
io.open(PEND, "w", encoding="utf-8", newline="").write(out)
print("shots_pending 移除 %d 行，剩 %d 行" % (dropped, len([x for x in keep if x.strip()])))
