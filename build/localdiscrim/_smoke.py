# -*- coding: utf-8 -*-
"""Smoke: can hostsim --io-case run v260 / v261 at bn=1 and bn=40?"""
import os
import sys
import subprocess
import numpy as np

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='backslashreplace')
    sys.stderr.reconfigure(encoding='utf-8', errors='backslashreplace')
except Exception:
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import radius_ref as R

OUT = os.path.join(ROOT, 'build', 'localdiscrim', 'out')
os.makedirs(OUT, exist_ok=True)

x = np.array([[i % 4, i // 4] for i in range(12)], np.float32)
y = np.array([[i % 4, (i // 4) % 3] for i in range(20)], np.float32)
case = R.CASE(x=x, y=y, r=1.5, k=8, ptr_x=np.array([0, 4, 8, 12]),
              ptr_y=np.array([0, 7, 13, 20]), ignore_same=False, dtype='f32')
cp = os.path.join(OUT, 'smoke_case.txt')
R.dump_case(case, cp)
print('case ->', cp)

for pkg in ('v260-q2ref', 'v261-bandedge'):
    kpath = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    for bn in (1, 40):
        op = os.path.join(OUT, 'smoke_%s_bn%d.txt' % (pkg, bn))
        cmd = [sys.executable, os.path.join(ROOT, 'tools', 'radius_hostsim.py'),
               '--io-case', cp, '--io-out', op, '--io-bn', str(bn), '--kernel', kpath]
        p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
        print('---', pkg, 'bn=%d rc=%d' % (bn, p.returncode))
        if p.stdout.strip():
            print('stdout:', p.stdout.strip()[:500])
        if p.stderr.strip():
            print('stderr:', p.stderr.strip()[:800])
        if os.path.exists(op):
            o = R.load_out(op)
            print('first 2 queries row0:', o[0][:16].tolist())
            print('first 2 queries row1:', o[1][:16].tolist())
