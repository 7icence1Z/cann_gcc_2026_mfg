#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""并排 diff 两个内核包，只打印"真正变了"的行（跳过纯上下文），用于裁决
`v719-tabdouble` / `v817-f2i` 到底有没有用 int32 向量算术。

用法: python -B build/revive-synth/kdiff.py <包A> <包B>
"""
import difflib
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
K = os.path.join('op_kernel', 'radius.cpp')


def load(pkg):
    path = os.path.join(ROOT, 'ops', 'radius', pkg, K)
    raw = io.open(path, 'rb').read()
    return path, raw.decode('utf-8', 'replace').replace('\r\n', '\n').split('\n')


# 判定"是否为向量/危险 API 行"的关键词
KEYS = ('Adds', 'Muls', 'Add(', 'Mul(', 'Duplicate', 'CreateVecIndex',
        'ArithProgression', 'Arange', 'Cast', 'GatherMask', 'Gather', 'SetValue',
        'LocalTensor', 'Compare', 'Select', 'Brcb', 'CumSum', 'Scatter', 'Reduce')


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    pa, la = load(sys.argv[1])
    pb, lb = load(sys.argv[2])
    print('A = %s  (%d B, %d 行)' % (pa, sum(len(x) + 1 for x in la), len(la)))
    print('B = %s  (%d B, %d 行)' % (pb, sum(len(x) + 1 for x in lb), len(lb)))
    print('A = %d B / B = %d B  ⇒ 净 %+d B'
          % (os.path.getsize(pa), os.path.getsize(pb),
             os.path.getsize(pb) - os.path.getsize(pa)))
    print('=' * 78)
    sm = difflib.SequenceMatcher(None, la, lb, autojunk=False)
    n = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            continue
        n += 1
        print('### [%s]  A L%d-%d  ->  B L%d-%d' % (tag, i1 + 1, i2, j1 + 1, j2))
        for ln in range(i1, i2):
            s = la[ln]
            hit = any(k in s for k in KEYS)
            print('  -A%5d %s %s' % (ln + 1, '!' if hit else ' ', s.rstrip()[:150]))
        for ln in range(j1, j2):
            s = lb[ln]
            hit = any(k in s for k in KEYS)
            print('  +B%5d %s %s' % (ln + 1, '!' if hit else ' ', s.rstrip()[:150]))
        print()
    print('变更块数 = %d   （`!` = 含向量/存储类 API 的行）' % n)
    return 0


if __name__ == '__main__':
    sys.exit(main())
