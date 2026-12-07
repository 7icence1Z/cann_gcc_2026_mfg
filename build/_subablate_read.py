# -*- coding: utf-8 -*-
"""读 `_suite_vec.py` 的落盘结果，逐格打印「A 列活值 / B 列活值 / 差值」。

用途：`ops/radius/v394~v398` 五个消融探针包的 NOTES.md §5 那张表就是本脚本的输出。
      （探针故意改坏语义 ⇒ 套件必然 FAIL，必须逐格说清"哪些不一致是故意的"。）

用法： python -X utf8 -B build\\_subablate_read.py [包名...]
       不给包名 ⇒ 五个消融探针全跑。
"""
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
SUITE = os.path.join(HERE, 'research', '2dtile', '_suite')

# 套件里 **fp32 且 K>=64** 的 6 格（= 探针门 `(!FP16) && (kk >= 64)` 唯一能命中的形状）
GATED = ['fullk64-d3-n1025', 'sparse-k64-d2-n2049', 'sparse-k128-d2-n2049',
         'm75-k64-d2-n256', 'm75-k128-d2-n256', 'n4097-d3-k64']
PKGS = ['v394-ab-nohit', 'v395-ab-nogm', 'v396-ab-noarith', 'v397-ab-nskip', 'v398-ab-negctl']


def load(pkg, case, col):
    p = os.path.join(SUITE, '%s.%s.%s.txt' % (pkg, case, col))
    if not os.path.isfile(p):
        return None
    t = io.open(p, encoding='utf-8').read().split()
    return int(t[0]), [int(x) for x in t[1:]]      # 首行是槽数 m·K，其余是 2·m·K 个值


def main():
    pkgs = [a for a in sys.argv[1:] if not a.startswith('-')] or PKGS
    for pkg in pkgs:
        print('== %s ==' % pkg)
        print('  %-22s %8s %8s %8s %8s' % ('case', 'm*K', 'A活值', 'B活值', '差值'))
        for c in GATED:
            a = load(pkg, c, 'A')
            b = load(pkg, c, 'B')
            if a is None or b is None:
                print('  %-22s  未跑' % c)
                continue
            nA = sum(1 for x in a[1] if x != -1)
            nB = sum(1 for x in b[1] if x != -1)
            d = sum(1 for x, y in zip(a[1], b[1]) if x != y)
            tag = '' if d else ('   <- 空金标准，探针天然不可见' if nA == 0 else '   <- 一致')
            print('  %-22s %8d %8d %8d %8d%s' % (c, a[0], nA, nB, d, tag))
        print('')
    return 0


if __name__ == '__main__':
    sys.exit(main())
