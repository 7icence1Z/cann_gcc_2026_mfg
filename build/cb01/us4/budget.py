# -*- coding: utf-8 -*-
"""us4 / cb01: mu 4 cells (c1 c2 c7 c8) budget arithmetic.

Model (all three terms measured or fitted in repo):
    T(B) = t0(B) + prep + ceil(m/B) * p
    t0(B) = 3.547 + 0.0812*(B-1)        [v579 B=1 / v623 B=20 / v578 B=48]
Measured today (v940, judge):
    c1 8.850  c2 7.240  c7 8.983  c8 7.297
tbest:
    c1 5.130  c2 4.527  c7 5.197  c8 4.660
Solve: what (B, prep, p) can hit tbest?  And what does tbest imply about
the opponent's (B, prep, p) given the same t0 law?
"""
import math

CELLS = [
    # name, m, D, fp16, tbest, today
    ("c1", 75, 3, False, 5.130, 8.850),
    ("c2", 20, 2, False, 4.527, 7.240),
    ("c7", 75, 3, True,  5.197, 8.983),
    ("c8", 20, 2, True,  4.660, 7.297),
]
BMAX = 40


def t0(B):
    return 3.547 + 0.0812 * (B - 1)


def T(B, m, prep, p):
    return t0(B) + prep + math.ceil(m / B) * p


def best(m, prep, p):
    cand = [(T(B, m, prep, p), B) for B in range(1, BMAX + 1)]
    v, b = min(cand)
    return b, v


def score(t, tb):
    return min(100.0, 100.0 / (1.0 + math.log(t / tb) / math.log(1.5)))


print("== 0. measured decomposition of today (T - t0(20) - prep) / (m/B) ==")
for nm, m, D, f16, tb, tdy in CELLS:
    prep = 1.597
    q = math.ceil(m / 20)
    p = (tdy - t0(20) - prep) / q
    print("  %s m=%2d B=20: T=%6.3f t0=%6.3f prep=%.3f q=%d -> p=%6.1f ns/query (%5.0f cycle)"
          % (nm, m, tdy, t0(20), prep, q, p * 1e3, p * 1e3 * 1.8))

print()
print("== 1. T(B) for today's p, per cell: is B=20 really optimal? ==")
for nm, m, D, f16, tb, tdy in CELLS:
    p = (tdy - t0(20) - 1.597) / math.ceil(m / 20)
    b, v = best(m, 1.597, p)
    print("  %s p=%.1fns -> B*=%2d T*=%.3f (B=20 gives %.3f)" % (nm, p * 1e3, b, v, T(20, m, 1.597, p)))

print()
print("== 2. what p is needed at fixed prep, per cell, to reach exactly tbest ==")
for nm, m, D, f16, tb, tdy in CELLS:
    print("  %s tbest=%.3f" % (nm, tb))
    for prep in (1.597, 0.8, 0.4, 0.2, 0.0):
        # smallest p such that exists B with T<=tbest
        ok = None
        for B in range(1, BMAX + 1):
            q = math.ceil(m / B)
            room = tb - t0(B) - prep
            if room <= 0:
                continue
            p_need = room / q
            if ok is None or p_need > ok[0]:
                ok = (p_need, B)
        if ok is None:
            print("     prep=%.3f : impossible for any B<=%d (t0 too big)" % (prep, BMAX))
        else:
            print("     prep=%.3f : need p <= %6.1f ns/query (%4.0f cycle) at B=%2d"
                  % (prep, ok[0] * 1e3, ok[0] * 1e3 * 1.8, ok[1]))

print()
print("== 3. reverse: what (B,prep,p) is the OPPONENT consistent with?"
      " (same t0 law, hits tbest exactly, minimise p) ==")
for nm, m, D, f16, tb, tdy in CELLS:
    rows = []
    for B in (2, 4, 6, 8, 10, 12, 16, 20):
        q = math.ceil(m / B)
        for prep in (0.0, 0.2, 0.3, 0.5, 0.8, 1.597):
            p = (tb - t0(B) - prep) / q
            if p > 0:
                rows.append((p, B, prep))
    rows.sort()
    p, B, prep = rows[0]
    print("  %s tbest=%.3f : most generous reading -> B=%2d prep=%.2f p=%6.1f ns (%4.0f cycle);"
          "  B=20 would need p=%6.1f ns (prep=0.3)"
          % (nm, tb, B, prep, p * 1e3, p * 1e3 * 1.8, (tb - t0(20) - 0.3) / math.ceil(m / 20) * 1e3))

print()
print("== 4. plan A / plan B predictions ==")
PLANS = [
    ("A: zero-V2S vector-domain line", 1.597, {2: 90, 3: 120}, {0: 1.00, 1: 1.12}),
    ("A' : A + prep 0.4", 0.40, {2: 90, 3: 120}, {0: 1.00, 1: 1.12}),
    ("A'' : A + prep 0.4 + 2q interleave", 0.40, {2: 70, 3: 90}, {0: 1.00, 1: 1.12}),
    ("B  : mask-word bit scan (1 V2S/q)", 0.80, {2: 200, 3: 240}, {0: 1.00, 1: 1.12}),
]
for label, prep, pcyc, fp16mul in PLANS:
    for nm, m, D, f16, tb, tdy in CELLS:
        p = pcyc[D] / 1.8e3 * (fp16mul[1] if f16 else fp16mul[0])  # ns
        b, v = best(m, prep, p)
        print("  %-34s %s m=%2d p=%5.1fns prep=%.2f -> B*=%2d T=%6.3f  t/tbest=%.3f  score=%5.1f"
              % (label, nm, m, p, prep, b, v, v / tb, score(v, tb)))
    print()

print("== 5. savings ledger for c1 (8.850 -> ?) ==")
c1 = 8.850
items = [
    ("floor: B 20 -> 7", t0(20) - t0(7), "blockDim=7 (host only, no kernel change)"),
    ("prep 1.597 -> 0.40", 1.597 - 0.40, "no per-core table / one DMA / overlap the chain"),
    ("per-query 577 -> 65 ns", (8.850 - t0(20) - 1.597) - math.ceil(75 / 7) * 0.065, "zero-V2S line (plan A)"),
]
s = 0.0
for n, d, why in items:
    s += d
    print("  -%-22s %5.3f us   (%s)" % (n, d, why))
print("  -%-22s %5.3f us   => T = %5.3f (tbest 5.130, t/tbest=%.3f)"
      % ("total", s, c1 - s, (c1 - s) / 5.130))
