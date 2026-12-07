# -*- coding: utf-8 -*-
"""ab_alm.py —— 同一驱动、同一形状，跑父包 / 子包的 ALM 行并逐字对照。"""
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
RS.OUTD = OUTD

EXES = [('parent', os.path.join(OUTD, '_v2571-yub_c6al.exe')),
        ('child', os.path.join(OUTD, '_v2586-c6lanes_c6al.exe'))]

CASES = [
    ('n4096-k32-r6', 4096, 15232, 2, 32, 6.0),
    ('n4096-k32-r1', 4096, 15232, 2, 32, 1.0),
    ('n5184-k17-r6', 5184, 15232, 2, 17, 6.0),
    ('n6000-k30-r6', 6000, 15232, 2, 30, 6.0),
]


def main():
    for name, n, m, d, k, r in CASES:
        case = ab.case_of(name, n, m, d, k, r, ign=False, dtype='f32',
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                          nohit=False, same=False, bx=1, by=1, half=400)
        c = case[1]
        print('=' * 100)
        print('[%s] n=%d m=%d k=%d r=%.1f' % (name, n, m, k, r))
        for tag, exe in EXES:
            assert os.path.exists(exe), exe
            out = os.path.join(OUTD, 'ab_%s_%s.txt' % (tag, name))
            raw, err = ab.run(exe, c, out, 40)
            if raw is None:
                print('  %-6s CRASH %s' % (tag, (err or '')[-200:]))
                continue
            ok, msg, det = RS.cmp_gold(raw, c)
            print('  %-6s res=%s' % (tag, 'PASS' if ok else 'FAIL'))
            for ln in (err or '').split('\n'):
                if ln.startswith(('ALM ', 'STAT ', 'SORT ')):
                    print('     ' + ln)


if __name__ == '__main__':
    main()
