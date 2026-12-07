# -*- coding: utf-8 -*-
# 临时：打印 dump 版的两列（g_ab_ok / g_ab_gate）—— 本版 dump = id1[b] 与 Sid[b]>>2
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

bn = int(sys.argv[1]) if len(sys.argv) > 1 else 40
N = int(sys.argv[2]) if len(sys.argv) > 2 else 300
ab.make_drv2()
exe = ab.compose('sd', ab.PKG, False, True)
_nm, case = ab.AB.case_of('sd', N, 40, 2, 4, 2.0, ign=False, seed=7, half=8)
_r, e = ab.AB.run(exe, case, os.path.join(ab.OUTD, '_sd.txt'), bn=bn)
f, g = [], []
for t in (e or '').split('\n'):
    if t.startswith('CORE '):
        p = t.split()
        f.append(int(p[2]))
        g.append(int(p[3]))
print('col1(id1)[0..40) :', f[:40])
print('col2(Sid>>2)[0..40):', g[:40])
print('col1 重复项:', sorted(set([x for x in f[:40] if f[:40].count(x) > 1])))
print('col2 重复项:', sorted(set([x for x in g[:40] if g[:40].count(x) > 1])))
