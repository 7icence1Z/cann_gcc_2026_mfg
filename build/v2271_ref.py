# -*- coding: utf-8 -*-
"""v2271 语义对拍：**以 numpy 精确参考为判据**（不用基线 A 当参照）。

为什么不用 A 列：`bn=40` + 小 `m` 时，基线 `RadiusGlobalCSR<2,true>` 在本地会漏点
（2026-12-03 实测：`r12-seed2` q0 得到 `0..9, 11..64`，漏 `j=10`；我们的臂给的是 `0..63`）。
所以「A == B」在本地不是正确性判据，只说明两条路一致。

参考口径（与题面逐字一致）：扫描序 first-K、`d2 <= r*r`、`ignSame` 跳过全局 `j == qi`、
空槽 `-1`、`out` int64。
"""
import importlib.util
import os
import sys
import zlib

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('g', os.path.join(HERE, 'v2271_gate.py'))
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)
BN = 40

CASES = [
    # name, n, m, d, k, r, dtype, ign, same, half
    ('ref-n2048-m8-r12', 2048, 8, 2, 64, 12.0, 'f16', 0, False, 10),
    ('ref-n2048-m8-r4', 2048, 8, 2, 64, 4.0, 'f16', 0, False, 10),
    ('ref-n4096-m16-r8', 4096, 16, 2, 64, 8.0, 'f16', 0, False, 20),
    ('ref-n2048-ign', 2048, 2048, 2, 64, 12.0, 'f16', 1, True, 10),
]


def expect(c, k):
    x = np.asarray(c.x).astype(np.float32)
    y = np.asarray(c.y).astype(np.float32)
    m = y.shape[0]
    r = np.float32(c.r)
    r2 = r * r
    ign = bool(getattr(c, 'ignore_same', False))
    rows0, rows1, nzs = [], [], []
    for qi in range(m):
        dx = x[:, 0] - y[qi, 0]
        dy = x[:, 1] - y[qi, 1]
        d2 = dx * dx + dy * dy
        if ign:
            d2[qi] = np.float32(3.402823466e38)
        hit = np.nonzero(d2 <= r2)[0][:k]
        r0 = np.full(k, -1, dtype=np.int64)
        r1 = np.full(k, -1, dtype=np.int64)
        r0[:len(hit)] = qi
        r1[:len(hit)] = hit
        rows0.append(r0)
        rows1.append(r1)
        nzs.append(len(hit))
    return np.array(rows0).ravel(), np.array(rows1).ravel(), nzs


def main():
    tag = 'v2271-c3-rawscan'
    exA = g.compose('A')
    exB = g.compose('B')
    bad = 0
    for name, n, m, d, k, r, dt, ign, same, half in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = g.ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                              same=same, half=half)
        oB = os.path.join(g.OUTD, '%s.%s.%d.B.txt' % (tag, name, BN))
        rB, eB = g.ab.run(exB, c, oB, BN)
        oA = os.path.join(g.OUTD, '%s.%s.%d.A.txt' % (tag, name, BN))
        rA, eA = g.ab.run(exA, c, oA, BN)
        tB = (rB or '').split()
        per = m * k
        nq = sum(1 for ln in (eB or '').split('\n')
                 if ln.startswith('[v2271]') and ' ok=1 ' in ln)
        e0, e1, nzs = expect(c, k)
        if len(tB) < 1 + 2 * per:
            print('== %-20s 输出不足 %d/%d' % (name, len(tB), 1 + 2 * per))
            bad += 1
            continue
        b0 = np.array([int(v) for v in tB[1:1 + per]], dtype=np.int64)
        b1 = np.array([int(v) for v in tB[1 + per:1 + 2 * per]], dtype=np.int64)
        ok0 = bool(np.array_equal(b0, e0))
        ok1 = bool(np.array_equal(b1, e1))
        tA = (rA or '').split()
        a1 = (np.array([int(v) for v in tA[1 + per:1 + 2 * per]], dtype=np.int64)
              if len(tA) > per else None)
        okA1 = a1 is not None and bool(np.array_equal(a1, e1))
        eqAB = a1 is not None and bool(np.array_equal(a1, b1))
        print('== %-20s 进臂=%2d/40  命中=%s  B:plane0 %s plane1 %s | A:plane1 %s | A==B %s'
              % (name, nq, ('%d..%d' % (min(nzs), max(nzs))) if nzs else '-',
                 'OK' if ok0 else 'BAD', 'OK' if ok1 else 'BAD',
                 'OK' if okA1 else 'BAD', 'Y' if eqAB else 'N'))
        if not (ok0 and ok1):
            bad += 1
            w = np.nonzero(b1 != e1)[0][:8]
            for i in w:
                print('     q=%d slot=%d got=%d want=%d' % (i // k, i % k, b1[i], e1[i]))
    print('RESULT:', 'PASS' if bad == 0 else 'FAIL (%d)' % bad)
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
