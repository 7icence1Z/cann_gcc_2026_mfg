# -*- coding: utf-8 -*-
"""临时诊断：为什么 A/B/P 三列都与 `REF.golden` 不一致（三列彼此一致 ⇒ 先怀疑 oracle 口径）。"""
import importlib.util
import io
import os
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
spec = importlib.util.spec_from_file_location('ab2dt', os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(HERE, '_diag_case.txt')

name, n, m, d, k, r, dt, ign, same, bx, by, bn, half = (
    'c8like-192-40-d2-k16-f16', 192, 40, 2, 16, 6.0, 'f16', False, False, 1, 4, 20, 400)
seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
_nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, bx=bx, by=by, half=half)
print('case: x%s y%s k=%d r=%s dt=%s px=%s py=%s ign=%s' % (
    c.x.shape, c.y.shape, c.k, c.r, c.dtype, c.ptr_x, c.ptr_y, c.ignore_same))
g = ab.REF.golden(c, {'excl': 'attr'})
print('golden shape', g.shape)
print('g row0[:12]', g[0][:12].tolist())
print('g row1[:12]', g[1][:12].tolist())
raw = io.open(os.path.join(HERE, '%s.B.txt' % name), encoding='utf-8').read().split()
E = int(raw[0])
print('E', E, 'tokens', len(raw) - 1)
b0 = [int(v) for v in raw[1:1 + 12]]
b1 = [int(v) for v in raw[1 + E:1 + E + 12]]
print('b row0[:12]', b0)
print('b row1[:12]', b1)
gr0 = [int(v) for v in g[0][:12]]
gr1 = [int(v) for v in g[1][:12]]
print('row0 match', b0 == gr0, ' swap match', b0 == gr1)
print('row1 match', b1 == gr1, ' swap match', b1 == gr0)
# 逐槽比较：统计"整对相同"的槽数，以及列交换后是否全同
E_ = g.size // 2
same_pair = sum(1 for i in range(E_) if int(raw[1 + i]) == gr0[i] and int(raw[1 + E_ + i]) == gr1[i])
print('整对相同槽 = %d / %d' % (same_pair, E_))
