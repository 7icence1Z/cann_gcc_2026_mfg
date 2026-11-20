#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""用 tools/radius_hostsim.py --io-case 在**真实的 v218 CORE 段代码**上跑不同核数 bn，
检查：(a) 所有槽位是否都被写过（驱动用 424242 当"未写哨兵"，见 radius_hostsim.py:318/324）；
      (b) 不同 bn 的输出是否逐元素相同。

只写 build/xcore/ 下的文件。
"""
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.join(ROOT, 'build', 'xcore')
HOSTSIM = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan', 'op_kernel', 'radius.cpp')
SENTINEL = 424242

CASES = [
    ('caseA_m5_single.txt', [1, 2, 5, 20, 40, 48], 5),
    ('caseB_m7_multibatch.txt', [1, 2, 3, 7, 40, 48], 7),
]


def md5(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest()


def run_bn(case, bn, tag):
    out = os.path.join(HERE, 'out_%s_bn%d.txt' % (tag, bn))
    cmd = [sys.executable, HOSTSIM, '--kernel', KERNEL,
           '--io-case', os.path.join(HERE, case), '--io-out', out, '--io-bn', str(bn)]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        print('RUN FAIL bn=%d rc=%d\n%s\n%s' % (bn, p.returncode, p.stdout[-2000:], p.stderr[-2000:]))
        return None
    toks = open(out, encoding='utf-8').read().split()
    E = int(toks[0])
    vals = [int(v) for v in toks[1:]]
    assert len(vals) == 2 * E, (len(vals), 2 * E)
    return vals, E


def main():
    print('kernel =', KERNEL)
    print('kernel md5 =', md5(KERNEL), os.path.getsize(KERNEL), 'bytes')
    print('hostsim md5 =', md5(HOSTSIM))
    print()
    ok = True
    for case, bns, m in CASES:
        print('=' * 78)
        print('case %s   m(查询数)=%d' % (case, m))
        base = None
        for bn in bns:
            tag = os.path.splitext(case)[0]
            r = run_bn(case, bn, tag)
            if r is None:
                ok = False
                continue
            vals, E = r
            if base is None:
                base = vals
            n_unwritten = sum(1 for v in vals if v == SENTINEL)
            unwritten_q = sorted({i // (E // m) for i, v in enumerate(vals[:E])
                                  if v == SENTINEL}) if E else []
            diff = sum(1 for a, b in zip(vals, base) if a != b)
            print('  bn=%-3d  E=%-4d  未写元素=%-3d  疑问未写查询=%-18s  与 bn=%d 差异元素=%d'
                  % (bn, E, n_unwritten, str(unwritten_q), bns[0], diff))
            if n_unwritten or diff:
                ok = False
        # 逐查询核对该查询的所有槽是否都被写过
        vals, E = r
        K = E // m
        bad = []
        for q in range(m):
            seg = vals[q * K:(q + 1) * K]
            if any(v == SENTINEL for v in seg):
                bad.append(q)
        print('  逐查询检查（每个查询 k=%d 个槽）: 有未写槽的查询 = %s' % (K, bad or '无'))
        print('  bn=1 的 row0:', vals[:E])
        print('  bn=1 的 row1:', vals[E:])
    print()
    print('RESULT:', 'PASS 所有 bn 覆盖完整且逐元素相同' if ok else 'FAIL 见上')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
