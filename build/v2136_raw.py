# -*- coding: utf-8 -*-
"""raw stderr 样本：看 bn=40 下到底有哪些 trace 行（不猜，直接看）。"""
import importlib.util
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('ab2dt', os.path.join(HERE, 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
spec2 = importlib.util.spec_from_file_location('v2136_verify', os.path.join(HERE, 'v2136_verify.py'))
V = importlib.util.module_from_spec(spec2)
spec2.loader.exec_module(V)
ab.CASE = os.path.join(V.OUTD, '_trace_case.txt')

SEG = {c[0]: c for c in V.SEG}
NAME = sys.argv[1]
BN = int(sys.argv[2]) if len(sys.argv) > 2 else 1
name, n, m, k, r, half, px, py, ign, same = SEG[NAME]
c = V.mk_case(name, n, m, 2, k, r, ign, same, half, px, py)
exe = V.compose('T', V.KERNEL_B, True, True, False, trace=True)
out = os.path.join(V.OUTD, '%s.raw.txt' % NAME)
r, err = ab.run(exe, c, out, BN, 0, 1, 0)
lines = [l for l in err.split('\n') if l.strip()]
print('stderr 行数 =', len(lines))
for l in lines[:40]:
    print(l[:200])
