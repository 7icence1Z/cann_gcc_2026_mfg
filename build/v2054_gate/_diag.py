# -*- coding: utf-8 -*-
"""一次性诊断：把 PAR/NEW/PROBE 三份 T 列的 STAT 全打出来，定位 Δvec 不等于核数的原因。"""
import importlib.util
import os
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
spec = importlib.util.spec_from_file_location(
    'ab2dt', os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
OUT = os.path.join(HERE, '_mech')
ab.CASE = os.path.join(OUT, '_case_diag.txt')


def mkcase(n, m, d, k, r, dt, half, px, py, name):
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    rng = ab.np.random.default_rng(seed)
    gx = ab.cloud(rng, n, d, half)
    gy = ab.cloud(rng, m, d, half)
    return ab.REF._mk_case(gx, gy, r, k, px, py, ignore_same=False, dtype=dt)


KEYS = ('vec', 'dc', 'get', 'set', 'bar', 'cmp', 'gmsk')
for nm, n, m, d, k, dt, px, py in (
        ('f16-d2', 448, 30, 2, 32, 'f16', [0, 224, 448], [0, 15, 30]),
        ('f16-d3', 448, 75, 3, 32, 'f16', [0, 448], [0, 38, 75])):
    c = mkcase(n, m, d, k, 100.0, dt, 4, px, py, nm)
    for bn in (20, 40):
        print('%s bn=%d  (m=%d)' % (nm, bn, m))
        for tag in ('par', 'new', 'probe', 'enter'):
            o = os.path.join(OUT, '_diag_%s_%d_%s.txt' % (nm, bn, tag))
            raw, err = ab.run(os.path.join(OUT, '_%s_T.exe' % tag), c, o, bn)
            st = ab.parse_stat(err)
            print('   %-6s ' % tag + '  '.join('%s=%s' % (k, st.get(k, '-')) for k in KEYS))
