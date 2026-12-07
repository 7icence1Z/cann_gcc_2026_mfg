# -*- coding: utf-8 -*-
"""v2268 最终 cycle 账（真计价律版）。

计价律（本仓校准值）：
  向量 op 0.156 cycle/lane；串行 op 发射 ≈73 cycle；UB 标量 7.4；GM 标量 73；1 µs = 1803.75 cycle
形状（FACTS §66 + §63.49.2 真机插桩）：c6 m=20480, bn=40 ⇒ nq=512 查询/核；n∈[4096,8192]
现状：181.770 µs = 327,868 cycle/核 = 640 cycle/查询

两个候选族的物理底价：
  A) 1D 分位桶（等点数桶）+ 批查询：每查询扫描点数 S(B) 由 model.py 实测（fixture r=6 half=400）
     建表 = 每层 5n lane-op（1 CompareScalar + 4 GatherMask，x/j 各两半），L = log2(n/B) 层
  B) 2D 细格：窗内点数 ≈ 几何下界（box 绕圆盘），但每查询要拼 5~25 段不规则行 ⇒ 发射 35 op
     ⇒ 5×7×73 = 2555 cycle/批(8) = 319 cycle/查询，纯发射绑定
"""
import os
import sys

CYC_US = 1803.75
LANE = 0.156
ISSUE = 73.0
NQ = 512
N = 8192
OPS = 7                 # sub, mul, sub, mul, add, cmp, gathermask
T_CUR = 181.770
CUR = 640.0             # cycle/查询（实测反解）
OTHER = CUR - OPS * 512 * LANE   # 现状里不属于"扫描常通量"的部分：发射分摊+命中处理+固定价
# 实测 S(B)（model.py, r=6 half=400；S_min=254）
S = {512: 777, 256: 500, 128: 377, 64: 313, 32: 281, 16: 264}


def main():
    print('现状 %.3f µs ⇒ %.0f cycle/查询；其中 7 op×512 lane 常通量 = %.0f，其余(发射/命中/固定) = %.0f'
          % (T_CUR, CUR, OPS * 512 * LANE, OTHER))
    print('扫描几何下界 S_min = 254 点（2r 在 x 上覆盖的点数）⇒ 任何 x 索引都不可能低于它\n')
    print('%-6s %-3s %-10s %-9s %-9s %-10s %-8s' % ('B', 'L', '建表cyc/q', '扫描cyc/q', '合计cyc/q', '折算µs', '倍数'))
    for B in (512, 256, 128, 64, 32, 16):
        L = 1
        while (1 << L) * B < N:
            L += 1
        build = 5 * N * L * LANE / NQ        # 每层 5n lane-op
        scan = OPS * S[B] * LANE
        tot = build + scan + OTHER
        us = tot * NQ / CYC_US
        print('%-6d %-3d %-10.0f %-9.0f %-9.0f %-10.1f x%.2f'
              % (B, L, build, scan, tot, us, T_CUR / us))
    print('\n注：B=512 一行是本该"免费"的对照 —— 已经没有比它更粗的桶，而它的 S=777 > 512')
    print('    说明现有路径的 512 点粒度已经等于 B=512 分位桶，细桶必须先用建表把这点优势赔进去。\n')
    # 2D 细格
    issue2d = 5 * OPS * ISSUE / 8
    print('2D 细格（5×5 邻域 / 8 查询一批）：发射 %.0f + 常通量 ~%.0f + 建表 ~%.0f ⇒ %.0f cyc/查询 = %.1f µs (x%.2f)'
          % (issue2d, OPS * 12 * LANE, 5 * N * 5 * LANE / NQ,
             issue2d + OPS * 12 * LANE + 5 * N * 5 * LANE / NQ,
             (issue2d + OPS * 12 * LANE + 5 * N * 5 * LANE / NQ) * NQ / CYC_US,
             T_CUR / ((issue2d + OPS * 12 * LANE + 5 * N * 5 * LANE / NQ) * NQ / CYC_US)))
    print('\n要达到 40~60 µs 需 <%.0f~%.0f cyc/查询 ⇒ 比 S_min 常通量(%.0f) 还低 ⇒ 只能靠"把 V→S 与逐命中标量从每查询一次降到每批一次"'
          % (40 * CYC_US / NQ, 60 * CYC_US / NQ, OPS * 254 * LANE))
    need = 40 * CYC_US / NQ
    print('  即：非扫描部分必须从 %.0f 压到 ≤ %.0f cycle/查询（现价的 %.0f%%）'
          % (OTHER, need - OPS * 254 * LANE, 100.0 * (need - OPS * 254 * LANE) / OTHER))


if __name__ == '__main__':
    main()
