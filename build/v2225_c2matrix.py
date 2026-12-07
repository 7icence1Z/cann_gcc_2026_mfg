# -*- coding: utf-8 -*-
# [v2225] c2 触发条件矩阵：定位 D=2/f32/seg 在薄路径上的错读边界（只用于诊断，不改包）
import io
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'build', 'v2225_c2matrix.json')

# name, n, m, d, k, r, dt, ign, same, half, bx, by, [bn]
R = [
    # --- 1. seg 轴拆分：bx 单独 / by 单独 / 两者 ---
    ('mx-bx2by1-f32', 2048, 28, 2, 8, 6.0, 'f32', 0, False, 400, 2, 1, [4, 8]),
    ('mx-bx1by2-f32', 2048, 28, 2, 8, 6.0, 'f32', 0, False, 400, 1, 2, [4, 8]),
    ('mx-bx2by2-f32', 2048, 28, 2, 8, 6.0, 'f32', 0, False, 400, 2, 2, [4, 8]),
    ('mx-bx2by1-f16', 2048, 28, 2, 8, 6.0, 'f16', 0, False, 400, 2, 1, [4, 8]),
    # --- 2. n 维度：从 448 抬到 2048 ---
    ('mx-n256-bx2by2', 256, 28, 2, 8, 6.0, 'f32', 0, False, 400, 2, 2, [4, 8]),
    ('mx-n1024-bx2by2', 1024, 28, 2, 8, 6.0, 'f32', 0, False, 400, 2, 2, [4, 8]),
    ('mx-n2048-bx2by2', 2048, 28, 2, 8, 6.0, 'f32', 0, False, 400, 2, 2, [4, 8]),
    # --- 3. m 维度（nq 大小）---
    ('mx-m8-bx2by2', 2048, 8, 2, 8, 6.0, 'f32', 0, False, 400, 2, 2, [4, 8]),
    ('mx-m75-bx2by2', 2048, 75, 2, 8, 6.0, 'f32', 0, False, 400, 2, 2, [4, 8]),
    # --- 4. k / D 维度 ---
    ('mx-d3k32-bx2by2', 2048, 28, 3, 32, 6.0, 'f32', 0, False, 400, 2, 2, [4, 8]),
    ('mx-d2k32-bx2by2', 2048, 28, 2, 32, 6.0, 'f32', 0, False, 400, 2, 2, [4, 8]),
    ('mx-d2k64-bx2by2', 2048, 28, 2, 64, 6.0, 'f32', 0, False, 400, 2, 2, [4, 8]),
    # --- 5. 稠密度 ---
    ('mx-r2-bx2by2', 2048, 28, 2, 8, 2.0, 'f32', 0, False, 400, 2, 2, [4, 8]),
    ('mx-r30-bx2by2', 2048, 28, 2, 8, 30.0, 'f32', 0, False, 400, 2, 2, [4, 8]),
    # --- 6. 官方 c2 用例原样（n=4097，应当落厚路径 = 绿）---
    ('mx-official-c2', 4097, 40, 2, 8, 6.0, 'f32', 0, False, 400, 2, 2, [4, 8]),
]

with io.open(OUT, 'w', encoding='utf-8', newline='\n') as f:
    json.dump(R, f, ensure_ascii=False)
print('wrote %s  (%d cases)' % (OUT, len(R)))
