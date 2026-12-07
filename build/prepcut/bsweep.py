# -*- coding: utf-8 -*-
# [v2568-prepcut] B 扫描：t = t0(B) + prep + body*ceil(m/B)，t0 = 3.466+0.0812B (B<=20)
import math
LN15 = math.log(1.5)
sc = lambda t, tb: 100.0 / (1.0 + math.log(t / tb) / LN15)
m = 75


def t(B, body, prep):
    return 3.466 + 0.0812 * B + body * math.ceil(m / B) + prep


for nm, tb, body, prep, Bnow, tmeas in [
        ("c1", 5.130, 0.184, 0.964, 12, 6.693),
        ("c7", 5.197, 0.236, 1.206, 11, 7.217)]:
    print("== %s (tbest %.3f, body %.3f, prep %.3f, now B=%d t=%.3f) ==" % (nm, tb, body, prep, Bnow, tmeas))
    rows = [(B, t(B, body, prep)) for B in range(8, 21)]
    best = min(rows, key=lambda r: r[1])
    for B, tv in rows:
        mark = ""
        if B == Bnow:
            mark += " <-现在"
        if B == best[0]:
            mark += " <-最优"
        if B in (13, 15) and B != best[0]:
            mark += " <-任务书点/非最优"
        print("   B=%2d  t=%.4f  ratio=%.3f  score=%.2f%s" % (B, tv, tv / tb, sc(tv, tb), mark))
    print("   离散最优 B=%d  t=%.4f  score=%.2f  (比现在 %+.3f us / %+.2f 分)" % (
        best[0], best[1], sc(best[1], tb), best[1] - tmeas, sc(best[1], tb) - sc(tmeas, tb)))
    print()
