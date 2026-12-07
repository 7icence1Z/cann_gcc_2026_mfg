# -*- coding: utf-8 -*-
"""Collect the facts NOTES.md needs (marker line numbers, md5s, call sites)."""
import hashlib
import io
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
PKG = 'v1975-all8-breakthrough'
BASE = 'v1972-us4-turbo'


def md5(p):
    return hashlib.md5(io.open(p, 'rb').read()).hexdigest()


FILES = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
print('== md5 ==')
for f in FILES:
    pb = os.path.join(ROOT, 'ops', 'radius', BASE, f)
    pn = os.path.join(ROOT, 'ops', 'radius', PKG, f)
    print('  %-30s base %s' % (f, md5(pb)))
    print('  %-30s new  %s' % ('', md5(pn)))

src = io.open(os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp'),
              encoding='utf-8').read()
L = src.split('\n')
print('== lines / markers ==')
print('  lines', len(L))
for i, l in enumerate(L, 1):
    if '[v1975' in l:
        tag = re.search(r'\[v1975[^]]*\]', l).group(0)
        print('  %5d  %s' % (i, tag))
print('== call sites ==')
for i, l in enumerate(L, 1):
    for k in ['RadiusUbDirect<', 'RadiusRunSegVec<', 'RadiusSmallDirect<DD, FP16>(a,',
              'RadiusSmallDirectSeg<DD, FP16>(a,', 'if constexpr (SMALL_US)']:
        if k in l and not l.strip().startswith('//'):
            print('  %5d  %s' % (i, l.strip()[:100]))
            break
