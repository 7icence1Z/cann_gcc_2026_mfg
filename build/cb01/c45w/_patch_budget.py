# -*- coding: utf-8 -*-
p = 'build/cb01/c45w/C45BUDGET.md'
t = open(p, encoding='utf-8').read()
subs = [
 # §2.2 表注：向量部分 7 op（算术 3D=6 + 比较 1），不是 6 op
 ('（`E` 向量部分 = `6 op \u00d7 73.0 = 438` cyc/查询，`m` 无关；比值 = 438/预算。）',
  '（`E` 向量部分 = `(3D+1) op \u00d7 73.0 = 7 \u00d7 73 = 511` cyc/查询，`m` 无关；比值 = 511/预算。）'),
 ('只有 `m < 10 500` 时它才小于整格预算',
  '只有 `m < 14 055` 时它才小于整格预算'),
 # §3 表：c4 行改 511
 ('| c4 | 438 | 3.17\u00d7 | 138 | **\u2212300 = \u221218.3 %** | 584.988\u2192478 µs | 17.40\u219219.00 | **+0.20** |',
  '| c4 | 511 | 3.17\u00d7 | 161 | **\u2212350 = \u221221.4 %** | 584.988\u2192460 µs | 17.40\u219219.40 | **+0.25** |'),
 ('**\u21d2 query-tile（把 `w` 条查询铺满 lane，使 `w\u00b7al > 2 028`）合计 `+0.34`。',
  '**\u21d2 query-tile（把 `w` 条查询铺满 lane，使 `w\u00b7al > 2 028`）合计 `+0.39`（c4 +0.25 / c5 +0.14）。'),
 ('**\u21d2 c4 单独立项成立：它的可恢复量 18.3 % 是 c5 的 2.3 倍',
  '**\u21d2 c4 单独立项成立：它的可恢复量 21.4 % 是 c5 的 2.7 倍'),
]
for a, b in subs:
    assert a in t, 'MISSING: ' + a[:60]
    t = t.replace(a, b)
open(p, 'w', encoding='utf-8', newline='\n').write(t)
bad = [hex(ord(c)) for c in t if ord(c) < 0x20 and c not in '\n\t']
print('C45BUDGET.md', len(t.encode()), 'ctrl', bad, 'CRLF', t.count(chr(13)))

# 四步算术复核（不许跳步）
import math
def sc(t, tb): return 100.0/(1.0 + math.log(t/tb)/math.log(1.5))
for nm, t0, t1, tb in (('c4', 584.988, 459.8, 85.356), ('c5', 266.638, 245.3, 67.390)):
    a, b = sc(t0, tb), sc(t1, tb)
    print(f'  {nm}: {t0:.3f}→{t1:.3f} µs | 分 {a:.3f}→{b:.3f} ⇒ 单格 {b-a:+.3f} ⇒ 均分 {(b-a)/8:+.3f}')
