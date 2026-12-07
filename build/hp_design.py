# -*- coding: utf-8 -*-
"""hp_design.py —— v1680-hitpack 的**建包前设计表**（只算，不建包、不发炮）。

题目：把 c1/c7 每查询 659 cycle 的「逐命中标量配对写出」换成"常量长度整行向量写"。
本脚本的**唯一目的**是回答一个问题：这样换之后，c1 机身能不能压到 0.9 µs 以下？
⇒ 不能就停（lead 的停写条件），并把**杀掉它的那个数**打印出来。

价格书（全部来自本仓，逐条给出处，不自创）：
  · 一条**依赖链上的向量 op** = max(73 cycle, lanes×0.036)   OPLAW.md §2.1 律 2′
      （直测：lchain 在 c1 上 10 op/730 cycle、clean4 7 op/511 cycle ⇒ 73.0；v886 幂等加倍 68.2/78.3）
  · UB 标量访问 = 7.4 cycle/次                              radius.cpp(L1560 v867 注释) ⇒ AGENTS §0.7 第 5 条
  · IP 第二价：UB 标量**存** 0.51 cycle/次                  build/cb01/perhit/NOTES.md §2（v860 判题实测）
  · 周期↔µs：1.803 GHz ⇒ 1 cycle = 0.554630 ns              OPLAW/PRICE2 全仓同用
  · 机身锚点：c1 机身 2.379 µs / 最满核 4 查询 = 1072 cycle/查询   build/_qt4_out.txt
  · t0(B) = 3.466 + 0.0812·B（v579/v578 三点拟合）；prep = 1.381 µs（v940, pfl=0）
  · tbest（唯一真源 = build/_read_shot.py 那一套）：c1 5.130 / c7 5.197
"""

import math

LN15 = math.log(1.5)
GHZ = 1.803
CYC_US = 1.0 / GHZ / 1000.0          # µs / cycle = 0.554630e-3
US_CYC = GHZ * 1000.0                # cycle / µs

# ---- 机身锚点 -------------------------------------------------------------
BODY_C1 = 2.379                      # µs，最满核（4 条查询）
NQ_FULL = 4                          # m=75, B=20 ⇒ ⌈75/20⌉ = 4
CYC_Q = BODY_C1 * US_CYC / NQ_FULL   # cycle/查询（绑定核）
EXTRACT = 659.0                      # qt4 分解：32 命中 × 20.6
BATCHABLE = 288.0                    # GatherMask 88 + 计数 V→S 200
COORD = 52.0
LANE = 73.7                          # 一次 2048-lane 通过
RESID = CYC_Q - (EXTRACT + BATCHABLE + COORD + LANE)

T0 = lambda B: 3.466 + 0.0812 * B
PREP = 1.381
M = 75
T0_20 = T0(20)

TWO_SIDED = {  # 格: (v940 µs, tbest µs, blockDim)
    'c1': (8.850, 5.130, 20),
    'c7': (8.983, 5.197, 20),
}


def score(t, tb):
    """四步算术，一步一打印（AGENTS §0.7(d) 第 (b) 条：跳过任何一步偏 15%）。"""
    ratio = t / tb                      # ① 比值
    lg = math.log(ratio)                #    取对数
    div = lg / LN15                     # ② ÷ 0.405465
    den = 1.0 + div                     # ③ + 1
    return 100.0 / den, (ratio, lg, div, den)


def main():
    print('=' * 78)
    print('hp_design —— v1680-hitpack 建包前设计表（[本地计算] 纯模型算术，无任何实测）')
    print('=' * 78)
    print()
    print('【锚点复算】机身 %.3f µs ÷ %d 查询 = %.1f cycle/查询  （1 cycle = %.6f µs）'
          % (BODY_C1, NQ_FULL, CYC_Q, CYC_US))
    print('            qt4 分解：抽出 %.0f + 可批 %.0f + 坐标 %.0f + lane %.1f = %.1f；'
          '未归因残差 %.1f' % (EXTRACT, BATCHABLE, COORD, LANE,
                              EXTRACT + BATCHABLE + COORD + LANE, RESID))
    assert abs(CYC_Q - 1072.0) < 1.0, CYC_Q
    print('            ⇒ 与 build/_qt4_out.txt 的 1072 cycle/查询 一致（差 %.2f）'
          % (CYC_Q - 1072.0))
    print()

    # ------------------------------------------------------------------
    print('【1】要替换的循环（ops/radius/v940-c2vec/op_kernel/radius.cpp，冻结，只读）')
    print('-' * 78)
    print('  A. 整掩码臂（c1/c7 走这条：segGate = (nq*kk > 4096) = (128 > 4096) = 假）')
    print('     L1284–1298  a.ignSame == 1 的两个 for 循环')
    print('     L1299–1313  a.ignSame == 0 的两个 for 循环   ← c1/c7 常态走这里')
    print('     循环体：sel2.GetValue(r>>1) 一次 64 bit 读换两条命中（v775 成对取出）')
    print('             + 每个命中一次 RadiusPut2 → RadiusGridSink::Put（L921–925）')
    print('             = u0.SetValue(t, i) + u1.SetValue(t, j)  **两次 UB 标量存**')
    print('  B. 分段压实臂（c3/c6，本包不动）L1333–1346（ignSame）/ L1340–1346（非 ignSame）')
    print('  C. 落盘：L1355–1395 已按行建 WCHUNK 视图 + DataCopyPad(blockCount=1) ⇒ **写端不用动**')
    print('  ⇒ 本包唯一要动的就是 A，把"每命中 2 次 UB 标量存"换成"每查询一次整行向量写"。')
    print()
    print('  每查询（c1/c7，kk=32 槽全满）的现行 op 数：')
    cur_reads = 16          # 32 命中，成对读
    cur_stores = 64         # 32 命中 × 2（i 半 + j 半）
    print('      · UB 标量读（64 bit 成对）      %3d 次' % cur_reads)
    print('      · UB 标量存（SetValue，int64）  %3d 次' % cur_stores)
    print('      · 下标还原：&0xFFFFFFFF / >>32 / ÷(DD*4)=÷12 / +nbase  ×32')
    print('      · 边界判据 ×2（非 burst 时才有；c1/c7 走 burst sink ⇒ 不付）')
    p_hi = cur_reads * 7.4 + cur_stores * 7.4          # 全部按 7.4
    p_lo = cur_reads * 7.4 + cur_stores * 0.51         # 存取 v860 实测 0.51
    print('    按 7.4/次（AGENTS §0.7-5）        ⇒ %.1f cycle/查询' % p_hi)
    print('    读 7.4 / 存 0.51（v860 判题实测） ⇒ %.1f cycle/查询' % p_lo)
    print('    qt4 分解给的数（32×20.6，含循环控制）⇒ %.0f cycle/查询' % EXTRACT)
    print('    ⚠️ 三者不是三个假设，是同一个量的三种口径：%.0f ≤ 抽出 ≤ %.0f'
          % (min(p_lo, p_hi), max(p_hi, EXTRACT)))
    print()

    # ------------------------------------------------------------------
    print('【2】替换方案：每查询一次「整行常量长度向量写」（不是逐命中）')
    print('-' * 78)
    print('  out 是**两个分离平面**（RadiusPut 逐字：o0 收 i 半、o1 收 j 半；'
          'Init L1966-2026：o1 = o0 + m*k）')
    print('  ⇒ 一行（kk 槽 = 256 B）里：i 半整行是同一个数 qi ⇒ 常量填充；')
    print('    j 半是压实后的命中表 ⇒ 它**已经在** sel 里（升序、填充槽已被掩码挡掉）。')
    print('  ⇒ 不需要"跨行重排 (i,id) 对"（这正是 v838 +8.4 µs 死掉的原因），也不需要逐命中取。')
    print()
    ops = [
        ('Adds<int32>(gall, sel, nbase, kk)', 1,
         '命中号还原 nbase+块内下标；nbase==0（单块）时可省'),
        ('Cast(w1view<int64>, gall, CAST_NONE, kk)', 1,
         'j 半：32 int32 → 32 int64，写 w1[qrow..qrow+32)，基址 32 B 对齐'),
        ('Duplicate(qi32, qi, kk)', 1, 'i 半源：同一个 qi'),
        ('Cast(w0view<int64>, qi32, CAST_NONE, kk)', 1,
         'i 半：写 w0[qrow..qrow+32)；**整块 i 平面可提到 chunk 级**（nq 次 Duplicate + 1 次 Cast）'),
    ]
    for txt, n, why in ops:
        print('    %d op  %-45s  %s' % (n, txt, why))
    print('    ⚠️ 没有 DataCopyPad：目标是 UB 里的 w0/w1，不是 GM（cells 臂的 2×55 cycle DMA 省掉）')
    print()
    ixi = 8 * 73                        # 8 条倍长 Adds（v1231-idrow L1112–1130 的真实造法）
    ixi_seed = 8 * 7.4                  # 8 个标量种子
    ixi_q = (ixi + ixi_seed) / NQ_FULL
    print('  另需一张**恒等表 ixi[e]=e**（因为 sel 里存的是 hit*(DD*4)，而本仓 int32 除法已闭：')
    print('    Muls<int32> v365 RE / int↔float Cast v371 RE / ArithProgression v370 RE / CreateVecIndex+Muls v640 RE）')
    print('    v1231-idrow 的做法：8 个标量种子 + 8 条倍长 Adds<int32>（L1112–1130）= %d cycle/核'
          % (ixi + ixi_seed))
    print('    ÷ 本核 %d 条查询 ⇒ **%.0f cycle/查询**（c1/c7 的 nq 只有 4，摊不薄）'
          % (NQ_FULL, ixi_q))
    print()

    repl_hi = 4 * 73 + ixi_q
    repl_mid = 3 * 73 + ixi_q
    repl_floor = 3 * 73                       # 假设 ixi 免费 + nbase==0：3 op
    print('  替换后每查询：')
    print('    4 op + ixi 摊薄 = %.0f + %.0f = **%.0f cycle/查询**' % (4 * 73, ixi_q, repl_hi))
    print('    3 op + ixi 摊薄 = %.0f + %.0f = **%.0f cycle/查询**（省掉 Adds）'
          % (3 * 73, ixi_q, repl_mid))
    print('    3 op、ixi 免费（**物理下限**）= %.0f cycle/查询' % repl_floor)
    print('    ⚠️ 73 是律 2′ 的**地板价**：这 3–4 条 op 全在依赖链上（每步吃上一步）⇒ 不能流水、不能按车道数摊薄。')
    print()

    # ------------------------------------------------------------------
    print('【3】机身预测（c1 与 c7 同 shape：D=3 / m=75 / k=32 / fp32 / B=20 ⇒ 同一条机身）')
    print('-' * 78)
    print('  机身_new = 1072 − 抽出 + 替换')
    print()
    cases = [
        ('① 免费删（lead 原设想：抽出→0）', 0.0),
        ('② 3 op + ixi 免费（物理下限）', repl_floor),
        ('③ 3 op + ixi 摊薄', repl_mid),
        ('④ 4 op + ixi 摊薄（真实落法）', repl_hi),
        ('⑤ 若抽出真值只有 %.0f（v860 存价口径）' % p_lo, None),
    ]
    print('    档                                 机身 cycle/查询  机身 µs(B=20)  B=20 总 µs   B=10 总 µs   0.9 µs 机身门')
    rows = []
    for name, r in cases:
        if r is None:
            body = max(CYC_Q - p_lo + repl_hi, 0.0)
        else:
            body = CYC_Q - EXTRACT + r
        bus20 = NQ_FULL * body * CYC_US
        b20 = T0_20 + PREP + bus20
        nq10 = -(-M // 10)
        b10 = T0(10) + PREP + nq10 * body * CYC_US
        rows.append((name, body, b20, b10))
        print('    %-32s %8.1f   %10.3f  %10.3f  %10.3f   %s'
              % (name, body, bus20, b20, b10,
                 '过' if bus20 <= 0.917 else '不过 ×%.2f' % (bus20 / 0.917)))
    print()
    print('  ⇒ 0.9 µs 门（机身，不含 t0/prep）**只有 ① 能过，而 ① 要求替换一个字都不花**——')
    print('    律 2′ 下任何非零实现的地板是 3 条 op = %d cycle ⇒ 机身地板 %.0f cycle/查询 = %.3f µs（门 ×%.2f）'
          % (repl_floor, CYC_Q - EXTRACT + repl_floor,
             NQ_FULL * (CYC_Q - EXTRACT + repl_floor) * CYC_US,
             NQ_FULL * (CYC_Q - EXTRACT + repl_floor) * CYC_US / 0.917))
    print()

    # ------------------------------------------------------------------
    print('【4】B 扫描：机身一降，"最优块数下降"这句话只在机身 < ~150 cycle 时成立')
    print('-' * 78)
    for body in (round(CYC_Q), 866, 793, 632, 413, 150):
        best = None
        for B in range(8, 41):
            nq = -(-M // B)
            t = T0(B) + PREP + nq * body * CYC_US
            if best is None or t < best[1]:
                best = (B, t)
        t20 = T0(20) + PREP + (-(-M // 20)) * body * CYC_US
        t10 = T0(10) + PREP + (-(-M // 10)) * body * CYC_US
        print('    机身 %4d cycle/查询：B=20 %.3f µs（⌈75/20⌉=4）| B=10 %.3f µs（⌈75/10⌉=8）'
              '| 最优 B=%d %.3f µs' % (body, t20, t10, best[0], best[1]))
    print('    ⚠️ 直接结论：**B=10 在机身 ≥ 413 时处处比 B=20 慢**。')
    print('       lead 的 4.278 + 1.381 + 0.917 = 6.576 µs 把机身当成与 B 无关的常数，')
    print('       而 B=10 时最满核要背 8 条查询 ⇒ 机身翻倍。同一机身 413 的正确读数是 7.492 µs（比 B=20 的 7.388 还慢）。')
    print()

    # ------------------------------------------------------------------
    print('【5】四步分数账（比值 → ÷0.405465 → +1 → 100÷）')
    print('-' * 78)
    for tag, body in (('④ 真实落法（4 op + ixi 摊薄）', CYC_Q - EXTRACT + repl_hi),
                      ('② 物理下限（3 op，ixi 免费）', CYC_Q - EXTRACT + repl_floor),
                      ('① 免费删（不可达）', CYC_Q - EXTRACT)):
        nq20 = NQ_FULL
        t = T0_20 + PREP + nq20 * body * CYC_US
        tot = 0.0
        print('  —— %s：机身 %.0f cycle/查询 ⇒ c1/c7 = %.3f µs（B=20）' % (tag, body, t))
        for c in ('c1', 'c7'):
            base_t, tb, _ = TWO_SIDED[c]
            s0, st0 = score(base_t, tb)
            s1, st1 = score(t, tb)
            print('     %s 基准 %.3f µs：① %.5f ② %.5f ③ %.5f ④ **%.2f 分**'
                  % (c, base_t, st0[0], st0[2], st0[3], s0))
            print('     %s 之后 %.3f µs：① %.5f ② %.5f ③ %.5f ④ **%.2f 分**  ⇒ 单格 %+.2f'
                  % (c, t, st1[0], st1[2], st1[3], s1, s1 - s0))
            tot += s1 - s0
        print('     合计均分 %+.3f ⇒ 折成 8 格均分 **%+.3f**' % (tot, tot / 8.0))
        print()
    print('  ⇒ 两个口径**符号相反**，这才是真正的风险：')
    print('     · 7.4/次存（AGENTS §0.7-5）：真实落法 ④ 值 **+0.72 均分**（过 +0.5 门，但机身门不过）')
    print('     · 0.51/次存（v860 判题实测）：抽出只值 151 ⇒ 换掉它净亏 302 cycle/查询 ⇒ **均分为负**')
    print('     同一构件两个价差 14 倍，且**这个循环里两个价都没单独 A/B 过**'
          '（perhit §7 第 2 条已写进 UNVERIFIED 清单）')
    print('  ⇒ 判定不依赖选哪个口径：两个口径下"机身 < 0.9 µs"都不成立 ⇒ 按 stop 条件停。')
    print('     而且**这个机制已经被建过了**：ops/radius/v1231-idrow [v1231-a8]，147 118 B、7/7 门禁 PASS、')
    print('     sid 未发、BLOCK_PLAN_1126.md L37 估值 +0.8~+1.2（修 a8 后 +0.38，主格 c3）。')
    print('     再建一个 v1680-hitpack 是**重复造包**，不是新攻击面。')
    print()

    # ------------------------------------------------------------------
    print('【6】UB / 对齐后果（AGENTS §4.1：32 B 写粒度，不按 calCount 截断）')
    print('-' * 78)
    print('  ✓ 行基址：qrow = qi*kk ⇒ 字节偏移 qi*kk*8 = qi*256（kk=32）⇒ 32 B 对齐；')
    print('    oW0 = (ubEnd+63)&~63、oW1 = oW0 + WSLOT*8 ⇒ 两平面基址都 64 B 对齐 ⇒ 落点合法。')
    print('  ✓ 写长度：整行 kk*8 = 256 B = 8×32 B ⇒ 恰好是 32 B 的整数倍，不会溢出到相邻槽。')
    print('    **但前提是整行写**：门必须是 (cntq == 0 && nh >= kk)。任何"从 cntq 续写"都要求')
    print('    cntq % 4 == 0（32 B = 4 槽）；这就是 v1231-idrow [v1231-a8] 把粒度从 4 槽改 8 槽的理由。')
    print('  ✓ UB 不涨：两次 Cast 直接写进既有 w0/w1 的行偏移，ixi 复用 v427 留下的死槽 oIX（NB*4 B）。')
    print('  ✗ 新同步：行改由 V 产出、flush 用 MTE3 读 ⇒ 需 V_MTE3 握手（今天的 S_MTE3 只覆盖标量写端）；')
    print('    v1035 的死因正是"跨查询 V_MTE3 握手"，本方案仍然要在 chunk 末尾收口 PipeBarrier<PIPE_ALL>。')
    print('  ✗ 依赖链相邻 UB 读写要 PipeBarrier<PIPE_V>（纪律 0）⇒ +2~3 道 × 1.04 cycle（可忽略）')
    print()

    # ------------------------------------------------------------------
    print('=' * 78)
    kill = NQ_FULL * (CYC_Q - EXTRACT + repl_floor) * CYC_US
    print('判决：**停**（不建 v1680-hitpack）')
    print('  杀死它的数：律 2′ 把每一条依赖向量 op 定价 73 cycle，而整行向量写最少要 3 条 op')
    print('  ⇒ 替换自身要付 %d cycle/查询，**买不回**它删掉的 %.0f cycle/查询；' % (repl_floor, EXTRACT))
    print('  机身因此**不可能**低于 %.0f cycle/查询 = %.3f µs（B=20，4 查询），是 0.9 µs 门的 %.2f 倍。'
          % (CYC_Q - EXTRACT + repl_floor, kill, kill / 0.917))
    print('  按真实落法（4 op + ixi 摊薄）机身 %.0f cycle/查询 = %.3f µs，门 ×%.2f。'
          % (CYC_Q - EXTRACT + repl_hi,
             NQ_FULL * (CYC_Q - EXTRACT + repl_hi) * CYC_US,
             NQ_FULL * (CYC_Q - EXTRACT + repl_hi) * CYC_US / 0.917))
    print('  最狠的一条：按 v860 判题实测的"UB 标量存 0.51 cycle/次"，现行循环只值 %.0f cycle/查询'
          % p_lo)
    print('  ⇒ 换掉它要 %.0f~%.0f cycle，是**净亏**（亏 %.0f~%.0f），不是赚。'
          % (repl_mid, repl_hi, repl_mid - p_lo, repl_hi - p_lo))
    print('=' * 78)


if __name__ == '__main__':
    main()
