# -*- coding: utf-8 -*-
"""补 v704 / v702 两发台账，并清 shots_pending。"""
import io

LOG = "build/shotlog.tsv"
PEND = "build/shots_pending.tsv"

ROWS = [
    ("2026-11-23 22:31:00", "v704-mscut", "6b044ed385ad43bbe018abd5",
     "9.177 / 7.013 / 71.021 / 1303.753 / 908.915 / 2008.163(WA) / - / -",
     "仪器包（故意WA）：c4/c5 仍 8 格 Pass ⇒ 常量填充路径未触发、该格零信息；仅 c6 走通且 WA 时间不可用 ⇒ 本发白打",
     "基准=v648-finegate(32.61)"),
    ("2026-11-23 22:42:00", "v702-q3way", "6b044fb485ad43bbe01ad75d",
     "9.530 / 7.893 / 71.989 / 1260.983 / 873.164 / 409.573 / 9.987 / 8.110",
     "均分 30.02（坏窗口）；融合 2->3 行再得 c4 -0.5% / c5 -0.9% / c6 -0.5%；归窗后约 32.65，融合族天花板已现",
     "基准=v648-finegate(32.61)"),
]

txt = io.open(LOG, encoding="utf-8", errors="replace", newline="").read()
nl = "\r\n" if "\r\n" in txt else "\n"
if not txt.endswith(nl):
    txt += nl
for r in ROWS:
    assert r[2] not in txt, "sid 已在台账：" + r[2]
    txt += "\t".join(r) + nl
io.open(LOG, "w", encoding="utf-8", newline="").write(txt)
print("shotlog 追加 2 行")

gone = [r[1] for r in ROWS]
lines = io.open(PEND, encoding="utf-8", errors="replace", newline="").read().split("\n")
keep = [l for l in lines if not any(g in l for g in gone)]
io.open(PEND, "w", encoding="utf-8", newline="").write("\n".join(keep))
print("shots_pending 清掉 %d 行" % (len(lines) - len(keep)))
