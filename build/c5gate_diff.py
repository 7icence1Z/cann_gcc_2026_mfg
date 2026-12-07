# -*- coding: utf-8 -*-
"""c5gate_diff：只读对比 v2402-c5cells 与血统包 v2335-us4-fma，报 hunk 行号与四文件 md5。
不改任何文件；只打印。用法: python -X utf8 -B build/c5gate_diff.py
"""
import difflib
import hashlib
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
CHILD = os.path.join(ROOT, 'ops', 'radius', 'v2402-c5cells')
PARENT = os.path.join(ROOT, 'ops', 'radius', 'v2335-us4-fma')
FILES = ['op_kernel/radius.cpp', 'op_host/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']


def rd(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read()


def main():
    for rel in FILES:
        cb = os.path.join(CHILD, rel)
        pb = os.path.join(PARENT, rel)
        b = open(cb, 'rb').read()
        pb2 = open(pb, 'rb').read()
        print('%-34s child %8d B  %s' % (rel, len(b), hashlib.md5(b).hexdigest()))
        print('%-34s parent%8d B  %s  %s' % ('', len(pb2), hashlib.md5(pb2).hexdigest(),
                                              'SAME' if b == pb2 else 'DIFF'))
    cl = rd(os.path.join(CHILD, FILES[0])).split('\n')
    pl = rd(os.path.join(PARENT, FILES[0])).split('\n')
    print('\nchild kernel lines=%d parent lines=%d' % (len(cl), len(pl)))
    sm = difflib.SequenceMatcher(None, pl, cl, autojunk=False)
    n = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            continue
        n += 1
        print('\n--- hunk %d: %s parent[%d:%d] -> child[%d:%d]  (%+d lines)' %
              (n, tag, i1 + 1, i2, j1 + 1, j2, (j2 - j1) - (i2 - i1)))
        for ln in pl[i1:i2][:8]:
            print('  P%5d- %s' % (i1 + 1, ln))
        if i2 - i1 > 8:
            print('  ... (%d more parent lines)' % (i2 - i1 - 8))
        for ln in cl[j1:j2][:40]:
            print('  C%5d+ %s' % (j1 + 1, ln))
        if j2 - j1 > 40:
            print('  ... (%d more child lines)' % (j2 - j1 - 40))
    print('\ntotal hunks=%d' % n)


if __name__ == '__main__':
    main()
