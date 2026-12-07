# -*- coding: utf-8 -*-
"""v2577-ubgrid 「全点驻留 UB + 纯暴力」可行性算术审计（不跑仿真、不改内核）。

每个输入量都带盘上出处；算完同时写 build/ubgrid/ubcalc.out。
用法：python -X utf8 -B build/ubgrid/ubcalc.py
"""
import io
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUTF = os.path.join(HERE, 'ubcalc.out')

UB = 188 * 1024            # 192 512 B：内核 static_assert 的自律线（radius.cpp L3186 等）
CLK = 1.81e9               # C4_ATTRIBUTION_1204.md 的判题机频率；lead 用 1.6 GHz（差 13%）
CUR_US = 418.7             # lead 给的 c4 现行 µs；C4_ATTRIBUTION 记 422.002（同一窗口）
TBEST_C4 = 77.606          # lead 的 tbest 表第 4 格
N_C4, M_C4 = 24025, 7585   # build/revruler/SHAPE_REVERSE.md L15；build/real_shape_bn40.py L101-102
N_C4_FIXTURE = 15350       # build/c4qtile/REPORT.md L44（SHAPE_REVERSE L23 已判「作废」）
CYC_PEAK = 1.0             # 1 repeat/cycle = 硬件峰值（FACTS §17.1：0.0156 cycle/lane）
CYC_REAL = 2.3             # 本仓紧凑向量循环实测 ≈0.0355 cycle/lane × 64 = 2.27


def score(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / math.log(1.5))


def pad512(n):
    return ((n + 511) // 512) * 512


def main():
    L = []
    w = L.append
    w('=' * 96)
    w('[ubcalc] 「全点驻留 UB + 空间网格剪枝」→ 实际只剩「全点驻留 + 纯暴力」的算术')
    w('=' * 96)

    # ---------- A. 容量：坐标载荷 vs UB ----------
    w('')
    w('A. 容量（c4 判题形状 n=%d, m=%d, D=2, f32）' % (N_C4, M_C4))
    w('   UB 自律线               = %d B (188 KiB)' % UB)
    w('   现行 c4 臂 ubEnd        = 190976 B  (RadiusCsrUB<2>::ubEndR, radius.cpp L3840)')
    w('   未带 ramp 的 ubEnd      = 188928 B  (radius.cpp L3832)')
    pay = 8 * N_C4
    aln = pad512(N_C4)
    w('   坐标载荷 2*4*n          = %d B' % pay)
    w('   512 对齐后的载荷 2*4*alN= %d B (alN=%d)' % (8 * aln, aln))
    w('   载荷后剩给 ixi/行/掩码  = %d B  ← 不够一条 512-lane 行缓冲(2 KB)，ixi 还要 %d B'
      % (UB - pay, 4 * aln))
    w('   相对现行 c4 臂 ubEndR   = %d B  （现行布局已用到 190976，载荷还要 192200）'
      % (190976 - pay))
    w('   点集本身能放下的最大 n  = %d  (8n <= %d)' % (UB // 8, UB))
    w('   v534 分箱上沿 n=24576   ⇒ 载荷 %d B = 超 %d B（连箱内上沿都放不下）'
      % (8 * 24576, 8 * 24576 - UB))
    w('   对 15350 这只**作废** fixture：载荷 %d B，剩 %d B（lead 的 122.8 KB/69.7 KB 出自这里）'
      % (8 * N_C4_FIXTURE, UB - 8 * N_C4_FIXTURE))
    w('')
    w('   其它格的点载荷（3 坐标 fp16 时 6n，3 坐标 f32 时 12n）：')
    w('     c5  n∈[57344,65536) D=3 fp16 → 6n = %d .. %d B  (超 UB %d B，放不下)'
      % (6 * 57344, 6 * 65536, UB - 6 * 57344))
    w('     c6  n<8192 D=2 f32        → 8n <= %d B       (放得下：这正是 v1982 UbDirect 的门 n<=8192)'
      % (8 * 8192))
    w('     c3  D=2 fp16 → 4n；c1/c2/c7/c8 的 n 本仓无直读 ⇒ 只能给门形 8n<=192512 ⇔ n<=24064')

    # ---------- B. 算术：暴力扫描的 repeat/cycle ----------
    w('')
    w('B. 算术（c4 真形状，距离 = 2 sub + 2 mul + 1 add + 1 cmp = 6 op/点对）')
    pairs = M_C4 * N_C4
    ops = 6 * pairs
    rep = ops / 64.0
    per_core = rep / 40.0
    w('   点对数 m*n              = %d' % pairs)
    w('   元素 op 数 6*m*n        = %d' % ops)
    w('   repeat 数 (÷64 lane)    = %.0f' % rep)
    w('   每核 repeat             = %.0f' % per_core)
    w('   峰值 1 repeat/cycle     = %.0f cycle/core = %.1f µs  ← 不可达的硬件峰值'
      % (per_core * CYC_PEAK, per_core * CYC_PEAK / CLK * 1e6))
    w('   实测 2.3 cycle/repeat   = %.0f cycle/core = %.1f µs  ← 本仓紧凑循环实测'
      % (per_core * CYC_REAL, per_core * CYC_REAL / CLK * 1e6))
    w('   lead 口径 1.60 GHz      = 峰值 %.1f µs / 实测价 %.1f µs（换频率不改结论）'
      % (per_core / 1.6e9 * 1e6, per_core * CYC_REAL / 1.6e9 * 1e6))
    w('   现行 c4                 = %.1f µs = %.0f cycle/core = 1582 op/核 × %.0f cycle/op'
      % (CUR_US, CUR_US * 1e-6 * CLK, CUR_US * 1e-6 * CLK / 1582))
    b = (N_C4 + 511) // 512
    w('   若按 512-lane 批：%d 批/查询 × 6 op = %d op/查询 × %.1f 查询/核 = %d op/核'
      % (b, 6 * b, M_C4 / 40.0, 6 * b * M_C4 / 40.0))
    w('   与现行 1582 op/核 之比  = %.1f×' % (6 * b * M_C4 / 40.0 / 1582))

    # ---------- C. lead 的 1421 是怎么来的 ----------
    w('')
    w('C. lead 的「纯暴力理论最小 1421/核」重建')
    l_pairs = M_C4 * N_C4_FIXTURE
    l_blk = l_pairs / 2048.0
    w('   m*n/2048 (n=15350, 2048-lane 一刀) = %.0f 块, ÷40 = %.0f 块/核' % (l_blk, l_blk / 40))
    w('   1 块 = 2048 lane = 32 repeat；距离要 6 op ⇒ 等价 repeat = %.0f 块 × 32 × 6 = %.0f cycle/core'
      % (l_blk / 40, l_blk / 40 * 32 * 6))
    w('   折算 = %.1f µs @1.81GHz；与 build/C4_TBEST_CONTRADICTION.md L18-20 的 272882 cycle / 170.6 µs 一致'
      % (l_blk / 40 * 32 * 6 / CLK * 1e6))
    w('   ⇒ 1582 与 1421 不是同一量纲：前者是「整条臂的已执行向量指令数」，后者是「一个 op 的 2048-lane 块数」')

    # ---------- D. 分数 ----------
    w('')
    w('D. 分数（score = 100/(1+ln(t/tbest)/ln1.5)，tbest(c4)=%.3f）' % TBEST_C4)
    w('   %-22s %-10s %-9s %-9s' % ('情景', 't(µs)', '单格分', '均分Δ'))
    s_cur = score(CUR_US, TBEST_C4)
    for name, t in [('现行 v2571', CUR_US), ('lead 模型 68 µs', 68.0),
                    ('峰值 236.0 µs @1.81G', per_core * CYC_PEAK / CLK * 1e6),
                    ('峰值 266.9 µs @1.60G', per_core * CYC_PEAK / 1.6e9 * 1e6),
                    ('实测价 542.7 µs @1.81G', per_core * CYC_REAL / CLK * 1e6),
                    ('实测价 613.9 µs @1.60G', per_core * CYC_REAL / 1.6e9 * 1e6)]:
        s = min(100.0, score(t, TBEST_C4))
        w('   %-22s %-10.1f %-9.2f %+9.2f' % (name, t, s, (s - s_cur) / 8.0))
    w('   （68 µs < tbest ⇒ 公式给 >100，按 100 封顶；即 lead 模型等价于「c4 直接满分」）')

    txt = '\n'.join(L) + '\n'
    with io.open(OUTF, 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    print(txt)


if __name__ == '__main__':
    main()
