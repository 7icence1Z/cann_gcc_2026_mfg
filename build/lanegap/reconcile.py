# -*- coding: utf-8 -*-
"""build/lanegap/reconcile.py —— c1/c4「每 lane 40×」的对账算术（只复算，不测、不发炮）。

约束（任务书）：只读源码 + 既有两组计数器；不改任何既有文件；本目录只放报告与本脚本。
本脚本里没有一处"本机实测"：所有输入都是别的 agent 已经落盘的计数/读数，来源见 SRC。
运行：python -X utf8 -B build/lanegap/reconcile.py
"""
import sys
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', newline='\n')

# ---------------------------------------------------------------- 单价（既有标定）
P_VEC_OP = 73.0      # cycle / 条向量指令（发行价；AGENTS §0.7 第 5 条 / floor_probe.PRICE）
P_LANE = 0.156       # cycle / lane（有效价，非峰值 0.0156；FACTS §17.1/§23）
P_UB_SC = 7.4        # cycle / 次 UB 标量访问（radius.cpp L1560 v867 注）
P_GM_SC = 73.0       # cycle / 次 GM 标量访问（v886 68/78、celltab 73.4 ⇒ 73）
P_MASKW = 15.5       # cycle / 掩码字扫描（c6gate 校准）
P_CHAIN_OP = 143.0   # cycle / 条依赖链 op（c4chain L81、FACTS L6929 同源）

GHZ_PROMPT = 1.365   # 题面归一用的时钟（3 014 = 418.653 µs × 1.365 GHz / 189.6）
GHZ_REPO = 1.800     # 本仓 c4roof/c4chain 口径（×1800 ⇒ 3 926）

# ---------------------------------------------------------------- 两个形状（判题）
C1 = dict(n=448, m=75, k=32, d=3, bn=12, lanes=5728.0, cyc_body=111.0,
          ops_vec=8.52, ops_all=20.86, frame_us=6.693)
C4 = dict(n=24025, m=7585, k=64, d=2, bn=40, cells=1058, qsum=7585,
          vec_ops=71274.0, lanes=2841.0, frame_us=418.653, t0_us=12.357, prep_us=1.381)

T0_40, PREP = C4['t0_us'], C4['prep_us']

# ---------------------------------------------------------------- c4 派生计数（全部源码可数）
qpc = C4['qsum'] / C4['bn']              # 每核查询数 189.625
cpc = C4['cells'] / C4['bn']             # 每核 (core,cell) 对 26.45
qn = C4['qsum'] / C4['cells']            # 每格查询数 7.169
al = 245.3                               # Σ(nb·al)/Σqn（qoverlap），与 al64 直方图均值一致
ops = C4['vec_ops'] / C4['qsum']         # 9.398 条向量指令/查询
cyc = C4['frame_us'] * 1e-6 * GHZ_PROMPT * 1e9 / qpc      # 3 014
cyc18 = C4['frame_us'] * 1e-6 * GHZ_REPO * 1e9 / qpc      # 3 975（1.8 GHz 口径）
floor_c4 = (T0_40 + PREP) * 1e-6 * GHZ_PROMPT * 1e9 / qpc  # 98.9
pts_per_q = C4['n'] / C4['qsum']         # 3.168 点/查询

# 阶段 4/5 的 GM 标量存（源码逐点/逐查询可数，DD=2 非 halo 支）
gm_st_per_q = 3.0 * pts_per_q + 3.0 + 1.0     # pSX/pSY/pSJ ×点 + pQX/pQY/pQJ ×查询 + pCN×1
uw_st_per_q = 8.4 * pts_per_q                 # c4roof 勘误：阶段 4 每点 8.4 次 UB 标量（读+写）

# ---------------------------------------------------------------- 桶
A_issue = ops * P_VEC_OP
A_lane = C4['lanes'] * P_LANE
B_gm = gm_st_per_q * P_GM_SC
B_ub = uw_st_per_q * P_UB_SC
B_sort = 243.0                 # c4chain 定值：RadiusSortPoolG ≈1 800/格 ÷ 7.169
B_mask = 124.0                 # c4chain：掩码字扫描（gmsk=7 585=1/查询）
B_row = 93.3 + 13.4            # c4roof：写回 93.3 + 屏障 13.4
C_res = cyc - (A_issue + A_lane + B_gm + B_ub + B_sort + B_mask + B_row)

# c1 侧。分母 = 慢核的查询数 = ceil(m/bn) = 7（census.py L126 同式；不是均值 6.25）
Q_C1 = -(-C1['m'] // C1['bn'])
frame_c1 = C1['frame_us'] * 1e-6 * GHZ_PROMPT * 1e9 / Q_C1   # 1 305
body_c1 = C1['cyc_body']
body_c4 = cyc - floor_c4
lane_c1_body = body_c1 / C1['lanes']
lane_c4_body = body_c4 / C4['lanes']
lane_c4_all = cyc / C4['lanes']
lane_c4_prompt = (cyc - A_issue - 103.0) / C4['lanes']    # 题面的 0.78 口径
lane_c1_all = frame_c1 / C1['lanes']

F = lambda x: '%.1f' % x


def line(tag, a, b, c, d):
    print('%-22s %10s %10s %8s %8s' % (a, b, c, d, tag))


print('=== 输入 ===')
print('c1  n=%d m=%d k=%d D=%d bn=%d  lane/查询=%.0f  机身=%.0f cycle/查询  帧=%.3f µs'
      % (C1['n'], C1['m'], C1['k'], C1['d'], C1['bn'], C1['lanes'], body_c1, C1['frame_us']))
print('c4  n=%d m=%d k=%d D=%d bn=%d  Σqn=%d 格=%d  qn=%.3f 格/核=%.2f 查询/核=%.3f'
      % (C4['n'], C4['m'], C4['k'], C4['d'], C4['bn'], C4['qsum'], C4['cells'], qn, cpc, qpc))
print('    ops/查询=%.3f  lane/查询=%.0f  帧=%.3f µs  ⇒ %.0f cycle/查询（%.3f GHz）/ %.0f cycle/查询（%.3f GHz）'
      % (ops, C4['lanes'], C4['frame_us'], cyc, GHZ_PROMPT, cyc18, GHZ_REPO))
print()

print('=== 逐桶（cycle/查询，题面 %d 口径）===' % round(cyc))
print('%-6s %-30s %9s %8s %10s' % ('桶', '来源', 'cycle/查询', '占比', 'cycle/op'))
rows = [
    ('A1', '9.40 条 × 73（发行价）', A_issue),
    ('A2', '2 841 lane × 0.156', A_lane),
    ('B1', '%.2f 次 GM 标量存 × 73' % gm_st_per_q, B_gm),
    ('B2', '%.1f 次 UB 标量 × 7.4' % uw_st_per_q, B_ub),
    ('B3', 'RadiusSortPoolG（Gather+排序）', B_sort),
    ('B4', '掩码字扫描', B_mask),
    ('B5', '写回 DMA + 屏障', B_row),
    ('C', '未归属（12 DMA/格 调用延迟）', C_res),
]
tot = 0.0
for t, s, v in rows:
    tot += v
    print('%-6s %-30s %9.1f %7.1f%% %10.1f' % (t, s, v, 100 * v / cyc, v / ops))
print('%-6s %-30s %9.1f %7.1f%% %10.1f' % ('合计', '', tot, 100 * tot / cyc, tot / ops))
print()

print('=== 题面四桶（686 / 443 / 1 782 / 103）与本账的关系 ===')
print('  题面 686 + 443 = %.0f  ＝ 本账 A（同一定义）' % (A_issue + A_lane))
print('  题面 1 782 + 103 = %.0f ＝ 本账 B + C = %.0f' % (cyc - A_issue - A_lane, B_gm + B_ub + B_sort + B_mask + B_row + C_res))
print('  但 103 桶只装得下 pCN(73)+屏障(13)+~3 次 UB 标量；阶段 4 的'
      ' %.1f 次 GM 标量存（%.0f cycle）与 %.1f 次 UB 标量（%.0f cycle）无处可去'
      % (gm_st_per_q, B_gm, uw_st_per_q, B_ub))
print('  ⇒ 103 少算 %.0f cycle/查询（%.1f×），1 782 相应多算；总额不变。'
      % (B_gm + B_ub + B_row - 103.0, (B_gm + B_ub + B_row) / 103.0))
print()

print('=== 每格（× %.3f）===' % qn)
print('  全口径 %.0f cycle/格 ；扣发行 686 ⇒ (%.0f−686)×%.3f = %.0f cycle/格（题面 16 653，差 %.1f%%）'
      % (cyc * qn, cyc, qn, (cyc - A_issue) * qn,
         100 * abs((cyc - A_issue) * qn - 16653.0) / 16653.0))
for t, s, v in rows:
    print('    %-3s %9.0f cycle/格  %5.1f%%' % (t, v * qn, 100 * v / cyc))
print()

print('=== 每 lane ===')
print('  c4 整帧 %.4f ; c4 机身 %.4f ; c4 题面 0.78 口径 %.4f ; c1 机身 %.5f ; c1 整帧 %.4f'
      % (lane_c4_all, lane_c4_body, lane_c4_prompt, lane_c1_body, lane_c1_all))
print('  比值：每查询整帧 %.2f× ; 每查询机身 %.1f× ; 每 lane 机身 %.1f× ; 每 lane 题面 %.1f× ; 每 lane 整帧 %.2f×'
      % (cyc / frame_c1, body_c4 / body_c1, lane_c4_body / lane_c1_body,
         lane_c4_prompt / lane_c1_body, lane_c4_all / lane_c1_all))
print()

print('=== 一致性自检 ===')
print('  A+B+C 闭合 : %.2f vs %.2f (%.3f%%)' % (tot, cyc, 100 * abs(tot - cyc) / cyc))
print('  9.4×143    : %.0f  （依赖链价，占 %.1f%%）⇒ 143 = 120（op 自身）+ 23（依赖停等）'
      % (ops * P_CHAIN_OP, 100 * ops * P_CHAIN_OP / cyc))
print('  16 653 与 (3 014−686)×7.169 = %.0f 同源' % ((cyc - A_issue) * qn))
print('  c1 机身/帧 = %.1f%% ；c4 地板+prep/帧 = %.1f%%' % (100 * body_c1 / frame_c1, 100 * floor_c4 / cyc))
