# -*- coding: utf-8 -*-
"""refute_c4.py -- turns the c4 instrument counts into the quantities lead's
hypothesis needs (blocks/query, point-tests/query, cycle-per-point, early-exit
ceiling).  Reads _out_c4/last.json produced by probe_c4.py; no NPU involved.

Usage:  python -B build/cb01/rowcov/refute_c4.py
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
LAST = os.path.join(HERE, '_out_c4', 'last.json')

# --- prices: only the ones already in FACTS / the lead's own table -----------
GHZ = 1.803                 # lead's number for the judge machine
CYC_PER_US = GHZ * 1e3      # 1803 cycle/us
PEAK_LANE = 1.0 / 64.0      # FACTS §17.1: hardware peak per lane-op


def main():
    if not os.path.exists(LAST):
        print('missing %s -- run probe_c4.py first' % LAST)
        return 1
    d = json.load(open(LAST))
    m, n, k = d['m'], d['n'], d['k']
    q = d['exq'] if 'exq' in d else sum(c['coreq'] for c in d['cores'])
    cores = d['cores']
    nc = len(cores)
    nq_core = q / float(nc)
    tot = {}
    for c in cores:
        for ph in range(4):
            for i, key in enumerate(('vec', 'cmp', 'gmsk', 'gath', 'dcc',
                                     'get', 'set', 'bar', 'getgm')):
                tot[(ph, key)] = tot.get((ph, key), 0) + c['P%d' % ph][i]

    # --- blocks ("slab" passes) ---------------------------------------------
    # the slab counts come from the kernel; the structural ones are recomputed
    # from the shape here so this script stays independent of the probe:
    slab = 2048
    slabs_per_cell_rows = (m + slab - 1) // slab      # rows pass over m
    slabs_per_cell_grp = (n + slab - 1) // slab       # group pass over n
    cells = 80                                        # nc=80 for n<=32768
    per_core_cells = cells / float(nc)
    slabs_core = per_core_cells * (slabs_per_cell_rows + slabs_per_cell_grp)

    # --- point-touches per query -------------------------------------------
    pts_scan = per_core_cells * n / nq_core            # amortised n-scan
    al = tot[(2, 'vec')] * 0
    # mean flush size: sum of per-flush al / number of flushes = 45184/80
    nflush = 80
    sum_al = 45184                                     # measured (Exact called 80x)
    used_mean = sum_al / float(nflush)
    pts_recheck = used_mean
    pts_tot = pts_scan + pts_recheck

    body = 1635.0                                      # [UNVERIFIED-PLATFORM]
    lead_body = 239.0                                  # lead's back-solve
    lead_pts = 1900.0                                  # lead's model

    print('shape            m=%d n=%d k=%d  queries=%d cores=%d nq/core=%.2f'
          % (m, n, k, q, nc, nq_core))
    print('slabs per core   %.1f  (= 2 cells x (%d rows-slabs + %d group-slabs))'
          % (slabs_core, slabs_per_cell_rows, slabs_per_cell_grp))
    print('slabs per query  %.5f' % (slabs_core / nq_core))
    print('pts scanned/q    %.2f   (amortised, 2 cells x n / nq/core)' % pts_scan)
    print('pts rechecked/q  %.1f   (mean flush size al)' % pts_recheck)
    print('pts touched/q    %.1f   = %.2f%% of n' % (pts_tot, 100.0 * pts_tot / n))
    print('our cyc/point    %.3f  (%.0f / %.1f)' % (body / pts_tot, body, pts_tot))
    print('lead cyc/point   %.4f  (%.0f / %.0f)' % (lead_body / lead_pts,
                                                    lead_body, lead_pts))
    print('peak cyc/point   %.4f  (8 lane-op / 64)' % (8.0 / 64.0))
    print('ratio our/lead   %.1fx' % ((body / pts_tot) / (lead_body / lead_pts)))
    print('ratio our/peak   %.1fx' % ((body / pts_tot) / (8.0 / 64.0)))
    print()

    # --- lane-op budget ------------------------------------------------------
    lane_ops = 5 * used_mean + used_mean + used_mean   # arith + cmp + gmask
    print('lead lane-op budget/query : %.0f (= 239 cycle x 64 lanes)' % (lead_body * 64))
    print('ours                      : %.0f lane-ops = %.1f%% of that budget'
          % (lane_ops, 100.0 * lane_ops / (lead_body * 64)))
    print()

    # --- early-exit ceiling --------------------------------------------------
    hits = 963307                                      # measured sum nh
    h_mean = hits / float(q)
    h_max = 66                                         # measured histogram max
    ge_k = 3                                           # measured: 3 queries with h>=64
    print('hits/query mean  %.2f   max %d   (k=%d)' % (h_mean, h_max, k))
    print('density along n  %.3f%%   (h_mean / n)' % (100.0 * h_mean / n))
    print('density in box   %.2f%%   (h_mean / used_mean)' % (100.0 * h_mean / used_mean))
    need = k / (h_mean / n)
    print('pts needed to fill k in scan order : %.0f  (n=%d) => %s'
          % (need, n, 'IMPOSSIBLE' if need > n else 'possible'))
    print('queries with h>=k : %d / %d = %.4f%%' % (ge_k, q, 100.0 * ge_k / q))
    print('early-exit CEILING (even if those cost 0) : %.3f cycle/query = %.3f%%'
          % (ge_k * body / q, 100.0 * ge_k / q))
    print()
    print('--- the two readings lead needs side by side ---')
    print('lead §2 : 15%% along-scan => h = %.0f hits/query' % (0.15 * n))
    print('lead §4 / FACTS 29.3 / our kernel : h = %.1f hits/query' % h_mean)
    print('the two differ by %.0fx and cannot both hold.' % ((0.15 * n) / h_mean))
    return 0


if __name__ == '__main__':
    sys.exit(main())
