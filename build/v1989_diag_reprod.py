# -*- coding: utf-8 -*-
"""一次性诊断 3：`ub-n777-k10` 的 `gmsk` 读数为什么不复现（84 vs 128 vs 126）。

三个 exe（同一份源码、同一份驱动、同一份用例数据、同 `mode=2 bn=1`）各跑 3 遍：
  · 同一个 exe 内 3 遍 **不同** ⇒ shim/harness 里有不确定性（真实风险，要查）；
  · 同一个 exe 内 3 遍 **相同**、跨 exe 不同 ⇒ exe 之间唯一的差别是"UB 未初始化的垃圾值"，
    属于本地 shim 的布局差异，**不能当内核证据**（只要 `gath` 与 `A==B` 稳定即可用）。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v1989_gmask_lib as L   # noqa: E402

EXES = [
    ('tail-B', os.path.join(L.OUTD, '_A_v1989-gmask-all8_B.exe')),
    ('diagarm-full', os.path.join(L.OUTD, '_A_v1989-gmask-all8_FULL_v1989_gmask_all8.exe')),
    ('diagcall-full', os.path.join(L.OUTD, '_A_v1989-gmask-all8_EF_v1989_gmask_all8.exe')),
    ('diagarm-cut', os.path.join(L.OUTD, '_A_UP_UP_build_v1989_arms_diag_noub_ours_NOUB_v1989_gmask_all8.exe')),
]
L.make_drv()
c = L.case('ub-n777-k10', 777, 40, 2, 10, 6.0, 'f32')
for tag, exe in EXES:
    if not os.path.isfile(exe):
        print('  缺 %s' % os.path.basename(exe))
        continue
    row = '  %-14s' % tag
    for rep in range(3):
        out = os.path.join(L.OUTD, 'R.%s.%d.txt' % (tag, rep))
        raw, err = L.runm(exe, c, out, 1, 2)
        ct = L.counts(err) or {}
        row += ' | %s/%s' % (ct.get('gath'), ct.get('gmsk'))
    print(row)
