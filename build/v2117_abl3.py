# -*- coding: utf-8 -*-
import io, os, sys
sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2116-t29-combo', 'op_kernel', 'radius.cpp')
OUT = os.path.join(ROOT, 'build', 'v2117_probe_out')
lines = io.open(SRC, encoding='utf-8', newline='').read().split('\n')
def patch(name, edits):
    L = list(lines)
    for (ln, old, new) in edits:
        i = ln - 1
        assert old in L[i], (name, ln, old, L[i])
        L[i] = L[i].replace(old, new)
    p = os.path.join(OUT, 'abl_%s.cpp' % name)
    io.open(p, 'w', encoding='utf-8', newline='\n').write('\n'.join(L))
    print('wrote', p)
patch('no_s2', [(4224, 'for (int32_t t = 0; t < len; ++t) {', 'for (int32_t t = 0; t < 0; ++t) {'),
                (4246, 'for (int32_t t = 0; t < len; ++t) {', 'for (int32_t t = 0; t < 0; ++t) {')])
patch('no_s6', [(5045, 'for (int32_t tb = 0; tb < nq; tb += rowB) {', 'for (int32_t tb = 0; tb < 0; tb += rowB) {')])
