# -*- coding: utf-8 -*-
"""诊断 2：① by>1 的用例应该用哪个 golden cell；② `ign` 用例 B 到底比 golden 差在哪。"""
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


def load(p):
    t = io.open(p, encoding='utf-8').read().split()
    E = int(t[0])
    v = [int(x) for x in t[1:]]
    return v[:E], v[E:]


def get(name, n, m, d, k, r, dt, ign, same, bx, by, bn, half):
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, bx=bx, by=by, half=half)
    return c


print('=== ① by>1：哪个 cell 能让 A（未改动的出厂标量链）与 golden 一致 ===')
for nm_, args in (
    ('c8like-192-40-d2-k16-f16', (192, 40, 2, 16, 6.0, 'f16', False, False, 1, 4, 20, 400)),
    ('c8k13-192-64-d2-k13-f16', (192, 64, 2, 13, 6.0, 'f16', False, False, 1, 4, 20, 400)),
):
    c = get(nm_, *args)
    a0, a1 = load(os.path.join(HERE, '%s.A.txt' % nm_))
    for cell in ({'excl': 'attr'}, {'excl': 'attr', 'beyond': 'full'},
                 {'excl': 'attr', 'beyond': 'clamp_last'}, {'excl': 'attr', 'beyond': 'skip'}):
        try:
            g = ab.REF.golden(c, cell)
        except Exception as e:
            print('  %-26s %-40s golden 抛错 %s' % (nm_, cell, e))
            continue
        g0 = [int(v) for v in g[0]]
        g1 = [int(v) for v in g[1]]
        d0 = sum(1 for x, y in zip(a0, g0) if x != y)
        d1 = sum(1 for x, y in zip(a1, g1) if x != y)
        print('  %-26s %-40s A差 row0=%d row1=%d' % (nm_, cell, d0, d1))

print('')
print('=== ② ign-256-d3-k32：B vs golden 的差异模式 ===')
c = get('ign-256-d3-k32', 256, 256, 3, 32, 6.0, 'f32', True, True, 1, 1, 20, 20)
g = ab.REF.golden(c, {'excl': 'attr'})
g0 = [int(v) for v in g[0]]
g1 = [int(v) for v in g[1]]
for col in ('A', 'P', 'B'):
    v0, v1 = load(os.path.join(HERE, 'ign-256-d3-k32.%s.txt' % col))
    bad = [(i, v0[i], v1[i], g0[i], g1[i]) for i in range(len(g0))
           if v0[i] != g0[i] or v1[i] != g1[i]]
    print('  %s: 差 %d 槽 / %d' % (col, len(bad), len(g0)))
    for i, x0, x1, e0, e1 in bad[:6]:
        q = i // 32
        print('     槽%5d (查询 %3d, 第 %2d 位) 得(%d,%d) 期望(%d,%d)' % (i, q, i % 32, x0, x1, e0, e1))
    #   统计差异槽的查询分布：这些查询的"自身点"是否出现在结果里
    qs = sorted(set(i // 32 for i, *_ in bad))
    print('     受影响查询数 %d，前 12 个 %s' % (len(qs), qs[:12]))
    #   每个受影响查询：B 的行里有没有点号 == 查询号（自点泄漏）
    leak = 0
    for q in qs:
        row = v1[q * 32:(q + 1) * 32]
        if q in row:
            leak += 1
    print('     这些查询里"自点泄漏进结果"的数量 = %d' % leak)
