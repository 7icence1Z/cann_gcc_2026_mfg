# -*- coding: utf-8 -*-
import sys
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\cann_gcc_2026_mfg\build\v2107_verify')
import harness as H
h = H.H()
CASES = [
    ('c1-d3-k32-f32', dict(n=448, m=75, d=3, k=32, r=6.0)),
    ('c7-d3-k32-f16', dict(n=448, m=75, d=3, k=32, r=6.0, dtype='f16')),
    ('c1-d3-k5-f32',  dict(n=448, m=75, d=3, k=5,  r=6.0)),
    ('c7-d3-k5-f16',  dict(n=448, m=75, d=3, k=5,  r=6.0, dtype='f16')),
    ('c1-d3-k64-ign', dict(n=448, m=60, d=3, k=64, r=6.0, ign=True, same=True)),
    ('c3-d3-k32',     dict(n=2048, m=128, d=3, k=32, r=6.0)),
    ('d2-k32-f32',    dict(n=448, m=75, d=2, k=32, r=6.0)),
    ('d2-k5-f16',     dict(n=448, m=75, d=2, k=5,  r=6.0, dtype='f16')),
]
print('%-14s %-4s %-4s %-6s %s' % ('case', 'bn', 'cmp', 'ok/nq', 'sum'))
allbad = 0
for name, kw in CASES:
    for bn in (40,):
        c = H.case_of(name, kw.pop('n'), kw.pop('m'), kw.pop('d'), kw.pop('k'), **kw)
        kw.update({})  # case_of 取走参数，下面重用需重建
        t, e, s = h.run(c, bn)
        g = H.golden(c)
        bad, first = H.cmp_tokens(t, g)
        su = s['sum'] or {}
        allbad += (bad != 0)
        print('%-14s %-4d %-4d %-6s %s' % (name, bn, bad, '%d/%d' % (su.get('ok', -1), su.get('nq', -1)), su))
        if bad != 0:
            print('   first_diff=%d  stderr_tail=%s' % (first, e.strip().split(chr(10))[-1][:160]))
print('RESULT: %s' % ('PASS' if allbad == 0 else 'FAIL(%d)' % allbad))
