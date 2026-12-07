# -*- coding: utf-8 -*-
"""v464 门禁加测：c3 形状（n=5800, m=1210, D=2, K=64, bn=40）上 攒批路 vs 标量链 逐字节对拍。
   本地只为语义：shim 的 DataCopyPad/S_MTE3 全为真语义实现，不构成性能证据。"""
import importlib.util
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
OUTD = os.path.join(HERE, 'research', '2dtile', '_suite')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

CASES = [
    ('c3like-d2-k64-dense', 5800, 1210, 2, 64, 100.0, 'f32'),
    ('c3like-d2-k64-sparse', 5800, 1210, 2, 64, 6.0, 'f32'),
    ('c3like-d3-k64-dense', 5800, 1210, 3, 64, 100.0, 'f32'),
    ('c4like-d2-k64-dense', 5800, 26000, 2, 64, 100.0, 'f32'),
]

ok = True
for (nm, n, m, d, k, r, dt) in CASES:
    case = ab.case_of(nm, n, m, d, k, r, dtype=dt, seed=7)
    cp = os.path.join(OUTD, '_c464_%s.txt' % nm)
    ab.REF.dump_case(case[1], cp)
    for bn in (40,):
        oa = os.path.join(OUTD, '_c464_%s_A.txt' % nm)
        ob = os.path.join(OUTD, '_c464_%s_B.txt' % nm)
        for exe, col, out in (('_v464-burstgrid_A.exe', 0, oa), ('_v464-burstgrid_B.exe', 1, ob)):
            p = subprocess.run([os.path.join(OUTD, exe), cp, out, str(col), str(bn), '0', '0', '0'],
                               capture_output=True, text=True, encoding='utf-8', errors='replace')
            tag = [l for l in (p.stderr or '').split('\n') if 'BURST' in l]
            if tag:
                print('   ', exe[:18], tag[0].strip())
        a = io.open(oa, 'rb').read()
        b = io.open(ob, 'rb').read()
        same = (a == b)
        ok = ok and same
        print('%-24s bn=%d  A=%s  B=%s  same=%s  bytes=%d' % (
            nm, bn, __import__('hashlib').md5(a).hexdigest()[:8],
            __import__('hashlib').md5(b).hexdigest()[:8], same, len(a)))
print('RESULT:', 'PASS' if ok else 'FAIL')
sys.exit(0 if ok else 1)
