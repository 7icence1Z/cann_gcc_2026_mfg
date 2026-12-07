# -*- coding: utf-8 -*-
"""§63.48 价目表（已加 100 封顶 + 地板可行性判据）。"""
import math
TB = [5.130, 4.527, 32.367, 85.356, 67.390, 38.860, 5.197, 4.660]
L15 = math.log(1.5)
V940 = [8.850, 7.240, 69.754, 584.988, 266.638, 385.774, 8.983, 7.297]
FLOOR = 6.471   # t0(20) + prep，四个 µs 格的硬地板

def sc(t, tb):
    r = t / tb
    if r <= 1.0:
        return 100.0                     # 封顶；比值 <1 时分母会转负，必须先判
    v = 100.0 / (1.0 + math.log(r) / L15)
    return min(100.0, max(0.0, v))

BASE = sum(sc(V940[i], TB[i]) for i in range(8)) / 8
print('基线 v940 = %.3f  (tbest 同一套)' % BASE)

def mean_of(v):
    return sum(sc(v[i], TB[i]) for i in range(8)) / 8

def bump(cells, factor):
    v = list(V940)
    for c in cells: v[c] = V940[c] / factor
    return mean_of(v) - BASE

def feasible(cells, factor):
    return all(V940[c] / factor >= FLOOR for c in cells) if all(c in (0,1,6,7) for c in cells) else True

print()
print('=== 价目表（100 封顶；µs 四格标可行性）===')
for cells, tag in [([3,4,5],'c4/c5/c6'), ([0,1,6,7],'µs四格'), ([0,6],'c1/c7'),
                   ([3],'c4'), ([5],'c6'), ([4],'c5'), ([2],'c3')]:
    parts = []
    for f in (1.5, 2, 3, 5):
        g = bump(cells, f)
        ok = feasible(cells, f)
        parts.append('%gx %+6.2f%s' % (f, g, '' if ok else '✗不可行'))
    print('  %-9s' % tag, ' | '.join(parts))

print()
print('=== µs 四格的真正上限（压到 6.471 地板）===')
v = list(V940)
for c in (0,1,6,7): v[c] = FLOOR
print('  均分 %.3f  (%+.3f)  ← 机身清零也不到 +8' % (mean_of(v), mean_of(v) - BASE))
print('  逐格需要降：', ' '.join('c%d %+.3f→%.2f%%' % (c+1, v[c]-V940[c], 100.0*(v[c]-V940[c])/V940[c]) for c in (0,1,6,7)))

print()
print('=== 三格 / 单格 上限 ===')
v = list(V940)
for c in (3,4,5): v[c] = TB[c]
print('  c4/c5/c6 同时到 tbest   = %+.3f  （需 6.85x / 3.96x / 9.93x 同时）' % (mean_of(v) - BASE))
for c in range(8):
    v = list(V940); v[c] = TB[c]
    print('    c%d 单格到 tbest = %+.3f' % (c+1, mean_of(v) - BASE))

print()
print('=== 已确认的单项（对真基线重算）===')
items = [
    ('v1602-idrowg (c3=48.53)', {2: 48.53}),
    ('v1602-idrowg (c3=51.86)', {2: 51.86}),
    ('c4 query-tile 375',       {3: 375.0}),
    ('c5 query-tile 230',       {4: 230.0}),
    ('c4 族内地板 187',         {3: 187.0}),
]
for tag, ov in items:
    v = list(V940)
    for k, x in ov.items(): v[k] = x
    print('  %-26s => 均分 %.3f  (%+.3f)' % (tag, mean_of(v), mean_of(v) - BASE))

print()
print('=== v1370 的正确记账 ===')
V1370 = [9.400, 7.663, 73.014, 590.685, 262.712, 435.611, 9.730, 7.507]
print('  v1370 = %.3f  vs  v940 %.3f  =>  %+.3f   【倒退】' % (mean_of(V1370), BASE, mean_of(V1370) - BASE))
