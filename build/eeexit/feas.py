# -*- coding: utf-8 -*-
"""build/eeexit/feas.py — per-cell tbest-compatibility ranges.

Ceiling: 392 GB/s HBM (910B4 official), f = 1.803 GHz, 73 cycle per vector op
(OPLAW 2.1 floor), t0(B) = 3.466 + 0.0812*B us (our own prologue, v579/v578/v623).

Two floors per cell:
  F_abs = t0(B) + out/BW                      <- irreducible for ANY implementation
                                                (prologue + the int64 output matrix)
  F_cur = F_abs + read + perq                 <- the CURRENT per-query O(n) family
             read = B*n*D*4/BW   (every core rescans all n points)
             perq = (m/B)*n_op*73/f
"""
import sys

sys.stdout.reconfigure(encoding='utf-8')

BW = 392e9
F = 1.803e9
CYC = 73.0
T0A, T0B = 3.466, 0.0812

TBEST = {'c1': 5.130, 'c2': 4.527, 'c3': 32.367, 'c4': 85.356,
         'c5': 67.390, 'c6': 38.860, 'c7': 5.197, 'c8': 4.660}

# cell: (k, D, B_c, m, n_lo, n_hi, n_op, m_provenance)
CELL = {
    'c1': (32, 3, 20,    75,    1,  8191, 7, 'Q=0 ruler ctrl'),
    'c2': (32, 2, 20,    20,    1,  8191, 7, 'Q=0 ruler ctrl'),
    'c3': (64, 2, 40,  1792, 16384, 24575, 7, 'm-ruler'),
    'c4': (64, 2, 40, 22272, 16384, 24575, 7, 'm-ruler'),
    'c5': (64, 3, 40,  5376, 57344, 65535, 7, 'm-ruler'),
    'c6': (16, 2, 40, 43264,  4097,  8191, 7, 'm-ruler'),
    'c7': (32, 3, 20,    75,    1,  8191, 7, 'Q=0 ruler ctrl'),
    'c8': (32, 2, 20,    20,    1,  8191, 7, 'Q=0 ruler ctrl'),
}


def floor(k, D, B, m, n, n_op):
    h = (T0A + T0B * B) * 1e-6                       # s
    w = m * k * 16.0 / BW                            # output write
    r = B * n * D * 4.0 / BW                         # full-n rescan by every core
    c = (m / float(B)) * n_op * CYC / F              # per-query vector ops
    return (h + w), (h + w + r + c), w, r, c, h


def m_max(k, D, B, n, n_op, per_query, tb):
    """largest m with floor <= tbest (bisection). 0.0 if even m->0 fails."""
    f_abs0, f_cur0, _, _, _, _ = floor(k, D, B, 1e-9, n, n_op)
    if (f_cur0 if per_query else f_abs0) * 1e6 > tb:
        return 0.0
    lo, hi = 1e-9, 5.0e6
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        f_abs, f_cur, _, _, _, _ = floor(k, D, B, mid, n, n_op)
        v = f_cur if per_query else f_abs
        if v * 1e6 <= tb:
            lo = mid
        else:
            hi = mid
    return lo


print('=' * 128)
print('PER-CELL FLOORS   (BW=392 GB/s, f=1.803 GHz, 73 cyc/op, n_op=7, prologue t0(B))')
print('=' * 128)
hdr = ('cell %4s %3s %3s %7s %7s | %7s %7s %7s %7s | %8s %8s | %7s %7s' %
       ('k', 'D', 'B', 'm', 'n(mid)', 'out_us', 'read_us', 'perq_us', 'F_cur',
        'F_cur/tb', 'F_abs/tb', 'tb', 'measured'))
print(hdr)
print('-' * 128)
MEAS = {'c1': 8.850, 'c2': 7.240, 'c3': 69.754, 'c4': 584.988,
        'c5': 266.638, 'c6': 385.774, 'c7': 8.983, 'c8': 7.297}
for cell in ['c1', 'c2', 'c3', 'c4', 'c5', 'c6', 'c7', 'c8']:
    k, D, B, m, nlo, nhi, n_op, prov = CELL[cell]
    n = 0.5 * (nlo + nhi)
    f_abs, f_cur, w, r, c, h = floor(k, D, B, m, n, n_op)
    tb = TBEST[cell]
    print('%-4s %4d %3d %3d %7d %7.0f | %7.2f %7.2f %7.1f %7.1f | %7.2fx %7.2fx | %7.2f %7.2f' % (
        cell, k, D, B, m, n, w * 1e6, r * 1e6, c * 1e6, f_cur * 1e6,
        f_cur * 1e6 / tb, f_abs * 1e6 / tb, tb, MEAS[cell]))

print('')
print('=' * 128)
print('INVERTED: max m compatible with tbest  (n at bin midpoint)')
print('=' * 128)
print('%-4s %7s | %10s %10s | %10s %10s | verdict (current family)' %
      ('cell', 'm(known)', 'M*_cur', 'M*_abs', 'm/M*_cur', 'm/M*_abs'))
print('-' * 128)
for cell in ['c1', 'c2', 'c3', 'c4', 'c5', 'c6', 'c7', 'c8']:
    k, D, B, m, nlo, nhi, n_op, prov = CELL[cell]
    n = 0.5 * (nlo + nhi)
    tb = TBEST[cell]
    mc = m_max(k, D, B, n, n_op, True, tb)
    ma = m_max(k, D, B, n, n_op, False, tb)
    v_cur = 'FEASIBLE %.2fx margin' % (mc / m) if m <= mc else (
        'INFEASIBLE (floor>tbest even at m->0)' if mc <= 0 else 'INFEASIBLE %.2fx' % (m / mc))
    v_abs = 'ok' if m <= ma else (
        'INFEASIBLE(abs) launch-bound' if ma <= 0 else 'INFEASIBLE(abs) %.2fx' % (m / ma))
    print('%-4s %7d | %10.0f %10.0f | %10s %10s | %s / %s' % (
        cell, m, mc, ma, ('%.2f' % (m / mc)) if mc > 0 else 'inf',
        ('%.2f' % (m / ma)) if ma > 0 else 'inf', v_cur, v_abs))

print('')
print('=' * 128)
print('us-CELL LAUNCH BOUND: tbest vs our own prologue t0(B)')
print('=' * 128)
for cell in ('c1', 'c2', 'c7', 'c8'):
    k, D, B, m, nlo, nhi, n_op, prov = CELL[cell]
    t0 = (T0A + T0B * B)
    tb = TBEST[cell]
    print('  %-3s t0(20) = %.3f us | tbest = %.3f us | headroom for ALL work = %+.3f us (%.0f%% of tbest)' % (
        cell, t0, tb, tb - t0, 100 * (tb - t0) / tb))
print('  => t0 is OUR prologue (v579/v578/v623), not the machine: others launch cheaper.')
print('  => these four cells are launch-bound, not math-bound; no (m,k,n) makes them fit.')
print('')
print('=' * 128)
print('c4 m-ruler CALIBRATION sensitivity (p = ns per serial 64-bit MAC on the JUDGE)')
print('=' * 128)
print('  Reading: dT = (m>>9) * 1000 * p   with the two-shot diff cancelling everything else.')
print('  Two independent absolutes disagree:')
print('    p = 2.333 ns (v534 DEVLAB calibration, different machine)')
print('        -> Q(c4)=43  => m(c4) in [22016, 22528),  Q(c6)=84 => m(c6) in [43008, 43520)')
print('    p forced so that m(c6) = 52028 (the FACTS/section-63.46.5 number)')
print('        -> Q(c6)=101.6 => p=1.922 ns  => Q(c4)=52.2 => m(c4) ~ 26726  (matches the OLD 25757 estimate)')
for p in (2.333, 1.922):
    print('    p=%.3f ns : m(c3)=%6d  m(c4)=%6d  m(c5)=%6d  m(c6)=%6d' % (
        p, 512 * 6.865 / (1000 * p / 1000), 512 * 100.241 / (1000 * p / 1000),
        512 * 23.007 / (1000 * p / 1000), 512 * 195.319 / (1000 * p / 1000)))
print('  => ONLY RATIOS BETWEEN CELLS ARE MACHINE-INDEPENDENT. The absolute m scale is not.')
print('     c4/c3 = %.1f, c6/c3 = %.1f, c5/c3 = %.1f  (dimensionless, calibration-free)' % (
    100.241 / 6.865, 195.319 / 6.865, 23.007 / 6.865))

k, D, B, m, n = 64, 2, 40, 22272, 20480
tb = TBEST['c4']
f_abs, f_cur, w, r, c, h = floor(k, D, B, m, n, 7)
print('  output write alone          : %7.2f us  (%.1f%% of tbest %0.3f)' % (w * 1e6, 100 * w * 1e6 / tb, tb))
print('  output BW implied by tbest  : %7.1f GB/s' % (m * k * 16 / (tb * 1e-6) / 1e9))
print('  prologue t0(40)             : %7.2f us' % (h * 1e6))
print('  full-n rescan (40 cores)    : %7.2f us' % (r * 1e6))
print('  per-query vector (7 ops)    : %7.2f us' % (c * 1e6))
print('  F_cur                       : %7.2f us = %.2fx tbest' % (f_cur * 1e6, f_cur * 1e6 / tb))
print('')
print('  budget for compute = tbest - t0 - out = %.2f us ; per-query family wants %.2f us' % (
    (tb - h * 1e6 - w * 1e6), (r + c) * 1e6))
print('  => over capacity by %.2fx' % ((r + c) * 1e6 / (tb - h * 1e6 - w * 1e6)))
print('')
print('  m needed to fit the per-query family : %d  (measured 22272 => ruler would need %.2fx error)' % (
    m_max(k, D, B, n, 7, True, tb), 22272 / m_max(k, D, B, n, 7, True, tb)))
print('  k needed (output term only, m fixed) : %.1f' % (
    (tb * 1e-6 - h - c - r) * BW / (m * 16.0)))
print('  n needed (rescan+perq, m/k fixed)    : %d  (v534 measured n in [16384,24576))' % (
    m_max(k, D, B, 1.0, 7, True, tb) * 0.0 + (tb * 1e-6 - h - w - c) * BW / (B * D * 4.0)))
print('')
print('  O(h) path: if per-query candidates = 64 (=k), lane-work = m*64 = %0.3e' % (m * 64.0))
print('    cycles = %.3e / 40 cores = %.1f us  => compute almost free' % (
    m * 64.0 * 0.035, m * 64.0 * 0.035 / 40 / F * 1e6))
print('    F_abs = %.2f us = %.2fx tbest  => COMPATIBLE if candidates are O(h)' % (
    f_abs * 1e6, f_abs * 1e6 / tb))
print('')
print('  c6 with m=52028 (FACTS) instead of 43264:')
for mm in (43264, 52028):
    fa, fc, ww, rr, cc, hh = floor(16, 2, 40, mm, 0.5 * (4097 + 8191), 7)
    print('    m=%6d : out %6.2f us  F_cur %7.2f us = %5.2fx tbest  (measured 385.774)' % (
        mm, ww * 1e6, fc * 1e6, fc * 1e6 / TBEST['c6']))
