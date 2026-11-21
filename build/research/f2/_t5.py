# -*- coding: utf-8 -*-
"""看单个用例前 3 条查询的 3 段掩码字 + 归并轨迹。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import f2ab

f2ab.KERN['X'] = os.path.join(os.path.dirname(os.path.abspath(__file__)), '_dbg_radius.cpp')
f2ab.PKG['X'] = ('', False, [])
f2ab.EXE.clear()
exX = f2ab.exe_for('X')
exA = f2ab.exe_for('A')

for name, n, m, K, r in [('bnd-n4095-m65-k64', 4095, 65, 64, 6.0),
                         ('c4like-r1-n5700-m256-k64', 5700, 256, 64, 1.0)]:
    nm, meta, c = f2ab.case_of(name, n, m, 2, K, r, seed=7 if n == 4095 else 11)
    rx, ex_ = f2ab.run(exX, c, os.path.join(f2ab.OUTD, 'x5.X.txt'))
    print('=' * 100)
    print(name)
    for ln in (ex_ or '').split('\n'):
        if 'DBG-' in ln:
            print(ln.strip())
    ra, _ = f2ab.run(exA, c, os.path.join(f2ab.OUTD, 'x5.A.txt'))
    t = ra.split()
    E = int(t[0])
    o1 = [int(x) for x in t[1 + E:1 + 2 * E]]
    gx = [int(x) for x in __import__('itertools').islice([], 0)]
    # 打印 A 列前 3 行的 j 列表（真值）
    for i in range(3):
        print('  A q=%d j=%s' % (i, [v for v in o1[i * K:(i + 1) * K] if v >= 0]))
