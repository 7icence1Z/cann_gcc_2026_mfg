# -*- coding: utf-8 -*-
"""临时诊断：哪些 (n,m,half,seed) 组合能让 CSR 向量臂在本地不崩。"""
import importlib.util, io, os, subprocess, sys
sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec); spec.loader.exec_module(ab)
OUTD = os.path.join(HERE, '_v2161')
ab.CASE = os.path.join(OUTD, '_case_sweep.txt')

COMBOS = [
    ('n16k_m2k_h400', 16384, 2048, 6.0, 400),
    ('n16k_m2k_h100', 16384, 2048, 20.0, 100),
    ('n16k_m8k_h400', 16384, 8192, 6.0, 400),
    ('n32k_m2k_h400', 32768, 2048, 6.0, 400),
]
for tag in ('D',):
    pass
exeD = os.path.join(OUTD, '_v2136-c2-thin-unlock_D.exe')
exeA = os.path.join(OUTD, '_v2161-c4-vecfold_A.exe')
for (nm, n, m, r, half) in COMBOS:
    _x, c = ab.case_of(nm, n, m, 2, 64, r, ign=False, dtype='f32', seed=1, same=False, half=half)
    for tag, exe in (('D', exeD), ('A', exeA)):
        o = os.path.join(OUTD, 'sweep.%s.%s.txt' % (nm, tag))
        raw, err = ab.run(exe, c, o, bn=40)
        st = ab.parse_stat(err or '')
        mm = [l for l in (err or '').split('\n') if 'CSRHIT' in l]
        print('%-14s %s  %s  len=%s  %s' % (nm, tag, 'OK' if raw is not None else 'CRASH',
                                            len(raw) if raw else '-', mm[-1] if mm else ''))
        sys.stdout.flush()
