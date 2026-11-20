# -*- coding: utf-8 -*-
"""逐元素差分：同一份 kernel（v218-wrapscan）在 bn ∈ {1,2,4,10,20,40} 下输出是否完全相同。
只读包、只跑本地 hostsim（IO 模式）；临时文件放 build/_bnsweep/。"""
import os
import subprocess
import sys

sys.path.insert(0, 'tools')
import numpy as np
import radius_ref as R

ROOT = os.path.abspath('.')
OUT = os.path.join(ROOT, 'build', '_bnsweep')
os.makedirs(OUT, exist_ok=True)
KERNEL = 'ops/radius/v218-wrapscan/op_kernel/radius.cpp'
BNS = (1, 2, 4, 10, 20, 40)
CASES = [
    ('A_3x3_60x40_k8', dict(seed=7, n=60, m=40, d=2, bx=3, by=3, k=8, r=1.5)),
    ('B_1x1_20x75_k32', dict(seed=11, n=20, m=75, d=2, bx=1, by=1, k=32, r=1.0)),
    ('C_2x2_90x90_k16', dict(seed=13, n=90, m=90, d=2, bx=2, by=2, k=16, r=1.2)),
]


def run_case(tag, kw, rc_holder):
    cpath = os.path.join(OUT, tag + '.case')
    cmd = [sys.executable, 'tools/radius_ref.py', '--gen-case', cpath,
           '--seed', str(kw['seed']), '--n', str(kw['n']), '--m', str(kw['m']),
           '--d', str(kw['d']), '--bx', str(kw['bx']), '--by', str(kw['by']),
           '--k', str(kw['k']), '--r', str(kw['r'])]
    subprocess.run(cmd, cwd=ROOT, check=True, capture_output=True, encoding='utf-8', errors='replace')
    outs = {}
    for bn in BNS:
        op = os.path.join(OUT, '%s.bn%d.out' % (tag, bn))
        cmd = [sys.executable, 'tools/radius_hostsim.py', '--kernel', KERNEL,
               '--io-case', cpath, '--io-out', op, '--io-bn', str(bn)]
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, encoding='utf-8', errors='replace')
        if r.returncode != 0:
            print('  [FAIL] bn=%-3d rc=%d %s' % (bn, r.returncode, (r.stderr or r.stdout)[-400:]))
            rc_holder.append(1)
            continue
        outs[bn] = op
    if len(outs) < 2:
        print('  %s 无可比输出' % tag)
        rc_holder.append(1)
        return
    base = R.load_out(outs[BNS[0]])
    print('\n== %s ==  E=%d（分母 D=%d）' % (tag, base.shape[1], 2 * base.shape[1]))
    for bn in BNS[1:]:
        if bn not in outs:
            continue
        cur = R.load_out(outs[bn])
        if cur.shape != base.shape:
            print('  bn=%-3d 形状不同 %s vs %s' % (bn, cur.shape, base.shape))
            rc_holder.append(1)
            continue
        ne = int((cur != base).sum())
        msg = '  bn=%-3d vs bn=1: 不同元素 %d / %d' % (bn, ne, base.size)
        if ne:
            idx = np.argwhere(cur != base)
            msg += '  ← 首个 idx=%s  值 %s→%s' % (tuple(int(v) for v in idx[0]),
                                                int(base[tuple(idx[0])]), int(cur[tuple(idx[0])]))
            rc_holder.append(1)
        print(msg)


def main():
    print('kernel =', KERNEL)
    rc = []
    for tag, kw in CASES:
        run_case(tag, kw, rc)
    print('\nRESULT:', 'PASS（全部逐元素相同）' if not rc else 'FAIL（存在差分或运行失败）')
    return 0 if not rc else 1


if __name__ == '__main__':
    sys.exit(main())
