# -*- coding: utf-8 -*-
"""补 v700 / v701 两发台账，并清 shots_pending。"""
import io

LOG = "build/shotlog.tsv"
PEND = "build/shots_pending.tsv"

ROWS = [
    ("2026-11-23 21:59:00", "v700-countonly", "6b04462085ad43bbe0ff84ea",
     "9.393 / 7.463 / 71.364 / 1329.583 / 930.855 / 415.151 / 9.873 / 8.103",
     "均分 30.44；净删 315 B（去 qfl 完成表）⇒ ms 三格全退 0.5~2.8%，删代码族第三次归零",
     "基准=v648-finegate(32.61)"),
    ("2026-11-23 22:03:00", "v701-qpair", "6b0446dc85ad43bbe001e5b9",
     "9.083 / 7.183 / 68.629 / 1267.410 / 881.078 / 411.719 / 9.513 / 7.893",
     "均分 31.42；两查询拼 2NB 长向量（D=2 API 12->8）⇒ c4 -2.6% / c5 -2.7% / c6 -0.3%，无 µs 税；归窗后约 33.09",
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
