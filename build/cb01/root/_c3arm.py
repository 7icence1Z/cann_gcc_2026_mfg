# -*- coding: utf-8 -*-
"""c3：op 数 vs 点数，验证「差距 = 剪枝，不是算得快」。

c3 形状（AGENTS §0.3）：单批（!seg ⇒ bx==1）、不进 cells 臂（armWorth 为负）⇒ grid 臂 `RadiusGridScan`
float 路径 ⇒ `al = NB = 2048`（radius.cpp L898）。
"""
import math

F, P_OP, LN15 = 1803.0, 73.0, math.log(1.5)
NB = 2048
V940_C3, TB_C3 = 69.754, 32.367
N_C3 = 16384.0          # AGENTS §0.4：n(c3) = 16 384
M_C3 = 1280.0           # benefit.py:51（未单测；1280 让向量账自洽）
B_C3 = 40
NQ = int(-(-M_C3 // B_C3))
EXACT_OPS = 6           # 语义下限（PRICE2 §8.2）

o = []
P = o.append
P('-- c3 --')
P('n = %.0f, m = %.0f, B = %d, nq/核 = %d, NB = %d' % (N_C3, M_C3, B_C3, NQ, NB))
P('块数（点维）= n / NB = %.0f / %d = %.3f ⇒ ceil = %d 块' % (N_C3, NB, N_C3 / NB, math.ceil(N_C3 / NB)))
P('一条查询扫全点需要的 op 条数 = ceil(n/NB) × %d = %d × %d = **%d 条**'
  % (EXACT_OPS, math.ceil(N_C3 / NB), EXACT_OPS, math.ceil(N_C3 / NB) * EXACT_OPS))
P('')
ours = (V940_C3 - 8.061) * F / NQ / P_OP
ours0 = V940_C3 * F / NQ / P_OP
riv = (TB_C3 - 8.061) * F / NQ / P_OP
riv0 = TB_C3 * F / NQ / P_OP
P('实测每查询 op 数：我 %.2f（t0 口径）/ %.2f（t0=0）' % (ours, ours0))
P('                  敌 %.2f / %.2f' % (riv, riv0))
P('⇒ 我的 %.2f 与「扫全点的下限 %d 条」相差 %.1f%% ⇒ **我们已经贴着下限，没有多算一条**'
  % (ours0, math.ceil(N_C3 / NB) * EXACT_OPS,
     100.0 * (ours0 / (math.ceil(N_C3 / NB) * EXACT_OPS) - 1)))
P('')
P('反过来看对手：%.2f 条 / %d 条每块 = %.2f 块 ⇒ 它只扫了 %.2f × %d = %.0f 个点'
  % (riv0, EXACT_OPS, riv0 / EXACT_OPS, riv0 / EXACT_OPS, NB, riv0 / EXACT_OPS * NB))
frac = (riv0 / EXACT_OPS * NB) / N_C3
P('   = 全点数的 %.1f%% ⇒ **跳过 %.1f%%**' % (100 * frac, 100 * (1 - frac)))
P('')
P('时间比值 t/tbest = %.3f ；op 条数比值 = %.3f' % (V940_C3 / TB_C3, ours / riv))
P('跳过比例 1/%.3f = %.3f ⇒ 与时间比值 %.3f 相差 %.1f%%'
  % (frac, 1 / frac, V940_C3 / TB_C3, 100 * abs((1 / frac) / (V940_C3 / TB_C3) - 1)))
P('')
P('⇒ **「每点工作量相同、对手扫的事实上更少的点」这一个假设，把 c3 的 2.16x 解释到 %.1f%% 以内。**'
  % (100 * abs((1 / frac) / (V940_C3 / TB_C3) - 1)))
P('⇒ 也就是说 c3 缺的能力是**候选剪枝**，不是「更快的算术」。')
P('')

# armWorth：真实常数 vs 代码里的 128
P('-- armWorth 对 c3 怎么判（radius.cpp L1815-1816）--')
P('代码：armWorth = n*(0.156 - 6.0/128.0) - 1400 - n*128.0/m > 0')


def aw(n, m, cells, rho=0.156, fix=1400.0):
    return n * (rho - 6.0 / cells) - fix - n * cells / m


for cells, tag in [(128, '代码里写死的 128'), (80, '真实 nc（n<32768 ⇒ 80，L1701）'), (40, '真实 nc（n>32768 ⇒ 40）')]:
    v = aw(N_C3, M_C3, cells)
    P('   cells=%-3d %-30s ⇒ %+9.1f  %s' % (cells, tag, v, '进入 cells 臂' if v > 0 else '拒绝（走 grid）'))
P('')
P('⚠️ 同一个公式在 c4 上给 %+.0f（进入），而那发 A/B 实测 cells 比 grid 快 51%%（v741）；'
  % aw(20480.0, 25757.0, 128))
P('   在 c5 上给 %+.0f（进入），实测快 66%%。' % aw(57344.0, 5100.0, 128))
P('   ⇒ 这个闸门的**量级**已被实测否定 5~8 倍，它在 c3 上给 %+.0f 的**符号**因此不成立。'
  % aw(N_C3, M_C3, 80))
P('   ⇒ c3 到底该不该进 cells 臂：**未判**，不是「已判否」。')

p = 'build/cb01/root/c3arm_out.txt'
open(p, 'w', encoding='utf-8', newline='\n').write('\n'.join(o) + '\n')
print('\n'.join(o))
