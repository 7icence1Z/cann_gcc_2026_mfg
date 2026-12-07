# -*- coding: utf-8 -*-
"""v2220 step 6 -- two-end scoring for every candidate (report tables).

v2217 own-window tbest (2026-12-02T19:23 shot) and per-cell us.
Every candidate is scored by recomputing the mean score at both ends, never by
multiplying a slope (AGENTS 0.7(b)).
"""
import io
import math
import os

LN = math.log(1.5)
TB = [5.130, 4.460, 31.851, 81.804667, 63.281333, 32.05, 5.196667, 4.660]
V2217 = [7.170, 7.204, 64.365, 413.372, 194.694, 187.744, 7.373, 7.417]


def sc(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / LN)


def mean(v):
    return sum(sc(t, b) for t, b in zip(v, TB)) / 8.0


BASE = mean(V2217)
print("v2217 mean (own-window tbest) = %.3f" % BASE)
print("v2217 per-cell score:", " ".join("%.2f" % sc(t, b) for t, b in zip(V2217, TB)))
print("v2217 t/tbest       :", " ".join("%.3f" % (t / b) for t, b in zip(V2217, TB)))
print()

CAND = [
    ("A1 c3 restore as=roundup256 (v2188 record)", {2: 60.386}),
    ("A2 c4 v2185-us4-tu-pipe (record)", {3: 411.765}),
    ("A2b c5 v2185-us4-tu-pipe (record)", {4: 191.434}),
    ("A3 c6 v2141-c6-vec (record, 12-01)", {5: 180.017}),
    ("B1 c4 v2195-batchtail -10.8%", {3: 413.372 * 0.892}),
    ("B1b c5 v2195-batchtail -5.3%", {4: 194.694 * 0.947}),
    ("B2 c4 v2148-s4s5 -3% / c5 -2%", {3: 413.372 * 0.97, 4: 194.694 * 0.98}),
    ("B3 c4 v2214 C fixed-slot -41us", {3: 413.372 - 41}),
    ("B3b c4 v2214 C fixed-slot -20us", {3: 413.372 - 20}),
    ("B4 c4 v2214 B Brcb -24us", {3: 413.372 - 24}),
    ("B4b c4 v2214 B Brcb -1us", {3: 413.372 - 1}),
    ("B5 v2216 L1 c3 -3.4 / c4 -6", {2: 64.365 - 3.4, 3: 413.372 - 6}),
    ("B6 v2218 c2/c8 B 20->4, 0.0812us/blk", {1: 7.204 - 1.30, 7: 7.417 - 1.30}),
    ("B6b v2218 as claimed (0.363us/blk, -5.8)", {1: 7.204 - 5.8, 7: 7.417 - 5.8}),
    ("C1 all four us cells -> body floor 6.471",
     {0: 6.471, 1: 6.471, 6: 6.471, 7: 6.471}),
    ("C2 only c1+c7 -> 6.471", {0: 6.471, 6: 6.471}),
    ("C3 only c2+c8 -> 6.471", {1: 6.471, 7: 6.471}),
    ("A+B (c3 record + c4/c5 v2185 + c6 v2141)",
     {2: 60.386, 3: 411.765, 4: 191.434, 5: 180.017}),
]

print("%-46s %8s %8s %8s" % ("candidate", "mean", "delta", "note"))
for name, ov in CAND:
    v = list(V2217)
    for i, x in ov.items():
        v[i] = x
    m = mean(v)
    print("%-46s %8.3f %+8.3f" % (name, m, m - BASE))

print()
print("--- what one cell to floor is worth, alone ---")
for i in range(8):
    v = list(V2217)
    v[i] = 6.471 if i in (0, 1, 6, 7) else V2217[i]
    print("c%d 6.471 -> delta %+.3f" % (i + 1, mean(v) - BASE))
