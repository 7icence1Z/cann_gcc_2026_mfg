# -*- coding: utf-8 -*-
"""记录 v721-qcells 一发（c2 WA，后续格被跳过），并从 shots_pending 移除。"""
import io

LOG = "build/shotlog.tsv"
PEND = "build/shots_pending.tsv"

NOTE = (
    "c2 **Wrong Answer**（precision 0.18125）⇒ 判题机在 c2 之后跳过 c3-c8，ms 三格零读数；"
    "差分定位：本包把 v648 的 RadiusScanQuery（多批/标量路径 128 行）整段删除重写 ⇒ c2 的 WA **与新臂无关**；"
    "同窗对照 c1 8.933（v719 8.987 / v717 9.337）无回归；已改包为 v722-qcells-arm（v648 原文 + 只加新臂）"
)

ROWS = [
    ("2026-11-24 01:19:35", "v721-qcells", "6b0475a885ad43bbe07b2068",
     "8.933 / WA(0.181) / SKIP / SKIP / SKIP / SKIP / SKIP / SKIP",
     NOTE,
     "基准=v648-finegate(32.61)；同窗对照=v719(00:19)"),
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
print("shots_pending 移除 %d 行，剩 %d 条" % (dropped, len([x for x in keep if x.strip()])))
