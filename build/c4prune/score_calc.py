# -*- coding: utf-8 -*-
# score_calc.py — 四步法对账 + 距离链逐项重算（只读，不写盘）
import math

TB = 77.606
BASE = 418.653
F = (7585.0 / 40.0) / 1.81e9 * 1e6  # µs per (cycle/query)


def score(t):
    return 100.0 / (1.0 + math.log(t / TB) / math.log(1.5))


def chain(al, nb=7.13):
    adds = 2.0 * (73.0 + 0.036 * al)
    bat = 4.0 * (73.0 + 0.036 * nb * al) / nb
    c = adds + bat
    return adds, bat, c, c * F


base_c = chain(245.2)[2]
base_us = base_c * F
print('F = %.8f us per c/q' % F)
print('gap_us = %.3f' % (BASE - TB))
print('score_base = %.4f' % score(BASE))
print('ln ratio = %.6f  /0.405465 = %.6f  +1 = %.6f  100/ = %.4f'
      % (math.log(BASE / TB), math.log(BASE / TB) / math.log(1.5),
         1 + math.log(BASE / TB) / math.log(1.5), score(BASE)))
for t in (BASE, BASE - 4.10, BASE - 2.19, BASE - 1.78):
    print('t=%.3f  score=%.4f  d=%+.4f' % (t, score(t), score(t) - score(BASE)))
print('chain base = %.2f c/q = %.3f us' % (base_c, base_us))
print()
for al in (245.2, 166.5, 148.5, 64.0):
    a, b, c, us = chain(al)
    print('al=%6.1f  adds=%7.2f  bat=%7.2f  c/q=%7.2f  us=%6.3f  save_us=%6.3f  (%.3f%%)'
          % (al, a, b, c, us, base_us - us, 100.0 * (base_us - us) / BASE))
print()
print('lane cut 5.4x: 245.2/5.4 = %.2f -> floor 64' % (245.2 / 5.4))
print('gap/max_save = %.1f' % ((BASE - TB) / (base_us - chain(64.0)[3])))
print('peak_full_pair_us = %.3f' % (182229625.0 * 6.0 / 64.0 / 40.0 / 1.81e9 * 1e6))
print('actual_lane_peak_us = %.3f' % (7585.0 * 245.2 * 6.0 / 64.0 / 40.0 / 1.81e9 * 1e6))
print('frame_over_pairpeak = %.1f' % (BASE / 2.408))
print('cycles_per_query = %.0f' % (BASE / F))
print('repeats_per_core = %.0f' % (7585.0 * 6.0 * 245.2 / 64.0 / 40.0))
print('cyc_per_repeat_frame = %.1f' % ((BASE / F) / (6.0 * 245.2 / 64.0)))
