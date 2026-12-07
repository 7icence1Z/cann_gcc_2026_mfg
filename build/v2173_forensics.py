#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""v2173 forensics: diff v2157 (PASS 8/8) vs v2172 (c6 ACL 507015) 4-file set.

Read-only. Writes only build/v2173_c6_bisect/*.  Never touches frozen packages.

Usage: python -B build/v2173_forensics.py [--dump path]
"""
import difflib
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, 'ops', 'radius', 'v2157-c6-csr-optc')
B = os.path.join(ROOT, 'ops', 'radius', 'v2172-c6-csr-kw-fix')
FILES = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']


def read_lines(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read().split('\n')


def main():
    out = []
    for rel in FILES:
        pa, pb = os.path.join(A, rel), os.path.join(B, rel)
        la, lb = read_lines(pa), read_lines(pb)
        d = list(difflib.unified_diff(la, lb, fromfile='v2157/' + rel.encode('ascii').decode(), tofile='v2172/' + rel, n=3, lineterm=''))
        out.append('#' * 70)
        out.append('# %s  (%d -> %d lines)' % (rel, len(la), len(lb)))
        out.append('#' * 70)
        removed = [l[1:] for l in d if l.startswith('-') and not l.startswith('---')]
        added = [l[1:] for l in d if l.startswith('+') and not l.startswith('+++')]
        out.append('SUMMARY: -%d / +%d lines' % (len(removed), len(added)))
        out.extend(d)
        out.append('')
    txt = '\n'.join(out)
    if '--dump' in sys.argv:
        dst = sys.argv[sys.argv.index('--dump') + 1]
    else:
        dst = os.path.join(ROOT, 'build', 'v2173_c6_bisect', 'DIFF_v2157_v2172.txt')
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with io.open(dst, 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt + '\n')
    print('wrote %s (%d B)' % (dst, len(txt.encode('utf-8'))))


if __name__ == '__main__':
    main()
