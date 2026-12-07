# -*- coding: utf-8 -*-
"""[v2191 · 诊断] `A != B` 那 4 条（fp32、`bx>1`、`k%8!=0`、`m=75`、厚路）到底是什么：
  是我的 fixture 用了**非均匀批**（`py=[0,19,38,56,75]`）触发的本地仪器差异，
  还是 `RadiusRunSegVecF32` 真有 bug？

判据：同一形状改成**均匀批**（`m % bx == 0`）再比一次。
  均匀批 → `A == B` ⇒ 差异来自"非均匀批 + 本机 shim"，且**与平台无关**：
  平台侧 `v2136` 之前的所有包（`v940`/`v2010`…）c2 都走这条厚路，8/8 Pass ⇒ 平台厚路对真形状是正确的。

用法：python -X utf8 -B build/v2191_dbg_batch.py     （复用 `_v2191_out/` 里已编好的可执行，不重编）
"""
import importlib.util
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('v', os.path.join(HERE, 'v2191_verify.py'))
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)

OUTD = v.OUTD
exA = os.path.join(OUTD, '_v2191_A.exe')
exB = os.path.join(OUTD, '_v2191_B.exe')
exB0 = os.path.join(OUTD, '_v2191_B0.exe')
for p in (exA, exB, exB0):
    if not os.path.isfile(p):
        raise SystemExit('缺 %s —— 先跑 python -X utf8 -B build/v2191_verify.py' % p)

spec2 = importlib.util.spec_from_file_location('ab2dt', v.AB)
ab = importlib.util.module_from_spec(spec2)
spec2.loader.exec_module(ab)

TESTS = [
    # (name, m, k, bx, py)  —— 非均匀批 vs 均匀批
    ('nonuni-m75-k5-bx4', 75, 5, 4, [0, 19, 38, 56, 75]),
    ('uni-m76-k5-bx4', 76, 5, 4, [0, 19, 38, 57, 76]),
    ('uni-m75-k5-bx3', 75, 5, 3, [0, 25, 50, 75]),
    ('uni-m75-k5-bx5', 75, 5, 5, [0, 15, 30, 45, 60, 75]),
    ('uni-m76-k5-bx1by4', 76, 5, 1, [0, 19, 38, 57, 76]),
]

print('%-22s %-4s %-4s %-4s | bn0 bn1 | thinC thinP | A==B  B==B0' % ('case', 'm', 'k', 'bx'))
for (name, m, k, bx, py) in TESTS:
    n = 1024
    by = 4 if 'by4' in name else 1
    if by == 1:
        bx_ = bx
        px = [int(round(n * i / bx_)) for i in range(bx_ + 1)]
        seg = bx_ > 1
    else:
        bx_ = bx
        px = [0, n]
        seg = True
    w, bd0, bd1 = v.oracle_run(os.path.join(OUTD, '_cap_oracle.exe'), [(m, k, n)])[(m, k, n)]
    c = v.mk_case(ab, name, n, m, 2, k, 6.0, 0, False, 400, px, py, 'f32')
    outs, th = {}, {}
    for tg, exe, bn in (('A', exA, bd1), ('B', exB, bd1), ('B0', exB0, bd0)):
        o = os.path.join(OUTD, 'dbg.%s.%s.txt' % (name, tg))
        rr, ee = ab.run(exe, c, o, bn, 0, 1, 0)
        outs[tg] = rr
        cc = v.cores_of(ee)
        th[tg] = (sum(1 for x in cc if x['q1'] > x['q0'] and x['thin']),
                  sum(1 for x in cc if x['q1'] > x['q0']))
    print('%-22s %-4d %-4d %-4d | %-3d %-3d | %-5s %-5s | %-5s %-5s'
          % (name, m, k, bx, bd0, bd1,
             '%d/%d' % th['B'], '%d/%d' % th['B0'],
             outs['A'] == outs['B'], outs['B'] == outs['B0']))
