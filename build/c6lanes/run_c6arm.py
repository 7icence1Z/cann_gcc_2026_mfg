# -*- coding: utf-8 -*-
"""run_c6arm.py —— reuse the already-built `_v2571-yub_c6arm.exe` (built by
build/c6ub/run_arm_census.py), re-run the c6 shapes and print the FULL stderr
counter lines (SORT / ARMQC / ARMNQ / BID / STAT / ST2).

Read-only on ops/. Writes only under build/c6lanes/_out.
"""
import os
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402

ab = RS.ab
OUTD = os.path.join(HERE, '_out')
os.makedirs(OUTD, exist_ok=True)
RS.OUTD = OUTD

EXE = os.path.join(ROOT, 'build', 'c6ub', '_out', '_v2571-yub_c6arm.exe')

# name, n, m, d, k, r
CASES = [
    ('n4096-k17', 4096, 15232, 2, 17, 6.0),
    ('n4096-k32', 4096, 15232, 2, 32, 6.0),
    ('n5184-k17', 5184, 15232, 2, 17, 6.0),
    ('n6000-k30', 6000, 15232, 2, 30, 6.0),
    ('n1960-k32', 1960, 15232, 2, 32, 6.0),
    ('n1960-k17', 1960, 15232, 2, 17, 6.0),
]

KEEP = ('LANE ', 'GLANES', 'ALIGN', 'ARMQC', 'ARMNQ', 'SORT', 'STAT', 'ST2', 'ST3',
        'CSR', 'SPOK', 'QSUM')


def main():
    assert os.path.exists(EXE), EXE
    sel = sys.argv[1:]
    for name, n, m, d, k, r in CASES:
        if sel and name not in sel:
            continue
        case = ab.case_of(name, n, m, d, k, r, ign=False, dtype='f32',
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                          nohit=False, same=False, bx=1, by=1, half=400)
        c = case[1]
        out = os.path.join(OUTD, '%s_b40_c6arm.txt' % name)
        raw, err = ab.run(EXE, c, out, 40)
        print('=' * 112)
        print('[%s] n=%d m=%d D=%d k=%d r=%.1f' % (name, n, m, d, k, r))
        if raw is None:
            print('CRASH', (err or '')[-400:])
            continue
        ok, msg, det = RS.cmp_gold(raw, c)
        print('res=%s  %s' % ('PASS' if ok else 'FAIL', msg))
        for ln in (err or '').split('\n'):
            if ln.startswith(KEEP):
                print('  ' + ln)


if __name__ == '__main__':
    main()
