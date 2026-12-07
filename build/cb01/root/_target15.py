# -*- coding: utf-8 -*-
"""把"要 1.5 倍/几十分"翻译成每一格必须降多少，以及均分对每格的敏感度。"""
import math

L = math.log(1.5)

def sc(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / L)

tb = [5.130, 4.527, 32.367, 85.356, 67.390, 38.860, 5.197, 4.660]
cur = [9.30, 7.59, 73.6, 584.988, 266.638, 419.3, 9.81, 8.31]
name = ['c1', 'c2', 'c3', 'c4', 'c5', 'c6', 'c7', 'c8']

s0 = [sc(cur[i], tb[i]) for i in range(8)]
m0 = sum(s0) / 8
print('=== 现状（tbest 用今天那套）===')
print('均分 %.2f' % m0)
for i in range(8):
    print('  %s  t=%9.3f  tbest=%7.3f  ratio=%6.2f  分=%6.2f' % (name[i], cur[i], tb[i], cur[i]/tb[i], s0[i]))

print()
print('=== 每格要"1.5 倍"（ratio=1.50）必须降多少 ===')
tgt = [1.5 * x for x in tb]
print('  格   目标 µs   需降 %    该格分   分增    均分贡献')
tot = 0.0
for i in range(8):
    d = (1.0 - tgt[i]/cur[i]) * 100.0
    s1 = sc(tgt[i], tb[i])
    tot += s1 - s0[i]
    print('  %s  %8.3f  %7.1f%%  %6.2f  %+6.2f   %+6.3f' % (name[i], tgt[i], d, s1, s1-s0[i], (s1-s0[i])/8))
print('  八格全部 1.5× ⇒ 均分 %.2f ⇒ +%.2f' % (sum(sc(tgt[i], tb[i]) for i in range(8))/8, tot/8))

print()
print('=== 只把 µs 四格做到 1.5× ===')
s = list(s0)
for i in [0, 1, 6, 7]:
    s[i] = sc(tgt[i], tb[i])
print('  均分 %.2f ⇒ +%.2f' % (sum(s)/8, sum(s)/8 - m0))

print()
print('=== "几十分" 需要 ms 三格到多少 ===')
for want in [40.0, 45.0, 50.0, 55.0]:
    # µs 四格已 1.5× (=50 each)
    need = (want*8 - 50.0*4 - s0[2]) / 3.0   # c3 保持不动，c4/c5/c6 均摊
    print('  均分 %.0f ⇒ 需 c4/c5/c6 各 ≈ %5.1f 分' % (want, need), end='')
    # reverse: what ratio gives that score
    def ratio_from_score(sv):
        return math.exp((100.0/sv - 1.0) * L)
    r = ratio_from_score(need)
    print('  ⇒ ratio ≈ %.2f×  ⇒ c4 %.0f→%.0f µs (÷%.1f), c5 %.0f→%.0f, c6 %.0f→%.0f'
          % (r, cur[3], cur[3]/r*(s0[3] and 1) , cur[3]/tb[3]/r, cur[4], cur[4]/r, cur[5], cur[5]/r))

print()
print('=== 反向：现在的均分主要被谁拖着 ===')
for i in sorted(range(8), key=lambda k: s0[k]):
    print('  %s  %6.2f 分   ratio %5.2f×' % (name[i], s0[i], cur[i]/tb[i]))
