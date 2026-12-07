# -*- coding: utf-8 -*-
"""第 6 轮：给「点侧分区」补上归并价与格测试价，并重算 c4 的 `Exact` 是否可能被对手付得起。

背景（已定）：
  律 2′：po = max(73, 0.036·al) cycle/向量 op（OPLAW §2.2 两处直测）
  cells 臂的 `al` = 候选池 630（EXACT.md:42 poolcount 均值）/ 504（OPLAW L62）⇒ al < 2028 ⇒ po ≡ 73
  v940 本体（减 t0）：c4 1638 cycle/查询 = 22.4 op；c3 3476 = 47.6 op；c5 3642 = 49.9 op
  对手本体：c4 216~239 cycle = 2.96~3.27 op
"""
import math

F, P_OP = 1803.0, 73.0
LN15 = math.log(1.5)
NB = 2048

# 每查询本体（cycle），由 v940 µs 反解：body = (us - t0)*F/nq
BODY = {'c3': 3476.0, 'c4': 1638.0, 'c5': 3642.0}
RIVAL = {'c3': (1370.0, 1824.0), 'c4': (216.0, 239.0), 'c5': (836.0, 949.0)}
N = {'c3': 16384.0, 'c4': 20480.0, 'c5': 57344.0}
M = {'c3': 1280.0, 'c4': 25757.0, 'c5': 5100.0}
NC = {'c3': 80, 'c4': 80, 'c5': 40}
US = {'c3': 69.754, 'c4': 584.988, 'c5': 266.638}
TB = {'c3': 32.367, 'c4': 85.356, 'c5': 67.390}
# EXACT.md:42 / C45BUDGET：cells 臂每查询的候选池
POOL = {'c4': 630.0, 'c5': 640.0, 'c3': None}
EXACT_OPS_POOL = 7.0     # 一次 CompareScalar 链打满一个 al 宽的向量 = 7 条 op


def sc(us, tb):
    r = us / tb
    return 100.0 if r <= 1.0 else 100.0 / (1.0 + math.log(r) / LN15)


o = []
P = o.append
P('=' * 96)
P('[r6] 两件事：① 点侧分区的真实净价 ② `Exact` 单次过一遍的价钱 vs 对手整条机身')
P('=' * 96)
P('')

# ---------- ① Exact 的单次价钱 vs 对手整条机身 ----------
P('-- 1. `Exact` 一次过一遍就比对手整条机身贵 --')
P('   cells 臂的 Exact = 对 `al` 宽的候选向量走 7 条 op（EXACT.md / PRICE2 §8.2 的 6~7 条）')
P('   al = 候选池（OPLAW L62：c4 504；EXACT L42：c4 630）；al < 2028 ⇒ po = 73（价格律地板）')
P('   ⇒ Exact 价 = 7 × 73 = %d cycle/查询，**与候选池多大无关**（PRICE2 §1）' % int(EXACT_OPS_POOL * P_OP))
P('')
P('   %-4s %14s %16s %10s %s' % ('格', 'Exact cycle/q', '对手整机身 cycle/q', '比', '结论'))
for c in ['c4']:
    ex = EXACT_OPS_POOL * P_OP
    lo, hi = RIVAL[c]
    P('   %-4s %14.0f %16.0f~%.0f %9.2fx  **对手整条机身比我们一条 Exact 还便宜**'
      % (c, ex, lo, hi, ex / hi))
P('')
P('   ⇒ 这一条不需要知道 m、不需要知道剪枝率、不需要知道块宽。它只用两件事：')
P('     ① Exact 语义下限 6~7 条（题面 L253 + 禁 FMA）；② 律 2′ 地板 73 cycle/op（OPLAW §2.2 直测）')
P('   ⇒ ⇒ **结论：对手不可能「每条查询各跑一遍 Exact」。它必然把多条查询铺进同一条 op。**')
P('   ⇒ ⇒ 也就是 T >= ceil(511 / 239) = **%d**，与 m 无关。（PRICE2 §8.2 的「或 m<=14055」这一支被排除）'
  % math.ceil(EXACT_OPS_POOL * P_OP / RIVAL['c4'][1]))
P('')

# ---------- ② 点侧分区的真实净价 ----------
P('-- 2. 点侧分区的净价：上一轮漏了「归并」和「格测试」两项 --')
P('   PRIZE.md §4 只算了 build，就报出 c4 +3.05。三项都必须算：')
P('')
P('   (a) build  = 2·nc·(n/NB)/nq  op/查询（cell 分区的计数排序价）')
P('   (b) celltest = 找「哪些格与查询盒相交」：格级判定，不是点块级 ⇒ ~1.5 op')
P('   (c) merge  = 把 χ 个按原始点号有序的 run 归并成一条扫描序序列')
P('                χ 个 run ⇒ 双调归并 = log2(χ) 级 × 2 op ⇒ 2·log2(χ) op')
P('                （**不是** log^2(h)/2 的全排序：run 内部已按点号有序，CSR 顺序给的是免费的）')
P('')
P('   %-4s %7s %8s %9s %9s %9s %9s' % ('格', 'scan', 'build', 'celltest', 'merge', 'Σcost', '需活命收益'))
rows = []
CHI = {'c3': 8, 'c4': 8, 'c5': 8}
for c in ['c3', 'c4', 'c5']:
    nq = M[c] / 40.0
    blk = N[c] / NB
    build = 2.0 * NC[c] * blk / nq
    ctest = 1.5
    merge = 2.0 * math.log(CHI[c], 2)
    cost = build + ctest + merge
    scan = BODY[c] / P_OP
    rows.append((c, scan, build, ctest, merge, cost))
    P('   %-4s %7.2f %8.2f %9.2f %9.2f %9.2f %9.2f'
      % (c, scan, build, ctest, merge, cost, cost))
P('')
P('   ⇒ 活命条件：(1-q)·scan > Σcost，q = 剪掉的点比例。按三档 q 反解：')
P('')
P('   %-4s %10s %10s %10s %10s' % ('格', 'q=0.30', 'q=0.50', 'q=0.70', 'q=对手实测'))
for c, scan, build, ctest, merge, cost in rows:
    lo, hi = RIVAL[c]
    q_emp = 1.0 - (hi / BODY[c])       # 对手机身 / 我们机身 = 我们要达到的比例
    def net(q):
        return (1.0 - q) * scan - cost
    P('   %-4s %+10.2f %+10.2f %+10.2f %+10.2f'
      % (c, net(0.30), net(0.50), net(0.70), net(q_emp)))
P('')
P('   ⇒ 单位是「op/查询」的净收益。折成均分（c4 一条 op = 0.043 均分，c3 0.070，c5 0.032）：')
P('')
P('   %-4s %10s %10s %10s %10s' % ('格', 'q=0.30', 'q=0.50', 'q=0.70', 'q=对手实测'))
VAL = {'c3': 0.070, 'c4': 0.043, 'c5': 0.032}
for c, scan, build, ctest, merge, cost in rows:
    lo, hi = RIVAL[c]
    q_emp = 1.0 - (hi / BODY[c])
    def net(q):
        return ((1.0 - q) * scan - cost) * VAL[c]
    P('   %-4s %+10.2f %+10.2f %+10.2f %+10.2f'
      % (c, net(0.30), net(0.50), net(0.70), net(q_emp)))
P('')
P('   ⇒ ⇒ **上一轮报的 c4 +3.05 作废**：它把 Σcost 当成 0，也就是假设')
P('      「点按空间排好之后，归并和找格都不要钱」。两项加起来 %0.2f op。' % rows[1][5])
P('')

# ---------- ③ F 才是要杀的东西 ----------
P('-- 3. 于是重点回到 `F`：Exact 只占我们机身的 32%，F 占 68% --')
P('')
P('   %-4s %9s %9s %9s %11s' % ('格', '机身op', 'Exact op', 'F op', 'F 占比'))
for c in ['c4']:
    scan = BODY[c] / P_OP
    ex = EXACT_OPS_POOL
    P('   %-4s %9.2f %9.2f %9.2f %10.0f%%' % (c, scan, ex, scan - ex, 100 * (scan - ex) / scan))
P('')
P('   ⇒ **对手整条机身 = %0.2f~%0.2f op，还不到我们的 F（%0.2f op）的五分之一。**'
  % (RIVAL['c4'][0] / P_OP, RIVAL['c4'][1] / P_OP, BODY['c4'] / P_OP - EXACT_OPS_POOL))
P('   ⇒ ⇒ 所以目标不是「摊 Exact」（摊到底也只省 7 op），而是**把 F 从 15 条压到 ~3 条**。')
P('   ⇒ `AGENTS §0.7(9)(c)` 把 c4 残差定价成 505~633 cycle（= 6.9~8.7 op），')
P('     四块：② 漏乘 ×10 slab/格 57、⑤ RadiusCellRows 87~208、④ 循环控制 108、逐命中 GM 存 49。')
P('   ⇒ 这四块合计 301~422 cycle，而 F 是 1104 cycle ⇒ **F 里还有 ~700 cycle（9.6 op）没被分解过。**')
P('')
P('   ⇒ 这就是第 6 轮真正定位的缺口：**F 的 1104 cycle 里只有 301~422 有账，其余是「每查询一次的固定开销」，')
P('     而对手整条机身只有 216~239 cycle ⇒ 它不是「F 更小」，而是**它没有这个结构**。**')
P('')

# ---------- ④ 结论 ----------
P('-- 4. 结论 --')
P('1. **c4 点侧分区从 +3.05 降到 %+.2f ~ %+.2f**（q=0.5 / q=对手实测），c3/c5 全负 ⇒ 不是主路。'
  % ((((1 - 0.5) * rows[1][1] - rows[1][5]) * VAL['c4']),
     (((1 - (1 - RIVAL['c4'][1] / BODY['c4'])) * rows[1][1] - rows[1][5]) * VAL['c4'])))
P('2. **`Exact` 一条就比对手整条机身贵**（511 对 216~239 cycle）⇒ **T >= 3 是被算术逼出来的，不是设计选择。**')
P('3. 于是 query-tile 是**唯一**符合算术的解释，而它的上限由 F 的摊薄率决定：')
P('   F 摊到 0.4 ⇒ 机身 7.80 op ⇒ c4 211.5 us ⇒ 均分 +1.69（PRICE2 §8.3）')
P('4. F 的 1104 cycle 里有 ~700 没有分解 ⇒ **下一轮该做的是把 F 逐条拆开**，那是比点侧分区更值钱的对象。')

p = 'build/cb01/root/r6_out.txt'
open(p, 'w', encoding='utf-8', newline='\n').write('\n'.join(o) + '\n')
print('\n'.join(o))
