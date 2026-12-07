# -*- coding: utf-8 -*-
"""第 7 轮 v2：把 cells 臂的每核账目重画在正确的分母上。

三处修正（前两轮的账都错在这里）：
  (1) 每个核只处理 `nc/B` 个 cell（L1752 ticket = cell*a.m/nc，只在 [qs0,qs1) 内才做）
      ⇒ 前两轮公式 `nc·(m/2048)·5 + nc·⌈nq_cell/W⌉·(n/2048)·14` **多了 B=40 倍**。
  (2) `RadiusCellGroup` **不测「查询×点」对**：它把点与该组查询的**包围盒**比，
      一次 `CompareScalar` 出 2048 个点的掩码 ⇒ 每核测的是 `(nc/B)·groups·n` 个「点 vs 盒」。
      真正的「查询×候选」对全在 `RadiusCellExact` 里（每查询一次 `al` 宽的 7 条 op）。
  (3) 于是账面只剩两项：盒子筛（每核几百条 op）+ `Exact`（每查询 7 条 al 宽 op）。
"""
import math

P_OP, F_CLK = 73.0, 1803.0
DENSE = 0.156
LN15 = math.log(1.5)
AL_KNEE = 73.0 / 0.036
SLAB, B = 2048.0, 40.0
N = {'c3': 16384.0, 'c4': 20480.0, 'c5': 57344.0}
M = {'c3': 1280.0, 'c4': 25757.0, 'c5': 5100.0}
NC = {'c3': 80, 'c4': 80, 'c5': 40}
US = {'c3': 69.754, 'c4': 584.988, 'c5': 266.638}
TB = {'c3': 32.367, 'c4': 85.356, 'c5': 67.390}
AL_MEAS = {'c4': 504.0, 'c5': 1610.0, 'c3': 2048.0}   # 实测/反解候选池

o = []
P = o.append


def sc(us, tb):
    r = us / tb
    return 100.0 if r <= 1.0 else 100.0 / (1.0 + math.log(r) / LN15)


def acct(c, nc=None, W=512.0):
    """每核、每查询的 op 账。返回 dict。"""
    nc = NC[c] if nc is None else nc
    nq = M[c] / B                       # 本核查询数
    cells = nc / B                      # 本核 cell 数（ticket 分区）
    nq_cell = M[c] / nc                 # 每 cell 的查询数
    groups = max(1.0, math.ceil(nq_cell / W))
    rows = cells * math.ceil(M[c] / SLAB) * 5.0        # L1494 扫 a.y 全部 m 个查询
    grp = cells * groups * math.ceil(N[c] / SLAB) * 14.0   # L1634 扫 a.x 全部 n 个点
    ex = 7.0 * nq                                      # 每查询 7 条 al 宽 op
    per_q = (rows + grp + ex) / nq
    return dict(nq=nq, cells=cells, groups=groups, rows=rows, grp=grp, ex=ex,
                rows_q=rows / nq, grp_q=grp / nq, ex_q=ex / nq, tot_q=per_q,
                meas=US[c] * F_CLK / nq, al=AL_MEAS[c])


P('=' * 104)
P('[r7b] cells 臂的正确每核账目：`Exact` 就是 `F`，而且它是**延迟受限**的')
P('=' * 104)
P('')
P('-- 1. 先撤回前两轮的分母错误 --')
P('   前两轮写的「每核成本 = nc·(m/2048)·5 + nc·⌈nq_cell/W⌉·(n/2048)·14」**多了 B = 40 倍**：')
P('   L1752 `ticket = (int64_t)cell*a.m/nc`、L1753 `if (ticket<qs0 || ticket>=qs1) continue;`')
P('   ⇒ **每个核只做 `nc/B` 个 cell**，不是 `nc` 个。')
P('   ⇒ 于是 `Rows` 与 `Group` 比前两轮报的小 40 倍 —— 它们不是机身的主体。')
P('')
P('-- 2. 第二处修正：`RadiusCellGroup` 不测「查询×点」对 --')
P('   L1619–1626 先把该组 `nq` 条查询装进 `u.ys` 并求包围盒 `lo/hi`（`u.ys` 只有 512×3 槽）；')
P('   L1634 起 `for (st=0; st<a.n; st+=slab)`：每 2048 点只做 **1 次** `CompareScalar(盒)`，')
P('   与查询数无关 ⇒ 每核的「点 vs 盒」次数 = `(nc/B)·groups·n`。')
P('   真正的「查询×候选」对全部落在 `RadiusCellExact`（L1527）：**每条查询一次 `al` 宽的 7 条 op**。')
P('')
P('   %-4s %5s %6s %6s %7s %9s %9s %9s %10s %10s' %
  ('格', 'nc', 'cells', 'nq', '组数', 'Rows/q', 'Group/q', 'Exact/q', '账面op/q', '实测op/q'))
for c in ['c4', 'c5']:
    a = acct(c)
    P('   %-4s %5d %6.2f %6.0f %7d %9.3f %9.3f %9.2f %10.2f %10.2f'
      % (c, NC[c], a['cells'], a['nq'], a['groups'], a['rows_q'], a['grp_q'], a['ex_q'],
         a['tot_q'], a['meas'] / P_OP))
P('   c3   —— **不在 cells 臂**（`armWorth(c3)` = −1250.5/−1096.9/−1813.7 < 0 ⇒ 走 grid 臂，本账不适用）')
P('')
_share = 100 * (acct('c4')['rows_q'] + acct('c4')['grp_q']) * P_OP / acct('c4')['meas']
P('   ⇒ ⇒ **`Rows` + `Group` 合计只值 46 cycle/查询（c4）—— 占机身 %.1f%%，不是前两轮说的 78%%。**' % _share)
P('   ⇒ ⇒ **`nc` / `W` 那个旋钮的天花板 = 这 46 cycle/查询 = %.1f%%。**' % _share)
P('      ⇒ 第 6 轮 `CELLRESCAN.md` 与 `_r6final.py` 里「降 nc + 提 W 能省一半」**作废**。')
P('')

P('-- 3. 那么机身里剩下的是什么？--')
for c in ['c4', 'c5']:
    a = acct(c)
    rest_q = a['meas'] - (a['rows_q'] + a['grp_q']) * P_OP
    P('   %-4s 实测 %6.0f cycle/查询；扣掉 Rows+Group %5.1f cycle ⇒ **剩 %6.0f cycle/查询（%.0f%%）在 `Exact` 的 7 条 op 上**'
      % (c, a['meas'], (a['rows_q'] + a['grp_q']) * P_OP, rest_q, 100 * rest_q / a['meas']))
    P('        ⇒ 折合单条 op **%.0f cycle**；同格两条现成价：律 2′ 地板 %.0f、稠密价 %.0f ⇒ **实测是它们的 %.1f 倍 / %.1f 倍**'
      % (rest_q / 7, max(73, 0.036 * a['al']), DENSE * a['al'],
         rest_q / 7 / max(73, 0.036 * a['al']), rest_q / 7 / (DENSE * a['al'])))
P('   ⇒ （`al(c4)=504`、`al(c5)=1610`；c5 的股价另见 `EXACT.md` 的双峰 552/2160，加权 1610。）')
P('')

P('-- 4. 为什么 `Exact` 是延迟受限的（结构论证）--')
P('   L1531–1609，每条查询的 7 条 op 是一条**深度为 7 的依赖链**：')
P('     Adds(dx) → Mul(dx²) → Adds(dy) → Mul(dy²) → Add(d²) → CompareScalar(≤r²) → GatherMask')
P('   相邻两条之间有 `PipeBarrier<PIPE_V>()`（L1537/1540/…），**chain 上不许重排**。')
P('   而 `al = 504` ⇒ 每条 op 只有 `504/64 ≈ 8` 条 64-lane 指令 ⇒ **填充不了流水**。')
P('   ⇒ 每条查询要为这 7 条链付 ~7 × 单指令延迟，与 `al` 几乎无关 ⇒ 这就是 `F`。')
P('   ⇒ ⇒ 这也解释了为什么两种吞吐价都对不上：**它们量的是「满流水」，而这里没有流水。**')
P('')

P('-- 5. 已有的 `nc` A/B 能不能判别？—— 不能，账面上两个机制都只解释 ~1% --')
P('   `v735` 的 nc A/B（L1695–1700）：c4 `757.915` vs `636.3`（差 19.1%，结论「40 更好」）。')
P('   账面能解释的部分：nc 80→40 ⇒ 本核 cell 数 2→1 ⇒ 盒子筛从 0.435 降到 0.217 op ⇒ 差 16 cycle/查询 = **1.0%**。')
P('   剩下 18% 与账面无关 ⇒ **落在窗口漂移内**（`FACTS` 已记 c2 同码可漂 18%）。')
P('   ⇒ ⇒ **这一对读数不能判别「延迟 vs 吞吐」，需要一个专门的 `T` 探针。**')
P('   ⚠️ 若硬读它：`al` 变大（504→596）反而更快，与吞吐价方向相反 —— 但那可能只是窗口，不许当证据。')
P('')

P('-- 6. 于是唯一有效的杠杆是「把 T 条查询铺进一次 op 的 lane 里」--')
P('   若 `Exact` 的 7 条 op 每条承载 `T·al` 个独立 lane，延迟就被摊掉 `T` 倍。')
P('   上限由 UB 布局给出（`AGENTS §0.7(9)(a)` 的真界）：**`T_max = min(4, 4096 // al)`**。')
P('   %-4s %6s %10s %8s' % ('格', 'al', '4096//al', 'T_max'))
for c in ['c4', 'c5']:
    t = min(4, int(4096 // AL_MEAS[c]))
    P('   %-4s %6.0f %10d %8d' % (c, AL_MEAS[c], int(4096 // AL_MEAS[c]), t))
P('')
P('   ⇒ c4 的 `al = 504` ⇒ `4096//504 = 8`，但 `AGENTS` 的界写 `min(4, …)` ⇒ **T = 4**；c5 的 `al = 1610` ⇒ **T = 2**。')
P('   ⇒ ⇒ **能摊掉多少「延迟」是这个假设唯一不能自证的部分 —— 本机无 NPU，`T` 的真实回收率必须上平台。**')
P('   ⇒ ⇒ **所以本文件不给任何 µs、不给任何均分**（一旦算出超过 `tbest` 的数，就证明算错了）。')
P('')

P('-- 7. 一句话 --')
_c4 = acct('c4')
_s = 100 * (_c4['rows_q'] + _c4['grp_q']) * P_OP / _c4['meas']
_ex = _c4['meas'] - (_c4['rows_q'] + _c4['grp_q']) * P_OP
P('   机身 %.0f cycle/查询里，前两轮盯着的「两个扫描循环」只占 **%.1f%%**；' % (_c4['meas'], _s))
P('   剩下 **%.1f%%** 全在 `RadiusCellExact` 的 7 条**依赖链** op 上，折合 **%.0f cycle/op**，'
  % (100 - _s, _ex / 7))
P('   是律 2′ 地板（%.0f）的 **%.1f 倍**、稠密价（%.0f）的 **%.1f 倍**。'
  % (max(73, 0.036 * AL_MEAS['c4']), _ex / 7 / max(73, 0.036 * AL_MEAS['c4']),
     DENSE * AL_MEAS['c4'], _ex / 7 / (DENSE * AL_MEAS['c4'])))
P('   唯一能摊掉延迟的是把 `T` 条查询铺进 lane（c4 `T ≤ 4`），**回收率必须上平台量。**')

open('build/cb01/root/r7b_out.txt', 'w', encoding='utf-8', newline='\n').write('\n'.join(o) + '\n')
print('\n'.join(o))
