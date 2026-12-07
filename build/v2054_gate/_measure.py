#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Measure byte sizes of candidate comment blocks in v2053 (read-only)."""
import sys

sys.stdout.reconfigure(encoding='utf-8')
P = 'ops/radius/v2053-t6-combo/op_kernel/radius.cpp'
raw = open(P, 'rb').read()
lines = raw.split(b'\n')
print('total bytes', len(raw), 'lines', len(lines))


def block(lo, hi):
    seg = lines[lo - 1:hi]
    b = b'\n'.join(seg) + b'\n'
    print('L%d-L%d  %d lines  %d B' % (lo, hi, len(seg), len(b)))
    for i, l in zip(range(lo, hi + 1), seg):
        print('   %5d  %3d  %s' % (i, len(l) + 1, l.decode('utf-8')[:110]))


block(2903, 2905)
block(2918, 2927)
block(2967, 2968)
block(2993, 2995)
block(3078, 3084)
block(3025, 3035)
block(3094, 3103)
block(3108, 3123)
block(3138, 3143)
