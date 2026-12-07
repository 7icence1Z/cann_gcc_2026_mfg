# -*- coding: utf-8 -*-
"""记录 v719-tabdouble 一发，并从 shots_pending 移除。"""
import io

LOG = "build/shotlog.tsv"
PEND = "build/shots_pending.tsv"

NOTE = (
    "8/8 Pass、precision 1、31.24 ⇒ 无收益但两条硬事实："
    "① ★int32 `Adds` 真机可用（4/4 RE 之后第一条活路，造偏移表/CSR 前缀有解）；"
    "② ★`SetValue` 真实单价 ≈1.2 ns 而非 4.9 ns：224 次标量写→32 次+3 条 Adds，c1 只动 -0.15 µs(8.987 vs 同窗 v711 9.137)、"
    "c2 +0.09 µs(7.190 vs 7.097) ⇒ §0.1『每核造表 1.1 µs 是硬地板』被反证（实际造表仅 ~0.18 µs，"
    "prep 的 1.597 µs 主要是点 DMA + 解交错）⇒ c2『删造表可得 +15 分/格』的推算作废"
)

ROWS = [
    ("2026-11-24 00:19:36", "v719-tabdouble", "6b04679785ad43bbe0585bd0",
     "8.987 / 7.190 / 68.621 / 1309.503 / 911.398 / 415.675 / 9.350 / 8.290",
     NOTE,
     "基准=v648-finegate(32.61)；同窗对照=v711(00:10)"),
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
