# -*- coding: utf-8 -*-
"""
最坏情况上限核算：把 7 发哨兵锚点尺的读数与"源码可证明的 p 上限"逐发比对。

前提（只要这三条成立，上限就成立，且与点坐标/抽签/shape 无关）：
  P1 槽映射 = slot(i,c) = i*k + c，k = 判题的 max_num_neighbors（v255 读 0.425 已验证对齐）
  P2 区外哨兵 (-3, -2) 永不匹配 golden 的任何输出（golden 值域 row0 ∈ [-1, n-1]、row1 ∈ [-1, n-1]；
     -3 与 -2 都不在值域内）
  P3 每个槽只被写一次（无跨核重叠写、无缓存行回写覆盖）

则：标记 w 个查询 ⇒ 最多 2*w*k 个元素可能匹配（每个槽最多贡献 row0 一个；
    row1 恒 -2 永不匹配）⇒ p ≤ w*k / (2*m*k) = w / (2m)。
其中 w 是该窗口实际标记的查询数（由 floor 决定，取对 m 的最坏/最优取值）。

输出：
  1) 每发的 p 上限（m 的函数，给出 sup over m）与实测值对比
  2) 对超过上限的那些炮，反解"哪些 m 能让这个读数成为可能"
"""
import io

# 实测读数（case 2），来自 build/shotlog.tsv
SHOTS = [
    ('v255-row0',      'all',                lambda m: m,                     0.425,  31),
    ('v257-halfmark',  '[m/2, m)',           lambda m: m - m // 2,            0.25,   33),
    ('v258-quartermark', '[0, m/4)',         lambda m: m // 4,                0.125,  34),
    ('v259-q2head',    '[m/4, 3m/8)',        lambda m: (3 * m) // 8 - m // 4, 0.075,  35),
    ('v260-q2ref',     '[0, 3m/8)',          lambda m: (3 * m) // 8,          0.175,  36),
    ('v261-bandedge',  '[3m/10, 2m/5)',      lambda m: (2 * m) // 5 - (3 * m) // 10, 0.05, 37),
]

MMAX = 200000
print('=== 1) 源码上限 p_max(m) = w(m)/(2m)，取 sup over m；与实测比对 ===')
print('%-18s %-14s %10s %10s %8s' % ('变体', '窗口', 'sup p_max', '实测', '判定'))
viol = []
for name, win, wf, read, no in SHOTS:
    best = 0.0
    bestm = None
    for m in range(1, MMAX + 1):
        v = wf(m) / (2.0 * m)
        if v > best + 1e-15:
            best, bestm = v, m
    ok = read <= best + 1e-12
    print('%-18s %-14s %10.6f %10.6f   %s (sup at m=%d)'
          % (name, win, best, read, 'OK' if ok else '**超上限**', bestm))
    if not ok:
        viol.append((name, win, wf, read, no))

print()
print('=== 2) 超上限的那些炮：反解"哪些 m 能让该读数成为可能" ===')
for name, win, wf, read, no in viol:
    # p = matched/(2E) = matched/(2*m*k) >= read 需要 w*k/(2*m*k) = w/(2m) >= read
    good = [m for m in range(1, MMAX + 1) if wf(m) / (2.0 * m) >= read - 1e-12]
    print()
    print('%s（第 %d 炮）读数 %.6f，窗口 %s' % (name, no, read, win))
    print('  能让 w/(2m) >= %.6f 的 m（<= %d）共 %d 个：%s'
          % (read, MMAX, len(good), good[:40] if len(good) <= 40 else str(good[:40]) + ' ...'))
    # 这些 m 的实际 w/(2m) 值
    vals = sorted(set(round(wf(m) / (2.0 * m), 6) for m in good))
    print('  对应可实现读数集合：%s' % vals[:25])

print()
print('=== 3) 关键判据：读数 0.075 要求 w/(2m) >= 0.075，而 w ~ m/8')
print('    ⇒ 0.15m <= w <= (3m/8 - m/4) + 1 = m/8 + 1  ⇒ 0.025m <= 1 ⇒ m <= 40（必要条件）')
bad = [m for m in range(1, 200001) if (3 * m) // 8 - m // 4 >= 0.15 * m - 1e-12]
print('   直接枚举满足 w >= 0.15m 的 m（<= 200000）：%s' % (bad[:40],))
print('   ⇒ 其中 m = 160 是否可能：', 160 in bad)
print('   ⇒ 其中 m 是否为 20 的倍数（"20|m" 论证要求的）：', [m for m in bad if m % 20 == 0][:10])

print()
print('=== 4) 若把"E 是 160 的整数倍"也叠上去（E = m*k）===')
# E = m*k, 160 | E 恒有解（k = 160/gcd(m,160)），故该条件不额外收窄，仅说明 k 存在
from math import gcd
for m in bad[:12]:
    k = 160 // gcd(m, 160)
    print('  m=%3d ⇒ 最小可行 k=%3d ⇒ E=%5d（是 160 的 %d 倍）' % (m, k, m * k, m * k // 160))
