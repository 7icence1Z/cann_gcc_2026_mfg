# -*- coding: utf-8 -*-
"""u1660_predict.py -- v1660-union 的**预测逐格 µs 与均分增量**（纯算术，不是实测）。

公式（AGENTS §2 / §0.7(9)(b)）：`score_c = 100 / (1 + ln(t_c/tbest_c)/ln1.5)`，`ln1.5 = 0.405465`，
均分 = 8 格等权。**每格必须走完四步：比值 → ÷0.405465 → +1 → 100÷**（跳一步偏 ~15%）。

输入只有**已发布的预测表**（逐格 µs，全部 `[UNVERIFIED]`）：
  v1650-c3nb2k   §6：c3 64.174 / 57.896（−8% / −17%）
  v1630-fullseg  §6：c6 300.36 / 237.54（−22% / −38%）
  v1620-us4qreg  §6：c1 8.7575/8.6650/8.4800、c2 7.2194/7.1989/7.1578、c7 8.8905/8.7980/8.6130、
                     c8 7.2764/7.2559/7.2148（nc = 1 / 2 / 4 条查询/核）
  c4/c5 不动（v1640 已被判题否掉 ⇒ 584.988 / 266.638 原样）
**唯一一处修正**：c8 在 union 里 `NB` 从 2048 抬到 3008（census: c8 是 D=2 fp16）⇒ 块数 ×2048/3008 = 0.681
⇒ v1620 的**每查询×每块**省额按 0.681 折 —— 这是三个机制里**唯一**真正互相吃收益的地方。

用法：python -X utf8 -B build\\u1660_predict.py
"""
import math
import sys

sys.stdout.reconfigure(encoding='utf-8')
LN15 = 0.405465
TBEST = [5.130, 4.527, 32.367, 85.356, 67.390, 38.860, 5.197, 4.660]
BASE = [8.850, 7.240, 69.754, 584.988, 266.638, 385.774, 8.983, 7.297]
NAMES = ['c1', 'c2', 'c3', 'c4', 'c5', 'c6', 'c7', 'c8']


def score(t, tb):
    r = t / tb                 # ① 比值
    x = math.log(r) / LN15     # ② ÷ ln1.5
    y = 1.0 + x                # ③ +1
    return 100.0 / y           # ④ 100÷


def mean(ts):
    return sum(score(t, b) for t, b in zip(ts, TBEST)) / 8.0


# 三档：low(保守) / mid / high(乐观)
SC = {
    'low':  [8.7575, 7.2194, 64.174, 584.988, 266.638, 300.36, 8.8905, 7.297 - 0.0206 * 0.681],
    'mid':  [8.6650, 7.1989, 61.035, 584.988, 266.638, 268.95, 8.7980, 7.297 - 0.0412 * 0.681],
    'high': [8.4800, 7.1578, 57.896, 584.988, 266.638, 237.54, 8.6130, 7.297 - 0.0822 * 0.681],
}
NCTXT = {'low': 'nc=1', 'mid': 'nc=2', 'high': 'nc=4'}

base_mean = mean(BASE)
print('== v1660-union 预测（[UNVERIFIED]，全部本地算术，无 NPU）==')
print('基线 = v940-c2vec；均分复算 = %.3f（ALLROADS §0 记 33.595）' % base_mean)
assert abs(base_mean - 33.595) < 0.02, base_mean
print('')
hdr = '  %-3s %9s %9s | %7s %7s | %7s %7s | %7s %7s' % (
    '格', 'baseline', 'tbest', 'low µs', 'low 分', 'mid µs', 'mid 分', 'high µs', 'high 分')
for tag in ('low', 'mid', 'high'):
    print('--- 档 %s（µs 四格 %s）---' % (tag, NCTXT[tag]))
    print(hdr)
    for i, nm in enumerate(NAMES):
        print('  %-3s %9.3f %9.3f | %7.3f %7.2f | %7.3f %7.2f | %7.3f %7.2f'
              % (nm, BASE[i], TBEST[i], SC['low'][i], score(SC['low'][i], TBEST[i]),
                 SC['mid'][i], score(SC['mid'][i], TBEST[i]),
                 SC['high'][i], score(SC['high'][i], TBEST[i])))
    m = mean(SC[tag])
    print('  均分 %.3f  Δ = %+.3f' % (m, m - base_mean))
    print('')

print('== 四步明细（mid 档；给出每格的 ①比值 ②÷0.405465 ③+1 ④100÷）==')
for i, nm in enumerate(NAMES):
    t = SC['mid'][i]
    r = t / TBEST[i]
    x = math.log(r) / LN15
    print('  %-3s t=%8.3f / tbest=%6.3f -> r=%.4f -> ln r/0.405465=%.4f -> 1+x=%.4f -> %.3f 分（基 %.3f，Δ%+.3f）'
          % (nm, t, TBEST[i], r, x, 1 + x, 100.0 / (1 + x), score(BASE[i], TBEST[i]),
             100.0 / (1 + x) - score(BASE[i], TBEST[i])))

lo, mid, hi = mean(SC['low']), mean(SC['mid']), mean(SC['high'])
# 未按 0.681 折价的 v1620 c8 值（= 上游 §6 原文），用来量出"竞争"到底吃掉了多少
UNSC = {'low': 7.2764, 'mid': 7.2559, 'high': 7.2148}
print('')
print('== 加和 vs 折扣 ==')
print('  三个上游包自己公布的预期均分：v1650 +0.53…+0.82、v1630 +0.19…+0.41、v1620 +0.16…+0.48')
print('  相加 = +0.88…+1.71；本脚本按逐格 µs 复算 = %+.3f…%+.3f（mid %+.3f）'
      % (lo - base_mean, hi - base_mean, mid - base_mean))
for tag in ('low', 'mid', 'high'):
    un = list(SC[tag])
    un[7] = UNSC[tag]
    print('  %-4s 未折价均分 %.3f ⇒ 折价吃掉 %.3f 均分（c8 一项，31.9%% 的块数缩减）'
          % (tag, mean(un) - base_mean, mean(un) - mean(SC[tag])))
print('  ⇒ 三个机制在本 union 里**按加和记账是安全的**：竞争项（c8 的 v1650×v1620）最多吃掉 0.02 均分，')
print('    远小于三档之间自身 1.2 分的跨度 ⇒ 报账用加和，不引入折扣系数。')
print('  ⚠️ 若判题 c3 的 k > 64（k 只知 ≥64），c3 的 segGate = nq·k 会 >4096 ⇒ v1630 的分段臂也会开，')
print('     那时 v1650 的块数下降会同时缩小 v1630 的段数 ⇒ 两机制在 c3 上竞争，union 应 < 加和。这是预登记反证之一。')
print('')
print('== 预登记反证（union 整体）==')
print('  R1 c1 与 c7 必须**同步**下降（v1620 的主判据）：c1 ≥ 8.80 且 c7 ≥ 8.93 ⇒ v1620 未兑现。')
print('  R2 c3 必须 ≤ 66.0（v1650 的 −8%% 下限 64.174 加噪声）且 c6 必须 ≤ 340（v1630 的 −22%% 下限 300.36 加噪声）；')
print('     两格都不动 ⇒ 该机制在判题机上被 segGate / 路由挡住。')
print('  R3 c4 ≥ 570 ∧ c5 ≥ 255 ⇒ 与 v1640 那发的反证同形：说明叠加没有把 cells 臂之外的东西带进来（c4/c5 应**逐位不变**）。')
print('  R4 均分 < 33.60（即 Δ < 0）⇒ union 有负向耦合（体积税/UB 布局移动），立即停线。')
