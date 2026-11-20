#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""构造性 no-op 实验：probe/bhead 两个语义开关在 seg==false（单批）输入上是否逐字节相同。

判据（AGENTS §8.5）：先证明实验有功效 —— 同一输入把 seg 打开（真多批，bx>1）时，
翻转 probe / bhead 必须**改变**输出；否则"没变"只是分支没跑到。

注：bx==1 && by>1 时（M4）seg 为真但 v313/bhead 在语义上退化：
    三区路径的 xb=px[0]=0、xbe=px[1]=N ⇒ 已知「头 = 全数组前 c 个」≡ 原路径；
    bhead 的第二段 [0,n) 在 |B|>=k 时根本不进。故 M4 预期 SAME，是退化而非失灵。
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EXE = os.path.join(HERE, 'harness.exe')


def run(n, m, d, k, ign, fp16, r, bx, by, seed, probe, bhead, bn=1, emptyb=0):
    cmd = [EXE, str(n), str(m), str(d), str(k), str(ign), str(fp16), repr(r),
           str(bx), str(by), str(seed), str(probe), str(bhead), str(bn), str(emptyb)]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        return None, p.stderr
    return p.stdout, p.stderr


# tag, n, m, d, k, ign, fp16, r, bx, by, seed, bn, emptyb, expect
#   expect: 'same' = 翻转必须不改变输出;  'diff' = 翻转必须改变输出（功效证明）
CASES = [
    ('S1 single fp32 D2 k8',      2000, 75, 2, 8, 0, 0, 1.0, 1, 1, 11, 1, 0, 'same'),
    ('S2 single fp32 D2 k32',     2400, 75, 2, 32, 0, 0, 1.0, 1, 1, 12, 1, 0, 'same'),
    ('S3 single fp16 D3 k32',     2400, 75, 3, 32, 0, 1, 1.0, 1, 1, 13, 1, 0, 'same'),
    ('S4 single fp16 D2 k64',     3000, 40, 2, 64, 1, 1, 1.2, 1, 1, 14, 1, 0, 'same'),
    ('S5 single r=0',             2000, 75, 2, 32, 0, 0, 0.0, 1, 1, 15, 1, 0, 'same'),
    ('S6 single fp32 D2 k16 n5000', 5000, 300, 2, 16, 0, 0, 0.9, 1, 1, 16, 1, 0, 'same'),
    ('M1 multi fp32 D2 k8 bx4',   2000, 75, 2, 8, 0, 0, 1.0, 4, 4, 21, 1, 0, 'diff'),
    ('M2 multi fp16 D2 k32 bx4',  2400, 75, 2, 32, 0, 1, 1.0, 4, 4, 22, 1, 0, 'diff'),
    ('M3 multi fp32 D3 k8 empty', 2000, 75, 3, 8, 0, 0, 1.0, 5, 6, 23, 1, 1, 'diff'),
    ('M4 bx1 by4 (degenerate)',   2000, 75, 2, 8, 0, 1, 1.0, 1, 4, 24, 1, 0, 'same'),
    ('M5 multi sparse hits k32',  4000, 200, 2, 32, 0, 0, 0.35, 3, 3, 25, 1, 0, 'diff'),
    ('M6 multi bn=7 ',            4000, 200, 2, 8, 0, 0, 1.0, 3, 3, 26, 7, 0, 'diff'),
]


def main():
    fails = 0
    print('%-30s %-12s %-12s %-8s' % ('case', 'probe 0->1', 'bhead 0->1', 'expect'))
    for (tag, n, m, d, k, ign, fp16, r, bx, by, seed, bn, emptyb, expect) in CASES:
        base, err0 = run(n, m, d, k, ign, fp16, r, bx, by, seed, 0, 0, bn, emptyb)
        if base is None:
            print('%-30s RUN FAIL %s' % (tag, (err0 or '')[:70]))
            fails += 1
            continue
        p1, _ = run(n, m, d, k, ign, fp16, r, bx, by, seed, 1, 0, bn, emptyb)
        b1, _ = run(n, m, d, k, ign, fp16, r, bx, by, seed, 0, 1, bn, emptyb)
        same_p = (p1 == base)
        same_b = (b1 == base)
        print('%-30s %-12s %-12s %-8s' % (tag,
              'SAME' if same_p else 'DIFF',
              'SAME' if same_b else 'DIFF',
              expect))
        if expect == 'same':
            if not (same_p and same_b):
                print('   !! 预期 no-op，实测改变了输出')
                fails += 1
        else:
            if same_p and same_b:
                print('   !! 功效不足：两个开关都没改变输出（分支没跑到）')
                fails += 1
    print()
    print('RESULT:', 'PASS' if fails == 0 else 'FAIL (%d)' % fails)
    return 0 if fails == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
