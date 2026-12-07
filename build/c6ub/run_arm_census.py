# -*- coding: utf-8 -*-
"""run_arm_census.py —— 复用冻结脚本 `build/c6_arm_census.py`，只做两件事：
  ① 把它的输出目录改到 `build/c6ub/_out`（本会话的写域）；
  ② 在它的 EXTRA 表后面补 c6 的 (n,k) 网格（k%8 与 n>=4096 两个分界的交叉）。

不改 `build/c6_arm_census.py` 一个字节；所有补丁只打在编译期 TU 文本上。
用法：python -X utf8 -B build/c6ub/run_arm_census.py [<包名> ...]
"""
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.dirname(HERE)
sys.path.insert(0, BUILD)
sys.path.insert(0, os.path.join(BUILD, 'v2202_suite'))

import run_suite as RS        # noqa: E402
RS.OUTD = os.path.join(HERE, '_out')
os.makedirs(RS.OUTD, exist_ok=True)

import c6_arm_census as C     # noqa: E402

# 冻结脚本 `patch()` 按 4 元组解包，而它的 `_cnt()` 只回 3 元组（既有 bug，不改源文件）
# ⇒ 在内存里补上臂名。
_NAMES = ('qc', 'ub', 't4', 'gs', 'csr')
C.ARMS = [( _NAMES[i], ) + tuple(C.ARMS[i]) for i in range(len(C.ARMS))]
assert all(len(t) == 4 for t in C.ARMS), C.ARMS

# v2571 里 `qy0/qy1.SetValue(q, yf[..])` 有两处（L1027 GridScan / L1466 Tile4Scan）；
# 冻结脚本的锚点只覆盖前者。这里换成 GridScan 那一处的**唯一**三行锚点，语义不变。
_YR2 = ('                    __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y)'
        ' + (qbase + q) * DD;\n'
        '                    qy0.SetValue((uint32_t)q, yf[0]);\n'
        '                    qy1.SetValue((uint32_t)q, yf[1]);')
C.YR = _YR2

# `RadiusChainBatch<float>(...)` 在 v2571 出现 2 次（Tile4Scan + GridScan），而 `build_exe`
# 只接受"锚点唯一"的替换 ⇒ 把冻结脚本那条 `g_cb` 插桩去掉（本会话不需要它，
# 向量指令条数由 probe_ub.py 的 g_n_vec 直接给）。
_orig_patch = C.patch


def _patch_no_cb(pkg):
    _orig_patch(pkg)
    n0 = len(RS.INJ)
    RS.INJ = [e for e in RS.INJ if 'g_cb' not in e[1]]
    print('[c6ub] 去掉 g_cb 插桩：INJ %d -> %d' % (n0, len(RS.INJ)))


C.patch = _patch_no_cb

# (name, n, m, d, k, r, dt, ign, same, hf, bx, by, bns)
C.EXTRA = [
    ('n1960-m15232-k32-r6',  1960, 15232, 2, 32, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('n1960-m15232-k17-r6',  1960, 15232, 2, 17, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('n1960-m15232-k31-r6',  1960, 15232, 2, 31, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('n754-m15232-k17-r6',    754, 15232, 2, 17, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('n754-m15232-k32-r6',    754, 15232, 2, 32, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('n4096-m15232-k17-r6',  4096, 15232, 2, 17, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('n4096-m15232-k32-r6',  4096, 15232, 2, 32, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('n5184-m15232-k17-r6',  5184, 15232, 2, 17, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('n300-m15232-k17-r6',    300, 15232, 2, 17, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
]

if __name__ == '__main__':
    pkgs = [a for a in sys.argv[1:] if not a.startswith('--')] or ['v2571-yub']
    sys.exit(C.main(['c6_arm_census'] + pkgs))
