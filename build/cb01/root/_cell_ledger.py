# -*- coding: utf-8 -*-
"""八格逐格台账（真基线 33.595）：现值 / tbest / 比值 / 分 / 到 tbest 与到地板各值多少。"""
import math
TB = [5.130, 4.527, 32.367, 85.356, 67.390, 38.860, 5.197, 4.660]
V  = [8.850, 7.240, 69.754, 584.988, 266.638, 385.774, 8.983, 7.297]
L15 = math.log(1.5); FLOOR = 6.471
NAME = ['c1','c2','c3','c4','c5','c6','c7','c8']

def sc(t, tb):
    r = t / tb
    if r <= 1.0: return 100.0
    return min(100.0, 100.0 / (1.0 + math.log(r) / L15))

base = sum(sc(V[i], TB[i]) for i in range(8)) / 8
print('基线 %.3f\n' % base)
print('%-4s %10s %10s %8s %7s %10s %10s %9s %9s' %
      ('格', '现值µs', 'tbest', '比值', '现分', '→tbest均分', '→地板均分', '每1%均分', '到地板需降'))
for i in range(8):
    s0 = sc(V[i], TB[i])
    g_tb = (100.0 - s0) / 8
    # 到地板（只对 µs 四格有意义）
    if i in (0,1,6,7):
        v = list(V); v[i] = FLOOR
        g_fl = (sc(FLOOR, TB[i]) - s0) / 8
        need = '%+.1f%%' % (100.0*(FLOOR-V[i])/V[i])
    else:
        g_fl = float('nan'); need = '—'
    # 每 1% 均分（局部斜率）
    s1 = sc(V[i]*0.99, TB[i])
    print('%-4s %10.3f %10.3f %7.3fx %7.2f %+10.3f %10s %9.4f %9s' %
          (NAME[i], V[i], TB[i], V[i]/TB[i], s0, g_tb,
           ('%+.3f' % g_fl) if g_fl == g_fl else '—', s1 - s0, need))

print()
print('=== 各格「有活路 / 无活路」的现状（按本轮已知）===')
ROAD = {
 'c1': '无。rowOK 在 c1 真跑但 C+1 的造表税对它为 0（c1 用表）；机身 1240 cycle 的逐查询 V→S 链无替代',
 'c2': '无，且从未有人做过。`!a.seg` 挡住 rowOK；seg 臂 `RadiusRunSegVecF32` 无任何已验机制',
 'c3': '有：roofline 缺口 2.24×，`tbest` 就是 1.19× roofline ⇒ 纯效率；`c3w` 在拆',
 'c4': '弱：query-tile +0.51；187µs 族内地板口径已撤回，只剩上限',
 'c5': '无：`O6` 是契约级死路（workspace=0 + ptr_x 行主序）；`C` 虚高 2× 是在重算账，不产生新路',
 'c6': '弱：`v1601-prow` 开 UB 落点 ⇒ +0.386（不是 +10.4）；9.93× 的其余部分无解释',
 'c7': '无。与 c1 同构，fp16 128 lane 那条已判死',
 'c8': '无，且从未有人做过。`seg` + fp16，与 c2 同病',
}
for i in range(8):
    print('  %s(%7.3fµs): %s' % (NAME[i], V[i], ROAD[NAME[i]]))

print()
print('=== 若把八格按「谁还没有一条已验机制」分组 ===')
have = ['c3']
weak = ['c4','c6']
none_ = ['c1','c2','c5','c7','c8']
for tag, g in [('有已验机制', have), ('只有弱机制', weak), ('一条都没有', none_)]:
    tot = sum((100.0 - sc(V[NAME.index(c)], TB[NAME.index(c)])) / 8 for c in g)
    print('  %-10s %-22s 这些格「到 tbest」合计值 %+6.3f 均分' % (tag, ' '.join(g), tot))
