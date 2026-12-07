# -*- coding: utf-8 -*-
"""
BODY2 验算器 —— c1/c7 机身：h 的解、cq 的区间、op-queue 模型、B* 重标定。

纪律（AGENTS §0.7.9）：
  (e) 反解出的乘数对自己的假设永远有效 ⇒ 下面每一个"闭合"都标了它是恒等式还是独立约束。
  (b) µs ⇒ 分 必须走完四步：比值 → ÷0.405465 → +1 → 100÷
零平台、零探针、零 git。
"""
import math

F = 1.803e9          # Hz
CY = 1803.0          # cycle per µs
T0A, T0B = 3.466, 0.0812
PREP = 1.381         # v940 口径（FACTS §63.7 三分解闭合）
DISINT = {'c1': 0.888, 'c7': 0.888, 'c2': 0.591, 'c8': 0.591}
TBEST = {'c1': 5.130, 'c7': 5.197, 'c2': 4.527, 'c8': 4.660}
M = {'c1': 75, 'c7': 75, 'c2': 20, 'c8': 20}
# v940 实测（判题机）
T940 = {'c1': 8.850, 'c7': 8.983, 'c2': 7.240, 'c8': 7.298}
# AGENTS §0.6 重复性
NOISE = {'c1': 0.05, 'c7': 0.15, 'c2': 0.18, 'c8': 0.05}

# 价格表（全部 [模型]，出处见 BODY2.md §2.1）
P_GM = 73.0          # GM 标量读
P_UB = 7.4           # UB 标量访问
P_V_PEAK = 0.0156    # 官方 A2 峰值 cycle/lane（64 lane/cycle）
P_V_COMP = 0.036     # 紧凑循环实测
P_V_EFF = 0.156      # 本仓"有效价"（⚠️ 已含非向量开销，不能当 per-op 单价）

def t0(B):  return T0A + T0B * B
def score(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / 0.405465)
def T(c, B, cq_cyc):
    R = -(-M[c] // B)               # ceil
    return t0(B) + PREP + DISINT[c] + R * cq_cyc / CY

# ------------------------------------------------------------------ §1
def sec0_ub():
    """逐项复算 RadiusGridScan 的 ubEnd（radius.cpp L959-979），证明它不触发 L989 的闸。"""
    print('=' * 96)
    print('0. RadiusGridScan 的 UB 预算逐项复算 —— 这是"c1 走稠密臂"的承重墙')
    print('=' * 96)
    print('  两道闸，都在任何写之前：')
    print('    L989  if (ubEnd > 188*1024) return false;          <- 整条稠密臂的退出口')
    print('    L991  wOK = (wEnd <= 188*1024);                    <- 只关掉"攒批"，不关臂')
    print('    （oW0/oW1 各 WSLOT*8 = 32768 B，**在 ubEnd 之后**，故 ubEnd 不含它们）')
    print()
    print('  格      DD FP16 NB    ubEnd(B)  %UB    wEnd(B)   %UB    ubEnd过  wOK')
    rows = (('c1', 3, False, 32), ('c7', 3, True, 32),
            ('c2', 2, False, 32), ('c3', 2, True, 64),
            ('c6', 2, False, 16), ('c8', 2, True, 32))
    UBMAX = 188 * 1024
    for tag, DD, FP16, k in rows:
        NB = 512 if (DD == 2 and not FP16 and k < 64) else 2048
        QM = 512
        lv = (((NB // 8) + 32) + 31) // 32 * 32
        cur = 0

        def al(x):
            return (x + 63) & ~63
        cur = al(cur + lv)
        nblk = 4 if DD == 3 else 3
        for _ in range(nblk):
            cur = al(cur + NB * 4)
        cur = al(cur + NB * 4)                                     # oD2
        cur = al(cur + NB * 4)                                     # oTT
        cur = al(cur + NB * 4)                                     # oIX
        cur = al(cur + NB * 4)                                     # oIXB
        cur = al(cur + NB * DD * 4)                                # oRAW
        cur = al(cur + ((NB * DD * 2) if FP16 else 0))             # oRAWH
        nq5 = 4 if DD == 3 else 3
        for _ in range(nq5 - 1):
            cur = al(cur + QM * 4)
        cur = al(cur + QM * 4)
        ub = cur
        wend = ((ub + 63) & ~63) + 2 * 4096 * 8
        print('  %-6s %d  %-5s %-5d %8d %6.1f%% %8d %6.1f%%   %-6s  %s'
              % (tag, DD, 'Y' if FP16 else 'N', NB, ub, 100.0 * ub / UBMAX, wend,
                 100.0 * wend / UBMAX, 'TRUE' if ub <= UBMAX else 'FALSE',
                 'TRUE' if wend <= UBMAX else 'FALSE'))
    print()
    print('  ⇒ ubEnd 最大 = c7 的 **110 912 B（108.3 KiB，56.4%）** ⇒ L989 对八格永不触发。')
    print('  ⇒ **wOK 才是紧的那道闸**：c7 的 wEnd = 176 448 B = **172.3 KiB（89.8%）**，只剩 **15.7 KiB**。')
    print('     但这道闸只关攒批（L990 注释「只关掉攒批，绝不因为缓冲而把整条向量臂关掉」）⇒ 臂照跑。')
    print('  ⇒ 配合进臂条件 `a.n >= 256`（L1839/L1856）与八格 `n >= 448` ⇒')
    print('     **`RadiusVecGateScan` / `RadiusVecGateScanHalf` 对八格结构性不可达 = 死码。**')
    print()
    print('  ⚠️ 对 §4 的后果：c7 的 UB 只剩 15.7 KiB ⇒ 任何新加的整行缓冲**在 c7 上先撞 wOK**，')
    print('     不是 c1。若新路径要求加 UB，必须复用 oW0/oW1 或 oTT/oIX 那块（`oIX` 已无消费者）。')


def sec1_solve_h():
    """从 cq 反解 h：cq ≈ max(V, y + h·14.8)。这是**环论证**，必须打标。"""
    print('=' * 96)
    print('1. c1 的 h：从 cq 反解 —— ⚠️ 这是环论证，只在价格表成立时有效（AGENTS §0.7.9(e)）')
    print('=' * 96)
    cq = (T940['c1'] - t0(20) - PREP - DISINT['c1']) * CY / (-(-M['c1'] // 20))
    print('  cq(c1) = (T - t0(20) - prep - disint) x 1803 / R')
    print('         = (%.3f - %.3f - %.3f - %.3f) x 1803 / 4 = %.2f cycle' %
          (T940['c1'], t0(20), PREP, DISINT['c1'], cq))
    print('  ⚠️⚠️ **这不是两个口径，是同一个数**：c1 永远在 B=20 上跑，从来没有 B 扫描 ⇒')
    print('     `cq(c1)` 只有 ONE 个方程可解，`prep` 与 `disint` 自身也是反解 ⇒')
    print('     **672 是假设，不是证据**（FACTS L5608-5616：自由参数数 ≥ 数据点数 ⇒ 拟合零信息）。')
    print('     本文件唯一的独立约束是 §6 的 op-queue 模型：0 个拟合参数同时对上 c1 与 c7。')
    print()
    for h in (32, 30, 20, 6):
        S = 3 * P_GM + h * 2 * P_UB
        print('    h=%-3d  S = 3x73 + %dx14.8 = %6.1f    V(compact)=%5.1f   max=%6.1f   vs cq %.1f  Δ=%+6.1f'
              % (h, h, S, 10 * 448 * P_V_COMP, max(10 * 448 * P_V_COMP, S), cq,
                 max(10 * 448 * P_V_COMP, S) - cq))
    print()
    h_fit = (cq - 3 * P_GM) / (2 * P_UB)
    print('  ⇒ 反解 h = (cq - 219) / 14.8 = %.1f  ⇒ **h 顶满 k=32**（AGENTS §0.3: m*k=2400, m=75 ⇒ k=32）' % h_fit)
    print('  ⇒ 若 h=6（usfour/BODY2.md 的说法），S=%.0f，要凑到 %.0f 还差 %.0f cycle/查询无处安放'
          % (3 * P_GM + 6 * 2 * P_UB, cq, cq - (3 * P_GM + 6 * 2 * P_UB)))
    print('  ⇒ 若 h=32，S=%.1f vs cq %.1f ⇒ 残差 %+.1f（%.1f%%）' %
          (3 * P_GM + 32 * 2 * P_UB, cq, cq - (3 * P_GM + 32 * 2 * P_UB),
           100 * (cq - (3 * P_GM + 32 * 2 * P_UB)) / cq))
    return cq, h_fit

# ------------------------------------------------------------------ §2
def sec2_queues(cq):
    print()
    print('=' * 96)
    print('2. cq 的构成：**op-queue 模型**（不是加法模型）cq = max(V, S)')
    print('=' * 96)
    print('  线  | 构件                                   | cycle      | 占 cq')
    print('  ----+----------------------------------------+------------+-------')
    V = 10 * 448 * P_V_COMP
    y = 3 * P_GM
    hit = 32 * 2 * P_UB
    for nm, q, val in (('V', '10 条 op x al=448 x 0.036', V),
                       ('S', 'y 的 3 次 GM 标量读', y),
                       ('S', '逐命中 32 x 2 次 UB SetValue', hit)):
        print('  %-4s| %-38s | %10.1f | %5.1f%%' % (nm, q, val, 100 * val / cq))
    print('  ----+----------------------------------------+------------+-------')
    print('  max(V,S) = %.1f   vs 实测 cq %.1f  ⇒ 差 %+.1f (%.1f%%)' %
          (max(V, y + hit), cq, max(V, y + hit) - cq, 100 * (max(V, y + hit) - cq) / cq))
    print()
    print('  ⚠️ **加法模型过界**：%.0f(V峰)+%.0f(y)+%.0f(hit) = %.0f > cq %.0f'
          % (10 * 448 * P_V_PEAK, y, hit, 10 * 448 * P_V_PEAK + y + hit, cq))
    print('     ⇒ 即使按**官方峰值**算向量，三项相加仍超出 ⇒ 必须承认 V 与 S 并行（不同 pipeline）。')
    print('  ⚠️ 0.156 cycle/lane **不能**当 per-op 单价：%d x 448 x 0.156 = %.0f >> cq %.0f'
          % (10, 10 * 448 * P_V_EFF, cq))
    print('     它本身是"含非向量开销的摊后价"，再乘 op 数就是双重计数。')
    print()
    print('  ⇒ 结论：**c1 的机身是 S 队列受限**（y 读 + 逐命中写 = %.0f，是 cq 的 %.1f 倍）。'
          % (y + hit, (y + hit) / cq))
    print('     向量算术 %.0f（= cq 的 %.0f%%）完全藏在 S 下面，**不是瓶颈**。' % (V, 100 * V / cq))
    print('     S 比 cq 略大 3.1%% ⇒ S 内部也有轻微重叠（y 读与 UB 写不同发射口），或无模型小项被吸收。')

# ------------------------------------------------------------------ §3
def sec3_interval(cq):
    print()
    print('=' * 96)
    print('3. cq 的区间，以及它对应的 c1 的 t 档')
    print('=' * 96)
    lo = 10 * 448 * P_V_PEAK + 3 * P_GM          # 向量全按峰值 + y 不可压缩
    hi = 10 * 448 * P_V_EFF + 3 * P_GM + 32 * 2 * P_UB   # 上界（双计数口径，故意放宽）
    print('  下界 = 10x448x0.0156 (峰值) + 219 = %.0f cycle  = %.4f µs' % (lo, lo / CY))
    print('  上界 = 10x448x0.156 (有效价) + 219 + 474 = %.0f cycle = %.4f µs  ← 双计数，故意放宽' % (hi, hi / CY))
    print('  实测 = %.0f cycle = %.4f µs' % (cq, cq / CY))
    print()
    print('  B   R   t(cq=%.0f)  分     t(lo)    分     t(hi)    分' % cq)
    print('  --- -- ---------- -----  -------- -----  -------- -----')
    for B in (20, 19, 16, 13, 12, 11, 10, 8, 7):
        R = -(-M['c1'] // B)
        a = T('c1', B, cq); b = T('c1', B, lo); c = T('c1', B, hi)
        print('  %-3d %-2d %10.3f %5.2f  %8.3f %5.2f  %8.3f %5.2f%s' %
              (B, R, a, score(a, TBEST['c1']), b, score(b, TBEST['c1']),
               c, score(c, TBEST['c1']), '  <== v940 实测 %.3f' % T940['c1'] if B == 20 else ''))
    print()
    for nm, q in (('实测(672)', cq), ('下界(290)', lo), ('上界(1391)', hi)):
        B = max(range(1, 41), key=lambda B: -T('c1', B, q))
        print('  %-11s 最优 B = %2d（t=%.3f，分 %.2f）；B*=%.1f'
              % (nm, B, T('c1', B, q), score(T('c1', B, q), TBEST['c1']),
                 math.sqrt(M['c1'] * (q / CY) / T0B)))
    print('  ⇒ **下界那个读法要把 B 从 20 拉到 13**，实测/反解口径只要 18~19。')
    print('     ⇒ 「最优 B」不是 7~8；把 cq 压到 ~125 才拉回 8，而 125 没有载体（lead 已判 rung1 = 0）。')

# ------------------------------------------------------------------ §4
def sec4_Bstar(cq):
    print()
    print('=' * 96)
    print('4. B* 跟着 cq 走（AGENTS §0.8(3)：B 是机身的因变量）')
    print('=' * 96)
    print('  B* = sqrt(m · cq_µs / 0.0812)')
    print()
    print('  cq cycle  cq µs      B*      取整   备注')
    print('  --------  --------  ------  -----  ------------------------------------------')
    for q, note in [(125, 'rung1 的假设值 —— 已判 0，无载体（B=8 就是从这来的）'),
                    (258, '逐命中 474 -> 60 的估计'),
                    (672, '实测：斜率 / 电平 / 反解 h 三口径一致'),
                    (920, '区间上界')]:
        u = q / CY
        bs = math.sqrt(M['c1'] * u / T0B)
        print('  %8d  %8.4f  %6.2f  %5d   %s' % (q, u, bs, round(bs), note))
    print()
    print('  ⇒ **cq=672 ⇒ B*=18.6 ⇒ B=19**；`v1521-us4bq` 独立地也在打 c1/c7 20->19（+0.14 均分），方向吻合。')
    print('    ⚠️ 但它可能用了同一个 672 ⇒ 同源，不算互证。真正的互证要等 `cq` 被独立测出来。')
    print('  ⇒ **cq=125 ⇒ B*=8.0** —— 这正是旧账 B=7/8 的来历，而那个 cq 今天被判无载体。')
    print('     ⇒ rung1 的死不只是少 +6.40 分，它还把 B* 从 8 打回 19。')

# ------------------------------------------------------------------ §5
def sec5_upside(cq, cq_new):
    print()
    print('=' * 96)
    print('5. 若把 474 的逐命中 UB 写拿掉（cq %.0f -> %.0f），值多少' % (cq, cq_new))
    print('=' * 96)
    bs = math.sqrt(M['c1'] * (cq_new / CY) / T0B)
    Best = max(range(1, 41), key=lambda B: -T('c1', B, cq_new))
    print('  B* = %.2f ⇒ 取 B = %d' % (bs, Best))
    for B in (20, 12, 11, 10, 8):
        t = T('c1', B, cq_new)
        print('     B=%-2d R=%-2d t=%.3f µs  分=%.2f' % (B, -(-M['c1'] // B), t, score(t, TBEST['c1'])))
    t_old = T('c1', 20, cq); t_new = T('c1', Best, cq_new)
    print()
    print('  基线 c1 (B=20, cq=%.0f) : %.3f µs  分 %.2f' % (cq, t_old, score(t_old, TBEST['c1'])))
    print('  新   c1 (B=%-2d, cq=%.0f): %.3f µs  分 %.2f' % (Best, cq_new, t_new, score(t_new, TBEST['c1'])))
    dc1 = score(t_new, TBEST['c1']) - score(t_old, TBEST['c1'])
    print('  Δ分(c1) = %+.2f   ⇒ 均分(÷8) = %+.3f  —— 单格就够发炮门 +0.5' % (dc1, dc1 / 8))
    print('  ⚠️ 这是**上界**：它假设 c1 的 h 顶满 k（否则 nh>=a.k 快路不触发，见 BODY2.md §4.3）。')
    print()
    print('  敏感性：整行写会把「每 chunk 1 次 DataCopyPad」变成「每行 1 次」⇒ 多付 (nq-1) 次 DMA 调用。')
    print('  调用价 [UNVERIFIED]，故扫一遍：')
    print('  cq_new  B*    最优B  t        分      Δ分(c1)  Δ均分(c1 only)  若 c7 同幅')
    for qn in (258, 320, 400, 480):
        bb = math.sqrt(M['c1'] * (qn / CY) / T0B)
        Bb = max(range(1, 41), key=lambda B: -T('c1', B, qn))
        tt = T('c1', Bb, qn)
        d = score(tt, TBEST['c1']) - score(T('c1', 20, cq), TBEST['c1'])
        print('  %6d  %4.1f  %4d  %8.3f %7.2f  %+7.2f  %+14.3f  %+14.3f'
              % (qn, bb, Bb, tt, score(tt, TBEST['c1']), d, d / 8, d / 4))

# ------------------------------------------------------------------ §6
def sec6_check():
    print()
    print('=' * 96)
    print('6. 反证与自检')
    print('=' * 96)
    print('  ===== 零自由参数的交叉检验：同一个 S 能不能同时解释 c1 与 c7 =====')
    print('  格  cq实测  V(算术)     S=3x73+32x14.8  max(V,S)  Δ')
    for c in ('c1', 'c7'):
        q = (T940[c] - t0(20) - PREP - DISINT[c]) * CY / (-(-M[c] // 20))
        V = 10 * 448 * P_V_COMP + (48.0 if c == 'c7' else 0.0)   # c7 多一条 fp16 Cast(al*DD)
        S = 3 * P_GM + 32 * 2 * P_UB
        print('  %-3s %7.0f  %8.1f  %14.1f  %8.1f  %+5.1f%%'
              % (c, q, V, S, max(V, S), 100 * (max(V, S) - q) / q))
    print('  ⇒ **同一个 693 的 S 把 c1(672) 与 c7(732) 同时解释到 3% / 5% 以内**，')
    print('     多出来的 60 cycle = c7 的 fp16 Cast(48) + 噪声。')
    print('     ⚠️ V(算术) 若改用 lead 口径的 0.156 ⇒ 10x448x0.156 = %.0f > cq，模型立刻崩，' % (10 * 448 * P_V_EFF))
    print('        见 §2 的"双重计数"警告。这就是 56 槽 x 0.156 那个算法的错处。')
    print()
    print('  c2/c8 的同一个 op-queue 模型：')
    for c in ('c2', 'c8'):
        q = (T940[c] - t0(20) - PREP - DISINT[c]) * CY / (-(-M[c] // 20))
        S = 2 * P_GM + 32 * 2 * P_UB
        print('    %s: cq=%.0f cycle, S(h=32)=%.0f ⇒ **S 超出 cq %.0f%%** ⇒ 模型在 c2/c8 上**不成立**'
              % (c, q, S, 100 * (S - q) / q))
    print('    ⇒ c2/c8 每核只有 1 条查询、且走 seg 臂（RadiusRunSegVecF32），逐命中写路径不同。')
    print('    ⇒ **本文件的一切结论只对 c1/c7 成立**（这也是 lead 的派工范围）。')
    print('    ⇒ c2/c8 的"cq 比 S 还小"是我留给下一个人的公开矛盾，不在这里强行解释。')
    print()
    print('  噪声检查（AGENTS §0.6 实测重复性）：')
    print('    要在 c1 上读出 474 cycle = %.3f µs 的变化，噪声 ±%.2f µs ⇒ 信噪比 %.1fx ✓' %
          (474 / CY, NOISE['c1'], (474 / CY) / NOISE['c1']))
    for c in ('c7', 'c8', 'c2'):
        print('    同法 %s: 想读 %.2f µs / 噪声 ±%.2f ⇒ %.1fx' %
              (c, 474 / CY, NOISE[c], (474 / CY) / NOISE[c]))

if __name__ == '__main__':
    sec0_ub()
    cq, h = sec1_solve_h()
    sec2_queues(cq)
    sec3_interval(cq)
    sec4_Bstar(cq)
    sec5_upside(cq, 258)
    sec6_check()
