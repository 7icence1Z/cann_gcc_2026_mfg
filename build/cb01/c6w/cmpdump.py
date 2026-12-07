# -*- coding: utf-8 -*-
"""[v1360-c6w] 自建对拍诊断（只读 _suite 的落盘文本，不改任何既有脚本）。

用法: python -B build/cb01/c6w/cmpdump.py <case名> [最大条数]
输出: 按 (行, 查询, 槽) 列出 A(标量链) vs B(向量臂) 的差异，并统计"空槽翻成值/值翻成空槽"。
"""
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
SUITE = os.path.join(ROOT, 'build', 'research', '2dtile', '_suite')
PKG = 'v1360-c6w'


def load(path):
    with io.open(path, 'r', encoding='utf-8') as f:
        toks = f.read().split()
    E = int(toks[0])
    row0 = [int(t) for t in toks[1:1 + E]]
    row1 = [int(t) for t in toks[1 + E:1 + 2 * E]]
    return E, row0, row1


def main():
    case = sys.argv[1]
    lim = int(sys.argv[2]) if len(sys.argv) > 2 else 20
    pa = os.path.join(SUITE, '%s.%s.A.txt' % (PKG, case))
    pb = os.path.join(SUITE, '%s.%s.B.txt' % (PKG, case))
    EA, a0, a1 = load(pa)
    EB, b0, b1 = load(pb)
    assert EA == EB, (EA, EB)
    k = int(os.environ.get('KK', '0'))
    nbad0 = sum(1 for i in range(EA) if a0[i] != b0[i])
    nbad1 = sum(1 for i in range(EA) if a1[i] != b1[i])
    print('case=%s  E=%d  不一致: row0 %d / row1 %d' % (case, EA, nbad0, nbad1))
    shown = 0
    for row, (va, vb) in ((0, (a0, b0)), (1, (a1, b1))):
        for i in range(EA):
            if va[i] == vb[i]:
                continue
            if shown >= lim:
                break
            q = i // k if k else -1
            s = i % k if k else -1
            print('  row%d  idx=%-7d q=%-5d slot=%-3d  A=%-8d B=%-8d  %s'
                  % (row, i, q, s, va[i], vb[i], '空槽/值翻转' if (va[i] == -1) != (vb[i] == -1) else '值不同'))
            shown += 1
        if shown >= lim:
            break
    # 统计翻转方向
    fwd = sum(1 for i in range(EA) for (x, y) in ((a1[i], b1[i]),) if x == -1 and y != -1)
    bwd = sum(1 for i in range(EA) for (x, y) in ((a1[i], b1[i]),) if x != -1 and y == -1)
    fwd0 = sum(1 for i in range(EA) for (x, y) in ((a0[i], b0[i]),) if x == -1 and y != -1)
    bwd0 = sum(1 for i in range(EA) for (x, y) in ((a0[i], b0[i]),) if x != -1 and y == -1)
    print('  row0: -1->值 %d 条, 值->-1 %d 条' % (fwd0, bwd0))
    print('  row1: -1->值 %d 条, 值->-1 %d 条' % (fwd, bwd))


main()
