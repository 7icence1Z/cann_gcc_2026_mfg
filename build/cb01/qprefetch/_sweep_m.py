# -*- coding: utf-8 -*-
"""扫 m：cells 臂到底在哪些 m 上真进。指纹 = stderr 的 STAT/ST2（臂内 40 格全点扫描 ⇒ dc/bar 暴涨）。"""
import importlib.util
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
OUTD = os.path.join(HERE, '_win')
spec = importlib.util.spec_from_file_location('ab2dt', os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_sweep_%d.txt' % os.getpid())

EXE = os.path.join(OUTD, '_A.exe')
n, k, r = 40960, 8, 6.0
print('%-8s %-9s %-10s %-8s %-8s %-8s' % ('m', 'armWorth', 'dc', 'get', 'gath', 'bar'))
for m in (2048, 2049, 2560, 3072, 4096, 5120, 6144, 8192):
    worth = n * (0.156 - 6.0 / 128.0) - 1400.0 - n * 128.0 / m
    _nm, cs = ab.case_of('sweep-m%d' % m, n, m, 2, k, r, ign=False, dtype='f32', seed=11,
                         same=False, half=400)
    o = os.path.join(OUTD, 'sweep.m%d.txt' % m)
    rr, err = ab.run(EXE, cs, o, 1)
    st = ab.parse_stat(err or '')
    print('%-8d %+9.0f dc=%-9d get=%-9d gath=%-6d bar=%-8d %s'
          % (m, worth, st.get('dc', -1), st.get('get', -1), st.get('gath', -1), st.get('bar', -1),
             '' if rr is not None else 'RUN-FAIL'))
