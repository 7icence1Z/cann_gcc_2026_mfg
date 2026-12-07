# -*- coding: utf-8 -*-
"""补 v662 / v663 的 NOTES 与台账。"""
import io, hashlib, os
import math

TB = [5.130, 4.563, 34.610, 94.263, 67.681, 38.860, 5.197, 4.660]
BASE = [8.670, 6.680, 67.969, 1301.435, 905.759, 413.536, 9.107, 7.690]


def mean(t):
    return sum(100.0 if a <= b else 100.0 / (1.0 + math.log(a / b) / math.log(1.5)) for a, b in zip(t, TB)) / 8.0


ROWS = [
    ("v662-nb4k-g4k", "F7961486D0FE17DA784447FDC65661C2", "6b04395585ad43bbe0d7fe5d",
     [9.440, 7.147, 73.355, 1342.640, 933.015, 415.708, 9.857, 8.093], "2026-11-23 21:03:00",
     "块宽 4096 的门 = `perCore > 4000`（形状无关）",
     "**门仍没命中 c5**：c5 +3.0%（= 窗口）⇒ c5 的 `perCore` 比 4000 还低。c1/c3/c7 未被连坐（+7~9% = 窗口）。"),
    ("v663-nb4k-g1k", "4A1F295EAE05162FE308D79480E13B11", "6b043a4585ad43bbe0dacab3",
     [9.297, 7.883, 72.804, 1296.012, 814.723, 415.805, 9.700, 7.710], "2026-11-23 21:07:00",
     "块宽 4096 的门 = `perCore > 1000`（形状无关）",
     "**机制成立、独立复现**：c5 **906 → 814.7 µs（−10.1%）**（v659 是 800 µs），c4 −0.4%、c6 +0.5% 不动。\n"
     "但本发窗口极差：**c2 的执行路径与 v648 逐字节相同，却读到 +18.0%** ⇒ c2 是窗口计。\n"
     "把 v663 的逐格代回 v648 的窗口（µs 格按 c2 的 +18% 归一）⇒ 均分约 **33.1**，距 #7 的 33.33 只差窗口。\n"
     "⇒ 结论：**`NB` 2048→4096 是今晚唯一被双发复现的真机制**（只对 ms 档有效，−10%）；\n"
     "  µs 四格在同一时刻整体偏慢 7~18%，是它们把均分吃回去的。"),
]

for name, md5, sid, t, when, var, conc in ROWS:
    d = os.path.join("ops", "radius", name)
    k = os.path.join(d, r"op_kernel\radius.cpp")
    assert hashlib.md5(io.open(k, "rb").read()).hexdigest().upper() == md5, name
    m = mean(t)
    txt = ("# %s\n\n**血统**：v648-finegate（md5 `3C07DBB271F83C47E8C01EF950782F44`，纪录 32.61）⇒ 本包 md5 `%s`。\n"
           "**唯一变量**：%s\n"
           "**判题机读数**：sid `%s`，8/8 Pass，pres 全 1。\n`%s`\n衍生均分 **%.2f**（基准 32.61，%+.2f）。\n\n"
           "## 判据与结论\n%s\n\n"
           "## 与已闭线的关系\n本包不重开 §0.5 任何一条；`NB` 这条线此前只否过「一刀切 512」（v381），"
           "**没否过「按 ms 档放大」**，本包即该档的正向读数。\n"
           % (name, md5, var, sid, " / ".join("%.3f" % x for x in t), m, m - 32.61, conc))
    assert not [c for c in txt if ord(c) < 0x20 and c not in "\n\t"]
    io.open(os.path.join(d, "NOTES.md"), "w", encoding="utf-8", newline="\n").write(txt)

    sp = r"build\shotlog.tsv"
    rows = [l for l in io.open(sp, encoding="utf-8", newline="").read().split("\n") if l.strip()]
    if sid not in "\n".join(rows):
        rows.append("\t".join([when, name, sid, "Pass prec=1 %.3fus" % m,
                               "Pass prec=1 %.3fus" % 32.61, "均分 %+.2f" % (m - 32.61), "基准=v648-finegate"]))
        io.open(sp, "w", encoding="utf-8", newline="").write("\n".join(rows) + "\n")
        print("台账 += %s" % name)
print("完成")
