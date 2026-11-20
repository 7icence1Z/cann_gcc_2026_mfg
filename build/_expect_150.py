# -*- coding: utf-8 -*-
"""第 150 炮兑现表（用**实时** tbest 重算）。基准 = 第 144 炮 v332 逐格 µs。

★ 2026-11-20 05:44 新事实：`/api/submissions/<sid>` 的 `result[i].best_time` **就是该格当下的官方 tbest**，
   而且 c4/c5/c6 相比 22:24 的 `data/hist/official_tbest.json` 快照**又降了**：
     c4 493.743 → **223.071**（2.21×）  c5 205.281 → **183.357**  c6 145.173 → **112.717**
     c1/c2/c3/c7/c8 逐位不变（7.087 / 5.350 / 53.861 / 7.107 / 5.177）
   ⇒ ① 第 144 炮的衍生均分按实时 tbest 应为 **15.77**（不是 16.11 —— 后者用的是 22:24 快照）；
      ② 深坑更深：`t/tbest` = **c3 37.93× / c4 56.69× / c5 56.39× / c6 85.84×**；
      ③ **「c4 的 ALU 地板 ≈ 450 µs」这条衍生估计被实时 tbest 否掉**（别人已做到 223 µs）——
         要么我的候选计数偏高，要么耗时冠军队用了更便宜的算法族（这正好是"缺一整条能力"的信号，不是参数问题）。
"""
import math, sys
sys.stdout.reconfigure(encoding='utf-8')
LN15 = math.log(1.5)

TB = [7.087, 5.350, 53.861, 223.071, 183.357, 112.717, 7.107, 5.177]      # 实时（2026-11-20 05:44 读取）
MINE = [46.247, 17.203, 2042.967, 12646.850, 10340.127, 9675.800, 56.607, 13.537]  # 第 144 炮


def score(t, tb):
    if t <= 0:
        return 0.0
    if t <= tb:
        return 100.0                      # 比 tbest 还快 ⇒ 满分（公式在 t<tbest 时无意义）
    return min(100.0, 100.0 / (1.0 + math.log(t / tb) / LN15))


base = [score(MINE[i], TB[i]) for i in range(8)]
print('第 144 炮（实时 tbest）逐格衍生分: %s' % ' '.join('%.2f' % x for x in base))
print('  衍生均分 = %.2f' % (sum(base) / 8))
print()
print('c4/c5/c6 = %.2f× / %.2f× / %.2f×' % (MINE[3] / TB[3], MINE[4] / TB[4], MINE[5] / TB[5]))
print()
print('=== 网格臂（c3/c4/c5/c6）兑现档位：假设四格耗时都乘同一个系数 k ===')
print('| 假设 | c3 µs | c4 µs | c5 µs | c6 µs | 四格倍数 | 四格衍生分 | 整表均分 | Δ均分 |')
print('|---|---|---|---|---|---|---|---|---|')
for k in (1.0, 0.5, 0.3, 0.2, 0.1, 0.05, 0.03, 0.02, 0.01):
    t = [MINE[i] * k for i in range(2, 6)]
    nz = [a / b for a, b in zip(t, TB[2:6])]
    sc = [score(t[j], TB[2 + j]) for j in range(4)]
    tot = sum(base[:2]) + sum(sc) + sum(base[6:])
    print('| k=%.4g | %.1f | %.1f | %.1f | %.1f | %.2f/%.2f/%.2f/%.2f× | %.1f | **%.2f** | %+.2f |'
          % (k, t[0], t[1], t[2], t[3], nz[0], nz[1], nz[2], nz[3], sum(sc), tot / 8, tot / 8 - sum(base) / 8))
print()
print('=== 单看 c4（最深的格）：不同耗时的收益 ===')
for us in (12646.85, 5000, 3000, 2000, 1200, 900, 700, 500, 450, 350, 300, 223.071):
    s = score(us, TB[3])
    print('  c4 %8.1f µs ⇒ %5.2f×  ⇒ 衍生 %5.2f（比现在 %+5.2f）' % (us, us / TB[3], s, s - base[3]))
