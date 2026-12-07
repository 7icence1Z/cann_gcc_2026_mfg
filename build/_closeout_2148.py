# -*- coding: utf-8 -*-
"""把今晚 21:41–21:48 三发写进台账（shotlog.tsv），并清掉 shots_pending 里已结清的三行。"""
import io

LOG = "build/shotlog.tsv"
PEND = "build/shots_pending.tsv"

ROWS = [
    ("2026-11-23 21:41:00", "v666-nbg1k-vbar", "6b04427685ad43bbe0f41043",
     "9.890 / 8.207 / 72.361 / 1298.372 / 814.813 / 417.795 / 10.153 / 8.253",
     "均分 29.46；NB门第3次复现 c5 -10.06%（配对 v664）；c2=8.207 坏窗口",
     "基准=v648-finegate(32.61)"),
    ("2026-11-23 21:44:00", "v664-erasenote", "6b04432f85ad43bbe0f69409",
     "9.157 / 7.370 / 67.829 / 1301.265 / 905.903 / 413.056 / 9.680 / 8.053",
     "均分 31.02；token 流与 v648 逐字相同（只剥注释 -51.8% 字节）⇒ ms 三格重现到 0.1%，体积工程关闭",
     "基准=v648-finegate(32.61)"),
    ("2026-11-23 21:48:00", "v691-halfblk256", "6b04442a85ad43bbe0f9c13a",
     "8.998 / 7.291 / 72.096 / 1304.312 / 910.124 / 479.044 / 9.389 / 7.524",
     "均分 31.40；c6 479.044 = 配对 v664(413.056) 的 +15.9% ⇒ 半块早退按预登记判死（判据 >=425 即死）",
     "基准=v648-finegate(32.61)"),
]

txt = io.open(LOG, encoding="utf-8", errors="replace", newline="").read()
nl = "\r\n" if "\r\n" in txt else "\n"
if not txt.endswith(nl):
    txt += nl
for r in ROWS:
    assert r[2] not in txt, "sid 已在台账里：" + r[2]
    txt += "\t".join(r) + nl
io.open(LOG, "w", encoding="utf-8", newline="").write(txt)
print("shotlog 追加 3 行")

gone = [r[1] for r in ROWS]
lines = io.open(PEND, encoding="utf-8", errors="replace", newline="").read().split("\n")
keep = [l for l in lines if not any(g in l for g in gone)]
io.open(PEND, "w", encoding="utf-8", newline="").write("\n".join(keep))
print("shots_pending 清掉 %d 行，剩 %d 行" % (len(lines) - len(keep), len([x for x in keep if x.strip()])))
