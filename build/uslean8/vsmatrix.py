# -*- coding: utf-8 -*-
"""US4 V->S census matrix.

生成稀疏档 fixture（判题主口径 = 稀疏 10~20%），连同已有的 dense(2.0)/zero 一起，
在 bn in {1,4,8,19,20} 上打印父包的 V->S 发起次数 / 核、标量读数 / 查询、GatherMask 次数、臂计数。

用法: python -B build/uslean8/vsmatrix.py --pkg v2335-us4-fma --tag vsm
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
sys.path.insert(0, HERE)

import vsprobe as V       # noqa: E402  （导入即完成 DECL/SHIM/CORE/DRVFIX 的 in-memory 改写）
import ab2dt as ab        # noqa: E402

REF = ab.REF
CASE_DIR = os.path.join(ROOT, 'build', 'uslean2', '_case')

# 与 uslean2/harness.py 同一组参数（n=2048 m=75 d=3 k=32 ⇒ seed=1000+2048+7*75+11*3+13*32=3515）
BASE = dict(seed=3515, n=2048, m=75, d=3, k=32)


def gen(tag, **kw):
    c = dict(BASE)
    c.update(kw)
    case = REF.gen_case(c['seed'], c['n'], c['m'], d=c['d'], k=c['k'], r=c['r'],
                        ignore_same=bool(c.get('ign', False)), dtype='f32')
    cp = os.path.join(CASE_DIR, tag + '.txt')
    REF.dump_case(case, cp)
    return cp, case, c


def hit_stats(case, c):
    """独立复账：每查询命中点数均值（稀疏度锚），用 numpy 朴素扫。
    CASE = (x, y, r, k, ptrx, ptry, ign, dtype)"""
    x = np.asarray(case[0], dtype=np.float64)
    y = np.asarray(case[1], dtype=np.float64)
    r2 = float(case[2]) ** 2
    hs = []
    for q in range(y.shape[0]):
        dd = ((x - y[q]) ** 2).sum(axis=1)
        hs.append(int((dd <= r2).sum()))
    hs = np.asarray(hs)
    return float(hs.mean()), int(hs.max()), float(hs.min())


def main():
    argv = sys.argv[1:]
    pkg = 'v2335-us4-fma'
    tag = 'vsm'
    bns = [1, 4, 8, 19, 20]
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == '--pkg':
            pkg = argv[i + 1]; i += 2
        elif a == '--tag':
            tag = argv[i + 1]; i += 2
        elif a == '--bns':
            bns = [int(s) for s in argv[i + 1].split(',')]; i += 2
        else:
            raise SystemExit('未知参数 %s' % a)

    want = [('dense', dict(r=2.0)), ('h20', dict(r=0.36)), ('h10', dict(r=0.30)),
            ('zero', dict(r=0.5, y_lo=8.0, y_hi=9.0))]
    made = []
    for nm, kw in want:
        cp, case, c = gen('vsm-' + nm, **kw)
        hmean, hmax, hmin = hit_stats(case, c)
        made.append((nm, os.path.basename(cp), hmean, hmax))
        print('%-6s r=%.2f  命中/查询 均值=%.2f  max=%d  min=%.0f' % (nm, c['r'], hmean, hmax, hmin))

    hit, log = V.patch()
    exe, sec = V.build(pkg, tag)
    print('\npkg=%s exe=%s (%.1fs) shim_patch=%d' % (pkg, os.path.basename(exe), sec, hit))
    for ln in log:
        print('   [inj] %-46s x%d' % ln)

    print('\n%-6s %4s %7s %9s %6s %6s %7s %6s %6s' % (
        'case', 'bn', 'get', 'get/q', 'V_S', 'S_V', 'gmsk', 'arm', 'rc'))
    for nm, fn, hmean, hmax in made:
        cpath = os.path.join(CASE_DIR, fn)
        for bn in bns:
            rows, tot, base, rc, pts = V.run_case(exe, cpath, bn)
            t = dict(x.split('=', 1) for x in (tot or '').split() if '=' in x)
            g = int(t.get('get', 0))
            print('%-6s %4d %7d %9.1f %6s %6s %7s %6s %6d' % (
                nm, bn, g, g / 75.0, t.get('vs', '?'), t.get('sv', '?'),
                t.get('gmsk', '?'), t.get('arm', '?'), rc))


if __name__ == '__main__':
    main()
