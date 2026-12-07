# -*- coding: utf-8 -*-
"""v1830-c3bin pre-registration arithmetic (no fire, analysis only).

Uses ONLY repo-owned judge-calibrated constants, no new measurements:
  * baseline c3 = 71.541 us                    (v1791 sid 6b09740885ad43bbe08b4efc, 8/8 Pass)
  * judge freq  = 1803 cycles/us               (FREQ, repo constant)
  * cores       = 40, m = 1792, n = 20480      (c3 shape per assigned brief)
  * F (cells arm per-query fixed cost) = 1400 cycle/query
      -> reverse-solved by v725 NOTES "变量 A" from c5 (n=61440, m~5.1e3, cells=128)
  * T_arm = m*F + n*(cells + 6*m/cells)        (same v725 formula, verbatim)
  * T_base = rho*m*n with rho calibrated so that T_base reproduces 71.541 us exactly
"""
import io

FREQ = 1803.0
CORES = 40
M = 1792
N = 20480
K = 64
BASE_US = 71.541
F = 1400.0

qpc = M / CORES                      # queries per core
base_cyc_core = BASE_US * FREQ       # measured cycles per core
base_cyc_q = base_cyc_core / qpc     # measured cycles per query
rho_eff = base_cyc_q / N             # effective judge price per point-pair visit


def arm_cyc_q(cells):
    return F + N * (cells + 6.0 * M / cells) / M


def us(c):
    return c * qpc / FREQ


L = []
w = L.append
w("# v1830-c3bin pre-registration arithmetic")
w("")
w("| item | value | source |")
w("|---|---|---|")
w("| c3 baseline (v1791) | **%.3f us** | sid `6b09740885ad43bbe08b4efc`, 8/8 Pass |" % BASE_US)
w("| judge freq | %d cycle/us | repo constant |" % int(FREQ))
w("| cores / m / n / k | %d / %d / %d / %d | assigned brief |" % (CORES, M, N, K))
w("| queries per core | %.2f | m/cores |" % qpc)
w("| baseline cycles/core | %.1f | 71.541 us x 1803 |" % base_cyc_core)
w("| baseline cycles/query | **%.1f** | /qpc |" % base_cyc_q)
w("| effective rho (point-pair) | %.4f cycle | baseline_cyc_q / n |" % rho_eff)
w("| F (cells arm per-query) | **%.0f cycle** | v725 NOTES varA, fit from c5 |" % F)
w("")
w("## T_arm(cells) = F + n*(cells + 6m/cells)/m   [v725 formula, verbatim]")
w("")
w("| cells | build term cycle/q | T_arm cycle/q | T_arm us | vs baseline |")
w("|---|---|---|---|---|")
best = None
for cells in (16, 32, 40, 64, 80, 104, 128, 192, 256, 512):
    b = N * (cells + 6.0 * M / cells) / M
    t = F + b
    r = t / base_cyc_q
    if best is None or t < best[0]:
        best = (t, cells)
    w("| %d | %.0f | %.0f | **%.1f** | %+.1f%% |" % (cells, b, t, us(t), (r - 1.0) * 100.0))
w("")
w("`cells* = sqrt(6m) = %.1f` -> minimum over every geometry: **%.0f cycle/q = %.1f us** "
  "(%+.1f%% vs baseline)." % ((6.0 * M) ** 0.5, best[0], us(best[0]), (best[0] / base_cyc_q - 1) * 100))
w("")
lead = arm_cyc_q(256)
w("## The assigned package: cells = 256 (side = 16), c3")
w("")
w("- predicted **%.0f cycle/query = %.1f us** = **%+.1f%% slower** than 71.541 us"
  % (lead, us(lead), (lead / base_cyc_q - 1) * 100))
w("- the judge-measured instance of the same skeleton on c3 (v725, n>=12288 gate) is "
  "**161.896 us** = 2.26x baseline; the formula above is *optimistic* by ~%.1fx at that point."
  % (161.896 / us(arm_cyc_q(128))))
w("")
w("## Why the '<=8 vector ops per query' premise does not transfer to c3")
w("")
w("- baseline costs %.0f cycle/query for n*rho = %.0f point-pair visits; there is no per-query "
  "fixed cost to remove, so the only way to win is to visit fewer point-pairs." % (base_cyc_q, N * rho_eff))
w("- any candidate-list (cells/bin) machine REPLACES that with F = %.0f cycle/query, i.e. "
  "%.0f%% of the whole baseline budget, before a single candidate is tested." % (F, 100.0 * F / base_cyc_q))
w("- c3 has only %.1f queries per core, so the build term n*(cells)/m never amortises: it is "
  "%.0f cycle/query at cells=256." % (qpc, N * 256.0 / M))
w("")
w("## Verdict")
w("")
w("`v1830-c3bin` (nc=256 fixed, side=16, routed for c3) is predicted to be a **%+.0f%% regression** "
  "on all available evidence; do not build/fire. The ordering contract is *not* the blocker "
  "(the cells arm builds candidate lists by an in-order slab scan, so hits are already ascending "
  "and no sort is needed) -- the blocker is F." % ((lead / base_cyc_q - 1) * 100))

io.open("build/v1830_c3bin/PREREG.md", "w", encoding="utf-8", newline="\n").write("\n".join(L) + "\n")
print("wrote build/v1830_c3bin/PREREG.md")
print("baseline cyc/q %.0f  rho_eff %.4f  F share %.1f%%" % (base_cyc_q, rho_eff, 100 * F / base_cyc_q))
print("cells=256 -> %.0f cyc/q = %.1f us (%+.1f%%)" % (lead, us(lead), (lead / base_cyc_q - 1) * 100))
print("best cells=%d -> %.0f cyc/q = %.1f us (%+.1f%%)" % (best[1], best[0], us(best[0]), (best[0] / base_cyc_q - 1) * 100))
