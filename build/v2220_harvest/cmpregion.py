# -*- coding: utf-8 -*-
"""只读：比较两个包在某个行区间上的文本是否逐字相同（用于判定移植锚点干净）。
用法: python -B build/v2220_harvest/cmpregion.py <pkgA> <L1>-<L2> <pkgB> <M1>-<M2>"""
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')


def load(pkg):
    p = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read().split('\n')


def parse(rng):
    a, b = rng.split('-')
    return int(a), int(b)


def main(argv):
    pa, ra, pb, rb = argv[1:5]
    a1, a2 = parse(ra)
    b1, b2 = parse(rb)
    la, lb = load(pa), load(pb)
    A = la[a1 - 1:a2]
    B = lb[b1 - 1:b2]
    print('A %s L%d-%d  (%d 行)' % (pa, a1, a2, len(A)))
    print('B %s L%d-%d  (%d 行)' % (pb, b1, b2, len(B)))
    if A == B:
        print('RESULT: IDENTICAL')
        return 0
    print('RESULT: DIFFERENT')
    n = min(len(A), len(B))
    shown = 0
    for i in range(n):
        if A[i] != B[i]:
            print('  第 %d 行起不同: A=L%d  B=L%d' % (i + 1, a1 + i, b1 + i))
            print('   A| %s' % A[i])
            print('   B| %s' % B[i])
            shown += 1
            if shown >= 5:
                break
    if len(A) != len(B):
        print('  长度不同: %d vs %d' % (len(A), len(B)))
    return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
