# -*- coding: utf-8 -*-
"""refmine: score arithmetic for the mx_driving radius gap analysis. [MODEL ONLY]

score = 100 / (1 + ln(t/tbest)/ln1.5),  ln1.5 = 0.405465
"""
import math
LN15 = 0.405465

def score(t, tb):
    r = t / tb
    return 100.0 / (1.0 + math.log(r) / LN15)

def four(t, tb):
    r = t / tb
    a = math.log(r)
    b = a / LN15
    return r, a, b, 1.0 + b, 100.0 / (1.0 + b)

# (name, our us, tbest us)
CELLS = [
    ("c1", 7.170, 5.130),
    ("c2", 6.683, 4.460),
    ("c3", 64.311, 31.128),
    ("c4", 422.002, 80.106),
    ("c5", 196.424, 60.555),
    ("c6", 187.501, 31.061),
    ("c7", 7.177, 5.197),
    ("c8", 6.917, 4.660),
]
# full 8-cell table in platform order
ORDER = ["c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8"]
TAB = {n: (t, tb) for n, t, tb in CELLS}
tot = sum(score(*TAB[n]) for n in ORDER) / 8.0
print("avg score now = %.4f  (user says 38.84)" % tot)
print()
print("%-3s %9s %9s %7s %8s" % ("cell", "t us", "tbest", "ratio", "score"))
for n in ORDER:
    t, tb = TAB[n]
    print("%-3s %9.3f %9.3f %7.3fx %8.2f" % (n, t, tb, t / tb, score(t, tb)))

print("\n--- 70-point target: ratio = 1.5**(1-100/70) ---")
r70 = 1.5 ** (100.0 / 70.0 - 1.0)          # inverse of the score formula
print("ratio needed for 70 = %.4f  (check score(1.19)=%.2f)" % (r70, score(1.19, 1.0)))
for n in ORDER:
    t, tb = TAB[n]
    need = tb * r70
    print("%-3s need t <= %8.2f us  (now %8.3f)  speedup %.3fx  score(now)=%.2f score(target)=%.2f"
          % (n, need, t, t / need, score(t, tb), score(need, tb)))

print("\n--- what a %d%% cut on each cell buys (avg points), four-step ---" % 8)
for pct in (3.0, 8.0):
    print(" cut %.1f%%:" % pct)
    tot2 = 0.0
    for n in ORDER:
        t, tb = TAB[n]
        s0 = score(t, tb)
        s1 = score(t * (1 - pct / 100.0), tb)
        tot2 += s1
        print("   %-3s %6.2f -> %6.2f  (+%.3f)" % (n, s0, s1, s1 - s0))
    print("   avg -> %.3f  (+%.3f)" % (tot2 / 8.0, tot2 / 8.0 - tot))

print("\n--- same-family floor model for c4 [MODEL] ---")
# vendor inner loop per (query, point): 5 d2 lanes-ops (D=2) + 1 compare + 1 gathermask = 7
# ours: identical 7 (L1096-1106).  So the only delta is the per-query scalar tail.
for lanes in (64, 128):
    for fGHz in (1.8,):
        for npts in (16384, 24576):
            for m in (20000, 40000):
                cyc = 7.0 * npts / lanes
                per_q = cyc
                tot_us = per_q * m / 40 / (fGHz * 1e3)
                print(" lanes=%3d n=%5d m=%5d -> per-query %.0f cyc, 40-core total %.1f us"
                      % (lanes, npts, m, per_q, tot_us))
print("\nnote: our measured 422.002 us for c4 back-solves to %.0f cycles/query at"
      " 40 core / 1.8 GHz if m=20000" % (422.002 * 1.8e9 / 20000 * 40 / 40))
