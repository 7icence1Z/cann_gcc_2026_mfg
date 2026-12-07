# -*- coding: utf-8 -*-
"""记录 v716-prefix0 一发，并从 shots_pending 移除。"""
import io

LOG = "build/shotlog.tsv"
PEND = "build/shots_pending.tsv"

NOTE = (
    "衍生均分 31.02（−1.59 对 v648）。预登记机制反向：预期 c2 <=6.280，实测 c2=7.163"
    "（同窗口 v715 的 c2=6.787 ⇒ 本包让目标格自己慢了 +5.5%），同时 c8 7.330->8.140(+11%)"
    " ⇒ 『批从 0 开始时把 先数命中/按前缀回写/补尾 三步塌缩成一次 0->K 扫』在 c2 上不省工："
    "c2 批长 384/64、K 未顶满时计数趟本来就不是瓶颈；+4 B 体量税可视为 0，故这是机制负结果"
    " ⇒ prefix0 关闭。窗口旁证：c4/c5/c6 相对 v715 反而各快 2.2%/2.3%/0.2%，说明窗口未恶化"
)

ROWS = [
    ("2026-11-24 00:00:40", "v716-prefix0", "6b04632a85ad43bbe04c4f73",
     "9.223 / 7.163 / 70.361 / 1303.526 / 907.938 / 417.661 / 9.540 / 8.140",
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
