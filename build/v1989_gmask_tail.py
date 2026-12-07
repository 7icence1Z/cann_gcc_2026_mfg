# -*- coding: utf-8 -*-
"""v1989-gmask-all8 · 四臂 × 尾部投毒专项门禁（**新建脚本，不是常设门禁**）。

本包唯一机制变量 = 解交错的 `Gather` 换成 `GatherMask` + 常量用户掩码。它落在**四个臂**里：
  ① `RadiusSmallDirect`（c1/c7）    ② `RadiusGridScan`（c2/c3/c8）
  ③ `RadiusCellLoad`（c4/c5）       ④ `RadiusUbDirect`（c6）
常设五门只能覆盖 ② ③（见 `v1989_gmask_lib.py` 的两条盲点说明），① 需要 `SMALL_US=true`、
④ 需要注入 `a.bn/a.bid`。本脚本逐臂用 `mode` 把两条盲点补上，并对**每个臂**都跑
"`n` 不是 8 的倍数"的尾部格 —— 那正是本包最危险的地方：
  `GatherMask` 落盘按 32 B（= 8 lane）取整，所以投毒**必须**排在它之后：
  ①`GatherMask` 写 `[0, nvu)` → ②`PipeBarrier<PIPE_ALL>` → ③标量补 `[nvu, nvu8)` 的 `GRID_FAR`
  → ④`Duplicate` 填 `[nvu8, al)`。顺序颠倒（先投毒）就会被 32 B 取整覆写掉前一段。
   ⇒ n=777/2100/4099/8191/1023/1031 这些格子**只有**本脚本会跑到。

每格同时打印 `gath/gmsk`（`shim2dt.h` 的全局计数）：父包 `gath>0` → 本包 `gath==0` 且
`Δgmsk ≡ Δgath`，即"每一次解交错 `Gather` 都被 `GatherMask` 顶替、无一路回退到标量链"。

用法：python -B build\\v1989_gmask_tail.py [包名] [--parent=<父包>]
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v1989_gmask_lib as L   # noqa: E402

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
PKG = argv[0] if argv else 'v1989-gmask-all8'
PARENT = None
for a in sys.argv[1:]:
    if a.startswith('--parent='):
        PARENT = a.split('=', 1)[1]

B1 = (1,)
B40 = (1, 40)

#  name                  n      m     d  k    r     dtype  mode  bns
ROWS = [
    # ---- ② `RadiusGridScan`（k%8==0 ⇒ UbDirect 不进；m<512 ⇒ cells 不进）----
    ('gs-n777-d2-k8',      777,   40, 2,  8, 6.0, 'f32', 0, B40),
    ('gs-n2100-d3-k8',    2100,   40, 3,  8, 6.0, 'f32', 0, B40),
    ('gs-n1031-d2-f16',   1031,   40, 2,  8, 6.0, 'f16', 0, B40),
    ('gs-n4099-d2-k8',    4099,   40, 2,  8, 6.0, 'f32', 0, B40),
    # ---- ④ `RadiusUbDirect`（mode bit1 = 注入 bn/bid；k%8!=0 是它的入口闸）----
    ('ub-n777-k10',        777,   40, 2, 10, 6.0, 'f32', 2, B40),
    ('ub-n4099-k10',      4099,   40, 2, 10, 6.0, 'f32', 2, B40),
    ('ub-n8191-k10',      8191,   40, 2, 10, 6.0, 'f32', 2, B40),
    ('ub-n600-k20',        600,   40, 2, 20, 6.0, 'f32', 2, B40),
    ('ub-n1023-k7',       1023,   40, 2,  7, 6.0, 'f32', 2, B40),
    # ---- ① `RadiusSmallDirect`（mode bit0 = 强制 SMALL_US；快路要求 nq<=16）----
    ('sd-n777-d2-k8',      777,   13, 2,  8, 6.0, 'f32', 1, B40),
    ('sd-n777-d3-k8',      777,   13, 3,  8, 6.0, 'f32', 1, B40),
    ('sd-n777-d2-k8-f16',  777,   13, 2,  8, 6.0, 'f16', 1, B40),
    ('sd-n4097-d3-k16',   4097,   13, 3, 16, 6.0, 'f32', 1, B40),
    # ---- ③ `RadiusCellLoad`（armWorth = n*0.1091 − 1400 − 128n/m = +1127 > 0）----
    ('cells-n32768-d2',  32768, 4000, 2,  8, 6.0, 'f32', 0, B1),
    ('cells-n32768-d3',  32768, 4000, 3,  8, 6.0, 'f32', 0, B1),
]

bad = L.main_check(PKG, PARENT, ROWS, '四臂 × 尾部投毒专项')
sys.exit(0 if bad == 0 else 1)
