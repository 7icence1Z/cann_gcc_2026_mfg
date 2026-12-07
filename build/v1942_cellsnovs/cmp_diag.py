# -*- coding: utf-8 -*-
"""比较 diag.py 落下的 A/B 输出文件，打印行级差异。"""
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), '_diag')


def load(nm, tag):
    p = os.path.join(D, '%s.%s.txt' % (nm, tag))
    with io.open(p, encoding='utf-8') as f:
        t = f.read().split()
    E = int(t[0])
    v = [int(x) for x in t[1:1 + 2 * E]]
    return E, v[:E], v[E:]


def main():
    names = sys.argv[1:] or ['cells-c4like-k64', 'cells-c4like-d3-k32',
                             'cells-c5like-f16-k64', 'cells-c5like-f16-d2',
                             'cells-c4like-k8', 'cells-c4like-dense64']
    for nm in names:
        E, a0, a1 = load(nm, 'A')
        _E, b0, b1 = load(nm, 'B')
        k = 64 if 'k64' in nm else (32 if 'k32' in nm else (8 if 'k8' in nm else 64))
        print('== %s   E=%d  kk=%d' % (nm, E, k))
        x = a0 + a1
        y = b0 + b1
        nd = [i for i in range(2 * E) if x[i] != y[i]]
        print('   ndiff=%d  rows=%s' % (len(nd), sorted({i // k for i in nd})[:12]))
        for r in sorted({i // k for i in nd})[:3]:
            print('   row %d A.o0 %s' % (r, a0[r * k:r * k + 10]))
            print('   row %d B.o0 %s' % (r, b0[r * k:r * k + 10]))
            print('   row %d A.o1 %s' % (r, a1[r * k:r * k + 10]))
            print('   row %d B.o1 %s' % (r, b1[r * k:r * k + 10]))
        r0 = 0
        print('   row 0 A.o0 %s | B.o0 %s' % (a0[:6], b0[:6]))
        print('   row 0 A.o1 %s | B.o1 %s' % (a1[:6], b1[:6]))
    return 0


sys.exit(main())
