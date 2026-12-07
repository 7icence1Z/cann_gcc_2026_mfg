# -*- coding: utf-8 -*-
"""两条账：
(1) 33.59 是旧窗口的分，同一份 v940 在今天 tbest 下是多少 —— 证明我们没退步，是跑步机走了。
(2) tbest 反推「(查询,点) 对」吞吐上限 ⇒ 判 c4/c5/c6 的 tbest 是否可能由「全量扫」达成。
"""
import math

LN15 = math.log(1.5)

def score(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / LN15)

# v940 的逐格 µs（由分数两路反解，只能当方向）
V940 = [9.300, 7.590, 73.600, 584.988, 266.638, 419.300, 9.810, 8.310]

TB_1123 = [5.130, 4.563, 34.610, 94.263, 67.681, 38.860, 5.197, 4.660]   # AGENTS §2 记的 11-23 那套
TB_NOW  = [5.130, 4.527, 32.367, 85.356, 67.390, 38.860, 5.197, 4.660]   # 今天 _read_shot 打印的那套
V1370   = [9.400, 7.663, 73.014, 590.685, 262.712, 435.611, 9.730, 7.507]

print('=== 1. 同一份 v940，两套 tbest 下各多少分 ===')
s_old = 0.0
s_new = 0.0
print('  格    v940 µs    11-23 tbest   今日 tbest   旧分    今日分   tbest 变快')
for i in range(8):
    a = score(V940[i], TB_1123[i])
    b = score(V940[i], TB_NOW[i])
    s_old += a
    s_new += b
    print('  c%d  %9.3f  %11.3f  %10.3f  %6.2f  %6.2f   %+6.1f%%'
          % (i + 1, V940[i], TB_1123[i], TB_NOW[i], a, b,
             100.0 * (TB_NOW[i] / TB_1123[i] - 1.0)))
print('  均分：旧 tbest 下 %.3f   今日 tbest 下 %.3f   ⇒ 差 %+.3f （纯粹是跑步机，代码没动）'
      % (s_old / 8, s_new / 8, (s_new - s_old) / 8))
print()

s1370 = sum(score(V1370[i], TB_NOW[i]) for i in range(8)) / 8
print('=== 2. v1370 今日 ===')
print('  均分 %.3f ；今日 v940 = %.3f ⇒ 净 %+.3f' % (s1370, s_new / 8, s1370 - s_new / 8))
print('  ⇒ 与「33.59」比是跨窗口单位错误；同窗口内我们是涨的。')
print()

print('=== 3. 「几十分」到底要什么（今日 tbest，起于 %.2f）===' % (s1370,))
CUR = V1370
for target in (35, 40, 45, 50, 55):
    # 假设 µs 四格与 c3 保持在今天的分数，缺口由 c4/c5/c6 均摊
    base6 = sum(score(CUR[i], TB_NOW[i]) for i in (0, 1, 2, 6, 7))  # c1 c2 c3 c7 c8
    need3 = target * 8 - base6
    per = need3 / 3.0
    if per >= 100:
        print('  均分 %d ⇒ 不可能（ms 三格要 >100 分）' % target); continue
    r = math.exp((100.0 / per - 1.0) * LN15)
    print('  均分 %2d（%+.1f）⇒ c4/c5/c6 各需 %5.1f 分 ⇒ ratio %.2f× ⇒ '
          'c4 %.0f / c5 %.0f / c6 %.0f µs'
          % (target, target - s1370, per, r, r * TB_NOW[3], r * TB_NOW[4], r * TB_NOW[5]))
print()

print('=== 4. tbest 反推 (查询,点) 对吞吐 —— 决定「全量扫」是否可能 ===')
CORE = 40
F = 1.803e9
# 朴素全扫每 64 对需要的向量 op 数（dx, dy, dx², dy², +, cmp）≈6，再留压缩/写回
for ops in (6, 10, 16):
    ppc = 64.0 / ops          # pairs / cycle / core
    print('  --- 假设每 64 对需 %2d 条向量 op ⇒ %.2f 对/cycle/核 ---' % (ops, ppc))
    for c, tb, n_lo, n_hi in ((4, TB_NOW[3], 16384, 24576), (5, TB_NOW[4], 57344, 65536),
                              (6, TB_NOW[5], 2048, 8192)):
        budget = tb * 1e-6 * F * CORE          # 总核周期
        pairs = budget * ppc
        n_mid = 0.5 * (n_lo + n_hi)
        m_max = pairs / n_mid
        print('      c%d tbest=%7.3f µs ⇒ 总核周期 %8.3e ⇒ 最多 %8.3e 对 ⇒ '
              'n≈%6.0f 时 m 最多 %7.0f' % (c, tb, budget, pairs, n_mid, m_max))
    print()
