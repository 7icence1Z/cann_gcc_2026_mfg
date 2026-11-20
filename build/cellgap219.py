# -*- coding: utf-8 -*-
"""独立交叉核验：不碰 kernel，只用 radius_ref.py 的两个 wrap 格（global vs local）
在 cell_diff 的同一份 PLAN（seed=9000+i）上逐元素比较，得出"两格真实差多少元素"。
若 v219 精确等于 local 格，则 v219 与 global 格的差 == 这个数。"""
import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location('ref_api', os.path.join(ROOT, 'tools', 'ref_api.py'))
ref = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ref)

sys.path.insert(0, os.path.join(ROOT, 'tools'))
import cell_diff  # noqa: E402  取同一份 PLAN，保证用例逐位相同

tot = 0
rows = []
for i, kw in enumerate(cell_diff.PLAN):
    case = ref.gen_case(seed=9000 + i, **kw)
    g = ref.golden(case, 'wrap-attrlocal-global-scan')
    l = ref.golden(case, 'wrap-attrlocal-local-scan')
    d = int((g != l).sum())
    tot += d
    rows.append((i, kw['bx'], kw['by'], d))
print('case bx by  diff')
for r in rows:
    print('%4d %2d %2d %5d' % r)
print('TOTAL diff between the two wrap cells =', tot)

# 顺便：local 格 vs 它自己当然 0；给出每格的形状确认
print('shape =', ref.golden(ref.gen_case(seed=9000, **cell_diff.PLAN[0]),
                            'wrap-attrlocal-local-scan').shape)
