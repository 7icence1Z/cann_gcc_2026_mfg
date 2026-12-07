# -*- coding: utf-8 -*-
"""[us4_break5] 核数 `B` 的价差台账 —— v2033 的 host 策略就是本脚本那 14 行公式。

模型（四个常数全部来自判题机读数，见 `ops/radius/v2033-us4-break5/NOTES.md` §3）：
    t(B) = t0(20) − c·(20−B) + prep_dt + β_dt·⌈m/B⌉ ,  B ≤ 20
      t0(20) = 5.090 µs   `v623-entryfloor`（进 Process 即 return，c1 单格）
      c      = 0.081 µs/块（区间到 0.125/0.129，见下）
      fp32 : prep 1.020 / β 0.300     ← (c1 7.31 − c2 6.71)/2 = 0.300
      fp16 : prep 1.190 / β 0.380     ← (c7 7.80 − c8 7.04)/2 = 0.380
    差值法只用"同一 dtype 的两格" ⇒ β 与 prep 对 t0 / c 的取值免疫。

**自检**：把 m 代进 t(20)，必须逐格复现判题机四个读数 7.31 / 6.71 / 7.80 / 7.04
（`m(c2/c8) ∈ [25,30]` 由 `cap=8` 未触发 + `cap=10` 的 Δ⌈m/B⌉=1 反解）。
本脚本只做算术，**不产生任何实测读数**。用法:
    python -X utf8 -B build/us4_break5/ledger.py [--all]
"""
import sys

sys.stdout.reconfigure(encoding='utf-8')
ALL = '--all' in sys.argv

T020 = 5.090
C_LO, C_MID, C_HI = 0.081, 0.100, 0.125
PREP = {'f32': 1.020, 'f16': 1.190}
BETA = {'f32': 0.300, 'f16': 0.380}
MARGIN = 0.30          # 换 B 的门槛（µs）

# (格, m, dtype, 依据)
SHAPES = [
    ('c1', 75, 'f32', 'm 已知（AGENTS §0.3 ④：m=75，每核≈3.75 条）'),
    ('c2', 25, 'f32', '反解下界（cap=10 ⇒ ⌈m/10⌉=3）'),
    ('c2', 28, 'f32', '反解中值 ← 概率最大'),
    ('c2', 30, 'f32', '反解上界（cap=8 未触发 ⇒ m>24）'),
    ('c7', 75, 'f16', '与 c1 同 shape、只换 dtype'),
    ('c8', 25, 'f16', '与 c2 同（k<=32 ∧ k%8!=0 ∧ m<512 同档）'),
    ('c8', 28, 'f16', '与 c2 同'),
    ('c8', 30, 'f16', '与 c2 同'),
    ('--', 40, 'f32', '容量边界（m=40,k=17 ⇒ 40*24=960 ≤ 1024）'),
    ('--', 64, 'f32', 'c6 档 m 的量级（但 c6 走 wide_axis ⇒ 不在本式管辖）'),
]


def t(B, m, dt, c):
    return T020 - c * (20 - B) + PREP[dt] + BETA[dt] * ((m + B - 1) // B)


def best_b(m, dt, c):
    f20 = t(20, m, dt, c)
    bb, bf = 20, f20
    for B in range(8, 20):
        f = t(B, m, dt, c)
        if f < bf - 1e-12:
            bb, bf = B, f
    return bb, f20, bf


def main():
    print('模型 t(B) = %.3f − c·(20−B) + prep + β·⌈m/B⌉   （fp32 β=%.3f / fp16 β=%.3f；换 B 门槛 %.2f µs）'
          % (T020, BETA['f32'], BETA['f16'], MARGIN))
    print('')
    print('== 自检：把反解出的 m 代进 t(20)，与判题机读数对表 ==')
    for (cell, m, dt, why) in SHAPES:
        if cell in ('--',):
            continue
        print('  %-3s m=%-3d %s  t(20)=%.3f  ← 判题机现读 %s'
              % (cell, m, dt, t(20, m, dt, C_MID),
                 {'c1': '7.31', 'c2': '6.71', 'c7': '7.80', 'c8': '7.04'}[cell]
                 if (cell, m) in (('c1', 75), ('c7', 75), ('c2', 28), ('c8', 28)) else '——'))
    print('  （c2/c8 只有 m=28 这一行是"读数对照"；m=25/30 是同一读数的下/上界解释）')
    print('')
    for c in ([C_LO, C_MID, C_HI] if ALL else [C_MID]):
        print('=' * 104)
        print('c = %.3f µs/块%s' % (c, '   ← 本包落地取值（区间中值）' if c == C_MID else ''))
        print('  %-4s %5s %4s %6s %8s %8s %6s %8s  %s'
              % ('格', 'm', 'dt', '⌈m/20⌉', 't(20)', 't(B*)', 'B*', '收益', '换B?'))
        for (cell, m, dt, why) in SHAPES:
            bb, f20, fbb = best_b(m, dt, c)
            print('  %-4s %5d %4s %6d %8.3f %8.3f %6d %8.3f  %s'
                  % (cell, m, dt, (m + 19) // 20, f20, fbb, bb, f20 - fbb,
                     'YES ← ' + why if (f20 - fbb) >= MARGIN else 'no'))
        print('')
        print('  ⌈m/B⌉ 与 t(B)（m=28, fp32）：')
        for B in range(8, 21):
            print('    B=%2d  ⌈m/B⌉=%d  t=%.3f%s'
                  % (B, (28 + B - 1) // B, t(B, 28, 'f32', c),
                     '   ← argmin' if B == best_b(28, 'f32', c)[0] else ''))
    print('=' * 104)
    print('结论（算术，非实测）：')
    print('  * c2/c8（m∈[25,30]）⇒ B* = 9/10，比 B=20 便宜 0.4~1.1 µs ⇒ **过 0.30 门槛**。')
    print('  * c1/c7（m=75）⇒ 收益 0.15~0.35，随 c 取值在门槛上下 ⇒ 本包 c=0.100 **留在 20**。')
    print('    c 取 0.125 时才过门槛（B*=15）⇒ 这是"改一个常数就翻向"的唯一决策点（NOTES §8.2）。')
    print('  * 全部是 t0+β 两段模型的推论；**没有任何一次真机测量** ⇒ 一律 [UNVERIFIED]。')
    print('')
    print('=' * 104)
    print('== 稳健性：机身价 β 变便宜之后 B* 往哪走（**本包是函数不是表，改 β 一个常数即重标定**）==')
    print('   AGENTS §0.8 第 3 条：机身改写后必须重标定 B。下表是同一段 host 代码在不同 β 下的落点。')
    print('  %-12s %-16s %-16s %-16s' % ('形状', 'β=0.30', 'β=0.21', 'β=0.09'))
    for (cell, m, dt) in (('c2/c8 (m=28)', 28, 'f32'), ('c1/c7 (m=75)', 75, 'f32')):
        out = []
        for b in (0.30, 0.21, 0.09):
            BETA['f32'] = b
            bb, f20, fbb = best_b(m, 'f32', C_MID)
            applied = bb if (f20 - fbb) >= MARGIN else 20
            out.append('argmin %d(%+.2f)→用%d' % (bb, fbb - f20, applied))
        print('  %-12s %-16s %-16s %-16s' % (cell, out[0], out[1], out[2]))
    BETA['f32'] = 0.300
    print('  ⇒ 列的是 `argmin B(收益) → 过 0.30 门后真正落地的 B`。')
    print('     c2/c8 在 β ∈ [0.09,0.30] 全程落地 ≤ 10（不翻向）；c1/c7 现在落 20，')
    print('     等机身真降到 β≈0.09 级（q-vs 那条线兑现后）**同一段代码自动**改判 —— 不需要再动 host。')
    print('')
    print('=' * 104)
    print('== 4.5~5.5 µs 目标的反解：机身价 β 得降到多少（m=28，c=0.081 锚定，prep=1.02）==')
    print('  %3s %10s %6s %12s %12s' % ('B', '地板', '⌈28/B⌉', '→5.5 需 β≤', '→5.0 需 β≤'))
    for B in (1, 2, 4, 8, 10, 20):
        fl = T020 - C_LO * (20 - B) + PREP['f32']
        nq = (28 + B - 1) // B
        def need(tgt):
            v = (tgt - fl) / nq
            return ('%.3f' % v) if v > 0 else '不可能'
        print('  %3d %10.3f %6d %12s %12s' % (B, fl, nq, need(5.5), need(5.0)))
    print('  ⚠️ 今天 β = %.3f ⇒ 上表每一行都够不着；最好 6.01（B=10）。' % BETA['f32'])
    print('  ⇒ 5.5 需要 β ≤ 0.09~0.10（≈1/3）；5.0 需要 β ≤ 0.03（≈1/10）⇒ **核数是"该省的钱"，机身才是钥匙**。')


main()
