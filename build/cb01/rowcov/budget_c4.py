# -*- coding: utf-8 -*-
"""把 last.json 里的实测条数 × 单价，重建成 c4 机身预算，并与 1635 cycle/查询 对账。

单价**全部照抄 lead 的口径**（不自造）：
  依赖向量 op   = max(73, lanes*0.036)
  GatherMask    = lanes/32
  Gather        = lanes/5
  GM 标量读     <= 224（上界；qvs 用 280）
  GM 标量存     = 0.53
  UB 标量访问   = 8.5
  屏障          = 1.04
块 DMA 没有单价 ⇒ 由对账残差反解（这就是唯一允许的"未知项"）。
"""
import io
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
J = json.load(io.open(os.path.join(HERE, '_out_c4', 'last.json'), encoding='utf-8'))
M = J['m']
CORES = len(J['cores'])
TARGET = 1635.0          # qvs：584.988 us * 1.8 GHz / (25757/40) = 1635
CYC_PER_US = 1.8e9
OPK = ('vec', 'cmp', 'gmsk', 'gath', 'dcc', 'get', 'set', 'bar')


def tot(key):
    return sum(c.get(key, 0) for c in J['cores'])


def ph(phase, key):
    """phase: 0=整个 QueryCells 调用, 1=Rows, 2=Group(含 Exact), 3=Exact."""
    i = OPK.index(key)
    return sum(c['P%d' % phase][i] for c in J['cores'])


def pq(key):
    return tot(key) / float(M)


def own(key):
    """Group 自身 = phase2 - phase3（phase2 含 Exact）。"""
    return (ph(2, key) - ph(3, key)) / float(M)


P_GM_R = 224.0
P_UB = 8.5
P_ST = 0.53
P_BAR = 1.04


def p_vec(lanes):
    return max(73.0, lanes * 0.036)


LANES = 2048.0
AL = tot('flush_al') / float(tot('ex_calls'))
AL = (int(AL) + 63) & ~63
PV = p_vec(LANES)
rows = []


def add(grp, name, cnt, price):
    rows.append((grp, name, cnt, price, cnt * price))


hits = pq('hit_store')
# --- 精确复核（每查询） ---
add('Exact', 'RadiusLoadPoint 的 2 次 GM 标量读（查询坐标）', 2.0 * pq('grp_loadp'), P_GM_R)
add('Exact', '逐命中 ids.GetValue（UB 读）', hits, P_UB)
add('Exact', '复核算术 5 条（Adds*2/Mul*2/Add，al=%d）' % AL, 5.0, p_vec(AL))
add('Exact', 'CompareScalar（al=%d）' % AL, 1.0, p_vec(AL))
add('Exact', 'GatherMask（al=%d）' % AL, 1.0, AL / 32.0)
add('Exact', '命中写回 2 次 GM 标量存', 2.0 * hits, P_ST)
add('Exact', '空槽 (-1,-1) 2 次 GM 标量存', 2.0 * pq('tail_fill'), P_ST)
add('Exact', 'counts/rows/ys 的 UB 访问（4 读 2 写）', 6.0, P_UB)
add('Exact', 'PipeBarrier', ph(3, 'bar') / float(M), P_BAR)
# --- Rows 分类（2048 lane） ---
add('Rows', 'CompareScalar', ph(1, 'cmp') / float(M), PV)
add('Rows', 'GatherMask', ph(1, 'gmsk') / float(M), LANES / 32.0)
add('Rows', 'Gather', ph(1, 'gath') / float(M), LANES / 5.0)
add('Rows', 'UB 读（掩码字 32*2DD + 每命中 1）', ph(1, 'get') / float(M), P_UB)
add('Rows', 'UB 写（rows.SetValue + 掩码字）', ph(1, 'set') / float(M), P_UB)
add('Rows', 'PipeBarrier', ph(1, 'bar') / float(M), P_BAR)
# --- 建候选 Group 自身 ---
add('Group', '算术 10 条/slab（Maxs/Mins/Sub/Mul/Add/Adds）',
    own('vec') - own('cmp') - own('gmsk'), PV)
add('Group', 'CompareScalar', own('cmp'), PV)
add('Group', 'GatherMask', own('gmsk'), LANES / 32.0)
add('Group', 'Gather', own('gath'), LANES / 5.0)
add('Group', 'UB 读（rows/counts 逐查询 + 点坐标尾写）', own('get'), P_UB)
add('Group', 'UB 写（ys.SetValue/零计数/垫片）', own('set'), P_UB)
add('Group', 'PipeBarrier', own('bar'), P_BAR)
# --- 每核建表 = phase0 - rows - group ---
for nm, k, price in (('UB 写（stride/serial 表）', 'set', P_UB), ('算术（倍长 serial）', 'vec', PV),
                     ('PipeBarrier', 'bar', P_BAR), ('UB 读', 'get', P_UB)):
    c = (ph(0, k) - ph(1, k) - ph(2, k)) / float(M)
    if c > 1e-9:
        add('Setup', nm, c, price)
# --- 其它 GM 标量读 ---
add('GM读', 'RadiusCellLoad 尾点（每 slab 末残余点）', 2.0 * pq('tailp'), P_GM_R)
add('GM读', '每核 32 个采样点（建 cuts）', 2.0 * 32.0 * CORES / float(M), P_GM_R)

s = sum(r[4] for r in rows)
dma = (ph(0, 'dcc')) / float(M)
resid = TARGET - s
print('每查询预算（m=%d, 核=%d, 每核 %.1f 查询, al=%d, h=%.2f）'
      % (M, CORES, M / float(CORES), AL, J['h_mean']))
print('| 组 | 项 | 条数/查询 | 单价 | cycle/查询 | 占比 |')
print('|---|---|---|---|---|---|')
for g, n, c, p, v in rows:
    print('| %s | %s | %.3f | %.2f | **%.1f** | %.1f%% |' % (g, n, c, p, v, 100.0 * v / TARGET))
print('| DMA | 块搬运（DataCopy 2048 lane） | %.4f | 反解 | **%.1f** | %.1f%% |'
      % (dma, resid, 100.0 * resid / TARGET))
print('| | **合计** | | | **%.1f** | 100%% |' % (s + resid))
print()
print('已知项合计 = %.1f，目标 = %.1f，残差 = %.1f ⇒ 隐含块 DMA 单价 = %.1f cycle/次'
      % (s, TARGET, resid, resid / dma if dma else 0))
big3 = 2.0 * pq('grp_loadp') * P_GM_R + hits * P_UB + 5.0 * p_vec(AL)
print('三大腿 = %.1f（%.1f%%）= GM 坐标读 %.0f + 逐命中 UB 读 %.0f + 复核算术 %.0f'
      % (big3, 100.0 * big3 / TARGET, 2.0 * pq('grp_loadp') * P_GM_R, hits * P_UB, 5.0 * p_vec(AL)))
print('整行写回（fast path）实测 = %d 次 / %d 查询 ⇒ %.2f cycle/查询（qvs 记 250）'
      % (tot('fast_ok'), M, 250.0 * tot('fast_ok') / float(M)))
print('GM 读若取 qvs 的 280 ⇒ 总价 %.1f（比对 224 高 %.1f）'
      % (s + 56.0 * (2.0 * pq('grp_loadp') + 2.0 * pq('tailp') + 64.0 * CORES / float(M)) + resid,
         56.0 * (2.0 * pq('grp_loadp') + 2.0 * pq('tailp') + 64.0 * CORES / float(M))))
print('al 从 %d 砍半的预测收益 = %.1f cycle/查询（只有 GatherMask 按 lane 计价）'
      % (AL, AL / 32.0 - (AL // 2) / 32.0))
GMQ = 2.0 * pq('grp_loadp') * P_GM_R
HITQ = hits * P_UB + 2.0 * hits * P_ST
print('删掉 2 次 GM 坐标读的预测收益 = %.0f cycle/查询 = %.0f us（每核 643.9 查询）'
      % (GMQ, GMQ * (M / float(CORES)) / 1800.0))
print('删掉逐命中链（37.4 UB 读 + 74.8 GM 存）的预测收益 = %.0f cycle/查询 = %.0f us'
      % (HITQ, HITQ * (M / float(CORES)) / 1800.0))
print('删掉全部 6 条向量指令的预测收益 = %.0f cycle/查询 = %.0f us'
      % (365.0 + 73.0, (365.0 + 73.0) * (M / float(CORES)) / 1800.0))
print('地面：6 条向量指令 * 73 = %.0f cycle/查询（target 220）' % (6 * 73.0))
print('现价 1635 cycle/查询 ⇒ 每核 %.0f cycle = %.0f us（1.8 GHz）'
      % (TARGET * M / float(CORES), TARGET * (M / float(CORES)) / 1800.0))
