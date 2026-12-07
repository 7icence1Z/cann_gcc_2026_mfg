# -*- coding: utf-8 -*-
"""v2274 专项：让 CSR 臂**真进**（`gO = m*kk*8` 太小会 `!picked`）。

容量关系（v2274 L4266/L4335）：`a0 = hB + nqA*qStep + npA*pSE + stB <= gO = m*kk*8`，
`hB = 1280 + 320*C`（C=1024 时已 328 960 B）⇒ **m=4320 ⇒ gO=414 720 太挤，臂必回退**。
判题 c6 是 `m≈20480` ⇒ 用 `m=20480` 才有 `gO = 1.97 MB`，容量才装得下 C=1024。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v2270_c6run as run  # noqa: E402

CASES = [(('big-m20k-k%d' % k), 8192, 20480, 2, k, 6.000, 'f32', 0, 400, 0)
         for k in (12, 20, 16)]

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
    sys.exit(run.run(pkg, '_v2274big', CASES, 'pass', force_c6=True, bns=(40,)))
