# -*- coding: utf-8 -*-
"""
§63.48 基线修正：v940-c2vec 在同一 tbest 下 = 33.595，不是 31.738。
根因：把 v1370 包的 NOTES「前」列（9.300 / 419.300，占位符族）当基线，
      又用 v735 的 c6 = 423.495 替换掉唯一有出处的 385.774。
"""
import math

TB = [5.130, 4.527, 32.367, 85.356, 67.390, 38.860, 5.197, 4.660]
L15 = math.log(1.5)

def sc(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / L15)

def table(us, name):
    ss = [sc(us[i], TB[i]) for i in range(8)]
    print('%-16s' % name, ' | '.join('%7.3f' % u for u in us), '=> %7.3f' % (sum(ss) / 8))
    print('%-16s' % '', ' | '.join('%7.2f' % s for s in ss), '  sum %7.2f' % sum(ss))
    return ss

# ---- 真值 ----
V940 = [8.850, 7.240, 69.754, 584.988, 266.638, 385.774, 8.983, 7.297]
# ---- 我错用的那套 ----
BOGUS = [9.300, 7.590, 69.754, 584.988, 266.638, 423.495, 9.810, 8.310]
V1370 = [9.400, 7.663, 73.014, 590.685, 262.712, 435.611, 9.730, 7.507]

print('=== 1. 两套基线对账（同一 tbest）===')
s_true = table(V940, 'v940 真值')
s_bogus = table(BOGUS, 'v940 我错用')
print('  两套差 = %.3f 均分（我低了 %.3f）' % (sum(s_true)/8 - sum(s_bogus)/8, sum(s_true)/8 - sum(s_bogus)/8))
print('  台账 L1425 登的 v940 均分 = 33.60  ⇒ 真值 %.3f 闭合 %.3f' % (sum(s_true)/8, abs(sum(s_true)/8 - 33.60)))

print()
print('=== 2. v1370 逐格（同 tbest）===')
s_1370 = table(V1370, 'v1370')
print('  v1370 均分 %.3f，台账登的 32.094，闭合 %.3f' % (sum(s_1370)/8, abs(sum(s_1370)/8 - 32.094)))
print('  对 v940 真值 = %+.3f 均分   ← 是倒退，不是 +0.357' % (sum(s_1370)/8 - sum(s_true)/8))
print('  逐格 µs delta（正 = 更慢）：')
print('   ', ' | '.join('%+8.3f' % (V1370[i]-V940[i]) for i in range(8)))
print('  逐格 %% delta：', ' | '.join('%+7.2f%%' % (100.0*(V1370[i]-V940[i])/V940[i]) for i in range(8)))
print('  逐格 均分 delta：', ' | '.join('%+7.3f' % (s_1370[i]-s_true[i]) for i in range(8)))
worse = [i for i in range(8) if V1370[i] > V940[i]]
print('  v1370 更慢的格数 = %d/8；唯一变快的格 = c%d' % (len(worse), [i+1 for i in range(8) if V1370[i] < V940[i]][0]))
print('  c6 单格倒退 %.3f µs = %.2f%%' % (V1370[5]-V940[5], 100.0*(V1370[5]-V940[5])/V940[5]))

print()
print('=== 3. v1602-idrowg（v940 + rowOK + C+1）预期 ===')
for tag, c3 in [('p=22', 48.53), ('p=19', 51.86)]:
    v = list(V940); v[2] = c3
    ss = [sc(v[i], TB[i]) for i in range(8)]
    print('  %s c3=%.2f => 均分 %.3f  (对 %.3f = %+.3f)' % (tag, c3, sum(ss)/8, sum(s_true)/8, sum(ss)/8 - sum(s_true)/8))
    print('  ', ' '.join('c%d %.2f' % (i+1, ss[i]) for i in range(8)))

print()
print('=== 4. 「几十分」价目表（对真基线 33.595 重算）===')
def bump(cells, factor):
    v = list(V940)
    for c in cells: v[c] = V940[c] / factor
    ss = [sc(v[i], TB[i]) for i in range(8)]
    return sum(ss)/8 - sum(s_true)/8
for cells, tag in [([3,4,5], 'c4/c5/c6'), ([0,1,6,7], 'µs 四格'), ([0,6], 'c1/c7'), ([3], 'c4'), ([5], 'c6')]:
    row = ['%s×%s %+.2f' % (tag, f, bump(cells, f)) for f in (1.5, 2, 3, 5, 7.2)]
    print('  ', ' | '.join(row))

print()
print('=== 5. 逐格推到 tbest（上限）===')
v = list(TB); ss = [100.0]*8
print('  全推到 tbest = 100.0（不可达，仅作价目上界）')
for c in range(8):
    v = list(V940); v[c] = TB[c]
    s1 = [sc(v[i], TB[i]) for i in range(8)]
    v = list(V940); v[c] = V940[c] / 2.0
    s2 = [sc(v[i], TB[i]) for i in range(8)]
    print('  c%d: 2× => 均分 %+.3f | 推到 tbest => 均分 %+.3f | 现 ratio %.3f×'
          % (c+1, sum(s2)/8 - sum(s_true)/8, sum(s1)/8 - sum(s_true)/8, V940[c]/TB[c]))

print()
print('=== 6. 三格同时 2× / 同时到 tbest ===')
for cells, tag in [([3,4,5], 'c4/c5/c6')]:
    v = list(V940)
    for c in cells: v[c] = V940[c]/2.0
    s2 = [sc(v[i], TB[i]) for i in range(8)]
    v = list(V940)
    for c in cells: v[c] = TB[c]
    s1 = [sc(v[i], TB[i]) for i in range(8)]
    print('  %s 同时 2× => %+.3f | 同时到 tbest => %+.3f' % (tag, sum(s2)/8 - sum(s_true)/8, sum(s1)/8 - sum(s_true)/8))

print()
print('=== 7. µs 四格地板（t0+prep = 6.471）===')
v = list(V940)
for c in [0,1,6,7]: v[c] = 6.471
ss = [sc(v[i], TB[i]) for i in range(8)]
print('  µs 四格全压到 6.471 地板 => 均分 %.3f  (%+.3f)' % (sum(ss)/8, sum(ss)/8 - sum(s_true)/8))
print(' ' * 2, ' '.join('c%d %.2f' % (i+1, ss[i]) for i in range(8)))
