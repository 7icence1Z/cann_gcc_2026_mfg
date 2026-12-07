# -*- coding: utf-8 -*-
"""记录 v722-qcells-arm 一发（8/8 Pass；c4/c5/c6 赚、c3 崩），并移出待发队列。"""
import io

LOG = "build/shotlog.tsv"
PEND = "build/shots_pending.tsv"

NOTE = (
    "**8/8 Pass、precision 全 1**；新臂在真机上成立：c4 1301.435→1131.759（-13.0%，校正窗口 -18%）、"
    "c5 905.759→550.861（-39.2%，校正窗口 -43%）、c6 +2.0%（校正 -4%）；"
    "**c3 被这条臂吃成 168.000µs（+147%）** ⇒ 8 格均分只有 29.44（c3 一格 -17.1 逐格）；"
    "窗口计 c2 6.680→7.000（+4.8%）。结论：机制成立、幅度大，下一发按形状排除 c3 并把格数 128→32（v723）"
)

ROWS = [
    ("2026-11-24 01:49:35", "v722-qcells-arm", "6b047cb085ad43bbe08a8e47",
     "9.400 / 7.000 / 168.000 / 1131.759 / 550.861 / 421.641 / 9.717 / 8.103",
     NOTE,
     "基准=v648-finegate(32.61)；同窗对照 v721(01:19)"),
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
keep = [ln for ln in lines if not any(ln.startswith(g + "\t") for g in gone)]
print("shots_pending 移除 %d 行，剩 %d 条" % (
    len(lines) - len(keep), len([x for x in keep if x.strip()])))
out = "\n".join(keep)
if lines and lines[-1] == "" and not out.endswith("\n"):
    out += "\n"
io.open(PEND, "w", encoding="utf-8", newline="").write(out)
