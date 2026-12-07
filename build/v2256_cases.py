# -*- coding: utf-8 -*-
"""生成两组用例 JSON（喂 `v2225_gate.py --cases=file:<json>`）

组 A `bn2040`：判题拓扑 bn=20/40 的薄路径用例（AGENTS §9-⑳ 的硬要求）。
组 B `dense`  ：**H > kk8 的稠密用例** —— T82 之前 28 条薄用例全是 `r=6.0`（稀疏，H <= kk8），
                所以 H3（`GatherMask` 直接写 `cS[rowOff]`，行距只有 kk8）在门禁里**一次都没被逼出来**。
                这批把 `r` 抬到能命中 > kk8 个点的量级（坐标跨度 400，D=3 体积分率 ≈ (r/400)^3·...）：
                  D=3, n=448, k=32, r=60/120 ⇒ 期望 H ≈ 50~200 ⇒ **H > kk8 = 32**
                  D=2, n=2048, k=8,  r=120/260 ⇒ 期望 H ≈ 100~800 ⇒ **H > kk8 = 8**
                这是"撤销 H3"的**硬证据组**：H3 在 → 必红；H3 撤 → 必绿。
"""
import io
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'build')

# 行格式（与 v2225_gate.py 的 file: 分支逐字段对应）：
#   [name, n, m, D, k, r, dtype, pad, bool, span, f1, f2, [bn]]
def row(name, n, m, dd, k, r, dt, b1, b2, bn):
    return [name, n, m, dd, k, r, dt, 0, False, 400, b1, b2, [bn]]

A = []
for bn in (20, 40):
    A.append(row('bn-c1-m75-b%d' % bn, 448, 75, 3, 32, 6.0, 'f32', 1, 1, bn))
    A.append(row('bn-c7-m75-b%d' % bn, 448, 75, 3, 32, 6.0, 'f16', 1, 1, bn))
    A.append(row('bn-c1-m64-b%d' % bn, 1024, 64, 3, 32, 6.0, 'f32', 1, 1, bn))
    A.append(row('bn-c2-m28-b%d' % bn, 2048, 28, 2, 8, 6.0, 'f32', 2, 2, bn))
    A.append(row('bn-c8-m28-b%d' % bn, 2048, 28, 2, 8, 6.0, 'f16', 2, 2, bn))
    A.append(row('bn-c1-m80-b%d' % bn, 2048, 80, 3, 32, 6.0, 'f32', 1, 1, bn))

B = []
for bn in (10, 20):
    for r in (60.0, 120.0):
        B.append(row('dn-c1-m75-b%d-r%d' % (bn, int(r)), 448, 75, 3, 32, r, 'f32', 1, 1, bn))
        B.append(row('dn-c7-m75-b%d-r%d' % (bn, int(r)), 448, 75, 3, 32, r, 'f16', 1, 1, bn))
for bn in (10, 20):
    for r in (120.0, 260.0):
        B.append(row('dn-c2-m28-b%d-r%d' % (bn, int(r)), 2048, 28, 2, 8, r, 'f32', 2, 2, bn))
        B.append(row('dn-c8-m28-b%d-r%d' % (bn, int(r)), 2048, 28, 2, 8, r, 'f16', 2, 2, bn))
B.append(row('dn-c1-m64-b10-r120', 1024, 64, 3, 32, 120.0, 'f32', 1, 1, 10))
B.append(row('dn-c1-m80-b10-r120', 2048, 80, 3, 32, 120.0, 'f32', 1, 1, 10))

C = A + B   # 一次跑完

for name, rows in (('bn2040', A), ('dense', B), ('bn2040_dense', C)):
    p = os.path.join(OUT, 'v2256_cases_%s.json' % name)
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(rows, f, ensure_ascii=False, indent=1)
    print('%-14s %2d 条  -> %s' % (name, len(rows), p))
