# -*- coding: utf-8 -*-
"""审计 lead 的「75–88 repeat/格 × 73 cycle」账。

不新增任何价，只用两条已有出处的价：
  · 价格律 po(n) = 73 + 0.036·n（**每个调用**一次 73 的发射价 + 每 lane 0.036；AGENTS §0.7(5)、OPLAW §2）
  · Gather = 73 + 1.19·n（FACTS §49.1）；Sort32/MrgSort = 73 + ρ·n（官方 A2 表 0.5 c/el，本仓模型 2.38）
op 数逐条来自源码 L4011–4045（DD=2 与 DD=3 两条分支都在），排序对价用**探针实测**（245.0 + 489.4），不是估的。
"""
import sys
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', newline='\n')

AL = 245.01          # 实测 al 均值（probe：half=265 档）
QN = 7.266           # 实测每格查询数（7574 spOK 查询 / 1045 次池调用）
BAR = 1.04
GL = 1.19
S32_PAIRS = 245.0    # 实测：每次池排序 Sort32 1.000 次 / 245.0 对
MRG_CALLS = 2.993    # 实测：MrgSort 2.993 次（= 归并树层级）
MRG_PAIRS = 489.4    # 实测：MrgSort 合计 489.4 对


def po(n):
    return 73.0 + 0.036 * n


def gather(n):
    return 73.0 + GL * n


def chunks(n):
    return -(-int(n) // 64)     # lead 的 repeat 单位 = 64-lane 一块


def main():
    print('=' * 108)
    print('审计 lead 的 repeat 表：al=%.1f，qn=%.3f，价格律 po(n)=73+0.036n（每**调用**一次 73）'
          % (AL, QN))
    print('=' * 108)

    # ---- (1) lead 的表，两个 DD 都给出（c4 是 D=2，只有 3 个投影通道）----
    print('')
    print('【1】lead 的 repeat 表（单位 = 64-lane 块），c4 的 DD=2 要比 lead 写的少一个通道')
    hdr = '   %-26s %10s %10s %10s' % ('块', 'DD=3 通道4', 'DD=2 通道3', 'c4 实际用的')
    print(hdr)
    print('   ' + '-' * 60)
    rows = [('造键 5 op（L4015–4019）', 5 * chunks(AL), 5 * chunks(AL)),
            ('Sort32（L3957，n/32 块）', chunks(AL), chunks(AL)),
            ('MrgSort（L3997 归并树）', 3, 3),
            ('Gather 取回 + Add×2（L4022–4025）', 3 * chunks(AL), 3 * chunks(AL)),
            ('散射 Gather+Adds（L4027–4043）', 8 * 4, 8 * 3)]
    t3 = sum(r[1] for r in rows)
    t2 = sum(r[2] for r in rows)
    for name, a, b in rows:
        print('   %-26s %10d %10d %10s' % (name, a, b, '←' if b == t2 else ''))
    print('   %-26s %10d %10d' % ('合计 repeat/格', t3, t2))
    print('   %-26s %10.2f %10.2f' % ('÷ qn = repeat/查询', t3 / QN, t2 / QN))
    print('   %-26s %10.0f %10.0f c/格  （×73）' % ('lead 价', t3 * 73.0, t2 * 73.0))
    print('   %-26s %10.0f %10.0f c/查询' % ('', t3 * 73.0 / QN, t2 * 73.0 / QN))

    # ---- (2) 同一条 op 清单，按「每调用一次发射价」重定价 ----
    print('')
    print('【2】同一条 op 清单，按价格律重定价（DD=2 那一列）')
    key = 5 * po(AL)
    srt = (73.0 + S32_PAIRS * 1.0) + (MRG_CALLS * 73.0 + MRG_PAIRS * 1.0)
    g1 = gather(AL)
    a2 = 2 * po(AL)
    sc = 3 * (gather(AL) + po(AL))
    bar = 9 * BAR
    for nm, v in (('造键 5 op', key), ('排序树 Sort32+MrgSort', srt), ('Gather 取回', g1),
                  ('Add×2', a2), ('散射 3 通道', sc), ('屏障 9 道', bar)):
        print('   %-26s %8.1f c/格' % (nm, v))
    mine = key + srt + g1 + a2 + sc + bar
    print('   %-26s %8.1f c/格 = %.1f c/查询   （lead 的 %d c/格 高估 %.2f×）'
          % ('合计', mine, mine / QN, t2 * 73, t2 * 73 / mine))

    # ---- (3) 高估来自哪里：把 73 当成每 64-lane 块的价 ----
    print('')
    print('【3】高估的机制：73 是**每个调用**的发射价，不是每 64-lane 块的价')
    n_op = chunks(AL)
    per_call = po(AL)
    print('   一条 elementwise op 在 245 lane 上：lead 算 %d 块 × 73 = %d c；真价 73 + 0.036×245 = %.1f c'
          % (n_op, n_op * 73, per_call))
    print('   ⇒ 每条 op 高估 %d − %.1f = %.0f c（%.1f×）；c4 的 10 条 elementwise 共虚增 %.0f c/格'
          % (n_op * 73, per_call, n_op * 73 - per_call, n_op * 73 / per_call,
             (n_op * 73 - per_call) * 10))
    print('   反过来 Gather 那一档 lead 是**低估**的：%d 块×73 = %d c vs 真价 %.1f c（−%.0f c/次，×4 次）'
          % (n_op, n_op * 73, gather(AL), n_op * 73 - gather(AL)))
    print('   ⇒ 我这边 %d repeat 里，%d 条是 elementwise（占 %.0f%%）—— 就是这 %d 条把账抬了 %.0f c/格'
          % (t2, (5 + 2 + 3) * n_op, 100.0 * (5 + 2 + 3) * n_op / t2,
             (5 + 2 + 3) * n_op, (n_op * 73 - per_call) * 10))

    # ---- (4) 命中端同样按 lead 的口径数一遍（这才是「净」的另一半）----
    print('')
    print('【4】命中端的 repeat 也要按同一把尺子数（lead 只数了 3 条/查询）')
    print('   128-lane 窗是**必须**的：读区到 [pad8, 2·pad8−nhx) ⇒ al=245 时按 qsArm 的既有做法取 128 lane')
    new_pq = 2 + 4 + 2 + 1
    print('   逐查询：prep 2（Cast 出键 + Muls 取负）+ Sort32 4（128 lane）+ MrgSort 2 + Gather 1 = %d repeat'
          % new_pq)
    print('   旧（池排序）：%.2f repeat/查询' % (t2 / QN))
    print('   ⇒ **repeat 条数是中性甚至略增的**（%.2f → %d，%+.0f%%），不存在 lead 那个 −9.3 条/查询'
          % (t2 / QN, new_pq, 100.0 * (new_pq - t2 / QN) / (t2 / QN)))
    print('   ⇒ 换掉的只是**成分**：elementwise 8.3 块/查询 → 2 块；Gather 2.2 → 1；**排序 1.5 → 6**')
    print('   ⇒ 而 elementwise 0.036 c/lane、排序 1.0–2.4 c/lane（差 28–67×）⇒ 成分换向更贵的族 ⇒ 必输')
    print('')
    print('【5】结论')
    print('   lead 的「−66.6 repeat/格」= 把 88 当 DD=3 且把 73 当块价；按 c4 的 DD=2 与价格律：')
    print('   池排序 %.0f c/格（= %.1f c/查询），命中端最省形态 384.9–330.5 c/查询'
          % (mine, mine / QN))
    print('   ⇒ 净 +%d…+%d c/查询（我 §3 的 +70.9…+125.3），不是 −680。'
          % (mine / QN - 384.9, mine / QN - 330.5))


if __name__ == '__main__':
    main()
