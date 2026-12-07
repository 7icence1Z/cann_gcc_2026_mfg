# -*- coding: utf-8 -*-
"""记录 v713-halfsim 一发，并从 shots_pending 移除。"""
import io

LOG = "build/shotlog.tsv"
PEND = "build/shots_pending.tsv"

ROWS = [
    ("2026-11-23 23:12:00", "v713-halfsim", "6b0457da85ad43bbe02fb26d",
     "9.050 / 7.380 / 71.334 / 1312.996 / 914.938 / 422.365 / 9.610 / 7.703",
     "衍生均分 31.13。fp16 粗筛+fp32 复判：c5 905.9->914.9(+1.0%) 判死（预登记 >=870 关族）；"
     "未执行新代码的 c4 +0.9% / c6 +2.3% / c3 +5.2% = +4467B 的体量税；8/8 Pass、precision 全 1。"
     "结论：此 AIV 的 fp16 lane 宽度不带来净吞吐，逐命中复判的 Gather/掩码/GatherMask 价吃光算术收益",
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
