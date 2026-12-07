# -*- coding: utf-8 -*-
"""v2276：找「CSR 臂真进 **且不崩**」的形状（扫 m）。

已定位：m=20480, k=12 的 AV 在 scatter `pSX[dst]`，`dst = INT32_MIN`（读 `cMy` 得 `-0.0f` 位型）
⇒ 该形状下候选循环挑到的配置（hB≈1.31 MB ⇒ C 很大）里 `cMy` 没被正确初始化。
`gO = m*kk*8` 决定候选，所以换 m ⇒ 换配置。本脚本扫 m，找 `true>0 且 PASS` 的点。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v2270_c6run as run  # noqa: E402

CASES = [
    ('c6big-k12-m8192',  8192,  8192, 2, 12, 6.000, 'f32', 0, 400, 0),
    ('c6big-k12-m10240', 8192, 10240, 2, 12, 6.000, 'f32', 0, 400, 0),
    ('c6big-k12-m12288', 8192, 12288, 2, 12, 6.000, 'f32', 0, 400, 0),
    ('c6big-k12-m16384', 8192, 16384, 2, 12, 6.000, 'f32', 0, 400, 0),
]

_DEAD = ('#if 0   /* TEST-ONLY: 喂回 v2270 的 kwCont 探针锚点（v2272 起 ② 已删） */\n'
         '                    bool kwCont = false;\n'
         '                                kwCont = false; break;\n'
         '#endif\n')
_orig = run.ab.SIM.extract_core


def _patched(path):
    core = _orig(path)
    if 'bool kwCont = false;' not in core:
        core = _DEAD + core
    return core


run.ab.SIM.extract_core = _patched

if __name__ == '__main__':
    pkg = sys.argv[1] if len(sys.argv) > 1 else 'v2274-c6-diro1'
    sys.exit(run.run(pkg, '_v2276m', CASES, 'pass', force_c6=True, bns=(40,)))
