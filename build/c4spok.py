# -*- coding: utf-8 -*-
"""c4spok.py —— 用 v2202_suite 的**真跑**机器，在**判题口径 `m`** 下读 c4 的 spOK 分支。

为什么不用 run_suite 现成的 `csr-c4*` 用例：它们的 `m = 512/1280/1600`，而 `Gs=32 / C=1024` 下
`qn = m/C = 0.5~1.6` ⇒ `qn >= 2` 恒不成立 ⇒ `spOK` 的第一道门就掉，读出来的 `spOK=0` 是 **fixture 假象**。
本脚本只换 `m`（追加 `m=12288 / 24576` 两条），其余完全照抄，看 `sort32 / mrg / calib / spOK / poolG` 怎么变。

用法：python -B build/c4spok.py <包名>
"""
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'v2202_suite'))
sys.path.insert(0, os.path.join(HERE, 'research', '2dtile'))

import run_suite as rs  # noqa: E402

# 判题口径：c4 = D=2, fp32, k=64, ignSame=1, n∈[16k,24k), m 未知但远大于 1600
EXTRA = [
    ('c4j-n16384-m12288', 16384, 12288, 2, 64, 6.0, 'f32', 1, False, 400, 1, 1, (40,)),
    ('c4j-n24576-m12288', 24576, 12288, 2, 64, 6.0, 'f32', 1, False, 400, 1, 1, (40,)),
    ('c4j-n24576-m24576', 24576, 24576, 2, 64, 6.0, 'f32', 1, False, 400, 1, 1, (40,)),
    ('c4j-n16384-m12288-ign0', 16384, 12288, 2, 64, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
]
rs.CASES = EXTRA
sys.exit(rs.main(sys.argv))
