# -*- coding: utf-8 -*-
"""Occupancy bound applied to the whole 88-shot ledger (no shots fired).

Bound (premises: same input, same E, same fixed slot layout, both sides write each
query's hits contiguously from the block head, row0 = global query index, empty = -1):

    matched  = A + B,  A = #row0 equal,  B = #row1 equal
    A        = E - SUM|h_i - g_i|
    B <= E                    =>  A >= 2*precision*E - E   =>  D/E >= 1 - 2*precision
    row1 equal => same occupancy => B <= A
                              =>  A >= precision*E       =>  D/E >= 1 - precision

D = E - A = SUM|h_i - g_i| = number of slots whose occupancy differs.
Both bounds are reported; the first is the conservative one (the doc's), the second
is valid whenever a slot's row1 can only match when both sides agree that it is filled.
"""
import io
import re

LEDGER = 'build/shotlog.tsv'


def load():
    rows = []
    with io.open(LEDGER, encoding='utf-8', newline='') as f:
        for line in f:
            t = line.rstrip('\n').split('\t')
            if len(t) < 6 or not re.match(r'^\d{4}-', t[0]):
                continue
            rows.append(t)
    return rows


def prec(cell):
    m = re.search(r'prec=([0-9.]+)', cell)
    return float(m.group(1)) if m else None


def main():
    rows = load()
    scored = []
    for t in rows:
        p = prec(t[4])
        if p is None:
            continue
        scored.append((p, t[0], t[1], t[5]))
    print('rows with a case2 precision: %d / %d' % (len(scored), len(rows)))
    print()
    print('%-28s %-8s %-9s %-9s %s' % ('variant', 'p', 'D/E>=1-2p', 'D/E>=1-p', 'verdict'))
    for p, ts, var, note in sorted(scored, reverse=True):
        lo, hi = 1 - 2 * p, 1 - p
        if p >= 0.5:
            v = 'vacuous (p>=0.5)'
            lo = hi = 0.0
        elif hi >= 1.0:
            v = 'p<=0'
        else:
            v = 'occupancy differs in >=%.2f%% of slots' % (100 * lo)
        print('%-28s %-8.5f %-9.4f %-9.4f %s' % (var[:28], p, lo, hi, v))
    print()
    top = sorted(scored, reverse=True)[:6]
    print('top-6 case2 readings:')
    for p, ts, var, note in top:
        print('  %-28s %.5f  %s  %s' % (var[:28], p, ts, note))
    sub = [s for s in scored if s[0] < 0.5]
    print()
    print('shots below 0.5 where the conservative bound bites: %d' % len(sub))
    print('  forcing at least %.1f%% occupancy disagreement (median %.1f%%)'
          % (100 * min(1 - 2 * s[0] for s in sub),
             100 * sorted(1 - 2 * s[0] for s in sub)[len(sub) // 2]))
    print()
    print('v273 : p=%.5f -> D/E >= %.4f (weak) / >= %.4f (strong)'
          % (0.18125, 1 - 2 * 0.18125, 1 - 0.18125))
    print('v202 : p=%.5f -> D/E >= %.4f (weak) / >= %.4f (strong)'
          % (0.16875, 1 - 2 * 0.16875, 1 - 0.16875))


if __name__ == '__main__':
    main()
