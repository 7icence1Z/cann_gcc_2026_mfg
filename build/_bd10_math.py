# -*- coding: utf-8 -*-
"""v1700-bd10 的全部算术（唯一真源：本脚本打印，不许手抄进 NOTES 之前先跑一遍）。

输入全部来自已发生的判题读数 / 项目权威常数，**没有一个是本脚本拟合的**：
  * v1700-bd40 判题读数（sid 6b08453f85ad43bbe088bde3，8/8 Pass）：
      before  c1 8.850 / c2 7.240 / c7 8.983 / c8 7.297   （= v940-c2vec 那一套）
      after   c1 22.660 / c2 14.507 / c7 17.640 / c8 17.004（窄格 cap 20→40）
      c3-c6 不变（它们本来就是 40 块）
  * t0(20) = 5.090 µs（v623-entryfloor，c1 单格读数，AGENTS §0.1）
  * prep = 1.381 µs（v940 口径，AGENTS §0.1）
  * tbest = [5.130, 4.527, 32.367, 85.356, 67.390, 38.860, 5.197, 4.660]（ALLROADS §0）
用法: python -X utf8 -B build/_bd10_math.py
"""
import math
import sys

sys.stdout.reconfigure(encoding='utf-8')

LN15 = 0.405465
TBEST = [5.130, 4.527, 32.367, 85.356, 67.390, 38.860, 5.197, 4.660]
BEFORE = [8.850, 7.240, 69.754, 584.988, 266.638, 385.774, 8.983, 7.297]
AFTER40 = [22.660, 14.507, None, None, None, None, 17.640, 17.004]

T0_20 = 5.090          # 入口地板，B=20
T0_FLOOR = 3.547       # 空核地板，B=1（v579-bd1probe）⇒ 任何 t0(B) >= 3.547
PREP = 1.381           # 每核固定 prep
M = [75, 20, None, None, None, None, 75, 20]   # AGENTS §0.3


def score(t, tb):
    """score = 100 / (1 + ln(t/tb)/ln1.5)   —— 四步，不跳步。"""
    r = t / tb
    return 100.0 / (1.0 + math.log(r) / LN15)


def main():
    print('== ① 从 v1700-bd40 的读数反解块税 ==')
    for i in (0, 1, 6, 7):
        d = AFTER40[i] - BEFORE[i]
        print('   c%d: %.3f -> %.3f  Δ=%+.3f' % (i + 1, BEFORE[i], AFTER40[i], d))
    # c2 机身完全不变（m=20，B=20 与 B=40 下每核都是 1 条查询 / 20 条空块）
    tax20 = AFTER40[1] - BEFORE[1]
    per_block = tax20 / 20.0
    print('   c2 增量 = %.3f µs，多起 20 块 ⇒ 块税 = %.5f µs/块  (旧 910B2 拟合 0.0812 的 %.1f×)'
          % (tax20, per_block, per_block / 0.0812))
    print('   c8 交叉验证：%+.3f µs / 20 = %.5f µs/块' % (AFTER40[7] - BEFORE[7], (AFTER40[7] - BEFORE[7]) / 20))
    print('   c1 交叉验证：%+.3f µs / 20 = %.5f µs/块（含机身不变：m=75、B=20→40 时 ceil 4→2 应更快，'
          '却更慢 ⇒ 全是块税）' % (AFTER40[0] - BEFORE[0], (AFTER40[0] - BEFORE[0]) / 20))

    print('\n== ② 当前机身（每查询 µs）反解 ==')
    body = {}
    for i in (0, 6):
        q = math.ceil(M[i] / 20.0)
        body[i] = (BEFORE[i] - T0_20 - PREP) / q
        print('   c%d: (%0.3f - %.3f - %.3f)/⌈75/20⌉=%d = %.5f µs/查询' % (i + 1, BEFORE[i], T0_20, PREP, q, body[i]))

    print('\n== ③ bn=10 的每核条数（kernel L2078-2079 同式）==')
    for m in (75, 20):
        q = [(m * b // 10, m * (b + 1) // 10) for b in range(10)]
        cnt = [b - a for (a, b) in q]
        print('   m=%-3d bn=10: 各核 %s  Σ=%d  最长核 %d 条  空核 %d'
              % (m, cnt, sum(cnt), max(cnt), sum(1 for x in cnt if x == 0)))
    q20 = [(75 * b // 20, 75 * (b + 1) // 20) for b in range(20)]
    print('   m=75 bn=20: 各核 %s  Σ=%d' % ([b - a for (a, b) in q20], sum(b - a for (a, b) in q20)))

    print('\n== ④ ★ 硬约束：t0(10) 不可能低于空核地板 ==')
    print('   t0(1)  = 3.547 µs（v579-bd1probe，B=1 空内核，判题机读数）= 启动税绝对地板')
    print('   t0(20) = 5.090 µs（v623-entryfloor，c1 单格；= 3.466 + 0.0812·20，FACTS §46.1 表逐位吻合）')
    print('   ⇒ 20→10 可省的上限 = 5.090 - 3.547 = %.3f µs（且只有 t0(10) 恰好贴地板才拿得到）'
          % (T0_20 - T0_FLOOR))
    print('   而每核查询 4→8 要付：c1 %+.3f µs / c7 %+.3f µs（⌈75/20⌉→⌈75/10⌉）'
          % (4 * body[0], 4 * body[6]))
    print('   ⇒ **即使 t0(10) 贴到 3.547 的地板，净额仍是 c1 %+.3f / c7 %+.3f µs（更慢）**'
          % ((4 * body[0]) - (T0_20 - T0_FLOOR), (4 * body[6]) - (T0_20 - T0_FLOOR)))
    print('   ⇒ 任务书里的 t0(10)=1.46（= 5.090 - 10×0.363）**低于空核地板 3.547，物理上不存在**：')
    print('      0.363 µs/块 是 20→40 那一段的「第 2 波整块串行价」，不是 20 块以下的边际价。')

    print('\n== ⑤ 三条可预登记臂（t0 取模型/地板/不动三档；机身照 ⌈75/10⌉=8 条）==')
    arms = [
        ('fit   t0(10)=3.466+0.0812·10=4.278（FACTS §46.1 表）', 3.466 + 0.0812 * 10),
        ('floor t0(10)=3.547（空核地板，赢面极限）', T0_FLOOR),
        ('flat  t0(10)=5.090（20 块以下完全不降，输面）', T0_20),
    ]
    base_mean = sum(score(BEFORE[i], TBEST[i]) for i in range(8)) / 8.0
    print('   基线均分（本脚本按公式复算）= %.3f' % base_mean)
    for nm, t0n in arms:
        row, mean = [], 0.0
        for i in range(8):
            t = BEFORE[i]
            if i in (0, 6):
                nq = math.ceil(M[i] / 10.0)          # 最慢核 8 条（5 核 8 条 / 5 核 7 条）
                t = t0n + PREP + nq * body[i]
                s = score(t, TBEST[i])
                row.append('c%d %.3f -> %.3f  %+.3f 分' % (i + 1, BEFORE[i], t, s - score(BEFORE[i], TBEST[i])))
            mean += score(t, TBEST[i])
        mean /= 8.0
        print('   %-52s ⇒ 均分 %.3f (Δ%+.3f)' % (nm, mean, mean - base_mean))
        for r in row:
            print('      ' + r)

    print('\n== ⑥ 翻盘条件（要 c1 赢，机身边际价必须掉到多少）==')
    for i in (0, 6):
        q_before = math.ceil(M[i] / 20.0)
        q_after = math.ceil(M[i] / 10.0)
        marg_need = (T0_20 - T0_FLOOR) / (q_after - q_before)
        print('   c%d: 地板口径下，后面 4 条查询的边际价必须 < %.4f µs/查询'
              '（今天均值 %.4f 的 %.0f%%）才不亏 ⇒ 即每核 8 条要能重叠掉 %.0f%%'
              % (i + 1, marg_need, body[i], 100 * marg_need / body[i],
                 100 * (1 - marg_need / body[i])))

    print('\n== ⑥ c2/c8 对照：本谓词下它们一个字节都不该动 ==')
    for i in (1, 7):
        print('   c%d: m=%d < 40 ⇒ cap=20 ⇒ block_dim=min(min(40,20),20)=20（与 v940 逐字节同路）'
              % (i + 1, M[i]))

    print('\n== ⑦ 八格 blockDim 前后（AIV=40，AGENTS §0.3 + host L112-152）==')
    cells = [('c1', 75, 'narrow'), ('c2', 20, 'narrow'), ('c3', 2048, 'wide'), ('c4', 22272, 'wide'),
             ('c5', 5376, 'wide'), ('c6', 43264, 'wide'), ('c7', 75, 'narrow'), ('c8', 20, 'narrow')]
    for nm, m, ax in cells:
        bd = min(40, m)
        before = min(bd, 20) if ax == 'narrow' else bd
        cap = m >= 40 if ax == 'narrow' else None
        after = min(bd, (10 if cap else 20)) if ax == 'narrow' else bd
        print('   %-3s m=%-6d %-6s min(40,m)=%-5d cap=%-3s before=%-3d after=%-3d'
              % (nm, m, ax, bd, (10 if cap else 20) if ax == 'narrow' else bd, before, after))


main()
