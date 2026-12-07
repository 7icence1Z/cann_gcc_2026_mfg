# -*- coding: utf-8 -*-
"""记录 v711-c6space 一发（c6 Runtime Error），并从 shots_pending 移除。"""
import io

LOG = "build/shotlog.tsv"
PEND = "build/shots_pending.tsv"

NOTE = (
    "c6 Runtime Error（预登记：任何 RE 立即回滚）⇒ 空间重排+位图回序臂在真机炸，c7/c8 被跳过，5/8 格给分 30.49。"
    "★同时得到本夜最重要的仪器读数：+23 536 B 源码未执行 ⇒ c4 1301.435->1306.229(+0.37%)、c5 905.759->911.423(+0.62%)、"
    "c1 +5.4%/c2 +6.2%（与 v716 的 +6.4/+7.2% 同向，全是窗口）⇒ 体量税 ≈ 噪声级(0.2~0.6%)，与 +4 B 的 v716 同量级；"
    "推翻『每 KB 0.2~1.2%』的旧推断（那是把 c3 的窗口漂移记成税）。结论：大结构建得起，收钱的只有被执行的指令"
)

ROWS = [
    ("2026-11-24 00:10:20", "v711-c6space", "6b04656d85ad43bbe052a505",
     "9.137 / 7.097 / 70.096 / 1306.229 / 911.423 / RE / - / -",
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
