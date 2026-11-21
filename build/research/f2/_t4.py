# -*- coding: utf-8 -*-
"""定位 F2 与标量 oracle 的逐槽差异形态：是「集合不同」(选错) 还是「顺序不同」(归并修复错)。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import f2ab

exA = f2ab.exe_for('A')
exB = f2ab.exe_for('B')
exD = f2ab.exe_for('D')

CASES = [
    ('bnd-n4095-m65-k64', 4095, 65, 2, 64, 6.0, 7),
    ('bnd-n2049-m33-k64', 2049, 33, 2, 64, 6.0, 7),
    ('c4like-r1-n5700-m256-k64', 5700, 256, 2, 64, 1.0, 11),
]

def load(raw):
    t = raw.split()
    E = int(t[0])
    return [int(x) for x in t[1:1 + E]], [int(x) for x in t[1 + E:1 + 2 * E]], E

for name, n, m, D, K, r, seed in CASES:
    nm, meta, c = f2ab.case_of(name, n, m, D, K, r, seed=seed)
    ra, _ = f2ab.run(exA, c, os.path.join(f2ab.OUTD, 'x4.A.txt'))
    rb, _ = f2ab.run(exB, c, os.path.join(f2ab.OUTD, 'x4.B.txt'))
    a0, a1, E = load(ra)
    b0, b1, _ = load(rb)
    print('=' * 92)
    print('%s  n=%d m=%d K=%d r=%g  DIFFtok=%d' %
          (name, n, m, K, r, sum(1 for x, y in zip(a0 + a1, b0 + b1) if x != y)))
    nrow_set_diff = nrow_ord_diff = nrow_ok = 0
    shown = 0
    for i in range(m):
        sa = list(zip(a0[i * K:(i + 1) * K], a1[i * K:(i + 1) * K]))
        sb = list(zip(b0[i * K:(i + 1) * K], b1[i * K:(i + 1) * K]))
        if sa == sb:
            nrow_ok += 1
            continue
        ja = [x[1] for x in sa if x[1] >= 0]
        jb = [x[1] for x in sb if x[1] >= 0]
        if sorted(ja) == sorted(jb):
            nrow_ord_diff += 1
            kind = '顺序不同(集合相同)'
        else:
            nrow_set_diff += 1
            missing = sorted(set(ja) - set(jb))
            extra = sorted(set(jb) - set(ja))
            kind = '集合不同 miss=%s extra=%s' % (missing[:6], extra[:6])
        if shown < 3:
            shown += 1
            print('  q=%d %s' % (i, kind))
            print('    A j: %s' % ja[:12])
            print('    B j: %s' % jb[:12])
            print('    A sorted==B sorted ? %s' % (sorted(ja) == sorted(jb)))
    print('  行统计：相同 %d / 顺序不同 %d / 集合不同 %d（共 %d 行）' %
          (nrow_ok, nrow_ord_diff, nrow_set_diff, m))
