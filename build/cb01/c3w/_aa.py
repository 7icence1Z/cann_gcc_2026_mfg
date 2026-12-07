# -*- coding: utf-8 -*-
"""c3 repeatability (A/A) from build/shotlog.tsv: group rows by variant name, report
repeats with identical sid vs differing sid, and the c3 spread."""
import io
import re
from collections import defaultdict

PATH = r"build\shotlog.tsv"
NUM = re.compile(r"(?<![\w.])(\d+\.\d+)(?![\w.])")

rows = []
with io.open(PATH, "r", encoding="utf-8", errors="replace") as f:
    for ln in f:
        ln = ln.rstrip("\n")
        if not ln or ln.startswith("#"):
            continue
        fs = ln.split("\t")
        if len(fs) < 4:
            continue
        nums = NUM.findall(fs[3])
        cs = [float(x) for x in nums] if len(nums) == 8 else None
        if cs:
            rows.append((fs[0], fs[1], fs[2], cs))

g = defaultdict(list)
for t, v, s, cs in rows:
    g[v].append((t, s, cs[2]))

print("=== variants fired more than once (c3 spread) ===")
for v, lst in sorted(g.items(), key=lambda kv: -len(kv[1])):
    if len(lst) < 2:
        continue
    sid_same = len(set(s for _, s, _ in lst)) == 1
    vals = [x for *_, x in lst]
    print("%-28s n=%d  sids=%d  c3=%s  spread=%.2f%%" % (
        v, len(lst), len(set(s for _, s, _ in lst)),
        " ".join("%.2f" % x for x in vals),
        100.0 * (max(vals) - min(vals)) / min(vals)))
    if sid_same:
        print("     ^ SAME sid re-read => true A/A")

print("\n=== all c3 in 67..70 (the 'fast tail') with 8-cell context ===")
for t, v, s, cs in rows:
    if cs[2] <= 70.0:
        print("%s %-26s c1=%.2f c2=%.2f c3=%.2f c4=%.1f c5=%.1f c6=%.1f c7=%.2f c8=%.2f" % (
            t, v, cs[0], cs[1], cs[2], cs[3], cs[4], cs[5], cs[6], cs[7]))

print("\n=== c1 vs c3 correlation (window indicator check) ===")
import statistics
c1 = [cs[0] for _, _, _, cs in rows]
c3 = [cs[2] for _, _, _, cs in rows]
mc1, mc3 = statistics.mean(c1), statistics.mean(c3)
cov = sum((a - mc1) * (b - mc3) for a, b in zip(c1, c3)) / len(c1)
r = cov / (statistics.pstdev(c1) * statistics.pstdev(c3))
print("n=%d  mean c1=%.3f sd=%.3f | mean c3=%.3f sd=%.3f | pearson r=%.3f" % (
    len(c1), mc1, statistics.pstdev(c1), mc3, statistics.pstdev(c3), r))
