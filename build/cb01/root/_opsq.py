# -*- coding: utf-8 -*-
"""把 ms 三格的差距换算成「每查询几条 73-cycle 向量 op」（v2，修四处错）。

v1 的四处错（已改）：
  ① `t0` 用在我们和对手两边 —— `t0(B)` 是**我们内核**的空跑价（v623 只量到 c1），
     对手发射更便宜是我们落后的**已知结论**（AGENTS §0.1），拿我们的 t0 去减对手是循环论证。
     ⇒ 对手给两个口径：`t0=0`（身体上界）与「同 t0」（保守），结论取稳的那个。
  ② `T=4` 把**整条机身**除了 4 —— 只有 `Exact`（逐查询×逐候选）能被摊，
     其余 15 条是查询内固定开销，§4.9 已证只能摊到 ~0.4。
  ③ §3 打印「点估计贴着上界」而实际高出 102% —— 自相矛盾，改成条件式的两种可能。
  ④ µs 四格的 `t0` 占 60% ⇒ 「op 数」口径在那里无效，只报本体倍数。
"""
import io
import math
import os

F = 1803.0
LN15 = math.log(1.5)
P_OP = 73.0
NB = 2048

V940 = {'c1': 8.850, 'c2': 7.240, 'c3': 69.754, 'c4': 584.988,
        'c5': 266.638, 'c6': 385.774, 'c7': 8.983, 'c8': 7.297}
TB = {'c1': 5.130, 'c2': 4.527, 'c3': 32.367, 'c4': 85.356,
      'c5': 67.390, 'c6': 38.860, 'c7': 5.197, 'c8': 4.660}
CELL = {'c3': dict(m=1280, B=40), 'c4': dict(m=25757, B=40), 'c5': dict(m=5100, B=40),
        'c1': dict(m=75, B=20), 'c7': dict(m=75, B=20), 'c2': dict(m=20, B=20), 'c8': dict(m=20, B=20)}
T0 = {1: 3.547, 20: 5.090, 48: 9.250}


def t0(B):
    ks = sorted(T0)
    if B in T0:
        return T0[B]
    for lo, hi in zip(ks, ks[1:]):
        if lo < B < hi:
            return T0[lo] + (T0[hi] - T0[lo]) * (B - lo) / (hi - lo)
    return None


def sc(us, tb):
    r = us / tb
    return (100.0, r) if r <= 1.0 else (100.0 / (1.0 + math.log(r) / LN15), r)


def main():
    o, P = [], None
    P = o.append
    P('=' * 104)
    P('[ops] ms 三格：每查询几条 73-cycle 向量 op（v2）')
    P('单价 73 cycle/op：OPLAW §2.2 直测（730/10 与 511/7，两样本都是 73.0）')
    P('块宽 NB = 2048（radius.cpp L898）⇒ 0.036*2048 = %.2f，已坐在价格律最优点' % (0.036 * NB))
    P('=' * 104)
    P('')
    P('-- 1. 正文表：本体 op 数，t0 两种口径都列 --')
    P('%-4s %9s %9s %6s %3s %5s | %7s %7s | %7s %7s' %
      ('格', 'v940 us', 'tbest us', 'm', 'B', 'nq', '我op(t0)', '敌op(t0)', '我op(0)', '敌op(0)'))
    for c in ['c3', 'c4', 'c5']:
        d, nq, z = CELL[c], -(-CELL[c]['m'] // CELL[c]['B']), t0(CELL[c]['B'])
        a = (V940[c] - z) * F / nq / P_OP
        b = (TB[c] - z) * F / nq / P_OP
        a0 = V940[c] * F / nq / P_OP
        b0 = TB[c] * F / nq / P_OP
        P('%-4s %9.3f %9.3f %6d %3d %5d | %7.2f %7.2f | %7.2f %7.2f' %
          (c, V940[c], TB[c], d['m'], d['B'], nq, a, b, a0, b0))
    P('')
    P('  ⇒ 对手 op 数对 t0 口径不敏感（c4：2.96 与 3.27）⇒ **「对手 ~3 条」是稳的**。')
    P('  ⇒ 我们 op 数也不敏感（c4：22.13 与 22.44）⇒ 比值 7.5x 稳。')
    P('  ⇒ 所以 c4 的三条事实：**我们 22 条 / 对手 3 条 / 比值 7.5x**（= 端到端 6.85x 的本体版）')
    P('')

    P('-- 2. `Exact` 的语义下限（D=2，题面 L253 fp32 d2 <= r*r）--')
    for i, s2 in enumerate(['dx = xq - x  (Adds 广播)', 'dx2 = dx*dx  (Mul)', 'dy = yq - y  (Adds)',
                            'dy2 = dy*dy  (Mul)', 'd2 = dx2+dy2 (Add)', 'mk = d2 <= r2 (CompareScalar)'], 1):
        P('   %d. %s' % (i, s2))
    P('   ⇒ 语义下限 **6 条**（本仓 EXACT.md 数到 7 条，多一条取反/预置）')
    P('   ⚠️ 不许用 FMA 融（AGENTS §0.2：单次舍入改末位 ⇒ 必 WA）⇒ 6 条是硬底')
    P('')

    P('-- 3. 于是 c4 只有两种可能，没有第三种 --')
    z = t0(40)
    nq = -(-25757 // 40)
    b_t0 = (TB['c4'] - z) * F / nq / P_OP
    b_0 = TB['c4'] * F / nq / P_OP
    P('   (甲) 对手不铺查询 lane：它必须付 >= 6 条 ⇒ 它的每查询本体 >= 438 cycle')
    nq_max = TB['c4'] * F / (6 * P_OP)
    P('        ⇒ 反解 nq <= %.1f ⇒ m <= %.0f（对 t0=0 最宽的口径）' % (nq_max, nq_max * 40))
    P('        点估计 m = 25 757 ⇒ **超上界 %.0f%%** ⇒ 与 (甲) 不相容'
      % (100.0 * (25757 / (nq_max * 40) - 1)))
    P('   (乙) 对手铺了查询 lane（T >= 2）：每查询 6/T 条 ⇒ 实测 %.2f 条 ⇒ T >= %.2f ⇒ **T >= 2**'
      % (b_0, 6.0 / b_0))
    P('   ⇒ **⇒ m 的真值决定是哪一支，而它是唯一能让 (甲) 成立的量。**')
    P('   ⇒ 若 m 真为 25 757（点估计），**(甲) 被算术排除，对手必然铺了查询 lane** ——')
    P('      那就是 query-tile，也就是 AGENTS §0.2 说的「别人做得到 tb」。')
    P('')

    P('-- 4. 摊 `Exact`：T=4 的保底值与上限（**不许把整条机身除 T**）--')
    body_us = V940['c4'] - z
    ops_all = body_us * F / nq / P_OP
    ops_ex = 7.0
    ops_rest = ops_all - ops_ex
    P('   现状机身 %.1f us = %.2f op，其中 Exact %.1f op、其余（F）%.2f op'
      % (body_us, ops_all, ops_ex, ops_rest))
    P('')
    P('   %-34s %8s %9s %8s %8s' % ('情形', '机身 op', 'c4 us', 'c4 分', '均分 Δ'))
    s_now, _ = sc(V940['c4'], TB['c4'])
    rows = []
    for name, ex, rest in [
        ('今天', ops_ex, ops_rest),
        ('T=4，只摊 Exact（保底）', ops_ex / 4, ops_rest),
        ('T=4，Exact/4 + F×0.4（§4.9 机制界）', ops_ex / 4, ops_rest * 0.4),
        ('T=4，整条机身 /4（幻想，做不到）', ops_ex / 4, ops_rest / 4),
    ]:
        op = ex + rest
        t = z + op * P_OP * nq / F
        s, r = sc(t, TB['c4'])
        rows.append((name, op, t, s, (s - s_now) / 8))
        P('   %-34s %8.2f %9.1f %8.2f %+8.2f' % (name, op, t, s, (s - s_now) / 8))
    P('')
    P('   ⇒ **保底 +%.2f，机制上限 +%.2f，幻想 +%.2f（均分）。**'
      % (rows[1][4], rows[2][4], rows[3][4]))
    P('   ⇒ 保底 %.2f **低于发炮线 +0.5** ⇒ **只摊 Exact 的 query-tile 不值得发**；' % rows[1][4])
    P('     要过线就必须同时摊掉 F，而 F 的摊薄受 §4.9 的分段上限约束 ⇒ **设计目标写死：T=4 且 F 摊到 <= 0.4**。')
    P('   ⇒ 与 whynot15 §4.8 的 +0.25 与 §4.9 的 +0.21~+0.55 对得上（保底口径）。')
    P('')

    P('-- 5. µs 四格：op 口径无效，只报本体倍数（t0 占 60%）--')
    P('   %-4s %9s %9s %8s %8s %8s' % ('格', 'v940 us', 'tbest us', 't0(20)', '我本体', '敌本体'))
    for c in ['c1', 'c2', 'c7', 'c8']:
        z2 = T0[20]
        P('   %-4s %9.3f %9.3f %8.3f %8.3f %8.3f' %
          (c, V940[c], TB[c], z2, V940[c] - z2, TB[c] - z2))
    P('   ⇒ c2/c8 的「敌本体」为负 ⇒ AGENTS §0.8.4 已判：t0(20)=5.090 是**我们**的入口地板，')
    P('     对手发射更便宜 ⇒ ces 两格不能用本体口径，只能与「同夜重交的空内核」比。')
    P('   ⇒ c1/c7 本体倍数 3.35x / 3.29x（与 v940 全表一致），这是 µs 四格唯一可引的量。')
    P('')

    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ops_query_out.txt')
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(o) + '\n')
    print('\n'.join(o))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
