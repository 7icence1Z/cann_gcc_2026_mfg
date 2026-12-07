#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""csr_next/acct.py -- v2023 RadiusGlobalCSR per-stage cycle accounting + plan deltas.

No device access, no new readings. Two price readings are carried side by side
because the repo has two unresolved prices for a dependent vector op:

  LAT  = max(73, 0.036*al)      OPLAW law 2' (per-op floor, dependency chain)
  THRU = 0.036*al               OPLAW law 2' (wide-vector alternative, al>=448)

Each reading is closed against the measured wall clock with ONE scale factor, so
the table reports a share RANGE per item instead of a fake exact number.
Plans are expressed as deltas against the closed base, in the same units.

Run:  python -B build/csr_next/acct.py
"""
from __future__ import print_function

F = 1.8e9          # cycles/s (repo convention, qvs/OPLAW)
B = 40             # blockDim on the ms cells (AGENTS 4(b))
BW = 400e9         # GM bandwidth floor [MODEL]
BWC = BW / B       # per-core share 10 GB/s
LN15 = 0.405465

P_STORE = 0.53     # GM scalar store, contiguous, no dep     [REAL v860]
P_PALL = 1.04      # PipeBarrier<PIPE_ALL>                    [REAL v836]
P_SC = 0.90        # scalar op in a throughput scalar loop    [MODEL 0.8-1.5]
P_EVP = 30.0       # SetFlag+WaitFlag pair without stall      [MODEL]
K64 = 73.0         # 64-lane row-buffer op, bottom of the floor


def pvec_lat(al):
    return max(73.0, 0.036 * al)


def pvec_thru(al):
    return max(8.0, 0.036 * al)


def pcmp(al):
    return 0.31 * al       # [MODEL] qvs band 0.20-0.34


def pgmask(al):
    return 0.24 * al       # [MODEL] 0.20-0.34 (v858/v859: 88 cyc @256 = 0.34)


# c4: n=20480 m=25757 -> C=1024, 20 pts/cell, 9 tiles * ceil(20/8)*8 = 216 -> 256
# c5: n=61440 m=5148  -> C=1000, 61 pts/cell, 27 tiles * ceil(61/8)*8 = 1728
CASES = [
    dict(tag='c4', n=20480, m=25757, k=64, D=2, C=1024, G=32, al=256, h=37,
         al_max=256, t_us=442.808, tb_us=82.826),
    dict(tag='c5', n=61440, m=5148, k=64, D=3, C=1000, G=10, al=1728, h=37,
         al_max=2176, t_us=200.501, tb_us=67.390),
]


def cid_ops(D):
    return 3 * 3 + 4 * D + 2


def items(c):
    D, al, h, kk = c['D'], c['al'], c['h'], c['k']
    npt, nq = c['n'] / float(B), c['m'] / float(B)
    cn = c['C'] / float(B)
    nsl = 9 if D == 2 else 27
    cf = cid_ops(D)
    d2 = 5 if D == 2 else 8
    hit_ops = h * (6 + 2 * 8.3)      # ~22.6 scalar ops per hit
    L = []
    L.append(('S1 bbox (scalar scan)', npt * (3 * D + 1) + 120 * D, 0))
    L.append(('S2 point+query hist', (npt + nq) * (D + cf + 4), 0))
    L.append(('S3 prefix (scalar, O(C))', 2 * c['C'] * 9, 0))
    L.append(('S3 prefix (vector adds)', 0, 2 * 40 * 0.036 * c['C']))
    L.append(('S3 hist reduce DMA', 2 * 41 * c['C'] * 4 / BWC * F, 0))
    L.append(('S4 point+query scatter', (npt + nq) * (D + cf + 6), 0))
    L.append(('S4 scalar GM stores', (npt + nq) * D * P_STORE, 0))
    L.append(('S5 per-cell scan+poison', cn * (nsl * 4 + 4 * pvec_lat(al)),
              cn * (nsl * 4 + 4 * pvec_thru(al))))
    L.append(('S5 per-cell pool DMA issue', cn * (nsl * (D + 1) + D + 1) * 8, 0))
    L.append(('S5 d2 chain (%d ops)' % d2, nq * d2 * pvec_lat(al),
              nq * d2 * pvec_thru(al)))
    L.append(('S5 CompareScalar', nq * pcmp(al), 0))
    L.append(('S5 GatherMask', nq * pgmask(al), 0))
    L.append(('S5 row32 Dup+Cast', nq * 2 * K64, 0))
    L.append(('S5 hits loop (sort)', nq * hit_ops * P_SC, 0))
    L.append(('S5 out1 DMA 512B', nq * (kk * 8 / BWC * F), 0))
    L.append(('S5 barriers+events', nq * (3 * P_PALL + 2 * P_EVP), 0))
    L.append(('S6 out0 row build', nq * (3 * K64 + 4 * P_SC + 3 * P_PALL
                                         + 2 * P_EVP + P_STORE), 0))
    L.append(('S6 out0 DMA 512B', nq * (kk * 8 / BWC * F), 0))
    tot_l = tot_t = 0.0
    for name, l, t in L:
        tot_l += l
        tot_t += (t if t else l)
    return L, tot_l, tot_t, dict(npt=npt, nq=nq, cn=cn, qn=nq / cn, nsl=nsl)


def score(t, tb):
    return 100.0 / (1.0 + __import__('math').log(t / tb) / LN15)


def report(c):
    L, tot_l, tot_t, g = items(c)
    meas = c['t_us'] * 1e-6 * F
    per_q = meas / g['nq']
    k_l, k_t = meas / tot_l, meas / tot_t
    us_per_cycq = g['nq'] / F * 1e6
    print('=' * 100)
    print('%s  n=%d m=%d k=%d D=%d C=%d G=%d al=%d (max %d) h=%d'
          % (c['tag'], c['n'], c['m'], c['k'], c['D'], c['C'], c['G'], c['al'],
             c['al_max'], c['h']))
    print('   per core: points=%.0f queries=%.1f cells=%.1f queries/cell=%.2f'
          % (g['npt'], g['nq'], g['cn'], g['qn']))
    print('   1 cyc/query = %.4f us' % us_per_cycq)
    print('   measured %.3f us = %.0f cyc/core = %.1f cyc/query'
          % (c['t_us'], meas, per_q))
    print('   tbest %.3f us = %.1f cyc/query | gap %.2fx | score_now %.2f'
          % (c['tb_us'], c['tb_us'] * 1e-6 * F / g['nq'], c['t_us'] / c['tb_us'],
             score(c['t_us'], c['tb_us'])))
    mb = 2 * c['m'] * c['k'] * 8 / 1e6
    print('   output = %.1f MB -> write floor %.1f us @400GB/s'
          ' (tbest is %.2fx that floor)' % (mb, mb * 1e6 / BW * 1e6,
                                            c['tb_us'] / (mb * 1e6 / BW * 1e6)))
    print('   closes with ONE factor: k_LAT=%.3f  k_THRU=%.3f' % (k_l, k_t))
    print('   %-32s %8s %8s   %13s %8s' % ('item', 'LAT c/q', 'THRU c/q',
                                           'share L/T', 'us(LAT)'))
    rows = []
    for name, l, t in L:
        vl, vt = l * k_l / g['nq'], (t if t else l) * k_t / g['nq']
        rows.append((name, vl, vt, l / tot_l, (t if t else l) / tot_t))
    for name, vl, vt, sl, st in sorted(rows, key=lambda r: -(r[1] + r[2])):
        print('   %-32s %8.1f %8.1f   %5.1f%%/%5.1f%% %8.1f'
              % (name, vl, vt, 100 * sl, 100 * st, vl * us_per_cycq))
    print('   %-32s %8.1f %8.1f' % ('SUM = measured', per_q, per_q))
    out = {n: (vl, vt) for n, vl, vt, _, _ in rows}
    build = (out['S1 bbox (scalar scan)'][1] + out['S2 point+query hist'][1] +
             out['S3 prefix (scalar, O(C))'][1] + out['S3 prefix (vector adds)'][1]
             + out['S3 hist reduce DMA'][1] + out['S4 point+query scatter'][1] +
             out['S4 scalar GM stores'][1])
    s6 = out['S6 out0 row build'][1] + out['S6 out0 DMA 512B'][1]
    print('   stages: build S1-S4 = %.0f cyc/q = %.1f us (%.0f%%) | S5 = %.0f'
          ' = %.1f us (%.0f%%) | S6 = %.0f = %.1f us (%.0f%%)'
          % (build, build * us_per_cycq, 100 * build / per_q,
             per_q - build - s6, (per_q - build - s6) * us_per_cycq,
             100 * (per_q - build - s6) / per_q, s6, s6 * us_per_cycq,
             100 * s6 / per_q))
    return dict(c=c, out=out, per_q=per_q, k_l=k_l, k_t=k_t, g=g,
                upc=us_per_cycq, meas=meas)


def delta():
    print('=' * 100)
    print('Q2  why 128 scalar GM stores/query bought only 6.75 us')
    print('  ceiling of that change = 128 x %.2f (judge store price, v860) ='
          ' %.1f cyc/query' % (P_STORE, 128 * P_STORE))
    for tag, m, d in (('c4', 25757, 6.75), ('c5', 5148, 1.95)):
        mq = m / float(B)
        net = d * 1e-6 * F / mq
        print('  %s: %.2f us = %.1f cyc/query net => the replacement (2 Duplicate'
              ' + 2 Cast + 2 DMA + 4 barriers, 64 lanes each) costs %.1f,'
              ' i.e. %.0f%% given back'
              % (tag, d, net, 128 * P_STORE - net,
                 100 * (128 * P_STORE - net) / (128 * P_STORE)))
    print('  the v2020 prediction used 24-35 cyc/store (qianyu cloud,'
          ' DECOMP_1124): 128x24 = 3072 cyc/query = 1099 us on c4')
    print('  -> impossible: the whole c4 wall clock is 443 us. The prediction'
          ' was 65x too big.')


def plans(r4, r5):
    print('=' * 100)
    print('REDESIGN DELTAS  (calibrated cyc/query; negative = faster)')
    o4 = r4['out']
    print('--- c4: base %.1f cyc/q = %.3f us, target 150us = %.0f cyc/q'
          % (r4['per_q'], r4['c']['t_us'], 150e-6 * F / r4['g']['nq']))
    A = [
        ('P1 2D query x point tiling of d2 (8q x 256p = 2048 lane)',
         -o4['S5 d2 chain (5 ops)'][0] + 5 * pvec_lat(2048) / 8.0 * r4['k_l'],
         -o4['S5 d2 chain (5 ops)'][1] + 5 * pvec_thru(2048) / 8.0 * r4['k_t']),
        ('P2 sort: drop dead saturation branch + hoist 9 run heads',
         -o4['S5 hits loop (sort)'][0] * 0.45, -o4['S5 hits loop (sort)'][1] * 0.45),
        ('P3 out0: 16-row mask build + one 8 KB DMA', 
         -(o4['S6 out0 row build'][0] - 25) - (o4['S6 out0 DMA 512B'][0] - 25),
         -(o4['S6 out0 row build'][1] - 25) - (o4['S6 out0 DMA 512B'][1] - 25)),
        ('P4 row32: Cast only, 8 rows per block',
         -(o4['S5 row32 Dup+Cast'][0] - 25), -(o4['S5 row32 Dup+Cast'][1] - 25)),
        ('P5 out1 DMA: 4-deep ring, defer the WAR wait',
         -(o4['S5 out1 DMA 512B'][0] - 25), -(o4['S5 out1 DMA 512B'][1] - 25)),
        ('P6 barriers: drop the per-query PIPE_ALL pair',
         -16.0, -16.0),
    ]
    for n, dl, dt in A:
        print('   %-56s %8.1f %8.1f' % (n, dl, dt))
    for tag, k in (('LAT', 0), ('THRU', 1)):
        s = r4['per_q'] + sum(x[1 + k] for x in A)
        t = s * r4['upc']
        print('   c4 plan A (%s reading) = %.1f cyc/q = %.1f us (%.2fx)'
              ' score %.2f -> %.2f  (+%.2f /8 = +%.2f avg)'
              % (tag, s, t, r4['c']['t_us'] / t,
                 score(r4['c']['t_us'], r4['c']['tb_us']),
                 score(t, r4['c']['tb_us']),
                 score(t, r4['c']['tb_us']) - score(r4['c']['t_us'],
                                                   r4['c']['tb_us']),
                 (score(t, r4['c']['tb_us']) - score(r4['c']['t_us'],
                                                    r4['c']['tb_us'])) / 8.0))
    # ---- plan B: grid re-tune (C 1024 -> 1764, al 256 -> 144) --------------
    print('--- c4 plan B = plan A + grid re-tune (C=1764 => 12 pts/cell,'
          ' al=144) + 2-phase hist reduce + vector prefix')
    al_b = 144
    Bp = [('P7 CompareScalar al 256->144',
           -o4['S5 CompareScalar'][0] * (1 - al_b / 256.0),
           -o4['S5 CompareScalar'][1] * (1 - al_b / 256.0)),
          ('P8 GatherMask al 256->144',
           -o4['S5 GatherMask'][0] * (1 - al_b / 256.0),
           -o4['S5 GatherMask'][1] * (1 - al_b / 256.0)),
          ('P9 2-phase hist reduce (41 rows -> 2)',
           -(o4['S3 hist reduce DMA'][0] - 10), -(o4['S3 hist reduce DMA'][1] - 10)),
          ('P10 vector prefix (O(C) scalar -> 240 ops)',
           -(o4['S3 prefix (scalar, O(C))'][0] - 40),
           -(o4['S3 prefix (scalar, O(C))'][1] - 40)),
          ('P11 +C growth cost (hist/scatter/scan/pool)',
           +40.0, +40.0)]
    for n, dl, dt in Bp:
        print('   %-56s %8.1f %8.1f' % (n, dl, dt))
    for tag, k in (('LAT', 0), ('THRU', 1)):
        s = r4['per_q'] + sum(x[1 + k] for x in A) + sum(x[1 + k] for x in Bp)
        t = s * r4['upc']
        print('   c4 plan B (%s reading) = %.1f cyc/q = %.1f us (%.2fx)'
              ' score %.2f' % (tag, s, t, r4['c']['t_us'] / t,
                               score(t, r4['c']['tb_us'])))
    # ---- c5 ---------------------------------------------------------------
    o5 = r5['out']
    print('--- c5: base %.1f cyc/q = %.3f us, target 100us = %.0f cyc/q'
          % (r5['per_q'], r5['c']['t_us'], 100e-6 * F / r5['g']['nq']))
    al5 = 704
    C5p = [
        ('Q1 grid re-tune: C 1000->2744 (G 10->14), al 1728->704',
         -(o5['S5 CompareScalar'][1] - o5['S5 CompareScalar'][1] * al5 / 1728.0)
         - (o5['S5 GatherMask'][1] - o5['S5 GatherMask'][1] * al5 / 1728.0),
         0),
        ('Q2 2-phase hist reduce', -(o5['S3 hist reduce DMA'][1] - 15), 0),
        ('Q3 vector prefix + vector bbox', -(o5['S3 prefix (scalar, O(C))'][1] - 60)
         - (o5['S1 bbox (scalar scan)'][1] - 12), 0),
        ('Q4 sort: dead-branch drop + run-head hoist',
         -o5['S5 hits loop (sort)'][1] * 0.45, 0),
        ('Q5 out0 16-row batch + row32 Cast only',
         -(o5['S6 out0 row build'][1] - 45) - (o5['S6 out0 DMA 512B'][1] - 25)
         - (o5['S5 row32 Dup+Cast'][1] - 40), 0),
        ('Q6 rolling 27-tile pool (reuse 18/27 across cells)',
         -o5['S5 per-cell pool DMA issue'][1] * 0.66, 0),
        ('Q7 2D tiling of the 8-op 3D chain (T=2, 1408 lane)',
         -o5['S5 d2 chain (8 ops)'][1] + 8 * pvec_lat(1408) / 2.0 * r5['k_t'], 0),
        ('Q8 +grid growth cost (tables/prefix/scan)', +90.0, 0),
    ]
    for n, dl, dt in C5p:
        print('   %-56s %8.1f' % (n, dl))
    s5 = r5['per_q'] + sum(x[1] for x in C5p)
    t5 = s5 * r5['upc']
    print('   c5 plan = %.1f cyc/q = %.1f us (%.2fx) score %.2f -> %.2f'
          '  (+%.2f /8 = +%.2f avg)'
          % (s5, t5, r5['c']['t_us'] / t5,
             score(r5['c']['t_us'], r5['c']['tb_us']), score(t5, r5['c']['tb_us']),
             score(t5, r5['c']['tb_us']) - score(r5['c']['t_us'],
                                                r5['c']['tb_us']),
             (score(t5, r5['c']['tb_us']) - score(r5['c']['t_us'],
                                                 r5['c']['tb_us'])) / 8.0))
if __name__ == '__main__':
    r4 = report(CASES[0])
    r5 = report(CASES[1])
    print()
    delta()
    plans(r4, r5)
