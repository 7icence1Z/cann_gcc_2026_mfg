# -*- coding: utf-8 -*-
"""证明 v2392-c3floor 的门在判题 c3 的 shape 下真的触发，并与基线逐格比较。"""
import io, os, sys
sys.path.insert(0, os.path.join(os.getcwd(), 'build', 'v2202_suite'))
import run_suite as RS          # noqa: E402
ab = RS.ab
import laneprobe as LP          # noqa: E402

BN = 40
CASES = [
    ('c3-n17515-m346-k64-f16', 17515, 346, 2, 64, 6.0, 'f16', 0, False),
]

def one(pkg, tag):
    sb, st = LP.patch_shim()
    exe = LP.build_exe(pkg, sb, st)
    for (nm, n, m, d, k, r, dt, ign, same) in CASES:
        c = ab.case_of(nm, n, m, d, k, r, ign=bool(ign), dtype=dt, same=bool(same))
        out = os.path.join(RS.OUTD, '_v2392_%s.txt' % tag)
        raw, err = ab.run(exe, c[1], out, BN)
        res = RS.cmp_gold(raw, c[1])
        print('%-18s %-14s cmp=%r' % (pkg, nm, res))
        for ln in (err or '').split('\n'):
            if any(t in ln for t in ('LANES', 'OP0', 'SPOK', 'POOLG', 'GMSK', 'CSR', 'NBATCH', 'DC')):
                print('     %s' % ln)

one('v2335-us4-fma', 'base')
one('v2392-c3floor', 'floor')
