# -*- coding: utf-8 -*-
"""[c4ovh] 由 [LOCAL COUNT] 生成 c4 逐查询价表 + 排名删除表（四步换算，不跳步）。

只做算术，不读内核、不碰任何冻结文件。输出直接贴进 build/c4ovh_REPORT.md。
用法：python -X utf8 -B build\c4ovh_table.py
"""
import math

T_C4 = 422.002          # [REAL] 判题机 c4 时间 / us
TBEST = 80.106          # [REAL] 判题机 tbest(c4) / us
CPQ_JUDGE = 3998.0      # [REAL] 422.002us * 1.8GHz / 7585 查询 ⇒ 每查询 cycle
F = 1.8e9               # [REAL] 判题机主频（给定）
LANG = 0.405465         # ln1.5

# ---- 价格表（只许用这几个价；280 / 8.5 / 15 已作废）----
P_GM = 73.0             # GM 标量读（OPLAW §2：v886 68/78 与 celltab 73.4 定在 73）
P_GM_ST_STAR = 19.7     # 事实 §23④ 反解：逐命中 2 次标量存 = 39.3 cycle/查询 ⇒ 每存 19.65
P_UB = 7.4              # UB 标量访问（radius.cpp L1560 v867 注释）
P_LANE = 0.156          # 向量有效 cycle/lane（FACTS §17.1/§23）
P_BAR = 1.04            # PipeBarrier<PIPE_ALL>（v836：2904 道 ⇒ c4 +0.36%）

# ---- [LOCAL COUNT] 原始读数：bn=40、只跑核 0（判题形状 c4like）、189 条查询 ----
NQ = 189
PH_LANE = {1: 2040, 2: 501818, 3: 63328, 4: 2048, 5: 300344, 6: 113088}
PH2_CORES = 40          # 阶段 2 被 fixture 改成"每核全量扫"⇒ 计数放大 40 倍
GMST_P, GMST_Q, GMST_CN = 1512, 567, 189
BAR = 2535
DCP, DCPW = 223, 278
DCP_B, DCPW_B = 46396, 209440
G_N_GET, G_N_SET = 170030, 166005
STAGE2_SCALAR = 3 * (20180 + 7585)   # 全量扫下阶段 2 的 UB 标量访问数（3/点 + 3/查询）
SORT32_PAIRS, MRGSORT_PAIRS = 4576, 8032
S6_LANE = 120960


def score(t):
    """四步：比值 -> ÷ln1.5 -> +1 -> 100÷。"""
    r = t / TBEST
    x = math.log(r) / LANG
    return 100.0 / (1.0 + x)


def mean_delta(cyc_per_q, base_t=T_C4, cpq=CPQ_JUDGE):
    """删掉 cyc_per_q 后：新 t -> 新单格分 -> 均分增量（1/8 权重）。"""
    t = base_t * (1.0 - cyc_per_q / cpq)
    return t, score(base_t) - score(t) if False else -(score(base_t) - score(t))


S0 = score(T_C4)
print('c4 单格分 = %.4f ; 均分贡献 = %.4f' % (S0, S0 / 8.0))

rows = []      # (构件, 每查询计数, 单价, 价格来源, cycle/查询, 可删?, 标记)


def add(name, cnt, price, src, tag, deletable, note=''):
    c = cnt * price
    rows.append((name, cnt, price, src, c, deletable, tag, note))


# ===== 向量段（0.156/lane）=====
lanes = {}
lanes[1] = PH_LANE[1] / NQ
lanes[2] = PH_LANE[2] / PH2_CORES / NQ
lanes[3] = PH_LANE[3] / NQ
lanes[4] = PH_LANE[4] / NQ
lanes[5] = PH_LANE[5] / NQ
lanes[6] = PH_LANE[6] / NQ
ph_name = {
    1: '阶段1 全局 bbox（8x16 采样规约 + 归约）',
    2: '阶段2 点/查询格号 + 直方图累加（fixture 全量扫，已 ÷40）',
    3: '阶段3 直方图 40 行归约 + 前缀（shHist 分片）',
    4: '阶段4 重排（写游标 Adds 等向量侧）',
    5: '阶段5 逐格 3x3 邻域扫描（距离链 + 掩码 + 压实 + 装池）',
    6: '阶段6 写回（10 条向量 op x totN）',
}
for p in (1, 2, 3, 4, 5, 6):
    add(ph_name[p], lanes[p], P_LANE, '向量有效价 0.156/lane', '[LOCAL COUNT]+[MODEL]', False)

# ===== 标量 GM 存（阶段4 重排落盘）=====
add('阶段4 点侧 GM 标量存 3 次/点（pSX/pSY/pSJ）', GMST_P / NQ, P_GM,
    'GM 标量价 73', '[LOCAL COUNT]+[MODEL]', False)
add('阶段4 查询侧 GM 标量存 3 次/查询', GMST_Q / NQ, P_GM, 'GM 标量价 73', '[LOCAL COUNT]+[MODEL]', False)
add('阶段5 pCN 每查询 1 次 GM 标量存', GMST_CN / NQ, P_GM, 'GM 标量价 73', '[LOCAL COUNT]+[MODEL]', False)

# ===== 屏障 =====
add('PipeBarrier<PIPE_ALL>', BAR / NQ, P_BAR, 'v836：2904 道 ⇒ +0.36%', '[LOCAL COUNT]+[MODEL]', False)

# ===== UB 标量（争议项：价与判题总时冲突）=====
ub = (G_N_GET + G_N_SET - STAGE2_SCALAR + STAGE2_SCALAR / PH2_CORES) / NQ
add('UB 标量 Get/SetValue（阶段2 已 ÷40 修正）', ub, P_UB, 'UB 标量价 7.4', '[LOCAL COUNT]+[MODEL]', False,
    '价 7.4 与 [REAL] 总时冲突，见 §4')

total = sum(r[4] for r in rows)
print('\n总计价 = %.1f cycle/查询 ; [REAL] = %.0f ; 缺口 = %.1f (%.1f%%)'
      % (total, CPQ_JUDGE, CPQ_JUDGE - total, 100 * (CPQ_JUDGE - total) / CPQ_JUDGE))

print('\n| 构件 | 每查询计数 | 单价 | 价格来源 | cycle/查询 | 占 3998 | 口径 |')
print('|---|---|---|---|---|---|---|')
for name, cnt, price, src, c, dele, tag, note in rows:
    print('| %s | %.1f | %g | %s | %.1f | %.1f%% | %s |'
          % (name, cnt, price, src, c, 100 * c / CPQ_JUDGE, tag))

print('\n## 排名删除表（四步换算）')
print('| # | 若删掉 X | 省 cycle/查询 | 新 t (us) | 新 c4 单格分 | 单格 + | 均分 + | 能否删 |')
print('|---|---|---|---|---|---|---|---|')
order = sorted(rows, key=lambda r: -r[4])
for i, (name, cnt, price, src, c, dele, tag, note) in enumerate(order, 1):
    t = T_C4 * (1.0 - c / CPQ_JUDGE) if c < CPQ_JUDGE else float('nan')
    ds = -(S0 - score(t)) if c < CPQ_JUDGE else float('nan')
    print('| %d | %s | %.1f | %.1f | %.3f | %+.3f | %+.3f | 不可删 |'
          % (i, name, c, t, score(t) if c < CPQ_JUDGE else float('nan'), ds, ds / 8.0))

# 残差 = [REAL] 总时 - 只按"价表允许的构件"计价之和（UB 标量那行整体剔除，见 §4）
priced_wo_ub = total - [r[4] for r in rows if 'UB 标量' in r[0]][0]
R = CPQ_JUDGE - priced_wo_ub
print('\n按价表可计价之和（剔除 UB 标量行）= %.1f cycle/查询 ; 残差 R = %.1f (%.1f%%)'
      % (priced_wo_ub, R, 100 * R / CPQ_JUDGE))

print('\n## 残差那一条：每查询一次 V→S 的摊销（不改语义）')
for keep, label in ((1.0, '不动（现状）'), (0.5, 'V→S 次数减半'), (1.0 / 7.0, 'V→S 降到每格 1 次（≈7 查询摊 1 次）'),
                    (0.0, 'V→S 完全消失（上界，物理不可达）')):
    save = R * (1.0 - keep)
    t = T_C4 * (1.0 - save / CPQ_JUDGE)
    ds = score(t) - S0
    print('- %s：省 %.0f cycle/查询 ⇒ t = %.1f us ⇒ 单格 %.3f（%+.3f）⇒ 均分 %+.3f'
          % (label, save, t, score(t), ds, ds / 8.0))

print('\n## 判题机折算校验（[REAL] 交叉核对）')
one = T_C4 / CPQ_JUDGE
print('- 每 1 cycle/查询 = %.4f us = %+.5f 单格分 = %+.5f 均分'
      % (one, score(T_C4 - one) - S0, (score(T_C4 - one) - S0) / 8))
print('- 阶段4 GM 存按判题机反解价 19.7：%.1f cycle/查询（占 %.1f%%）'
      % ((GMST_P + GMST_Q + GMST_CN) / NQ * P_GM_ST_STAR,
         100 * (GMST_P + GMST_Q + GMST_CN) / NQ * P_GM_ST_STAR / CPQ_JUDGE))
print('- 阶段4 GM 存按价表 73：%.1f cycle/查询（占 %.1f%%）'
      % ((GMST_P + GMST_Q + GMST_CN) / NQ * P_GM,
         100 * (GMST_P + GMST_Q + GMST_CN) / NQ * P_GM / CPQ_JUDGE))
