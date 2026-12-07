# -*- coding: utf-8 -*-
"""c4-ign-k32 差异定位：bn=1 / bn=40 各跑一次，看差异落在哪些行、哪些槽位。"""
import importlib.util
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
spec = importlib.util.spec_from_file_location(
    'ab', os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
REF = ab.REF

name, n, m, d, k, r, dt, ign, same, half = ('c4-ign-k32', 6144, 6144, 2, 32, 0.12, 'f32', True, True, 400)
seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
_nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
cpath = os.path.join(HERE, '_d_case.txt')
REF.dump_case(c, cpath)
exp = REF.golden(c, {})
exe = os.path.join(HERE, '_test1978.exe')

for bn in (1, 5, 40):
    opath = os.path.join(HERE, '_d_out_%d.txt' % bn)
    p = subprocess.run([exe, cpath, opath, str(bn), '0', 'A', '0'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        print('bn=%d 驱动失败:' % bn, (p.stderr or '')[:400])
        continue
    got = REF.load_out(opath)
    bad = got != exp
    print('bn=%-3d 差异槽=%d / %d' % (bn, int(bad.sum()), bad.size))
    if bad.any():
        rows = sorted(set(int(i) // k for i in bad.nonzero()[1]))
        print('        涉及行数=%d  行号前 12 = %s' % (len(rows), rows[:12]))
        r0 = rows[0]
        cols = [int(j) for j in bad[0].nonzero()[0] if j // k == r0]
        print('        行 %d 的 o0 差异列 = %s' % (r0, cols[:40]))
        cols1 = [int(j) for j in bad[1].nonzero()[0] if j // k == r0]
        print('        行 %d 的 o1 差异列 = %s' % (r0, cols1[:40]))
        print('        exp 行 %d:' % r0, exp[0][r0 * k:(r0 + 1) * k].tolist()[:16])
        print('        got 行 %d:' % r0, got[0][r0 * k:(r0 + 1) * k].tolist()[:16])
        print('        exp 行 %d o1:' % r0, exp[1][r0 * k:(r0 + 1) * k].tolist()[:16])
        print('        got 行 %d o1:' % r0, got[1][r0 * k:(r0 + 1) * k].tolist()[:16])
        # 每核 q 窗口（m*bid/bn）
        for bn2 in (40,):
            per = [(m * b // bn2, m * (b + 1) // bn2) for b in range(bn2)]
            hit = [b for b, (q0, q1) in enumerate(per) if q0 <= r0 < q1]
            print('        bn=40 时行 %d 属于核 %s（窗口 %s）' % (r0, hit, [per[b] for b in hit]))
