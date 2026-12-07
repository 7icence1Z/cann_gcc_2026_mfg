# -*- coding: utf-8 -*-
"""在 build/ubgrid/_out 下跑 build/real_shape_bn40.py 的 c4 判题形状夹具。

冻结目录零写入：只把 run_suite.OUTD / ab2dt.CASE 重定向到 build/ubgrid/_out。
插桩逻辑原样沿用（`qsum` 锚点在 v2571 的 4 棵互斥分支里各出现一次，
每核只执行其中一棵 ⇒ Σnq 仍应等于 m；见 run 后报告）。

用法：python -X utf8 -B build/ubgrid/wrap_fixture.py [包名]
"""
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build'))

OUTD = os.path.join(ROOT, 'build', 'ubgrid', '_out')
os.makedirs(OUTD, exist_ok=True)

import run_suite as RS  # noqa: E402

RS.OUTD = OUTD
RS.ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

import real_shape_bn40 as F  # noqa: E402

if len(sys.argv) > 1:
    F.PKG = sys.argv[1]


class Tee(object):
    def __init__(self, a, b):
        self.a = a
        self.b = b

    def write(self, s):
        self.a.write(s)
        self.b.write(s)
        return len(s)

    def flush(self):
        self.a.flush()
        self.b.flush()


log = io.open(os.path.join(ROOT, 'build', 'ubgrid', 'fixture.out'), 'w',
              encoding='utf-8', newline='\n')
old = sys.stdout
sys.stdout = Tee(old, log)
try:
    F.main()
finally:
    sys.stdout = old
    log.close()
