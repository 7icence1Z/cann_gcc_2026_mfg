import math

LN15 = math.log(1.5)


def score(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / LN15)


TB = {'c1': 5.130, 'c2': 4.527, 'c7': 5.197, 'c8': 4.660}
ME = {'c1': 8.850, 'c2': 7.240, 'c7': 8.983, 'c8': 7.297}
M = {'c1': 75, 'c2': 20, 'c7': 75, 'c8': 20}
T0 = 5.090
PREP = 1.381
FIX = T0 + PREP


def t0(B):
    return 3.466 + 0.0812 * B


print('=== A. 固定段与机身占比 ===')
for c in ('c1', 'c2', 'c7', 'c8'):
    body = ME[c] - FIX
    print('%s meas=%.3f fixed=%.3f body=%.3f  body%%=%.2f  fixed%%=%.2f  gap=%.3f  gap/body=%.2f'
          % (c, ME[c], FIX, body, 100 * body / ME[c], 100 * FIX / ME[c], ME[c] - TB[c], (ME[c] - TB[c]) / body))

print()
print('=== B. 到 tbest 需要的降幅 ===')
for c in ('c1', 'c2', 'c7', 'c8'):
    print('%s 需降 %.2f%%   (ratio %.4f)' % (c, 100 * (1 - TB[c] / ME[c]), ME[c] / TB[c]))

print()
print('=== C. B=20 固定、机身归零的天花板（§7.1） ===')
tot = 0.0
for c in ('c1', 'c2', 'c7', 'c8'):
    s_now = score(ME[c], TB[c])
    s_cap = score(FIX, TB[c])
    tot += s_cap - s_now
    print('%s 现分 %.2f -> 上限 %.2f  (ratio %.4f)  增量 %+.2f'
          % (c, s_now, s_cap, FIX / TB[c], s_cap - s_now))
print('均分增量 = %+.3f   (全量 +27.622 => 锁在 B<20 的 = %+.3f = %.1f%%)'
      % (tot / 8, 27.622 - tot / 8, 100 * (27.622 - tot / 8) / 27.622))

print()
print('=== D. c2 可行域反解（§4.1） tbest=4.527 m=20 ===')
for prep in (0.4, 0.583):
    print(' prep=%.3f:' % prep)
    for B in (20, 10, 7, 6, 5, 4, 3, 2, 1):
        r = 4.527 - t0(B) - prep
        n = -(-20 // B)
        c = r / n
        flag = 'IMPOSSIBLE' if c < 0 else 'c=%.4f us = %.0f cycle' % (c, c * 1803)
        print('   B=%2d t0=%.3f rounds=%d  %s' % (B, t0(B), n, flag))

print()
print('=== E. ntab 反解 ===')
print('798ns / 5.2ns = %.1f 次 => ntab = %.0f' % (798 / 5.2, 2 * 798 / 5.2))
print('ntab 上界: 1381ns/5.2ns*2 = %.0f' % (2 * 1381 / 5.2))
print('若 n>=3840 (c1): 造表 >= %.2f us  (>> prep 1.381 => 矛盾)' % (3840 / 2 * 5.2 / 1000))

print()
print('=== F. 机身 60ns 前瞻（§7.1 末，UNVERIFIED） ===')
tot2 = 0.0
for c in ('c1', 'c2', 'c7', 'c8'):
    cbody = 0.060 * (ME[c] - FIX) / (M[c] / 20) / 0.595 if False else None
    # 按每查询线性：现机身 / ceil(m/20)
    cur = (ME[c] - FIX) / (-(-M[c] // 20))
    tgt = 0.060 * (cur / 0.595) if c in ('c1', 'c7') else 0.060 * (cur / 0.769)
    B = int(round(math.sqrt(M[c] * tgt / 0.0812)))
    best = None
    for b in range(1, 21):
        r = -(-M[c] // b)
        t = t0(b) + PREP + r * tgt
        if best is None or t < best[1]:
            best = (b, t)
    s = score(best[1], TB[c])
    tot2 += s - score(ME[c], TB[c])
    print('%s 现机身/查询 %.1f ns -> 目标 %.1f ns ; B*=sqrt(m c/beta)=%.1f ; 枚举最优 B=%d T=%.3f 分 %.1f'
          % (c, cur * 1000, tgt * 1000, math.sqrt(M[c] * tgt / 0.0812), best[0], best[1], s))
print('均分增量 = %+.2f' % (tot2 / 8))

print()
print('=== G. 三段锚点共线性（§2.7） ===')
for (a, b) in ((1, 20), (20, 48), (1, 48)):
    ta = 3.547 if a == 1 else 5.090
    tb_ = 5.090 if b == 20 else 9.250
    print('  (%d,%.3f)-(%d,%.3f) 斜率 %.4f' % (a, ta, b, tb_, (tb_ - ta) / (b - a)))
print('  过 (1,3.547)/(48,9.250) 直线预测 B=20: %.3f  vs 实测 5.090  差 %.3f'
      % (3.547 + (9.250 - 3.547) / 47 * 19, 5.090 - (3.547 + (9.250 - 3.547) / 47 * 19)))
