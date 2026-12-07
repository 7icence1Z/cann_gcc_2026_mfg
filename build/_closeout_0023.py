# -*- coding: utf-8 -*-
"""记录 v717-spfix 一发（RE），并从 shots_pending 移除。"""
import io

LOG = "build/shotlog.tsv"
PEND = "build/shots_pending.tsv"

NOTE = (
    "c6 Runtime Error（第 7/8 格被跳过，5/8 格 30.20）⇒ spatialc6 找出的三条 4 B 基址违规"
    "（未对齐 Duplicate 基址 / 未对齐 acc 前缀和 / 整面投毒基址 4n）**不是** v711 的那个 RE 死因，或不止于此；"
    "空间重排线已 **两连 RE**（v711、v717）⇒ 不在同一份代码上连发第三次；"
    "同窗对照：c1 9.337 / c2 7.190 / c3 69.737 / c4 1309.173 / c5 910.217，与 v719 同窗（8.987/7.190/68.621/1309.503/911.398）逐格同量级 ⇒ 非 c6 格无回归"
)

ROWS = [
    ("2026-11-24 00:49:36", "v717-spfix", "6b046ea185ad43bbe06a26e3",
     "9.337 / 7.190 / 69.737 / 1309.173 / 910.217 / RE / SKIP / SKIP",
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
print("shots_pending 移除 %d 行，剩 %d 行" % (dropped, len([x for x in keep if x.strip()])))
