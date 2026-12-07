# -*- coding: utf-8 -*-
"""用 test_v1972.py 的**确切 seed** 重放 c7 / c8，看 rc 与完整 stderr。"""
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, r'build/research/2dtile')
import ab2dt as ab  # noqa: E402

OUTD = r'build/v1972_us4/_out'
CASE = os.path.join(OUTD, '_probe_case.txt')


def seed_of(name):
    return 1000 + sum((i + 1) * ord(ch) for i, ch in enumerate(name)) % 1000


def probe(name, n, m, dd, k, r, dt, ign, bx, by, half, same, bn, ooff=0):
    sd = seed_of(name)
    _nm, c = ab.case_of(name, n, m, dd, k, r, ign=ign, dtype=dt, seed=sd,
                        same=same, bx=bx, by=by, half=half)
    ab.REF.dump_case(c, CASE)
    print('=' * 78)
    print('%s  seed=%d  N=%d M=%d D=%d K=%d bx=%d by=%d bn=%d' % (name, sd, n, m, dd, k, bx, by, bn))
    for tag, arm in (('A', 0), ('B', 1)):
        exe = os.path.join(OUTD, '_%s.exe' % tag)
        p = subprocess.run([exe, CASE, os.path.join(OUTD, '_probe_%s.txt' % tag),
                            str(arm), str(bn), str(ooff), '0'],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        lines = (p.stderr or '').strip().split('\n')
        print('  列 %s rc=%d  stderr: %s' % (tag, p.returncode, ' | '.join(lines[:6])))
        a = os.path.join(OUTD, '_probe_%s.txt' % tag)
        if os.path.isfile(a):
            print('      out md5 %s' % __import__('hashlib').md5(io.open(a, 'rb').read()).hexdigest()[:16])


if __name__ == '__main__':
    probe('c7-f16-d3-n1024-k32', 1024, 75, 3, 32, 6.0, 'f16', False, 1, 1, 400, False, 20)
    probe('c8-f16-d2-bx1-by4-k24', 1024, 300, 2, 24, 6.0, 'f16', False, 1, 4, 400, False, 20)
