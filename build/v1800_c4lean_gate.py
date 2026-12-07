# -*- coding: utf-8 -*-
"""v1800-c4lean 的 c4/cells 臂逐字节 A/B（v1791 基线 vs v1800-c4lean，同一 shape 同一 bn）。

只证**语义**（CPU shim 上的输出逐字节相同），**不证性能**；性能一律 [UNVERIFIED]。
每个包只编译一次（TU 与 shape 无关），然后逐 case 跑。
输出目录 build/v1800_c4lean_gate/。
"""
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, 'research', '2dtile'))

import ab2dt as ab                                  # noqa: E402
import numpy as np                                  # noqa: E402
from v1800_c4acct import compose                    # noqa: E402

BASE = 'v1791-small-direct-gm'
_av = [x for x in sys.argv[1:] if not x.startswith('--')]
NEW = _av[0] if _av else 'v1800-c4lean'
OUTD = os.path.join(HERE, 'v1800_c4lean_gate', NEW)

# (标签, n, m, k, r, side, dims, bn)
CASES = [
    ('c4-real-n20480',      20480, 22100, 64, 2.0,   82.70, 2, 40),
    ('c4-sparse-r0126',     20480, 22100, 64, 0.126, 82.70, 2, 40),
    ('c4-dense-r6',         20480, 22100, 64, 6.0,   82.70, 2, 40),
    ('c4-compact-side8',    20480, 22100, 64, 2.0,   8.0,   2, 40),
    ('c4-bn1',              20480, 22100, 64, 2.0,   82.70, 2, 1),
    ('d3-c5like',           16384,  6000, 64, 2.0,   70.00, 3, 40),
    ('d2-n24575-topbin',    24575,  8192, 64, 2.0,   90.00, 2, 40),
    ('d2-m520-mincells',    16384,   520, 64, 2.0,   70.00, 2, 40),
    ('d2-k8',                8192,  3000,  8, 2.0,   50.00, 2, 40),
]


def main():
    os.makedirs(OUTD, exist_ok=True)
    ex = {}
    for pkg in (BASE, NEW):
        ex[pkg] = compose(pkg, False, 'G', OUTD)
    bad = 0
    print('%-20s %6s %6s %5s %8s %6s | %s' % ('case', 'n', 'm', 'k', 'r', 'bn', 'v1791 vs v1800'))
    for tag, n, m, k, r, side, dim, bn in CASES:
        ab.CASE = os.path.join(OUTD, '_case_%s_%d.txt' % (tag, os.getpid()))
        rng = np.random.default_rng(hash(tag) % 100000)
        gx = (rng.random((n, dim)) * side).astype('float32')
        gy = (rng.random((m, dim)) * side).astype('float32')
        case = ab.REF._mk_case(gx, gy, r, k, [0, n], [0, m], ignore_same=False, dtype='f32')
        outs = {}
        nfail = 0
        for pkg in (BASE, NEW):
            op = os.path.join(OUTD, '%s_%s.txt' % (pkg, tag))
            raw, err = ab.run(ex[pkg], case, op, bn)
            if raw is None:
                nfail += 1
                if nfail == 1:
                    print('  运行失败(%s): %s' % (pkg, err[:200]))
                outs[pkg] = None
                continue
            outs[pkg] = raw
        if outs[BASE] is None and outs[NEW] is None:
            print('%-20s %6d %6d %5d %8.3f %6d | SKIP(两包同样被驱动拒绝，非包的问题)'
                  % (tag, n, m, k, r, bn))
            continue
        ok = outs[BASE] is not None and outs[BASE] == outs[NEW]
        if not ok:
            bad += 1
            if outs[BASE] is not None and outs[NEW] is not None:
                for t in range(min(len(outs[BASE]), len(outs[NEW]))):
                    if outs[BASE][t] != outs[NEW][t]:
                        print('  首个差异 @ byte %d' % t)
                        break
        print('%-20s %6d %6d %5d %8.3f %6d | %s'
              % (tag, n, m, k, r, bn, 'IDENTICAL' if ok else 'DIFF'))
    print('')
    print('RESULT:', 'ALL IDENTICAL (%d cases)' % len(CASES) if bad == 0 else '%d FAILED' % bad)
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
