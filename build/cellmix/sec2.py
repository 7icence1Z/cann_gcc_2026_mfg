# -*- coding: utf-8 -*-
"""cellmix 第七步：§2 三发对照 + 用均分反解 v563 的未知四格。只读。"""
import math, sys
sys.stdout.reconfigure(encoding='utf-8')
LN15 = math.log(1.5)
TB = [5.313, 4.603, 35.377, 99.879, 72.102, 58.321, 5.647, 4.660]
TB_OLD = [5.313, 4.603, 35.377, 101.499, 73.303, 58.321, 5.647, 4.860]
def sc(t, i, tb=TB): return 100.0 / (1.0 + math.log(t / tb[i]) / LN15)

v550 = [17.923, 23.193, 71.851, 1357.774, 940.462, 444.356, 15.210, 17.413]
v563 = [None, None, None, 1342.713, 932.391, 443.325, None, 14.897]
print('=== §2 v550 逐格（live tbest） ===')
for i, t in enumerate(v550):
    print(' c%d %9.3f  ratio %.2f  score %.3f' % (i + 1, t, t / TB[i], sc(t, i)))
print(' v550 均分(live) = %.3f   (旧 tbest 口径 = %.3f)'
      % (sum(sc(t, i) for i, t in enumerate(v550)) / 8,
         sum(sc(t, i, TB_OLD) for i, t in enumerate(v550)) / 8))

print('\n=== v563 已核 4 格 vs v550 ===')
for i in (3, 4, 5, 7):
    a, b = v550[i], v563[i]
    print(' c%d %9.3f -> %9.3f  Δ=%+.3f (%+.2f%%)  score %.3f -> %.3f (Δ %+.3f)'
          % (i + 1, a, b, b - a, 100 * (b - a) / a, sc(a, i), sc(b, i), sc(b, i) - sc(a, i)))
known_new = sum(sc(v563[i], i) for i in (3, 4, 5, 7))
known_old = sum(sc(v550[i], i) for i in (3, 4, 5, 7))
print(' 四格合计 %.3f -> %.3f (Δ %+.3f)  其中"格贡献"均分 Δ = %+.3f'
      % (known_old, known_new, known_new - known_old, (known_new - known_old) / 8))
tot_new = 21.51 * 8
print(' v563 均分 21.51 ⇒ 八格合计 %.2f ⇒ 未知四格(c1/c2/c3/c7) 合计 %.2f（v550 同四格 %.2f，Δ %+.2f）'
      % (tot_new, tot_new - known_new, sum(sc(v550[i], i) for i in (0, 1, 2, 6)),
         (tot_new - known_new) - sum(sc(v550[i], i) for i in (0, 1, 2, 6))))
print(' 未知四格均分 %.2f（v550 同四格均分 %.2f）'
      % ((tot_new - known_new) / 4, sum(sc(v550[i], i) for i in (0, 1, 2, 6)) / 4))
print('\n 反解示例：c2 若 = v545 的 27.168（%0.2f 分），c1/c3/c7 需合计 %.2f'
      % (sc(27.168, 1), (tot_new - known_new) - sc(27.168, 1)))
print('   则 c1/c3/c7 若不变(%.2f) 会合计 %.2f ⇒ 仍差 %.2f 分 ⇒ 至少还要两格各掉 ~%.1f µs'
      % (sum(sc(v550[i], i) for i in (0, 2, 6)), sum(sc(v550[i], i) for i in (0, 2, 6)),
         (tot_new - known_new) - sc(27.168, 1) - sum(sc(v550[i], i) for i in (0, 2, 6)),
         ((tot_new - known_new) - sc(27.168, 1) - sum(sc(v550[i], i) for i in (0, 2, 6))) / 2 * 3))
print('\n=== v567：只知道均分 21.24 ===')
print(' 八格合计 %.2f（比 v550 少 %.2f 分）' % (21.24 * 8, 21.24 * 8 - sum(sc(t, i) for i, t in enumerate(v550))))
