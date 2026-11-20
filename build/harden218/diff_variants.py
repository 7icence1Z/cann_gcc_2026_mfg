#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把 v218 的 kernel 与后续 5 个拷贝逐行 diff，找出"复制时新引入的硬假设"。

只读 ops/，只写本目录。
"""
import difflib
import io
import os
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
BASE = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan', 'op_kernel', 'radius.cpp')
VARIANTS = ['v219-wraplocal', 'v220-fulllocal', 'v221-wrapsorted',
            'v222-wrapdistidx', 'v223-closedequal', 'v224-wrapequal', 'v225-wraplt']


def rd(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read().split('\n')


def main():
    a = rd(BASE)
    out = []
    out.append('# v218 kernel 与后续拷贝的逐行 diff（只列增删行）')
    out.append('')
    for name in VARIANTS:
        p = os.path.join(ROOT, 'ops', 'radius', name, 'op_kernel', 'radius.cpp')
        if not os.path.exists(p):
            out.append('## %s  (缺文件)' % name)
            continue
        b = rd(p)
        d = list(difflib.unified_diff(a, b, 'v218', name, lineterm='', n=2))
        add = [l for l in d if l.startswith('+') and not l.startswith('+++')]
        rem = [l for l in d if l.startswith('-') and not l.startswith('---')]
        out.append('## %s  (+%d / -%d)' % (name, len(add), len(rem)))
        out.append('```diff')
        out.extend(d)
        out.append('```')
        out.append('')
    txt = '\n'.join(out) + '\n'
    dst = os.path.join(ROOT, 'build', 'harden218', 'DIFF_VARIANTS.md')
    with io.open(dst, 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    print('wrote', dst, len(txt), 'bytes')


if __name__ == '__main__':
    main()
