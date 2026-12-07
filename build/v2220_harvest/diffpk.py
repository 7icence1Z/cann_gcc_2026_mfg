# -*- coding: utf-8 -*-
"""只读 diff 工具：比对两个变体包的 op_kernel/radius.cpp，打印 hunk 列表。
用法: python -B build/v2220_harvest/diffpk.py <pkgA> <pkgB> [--ctx=N] [--full]
不写任何既有文件。"""
import difflib
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')


def kern(pkg):
    p = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read().split('\n')


def main(argv):
    a, b = argv[1], argv[2]
    ctx = 2
    full = '--full' in argv
    for x in argv[3:]:
        if x.startswith('--ctx='):
            ctx = int(x.split('=', 1)[1])
    la, lb = kern(a), kern(b)
    print('A %s  %d 行  %d B' % (a, len(la), sum(len(s) + 1 for s in la)))
    print('B %s  %d 行  %d B' % (b, len(lb), sum(len(s) + 1 for s in lb)))
    sm = difflib.SequenceMatcher(None, la, lb, autojunk=False)
    ops = [o for o in sm.get_opcodes() if o[0] != 'equal']
    print('hunks = %d' % len(ops))
    add = sum(o[4] - o[3] for o in ops)
    dele = sum(o[2] - o[1] for o in ops)
    print('raw -%d / +%d 行' % (dele, add))
    for k, o in enumerate(ops):
        tag, i1, i2, j1, j2 = o
        print('-' * 100)
        print('H%d  %-8s A[%d:%d](%d) -> B[%d:%d](%d)   A:L%d  B:L%d' %
              (k + 1, tag, i1, i2, i2 - i1, j1, j2, j2 - j1, i1 + 1, j1 + 1))
        lo = max(0, i1 - ctx)
        for t in range(lo, i1):
            print('   %5d | %s' % (t + 1, la[t]))
        for t in range(i1, i2):
            print(' - %5d | %s' % (t + 1, la[t]))
        for t in range(j1, j2):
            print(' + %5d | %s' % (t + 1, lb[t]))
        hi = min(len(la), i2 + ctx)
        for t in range(i2, hi):
            print('   %5d | %s' % (t + 1, la[t]))
    if full:
        pass


if __name__ == '__main__':
    main(sys.argv)
