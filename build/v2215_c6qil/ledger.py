# -*- coding: utf-8 -*-
"""v2215 c6 Queries-in-Lanes (QIL) cycle ledger — arithmetic only, no NPU.

Every price below is quoted from build/v2212_c6_cost/REPORT.md (which closed the
measured 191.5 us decomposition to 0.05% residual) and OPLAW.md:
  po(al) = max(73, 0.036*al)      per vector op, al = active lanes
  PIPE_ALL = 1.04 cycle
  1 cycle = 0.5544 ns  =>  1 us = 1803.75 cycle
  launch t0(40) = 12.357 us ; per-query row writeback (cast+DataCopyPad) = 3.4 us
"""
import math
from math import comb

CYC_NS = 0.5544
CYC_US = 1.0 / (CYC_NS * 1e-3)      # 1803.75
FLOOR = 73.0
DENSE = 0.036
LAUNCH_US = 12.357
ROWDMA_US = 3.4
NQ = 1082
M = 43264
BN = 40
K6 = 7          # c6 k in {3..7}; take the worst (7)
P6 = 0.15       # c6 hit rate 10-20% (v741 / v2205)


def po(al):
    return max(FLOOR, DENSE * al)


def us(cyc):
    return cyc / CYC_US


def score(t, tbest=32.05):
    return 100.0 / (1.0 + math.log(t / tbest) / math.log(1.5))


def binom_le(k, n, p):
    """P(X <= k) for X ~ Binomial(n,p)."""
    return sum(comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(0, k + 1))


print("=" * 78)
print("0. BASELINE (v2212 measured ledger, residual 0.05%)")
print("=" * 78)
cur = 292.9 * NQ
print(f"  current body = 292.9 cyc/query x {NQ} = {cur:,.0f} cyc = {us(cur):.2f} us")
print(f"  + launch {LAUNCH_US} + misc {ROWDMA_US} = {us(cur)+LAUNCH_US+ROWDMA_US:.2f} us")
print(f"  measured 191.5 us ; score {score(191.5):.2f} ; tbest 32.05 score {score(32.05):.2f}")
print(f"  per-op floor 73 cyc = {73*CYC_NS:.1f} ns ; 512-lane op at dense law = "
      f"{DENSE*512*CYC_NS:.1f} ns (floor dominates)")
print(f"  knee al = 73/0.036 = {FLOOR/DENSE:.1f} lanes")

print()
print("=" * 78)
print("1. QIL SWEEP PRICE  (point-major: lanes = all nq queries, 6 ops per point)")
print("=" * 78)
print("  per point: Adds dx | Mul dx^2 | Adds dy | Mul dy^2 | Add d2 | CompareScalar")
for nq_blk in (1024, 1088):
    print(f"  al={nq_blk}: po={po(nq_blk):.1f} -> 6 ops/point = {6*po(nq_blk):.1f} cyc/point")
print()
print(f"  {'P':>5} {'sweep cyc':>10} {'sweep us':>9} {'share/query':>11}")
for P in (64, 96, 128, 160, 192, 224, 256, 320, 384, 512):
    s = 6 * FLOOR * P
    print(f"  {P:5d} {s:10,.0f} {us(s):9.2f} {s/NQ:11.1f}")

print()
print("=" * 78)
print("2. STRAGGLER (early-exit) PROBABILITY  P(X <= k-1 | P, p)   [X~Bin(P,p)]")
print("=" * 78)
print(f"  {'P':>4} " + " ".join(f"p={p:<5.2f}" for p in (0.05, 0.08, 0.10, 0.15, 0.20)))
for P in (64, 96, 128, 160, 192, 224, 256, 320, 384, 512):
    row = f"  {P:4d} "
    for p in (0.05, 0.08, 0.10, 0.15, 0.20):
        q = binom_le(K6 - 1, P, p)
        row += f" {q:8.5f}"
    print(row)
print("  (P=256, p=0.05 -> 2.6% : matches v2212 V1's '2.8% fallback' at P=256)")

print()
print("=" * 78)
print("3. QIL FULL LEDGER:  TOTAL = sweep + per-query GatherMask + stragglers")
print("                              + row DMA + launch (+ bit-transpose T)")
print("=" * 78)
COMP = 73 * NQ
SLOW = 511.0   # one 512-pt slow-pass (438 arith + 73 gather + checks) -- not 2044
print(f"  per-query GatherMask compaction = 73 x {NQ} = {COMP:,.0f} cyc = {us(COMP):.2f} us")
print(f"  straggler fallback = one 512-pt pass = {SLOW:.0f} cyc/query "
      f"(2044 only if k-th hit is beyond j=512)")
print()
hdr = f"  {'P':>4} {'p':>5} {'k':>2} {'strg':>6} {'sweep':>8} {'comp':>7} {'strg cyc':>9} {'T us':>5} {'total us':>9} {'x':>5} {'score':>6}"
print(hdr)
best = {}
for T in (5.0, 15.0, 46.0):
    print(f"  --- assume bit-transpose T = {T:.0f} us ---")
    for P in (96, 128, 160, 192, 256, 384, 512):
        for p in (0.10, 0.15, 0.20):
            for k in (3, 7):
                q = binom_le(k - 1, P, p)
                st = P * q * SLOW * 0  # placeholder to keep shape
                strg = NQ * q
                strg_cyc = strg * SLOW
                sweep = 6 * FLOOR * P
                total = us(sweep + COMP + strg_cyc) + ROWDMA_US + LAUNCH_US + T
                tag = f"{total:9.2f} {total/191.5:5.2f} {score(total):6.2f}"
                if k == 7 and p == 0.15:
                    print(f"  {P:4d} {p:5.2f} {k:2d} {strg:6.1f} {us(sweep):8.2f} "
                          f"{us(COMP):7.2f} {strg_cyc:9,.0f} {T:5.0f} {tag}")
                key = (T, P, p, k)
                best[key] = total
    print()

print("=" * 78)
print("4. SENSITIVITY OF THE <90 us GATE (T=0, i.e. transpose is FREE)")
print("=" * 78)
print(f"  {'P':>4} {'p':>5} {'k':>2} {'total us (T=0)':>15} {'<90?':>6}")
for P in (96, 112, 128, 144, 160, 192):
    for p in (0.10, 0.15, 0.20):
        for k in (3, 7):
            q = binom_le(k - 1, P, p)
            strg_cyc = NQ * q * SLOW
            sweep = 6 * FLOOR * P
            total = us(sweep + COMP + strg_cyc) + ROWDMA_US + LAUNCH_US
            print(f"  {P:4d} {p:5.2f} {k:2d} {total:15.2f} {'YES' if total < 90 else 'no':>6}")
print("  => even with a FREE transpose, <90 needs P<=112 (p>=0.10).")
print("     P=128 already gives 90.6; the 43.8 us compaction alone is 46% of the budget.")
print("     QIL FLOOR (P->0, free transpose) = 43.8 + 15.8 = 59.6 us = 1.86x, above tbest 32.05.")

print()
print("=" * 78)
print("5. n-DEPENDENCE: QIL vs GRID")
print("=" * 78)
print("  QIL cost is INDEPENDENT of n (sweeps only first P points);")
print("  a grid must prune the candidate set C and pays 6*73*C per core.")
print("  QIL beats the current body iff 438*C/Q < 292.9  <=>  C/Q < 0.667.")
print()
print(f"  {'n':>6} {'per-core Q':>10} {'needed C':>9} {'grid omega (v2205)':>19} {'C/Q':>6} {'cyc/query':>10}")
for n in (4096, 8192):
    for omega in (1229, 2638):
        print(f"  {n:6d} {NQ:10d} {0.667*NQ:9.0f} {omega:19d} {omega/NQ:6.2f} {438*omega/NQ:10.0f}")
print()
print("  uniform-random queries: a cell of area fraction f holds Q=nq*f queries and")
print("  C=n*(f+halo) points => C/Q >= n/nq (halo only makes it worse, since at p=0.15")
print("  r/L=0.218 > cell side for any 40-cell partition).")
for n in (4096, 8192):
    print(f"    n={n}: floor of C/Q even with a zero-width halo = {n/NQ:.2f}  (need <0.667)")
print("  global repartition (each core owns a region) would give C/Q = n/m = %.3f,"
      % (8192 / M))
print("  but each of the 40 cores still owns nq=1082 queries of that region, and the")
print("  region's halo at p=0.15 is >= pi*r^2 = %.1f%% of the domain => C >= %.0f pts."
      % (math.pi * 0.218 ** 2 * 100, 8192 * math.pi * 0.218 ** 2))
print("  => structurally closed without GM scratch (workspace=0 forbidden) or SyncAll.")

print()
print("=" * 78)
print("6. SCORE TABLE   (total = mean of 8 cells; 1 cell delta / 8 = avg delta)")
print("=" * 78)
print(f"  {'t us':>7} {'cell score':>10} {'d_cell':>8} {'d_avg':>7} {'x':>6}")
base = score(191.5)
for t in (191.5, 170, 158, 143.8, 131, 125, 121, 111, 106, 100, 90, 80, 60, 59.6, 32.05):
    s = score(t)
    print(f"  {t:7.1f} {s:10.2f} {s-base:+8.3f} {(s-base)/8:+7.3f} {t/32.05:6.2f}")
print()
print("  gate +0.5 avg  => 1 cell delta >= +4.0  =>  t <= 130.4 us")
print("  gate +0.8 avg  => 1 cell delta >= +6.4  =>  t <= 109.4 us")

