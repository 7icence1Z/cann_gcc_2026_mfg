# -*- coding: utf-8 -*-
import sys, io
sys.path.insert(0, 'build/v2202_suite')
import run_suite as RS
for r in RS.CASES:
    if 'csr-c4' in r[0]:
        print(r[0], 'n=%d m=%d d=%d k=%d dtype=%s seg=%s' % (r[1], r[2], r[3], r[4], r[6], 'bx=%d by=%d' % (r[10], r[11])))
