"""每炮成绩台账硬校验：build/shotlog.tsv 必须逐行三要素齐全。

用法：python tools/shots_verify.py [--quiet]
退出码：0 = 全部齐全；1 = 有炮缺 sid / 用例1 / 用例2。
台账是唯一权威表，由 python tools/shots.py table --tsv --md 生成。
"""
import io
import csv
import sys
import os


t = io.open("build/shotlog.tsv", encoding="utf-8").read().splitlines()
print("表头:", t[0])
for l in t[1:3]: print("样例行:", l)
rows = list(csv.DictReader(io.StringIO("\n".join(t)), delimiter="\t"))
K = list(rows[0].keys())
sid_k, c1_k, c2_k = K[2], K[3], K[4]
full = [r for r in rows if (r[sid_k] or "").strip() and (r[c1_k] or "").strip() and (r[c2_k] or "").strip()]
quiet = "--quiet" in sys.argv
n_bad = len(rows) - len(full)
print("%s 台账三要素: %d / %d" % ("OK  " if n_bad == 0 else "FAIL", len(full), len(rows)))
if n_bad:
    for r in rows:
        if r not in full:
            print("  缺: %s  sid=%r case1=%r case2=%r" % (r[K[1]], r[sid_k], r[c1_k], r[c2_k]))
    sys.exit(1)

for r in rows:
    if r not in full:
        print("   缺:", r[K[1]], "| sid=%r c1=%r c2=%r" % (r[sid_k], r[c1_k], r[c2_k]))
