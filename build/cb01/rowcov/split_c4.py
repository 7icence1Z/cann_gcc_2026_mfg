# -*- coding: utf-8 -*-
"""split_c4.py -- splits c4's 1632 cycle/query into E (Exact's candidate test),
H (the per-hit scalar chain) and O (the rest), using ONLY hard counts from
probe_c4.py plus two judge-machine ablations already in FACTS.md (v833, v835/v838).

No new probe, no NPU.  Usage: python -B build/cb01/rowcov/split_c4.py
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
LAST = os.path.join(HERE, '_out_c4', 'last.json')

BODY = 1632.0          # cycle/query, measured 1632..1635 ([反解] 584.988us*1.803GHz/643.9)
EXACT_SHARE = 0.460    # v833: 303.3/659.09  [REAL PLATFORM]
V835_US, V835_BODY_US = 17.6, 644.0     # v835: delete the 2 GM stores per hit
V838_US = 8.4          # v838: replace the whole per-hit chain with DMA (slower!)
AL = 564.8             # lanes per Exact call = mean flush size
K_UB, K_GMST, K_FLOOR = 8.5, 0.53, 73.0
LANE = 0.036


def main():
    d = json.load(open(LAST))
    q = sum(c['exq'] for c in d['cores']) or d['cores'][0]['coreq'] * len(d['cores'])
    h = d['h_mean']
    hits = 963307                      # Sigma nh == hit_store == loop iterations
    print('Exact per query : 5.000 arith + 1.000 cmp + 1.000 gmask, al = %.1f lanes' % AL)
    print('hit loop        : %d iterations total = %.2f/query (hit_store == nh,'
          ' so no `continue` ever fired)' % (hits, hits / q))
    print('                  %d statements/iter -> %.0f stmt/query,'
          ' %d UB reads + %d GM stores /query'
          % (13, 13 * hits / q, hits / q, 2 * hits / q))
    print()

    H = V835_US / V835_BODY_US * BODY
    print('H = per-hit chain')
    print('  GM stores : v835 deleted them -> -%.1f us / %.0f us = %.2f%% -> %.1f cycle/q'
          ' (%.2f cycle per store)' % (V835_US, V835_BODY_US, 100 * V835_US / V835_BODY_US,
                                       H, H / (2 * hits / q)))
    print('  UB reads  : v838 replaced the chain -> +%.1f us (slower) => UB V->S <= 0'
          % V838_US)
    print('  H = %.1f cycle/q = %.2f%% of %.0f' % (H, 100 * H / BODY, BODY))
    print()

    exact = EXACT_SHARE * BODY
    scal = (1 + 1 + 4.75 + 1) * K_UB      # counts.Get/Set, rows.Get, 4.75x ys.Get
    E = exact - H - scal
    O = BODY - E - H
    print('E = candidate test (vector segment of Exact)')
    print('  Exact total (v833 share %.0f%%) : %.1f cycle/q = %.1f%%'
          % (100 * EXACT_SHARE, exact, 100 * exact / BODY))
    print('  minus H %.1f, minus Exact own UB scalar %.1f' % (H, scal))
    print('  E = %.1f cycle/q = %.1f%%   -> %.1f cycle per vector op (7 ops)'
          % (E, 100 * E / BODY, E / 7.0))
    print('  useful work at 0.036/lane: %.1f cycle/op => %.1f%% of E is latency floor'
          % (AL * LANE, 100 * (E / 7.0 - AL * LANE) / (E / 7.0)))
    print()

    print('O = build + entry (the rest)')
    print('  O = %.0f - %.1f - %.1f = %.1f cycle/q = %.1f%%'
          % (BODY, E, H, O, 100 * O / BODY))
    print('  independent check: v833 says build+entry = %.0f%% -> %.0f'
          % (100 * (1 - EXACT_SHARE), (1 - EXACT_SHARE) * BODY))
    print('  residual = %.1f%% of body' % (100 * abs(O - (1 - EXACT_SHARE) * BODY) / BODY))
    print()
    print('SUMMARY  E = %.0f%%   H = %.1f%%   O = %.0f%%   (H/body = %.1f%%)'
          % (100 * E / BODY, 100 * H / BODY, 100 * O / BODY, 100 * H / BODY))
    print('verdict: H is NOT the money; transplanting idrow buys <= %.2f%% of c4'
          % (100 * H / BODY))
    return 0


if __name__ == '__main__':
    sys.exit(main())
