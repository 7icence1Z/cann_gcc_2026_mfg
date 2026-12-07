# -*- coding: utf-8 -*-
"""v2260 的 c5 零收益根因排查：只改输入属性，看 postS 门到底关在哪一条。

`run_suite` 的汇总行已经直接打印 `spOK=` / `poolG=` 计数：
  poolG 小（≈7）   ⇒ postS 生效（跳过整池排）
  poolG ≈ 1057     ⇒ postS 未生效（走的原路）
所以**不需要新插桩**，只要把 c5 形状按 `ignSame` / `m`（⇒ qn）扫一遍。
"""
import importlib.util
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2260-c5c6-combo'

rs = os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py')
spec = importlib.util.spec_from_file_location('run_suite', rs)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

CASES = [
    ('c5-ig0-m5120', 57344, 5120, 3, 64, 6.0, 'f16', 0, False, 400, 1, 1, (40,)),
    ('c5-ig1-m5120', 57344, 5120, 3, 64, 6.0, 'f16', 1, False, 400, 1, 1, (40,)),
    ('c5-ig0-m20k', 57344, 20000, 3, 64, 6.0, 'f16', 0, False, 400, 1, 1, (40,)),
    ('c5-ig0-m512', 57344, 512, 3, 64, 6.0, 'f16', 0, False, 400, 1, 1, (40,)),
    ('c4-ig0-m25600', 24576, 25600, 2, 64, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('c4-ig1-m25600', 24576, 25600, 2, 64, 6.0, 'f32', 1, False, 400, 1, 1, (40,)),
]
mod.CASES[:] = CASES
sys.exit(mod.main(['run_suite.py', PKG]) or 0)
