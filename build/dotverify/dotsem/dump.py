# -*- coding: utf-8 -*-
"""逐查询证据转储（配套 cmp.py）：把若干关键查询的两行输出并排打印，
用来在 REPORT.md 里给出「第几槽、期望什么、实际什么」的可核对证据。"""
import sys
import os

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cmp  # noqa: E402

CASES = cmp.build_cases()
BY = dict((c[0], c[2]) for c in CASES)
SHOW = [
    ('c01-single-bx1-d2-k4', 0, 4, '单批：扫描序前4 vs 最近4'),
    ('c03-boundary-le-d2-k8', 0, 8, 'd2==r^2 边界 + K>命中数（空槽）'),
    ('c05-multibx2-by3-bge', 4, 4, 'b>=bx：整段应为空'),
    ('c06-bx1-by2', 2, 4, 'bx=1 by=2：b>=bx 的整段应为空'),
    ('c09-wrap-tail-bx2', 0, 6, '非空回绕尾段：第5槽应为 j=7'),
    ('c09-wrap-tail-bx2', 2, 6, '批内 3 命中 + 3 空槽'),
    ('c12-head-ambiguity', 1, 4, '头段歧义用例（A_hits≠∅）'),
]

for (name, q, k, why) in SHOW:
    case = BY[name]
    g = cmp.golden_of(case, cmp.TRUE_CELL)
    v = cmp.run_variant('baseline', case)
    print('%-24s q=%-2d K=%-2d  %s' % (name, q, k, why))
    print('   golden   row0=%s' % [int(z) for z in g[0, q * k:(q + 1) * k]])
    print('   golden   row1=%s' % [int(z) for z in g[1, q * k:(q + 1) * k]])
    print('   baseline row0=%s' % [int(z) for z in v[0, q * k:(q + 1) * k]])
    print('   baseline row1=%s' % [int(z) for z in v[1, q * k:(q + 1) * k]])
    print('')
