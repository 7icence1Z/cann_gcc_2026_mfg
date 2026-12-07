# -*- coding: utf-8 -*-
"""单独重放一个用例，看原始 stderr（诊断用，不属于门禁）。"""
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, r'build/research/2dtile')
import ab2dt as ab  # noqa: E402

OUTD = r'build/v1972_us4/_out'
CASE = os.path.join(OUTD, '_probe_case.txt')

name, n, m, dd, k, r = 'c7-probe', 1024, 75, 3, 32, 6.0
_nm, c = ab.case_of(name, n, m, dd, k, r, ign=False, dtype='f16', seed=1234,
                    same=False, bx=1, by=1, half=400)
ab.REF.dump_case(c, CASE)

for tag in ('A', 'B'):
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    for bn in (20,):
        p = subprocess.run([exe, CASE, os.path.join(OUTD, '_probe_%s.txt' % tag),
                            '1' if tag == 'B' else '0', str(bn), '0', '0'],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        print('=' * 70)
        print('列 %s bn=%d  rc=%d' % (tag, bn, p.returncode))
        print('-- stdout --')
        print((p.stdout or '')[:2000])
        print('-- stderr (末 40 行) --')
        lines = (p.stderr or '').strip().split('\n')
        print('\n'.join(lines[-40:]))
