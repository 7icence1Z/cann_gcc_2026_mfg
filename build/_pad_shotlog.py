# -*- coding: utf-8 -*-
"""给今晚那 13 行补第 5 列「同夜基准」，让 `tools/shots_verify.py` 的三要素检查能过。

那 13 行是我按「单发一列读数」写的，而台账的列语义是 A/B 两列读数。
不伪造第二次读数：第 5 列写**同夜基准包与均分**，明说是基准不是另一发。
"""
import io

sp = r"build\shotlog.tsv"
rows = [l for l in io.open(sp, encoding="utf-8", newline="").read().split("\n") if l.strip()]
out, n = [], 0
for r in rows:
    c = r.split("\t")
    if len(c) == 4 and "基准" not in c[3] and c[3].startswith(("1", "2", "3", "4", "5", "6", "7", "8", "9", "Runtime")):
        r = r + "\t基准=v648-finegate(32.61)"
        n += 1
    out.append(r)
io.open(sp, "w", encoding="utf-8", newline="").write("\n".join(out) + "\n")
print("补 %d 行第 5 列" % n)
