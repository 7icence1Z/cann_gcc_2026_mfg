# -*- coding: utf-8 -*-
# 临时：跑一个用例并把 CORE 行（本 dump 版里 = basv / 桶容量）与 NQSUM 打出来
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
try:
    sys.stdout.reconfigure(errors='replace')
except Exception:
    pass

_sp = importlib.util.spec_from_file_location('v1830_ab', os.path.join(HERE, 'v1830_ab.py'))
ab = importlib.util.module_from_spec(_sp)
_sp.loader.exec_module(ab)

bn = int(sys.argv[1]) if len(sys.argv) > 1 else 1
N = int(sys.argv[2]) if len(sys.argv) > 2 else 300
ab.make_drv2()
exe = ab.compose('dump', ab.PKG, False, True)
_nm, case = ab.AB.case_of('dump', N, 40, 2, 4, 2.0, ign=False, seed=7, half=8)
_r, e = ab.AB.run(exe, case, os.path.join(ab.OUTD, '_dump.txt'), bn=bn)
rows = [t.split() for t in e.split('\n') if t.startswith('CORE ')]
print('n=%d bn=%d  核数=%d' % (N, bn, len(rows)))
print('%-4s %-8s %-8s' % ('b', 'basv', 'cap'))
tot = 0
for r in rows:
    b = int(r[1])
    if b > 25:
        break
    print('%-4d %-8s %-8s' % (b, r[2], r[3]))
    if b < 24:
        tot += int(r[3])
print('Σcap = %d   （n=%d）' % (tot, N))
