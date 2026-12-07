# -*- coding: utf-8 -*-
"""把 O = 947 cycle/查询 逐项定价（`build/cb01/cellsrow/VERDICT.md` 的可复算版）。

三个输入全部是**既有读数**，本脚本不新造条数：
  1. `build/cb01/rowcov/_out_c4/last.json` —— 插桩硬计数（m=25 757、h=37.41、al=576、322 查询/格）
  2. 单价：GM 标量读 71（§48）/ GM 标量存 0.53（v835）/ UB 标量 8.5 / 屏障 1.04（v836）
           / 依赖向量 op = max(73, lanes*0.036) / GatherMask = lanes/32 / Gather = lanes/5
  3. 机身 = 1 632 cycle/查询；E = 640、H = 44.6（rowcov SPLIT_c4.md）

唯一自造的单价：空槽回填标量循环本体 2.0 cycle/次（`[反解]`，见 VERDICT ④ 的反证条件 2）。
用法：`python -B build\\cb01\\cellsrow\\price_o.py`
"""
import io
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
J_PATH = os.path.join(ROOT, 'cb01', 'rowcov', '_out_c4', 'last.json')

BODY = 1632.0      # qvs：584.988 us * 1.8 GHz / (25757/40)
E = 640.0          # rowcov：7 op * 91.5
H = 44.6           # v835：2.73%
O = BODY - E - H

P_GM_R = 71.0      # §48：GM 标量读 71 cycle（NOT 224/280）
P_ST = 0.53        # v835
P_UB = 8.5
P_BAR = 1.04       # v836
LANES = 2048.0


def p_vec(lanes):
    return max(73.0, lanes * 0.036)


PV = p_vec(LANES)              # 73.73
P_GMK = LANES / 32.0           # 64.0
P_GATH = LANES / 5.0           # 409.6
P_LOOP = 2.0                   # [反解] 空槽回填循环本体

J = json.load(io.open(J_PATH, encoding='utf-8'))
M = float(J['m'])
CORES = len(J['cores'])
OPK = ('vec', 'cmp', 'gmsk', 'gath', 'dcc', 'get', 'set', 'bar')


def tot(key):
    return sum(c.get(key, 0) for c in J['cores'])


def ph(phase, key):
    i = OPK.index(key)
    return sum(c['P%d' % phase][i] for c in J['cores'])


def pq(key):
    return tot(key) / M


def own(key):
    return (ph(2, key) - ph(3, key)) / M


rows = []


def add(grp, name, line, cnt, price, why):
    rows.append((grp, name, line, cnt, price, cnt * price, why))


hits = pq('hit_store')
add('(1) 前导', 'RadiusLoadPoint 裸 GM 标量读（DD=2）', 'L1623', 2.0 * pq('grp_loadp'),
    P_GM_R, '§48')
add('(1) 前导', 'ys.SetValue*2 + counts.SetValue', 'L1625/1631', 3.0, P_UB, '台账')
add('(2) 点扫描', '向量算术 10 条/slab（Maxs/Mins/Sub/Mul/Add/Adds）', 'L1638-1654',
    own('vec') - own('cmp') - own('gmsk'), PV, '价格律')
add('(2) 点扫描', 'CompareScalar', 'L1655', own('cmp'), PV, '价格律')
add('(2) 点扫描', 'GatherMask（DD+1=3 次）', 'L1659-1664', own('gmsk'), P_GMK, '价格律')
add('(2) 点扫描', 'Gather（解交错）', 'L1637/1476', own('gath'), P_GATH, '价格律')
add('(2) 点扫描', 'UB 读（rows/counts/坐标尾点）', 'L1642-1664', own('get'), P_UB, '台账')
add('(2) 点扫描', 'UB 写（packed 尾垫 + used）', 'L1666-1675', own('set'), P_UB, '台账')
add('(2) 点扫描', 'PipeBarrier', 'L1657/1665', own('bar'), P_BAR, 'v836')
add('(4) 空槽回填', 'GM 标量存（53.185 次/查询）', 'L1682-1685', 2.0 * pq('tail_fill'),
    P_ST, 'v835')
add('(4) 空槽回填', '标量循环本体（26.6 次/查询）', 'L1683', pq('tail_fill'), P_LOOP, '反解')
add('(5) 建行表', 'Rows 全项（cmp/gmsk/gath/UB/bar）', 'L1494-1522', 0.0, 0.0, '分项见下')
rows.pop()
rows.append(('(5) 建行表', 'CompareScalar', 'L1499-1500', ph(1, 'cmp') / M, PV, ph(1, 'cmp') / M * PV, '价格律'))
rows.append(('(5) 建行表', 'GatherMask', 'L1519', ph(1, 'gmsk') / M, P_GMK, ph(1, 'gmsk') / M * P_GMK, '价格律'))
rows.append(('(5) 建行表', 'Gather', 'L1497', ph(1, 'gath') / M, P_GATH, ph(1, 'gath') / M * P_GATH, '价格律'))
rows.append(('(5) 建行表', 'UB 读（掩码字 32*2DD + 每行 1）', 'L1509-1521', ph(1, 'get') / M, P_UB,
             ph(1, 'get') / M * P_UB, '台账'))
rows.append(('(5) 建行表', 'UB 写（掩码字 + rows.SetValue）', 'L1515/1521', ph(1, 'set') / M, P_UB,
             ph(1, 'set') / M * P_UB, '台账'))
rows.append(('(5) 建行表', 'PipeBarrier', 'L1502/1517/1520', ph(1, 'bar') / M, P_BAR,
             ph(1, 'bar') / M * P_BAR, 'v836'))
for nm, k, price in (('stride/serial 表', 'set', P_UB), ('倍长 serial', 'vec', PV),
                     ('PipeBarrier', 'bar', P_BAR)):
    c = (ph(0, k) - ph(1, k) - ph(2, k)) / M
    if c > 1e-9:
        rows.append(('(6) 造表', nm, 'L1740-1747', c, price, c * price, '台账'))
add('(7) 尾点/采样', 'RadiusCellLoad 尾点 0.031 + 每核 32 采样 0.099', 'L1479-1483 + cuts',
    2.0 * pq('tailp') + 2.0 * 32.0 * CORES / M, P_GM_R, '§48')

s = sum(r[5] for r in rows)
dma = ph(0, 'dcc') / M
resid = O - s
print('机身 %.0f = E %.1f + H %.1f + O %.1f  [反解]' % (BODY, E, H, O))
print('（m=%d、核=%d、每核 %.1f 查询、h=%.2f、al=576、322 查询/格、10 slab/格）'
      % (M, CORES, M / CORES, J['h_mean']))
print()
print('| # | 构成项 | 行号 | 条数/查询 | 单价 | cycle/查询 | 占 O |')
print('|---|---|---|---|---|---|---|')
for g, n, line, c, p, v, why in rows:
    print('| %s | %s | %s | %.3f | %.2f [%s] | **%.1f** | %.1f%% |'
          % (g, n, line, c, p, why, v, 100.0 * v / O))
print('| — | **可命名合计** | | | | **%.1f** | **%.1f%%** |' % (s, 100.0 * s / O))
print('| — | **残差（无名）** | | | 无台账价 | **%.1f** | **%.1f%%** |' % (resid, 100.0 * resid / O))
print()
print('残差若按 DMA 解释：%.4f 次/查询 ⇒ 隐含 %.0f cycle/次（对照"2048-lane 块访问 ≈1317" ⇒ 不成立）'
      % (dma, resid / dma if dma else 0))
print('若采信 v844（裸读被流水吃掉）⇒ (1) 的 142 记 0 ⇒ 可命名 %.1f（%.1f%%）、残差 %.1f（%.1f%%）'
      % (s - 142.0, 100.0 * (s - 142.0) / O, O - (s - 142.0), 100.0 * (O - (s - 142.0)) / O))
pts = 20000.0 / 322.0
grp = sum(r[5] for r in rows if r[0] == '(2) 点扫描')
print()
print('点扫描可命名 %.1f cycle/查询 ÷ %.1f 点/查询 = %.2f cycle/点（结构价 2002/slab ÷ 2048 = %.2f）'
      % (grp, pts, grp / pts, 2002.0 / 2048.0))
print('建行表 %.1f ÷ 每查询被扫 %.1f 条 = %.2f cycle/被扫元素'
      % (sum(r[5] for r in rows if r[0] == '(5) 建行表'), M / 322.0,
         sum(r[5] for r in rows if r[0] == '(5) 建行表') / (M / 322.0)))
print('E/PV = %.1f 条向量 op（lchain：D=2 ⇒ 7 条 = 511 cycle，7*73.73 = %.0f ⇒ 两条读数一致）'
      % (E / PV, 7 * PV))
print('O 里最大可命名块 = (2)+(5) = %.1f（O 的 %.1f%%、机身的 %.1f%%）'
      % (grp + sum(r[5] for r in rows if r[0] == '(5) 建行表'),
         100.0 * (grp + sum(r[5] for r in rows if r[0] == '(5) 建行表')) / O,
         100.0 * (grp + sum(r[5] for r in rows if r[0] == '(5) 建行表')) / BODY))
print('E/T 预估（按 v1370 实际形状：Adds 每段一次，只有 Mul/Add/cmp 变宽）：'
      'T=3（al=576 ⇒ 1728<=2028）⇒ E %.0f -> %.0f ⇒ 机身 %.0f -> %.0f（-%.1f%%）'
      % (E, 2 * 73.0 + 3 * 73.0 / 3 + 73.0 / 3 + 18.0, BODY,
         BODY - E + (2 * 73.0 + 73.0 + 73.0 / 3 + 18.0),
         100.0 * (E - (2 * 73.0 + 73.0 + 73.0 / 3 + 18.0)) / BODY))

# ===================== ② 判题机消融口径（本判决的主表） =====================
# 全部 [REAL] 读数，出处 build/probe-residual/REPORT.md §3；窗口 659.090 us。
WIN = 659.090
R = 643.9          # 查询/核（rowcov 口径）；换 512 只改 cycle 列，不改百分比
REAL = [
    ('建候选（Rows 全量重扫 + Group 盒扫 + 3 GatherMask + 哨兵填 + 尾槽 -1）',
     'L1489-1522 / L1634-1685', 355.797, 'v833-probe-notexact 6b05c27d85ad43bbe06b218c'),
    ('逐命中两次标量 GM 存（写回）', 'L1603-1609 / L1682-1685', 14.0,
     'v860 +13.6 / v835 ~0（低置信）'),
    ('（参）Exact 算术链 5 op + 5 PIPE_V', 'L1535-1542', 122.8, 'v886-chain2x'),
    ('（参）每查询 CompareScalar+GatherMask 压实', 'L1543-1547', 28.8, 'v859-gm8x'),
    ('（参）64 次干跑 V->S 读（ids.GetValue）', 'L1567-1579', 36.0, 'v867-nopadcheck'),
    ('（参）每行 2 次 DataCopyPad', 'L1594-1600', 22.0, 'v873-wamp2'),
    ('（参）Exact 内未定价残余（上界）', '-', 79.7, '303.293 - 223.593'),
]
print()
print('=== (2) 判题机消融口径（窗口 %.3f us，R=%.1f 查询/核） ===' % (WIN, R))
print('| 构成项 | 行号 | us [REAL] | pct 机身 | cycle/查询 | 出处 |')
print('|---|---|---|---|---|---|')
for n, line, us, src in REAL:
    print('| %s | %s | %.3f | %.1f | %.0f | %s |'
          % (n, line, us, 100 * us / WIN, us / WIN * BODY, src))
o_named = (355.797 + 14.0) / WIN * BODY
o_res = O - o_named
print('| **O 可命名小计** | | **369.8** | **56.1** | **%.0f** | |' % o_named)
print('| **O 残差** | | | | **%.0f（%.1f%%）** | |' % (o_res, 100 * o_res / O))
print('| 全机身 | | %.2f | 100.0 | 1632 | 恒等 |' % WIN)
print()
print('O 收到 %.0f / %.0f = %.1f%%；残差 %.0f = %.1f%%（要求 ±10%%）'
      % (o_named, O, 100 * o_named / O, o_res, 100 * o_res / O))
OPS = 388
print('建候选 388 块操作/核 => %.3f us * 1800 / 388 = %.0f cycle/块操作（价格律 %.2f，%.1f 倍）'
      % (355.797, 355.797 * 1800.0 / OPS, PV, 355.797 * 1800.0 / OPS / PV))
print('三个分母的 X：结构价 %.2f / 摊薄 %.2f / 消融锚定 %.2f cycle/点（最后这个就是 lead 的 15.2）'
      % (2002.0 / 2048.0, grp / pts, o_named / (20000.0 / 322.0)))
