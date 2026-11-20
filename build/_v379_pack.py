# -*- coding: utf-8 -*-
"""v379-c3pack：把 RadiusGridScan 的 D=2 内层由「逐对全宽扫描」改成「按查询维批打包」。

唯一变量（一行话）：**D=2 的候选不再逐对跑链，而是拼进同一个 2048-lane 缓冲区，
一批（<=16 段）只跑一次链** —— L4 的分支上这是"变宽"而不是"缩短"。

设计账在 build/research/speed2/pack.md §4。本脚本只做精确插入，每一处都断言锚点唯一。
"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'ops\radius\v379-c3pack\op_kernel\radius.cpp'
t = io.open(P, encoding='utf-8', newline='').read()
orig_len = len(t)


def sub1(old, new, tag):
    global t
    n = t.count(old)
    assert n == 1, '%s: 锚点出现 %d 次（要求 1）' % (tag, n)
    t = t.replace(old, new)
    print('OK  %-28s  +%d B' % (tag, len(new) - len(old)))


# ---------------------------------------------------------------- 1) UB 槽位
OLD = """    const uint32_t oQFL = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    const uint32_t ubEnd = cur;"""
NEW = """    const uint32_t oQFL = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    // ===== [v379 · 本炮唯一变量] 批打包的 5 块平板 + 段元数据 =====
    //   **只在 DD == 2 实体化**（DD == 3 各占 1 个元素 ⇒ D=3 的 ubEnd 与 v373 逐字节相同，
    //   不给 c1/c5/c7 加任何布局税 —— AGENTS §5 第 5 条）。
    //   px0/px1：打包后的 x 平面（pad lane 每批冲刷后毒化成 GRID_FAR）
    //   py0/py1：打包后的 **(-y)** 平面（存负号 ⇒ 冲刷时用 Add 就能做 (x-y)，
    //            与基链的 `Adds(d2, c0, -yy0)` 是同一次 fp32 加法、逐位相同；本仓从无 `Sub` 形态）
    //   pj    ：每 lane 的块内下标（= j*(DD*4)，与 `ix` 同标度 ⇒ 除回去即 j）
    //   mta   ：每段 {q, nbase, cnt}，stride 4（16 段 x 4 x 4 B = 256 B）
    const uint32_t oPX0 = cur; cur = ((cur + (uint32_t)((DD == 2 ? NB : 1) * 4) + 63u) & ~63u);
    const uint32_t oPX1 = cur; cur = ((cur + (uint32_t)((DD == 2 ? NB : 1) * 4) + 63u) & ~63u);
    const uint32_t oPY0 = cur; cur = ((cur + (uint32_t)((DD == 2 ? NB : 1) * 4) + 63u) & ~63u);
    const uint32_t oPY1 = cur; cur = ((cur + (uint32_t)((DD == 2 ? NB : 1) * 4) + 63u) & ~63u);
    const uint32_t oPIX = cur; cur = ((cur + (uint32_t)((DD == 2 ? NB : 1) * 4) + 63u) & ~63u);
    const uint32_t oMTA = cur; cur = ((cur + (uint32_t)((DD == 2 ? 64u : 4u)) + 63u) & ~63u);
    const uint32_t ubEnd = cur;"""
sub1(OLD, NEW, '1 UB 槽位')

# ---------------------------------------------------------------- 2) 张量声明
OLD = """    LocalTensor<uint32_t> qfl (TPosition::VECCALC, oQFL, (uint32_t)QM);"""
NEW = """    LocalTensor<uint32_t> qfl (TPosition::VECCALC, oQFL, (uint32_t)QM);
    // [v379] 批打包平板（DD == 3 时长度 1，代码被模板常量折掉）
    const uint32_t pvl = (uint32_t)(DD == 2 ? NB : 1);
    LocalTensor<float>    px0 (TPosition::VECCALC, oPX0, pvl);
    LocalTensor<float>    px1 (TPosition::VECCALC, oPX1, pvl);
    LocalTensor<float>    py0 (TPosition::VECCALC, oPY0, pvl);
    LocalTensor<float>    py1 (TPosition::VECCALC, oPY1, pvl);
    LocalTensor<uint32_t> pj  (TPosition::VECCALC, oPIX, pvl);
    LocalTensor<int32_t>  mta (TPosition::VECCALC, oMTA, (uint32_t)(DD == 2 ? 64u : 4u));"""
sub1(OLD, NEW, '2 张量声明')

# ---------------------------------------------------------------- 3) 造表：ixs 改成字节偏移
OLD = """    // [v358] 恒等表 ixs[e] = e（GatherMask 的 src）。标量建表 = v327 的真机形态；
    //   一次性、每核 2048 次 SetValue，相对稠密扫的 M·n 成本可忽略。
    for (uint32_t e = 0; e < ntab; ++e) { ixs.SetValue(e, (int32_t)e); }"""
NEW = """    // [v358] 恒等表（GatherMask 的 src）。标量建表 = v327 的真机形态；
    //   一次性、每核 2048 次 SetValue，相对稠密扫的 M·n 成本可忽略。
    // [v379] **表值从 e 改成 4e**（同一个循环，零新增造表开销）：
    //   ① 基链的读点改成 `sel >> 2` 取回下标，语义逐位不变；
    //   ② 打包路径直接拿 `sel` 当 `Gather` 的**字节偏移**（指向 fp32 的 c0 平面 ⇒ 4e 即第 e 项），
    //      ⇒ 省掉一次 `Gather(ix, pof)` 和一张新表（多造一张 2048 项的表 ≈ 一条 c1 的固定开销，绝不加）。
    for (uint32_t e = 0; e < ntab; ++e) { ixs.SetValue(e, (int32_t)(e * 4u)); }"""
sub1(OLD, NEW, '3 ixs 表值')

# ---------------------------------------------------------------- 4) 基链读点
OLD = """                for (int64_t r = 0; r < nh && cntq < kk; ++r) {
                    const int64_t g = nbase + (int64_t)sel.GetValue((uint32_t)r);"""
NEW = """                for (int64_t r = 0; r < nh && cntq < kk; ++r) {
                    // [v379] `sel` 现在是**字节偏移** 4e（见造表处）⇒ 右移 2 位取回块内下标，逐位不变
                    const int64_t g = nbase + (int64_t)((uint32_t)sel.GetValue((uint32_t)r) >> 2);"""
sub1(OLD, NEW, '4 基链读点')

# ---------------------------------------------------------------- 5) sel 的注释订正
OLD = """                //   src0 = ixs（恒等表）⇒ sel[r] = 第 r 个命中的**块内**下标（升序，掩码序 = 扫描序）。"""
NEW = """                //   src0 = ixs（恒等表；[v379] 起表值是 4e）⇒ sel[r] = 第 r 个命中的**字节偏移** 4e
                //   （升序，掩码序 = 扫描序）；下标 = sel[r] >> 2。"""
sub1(OLD, NEW, '5 sel 注释')

# ---------------------------------------------------------------- 6) 两个宏
MACRO = []
MACRO.append('// ===== [v379 · 本炮唯一变量] 批打包的两条宏 =====')
MACRO.append('// 为什么要宏而不是循环：`Gather`/`Duplicate` 的**目的**落点必须是对编译期常量偏移',
             )
MACRO.append('//   （`LocalTensor<T>(TPosition::VECCALC, oPX0 + S*512u, 128u)` —— 与本函数开头那些声明同形）；')
MACRO.append('//   运行时 `for (s...)` 的 `s*512` 恰恰就是那个"真机从未跑过"的运行时目的偏移，故必须展开成 16 个 case。')
MACRO.append('//   写成宏则**源码只占一份**（编译时间悬崖看源码字节）。')
MACRO.append('//')
MACRO.append('// 每条 Gather 的偏移张量 = `sel`（字节偏移 4j，指向 fp32 的 c0/c1 平面）⇒ 与')
MACRO.append('// `Gather(c0, raw, ix, 0u, nvu)` 是**同一个形态**，只是 src 换成已实体化的平面、标度换成 4。')
MACRO.append('#define RP_SLOT(S)                                                                    \\')
MACRO.append('    case (S): {                                                                   \\')
MACRO.append('        LocalTensor<float> sx0(TPosition::VECCALC, (uint32_t)(oPX0 + (S) * 512u), 128u); \\')
MACRO.append('        LocalTensor<float> sx1(TPosition::VECCALC, (uint32_t)(oPX1 + (S) * 512u), 128u); \\')
MACRO.append('        LocalTensor<float> sy0(TPosition::VECCALC, (uint32_t)(oPY0 + (S) * 512u), 128u); \\')
MACRO.append('        LocalTensor<float> sy1(TPosition::VECCALC, (uint32_t)(oPY1 + (S) * 512u), 128u); \\')
MACRO.append('        LocalTensor<uint32_t> six(TPosition::VECCALC, (uint32_t)(oPIX + (S) * 512u), 128u); \\')
MACRO.append('        Gather(sx0, c0, sel.ReinterpretCast<uint32_t>(), 0u, cw);                \\')
MACRO.append('        Gather(sx1, c1, sel.ReinterpretCast<uint32_t>(), 0u, cw);                \\')
MACRO.append('        Gather(six, ix, sel.ReinterpretCast<uint32_t>(), 0u, cw);                \\')
MACRO.append('        Duplicate(sy0, nyy0, 128u);                                               \\')
MACRO.append('        Duplicate(sy1, nyy1, 128u);                                               \\')
MACRO.append('        break;                                                                   \\')
MACRO.append('    }')
MACRO.append('')
MACRO.append('// 冲刷：把 pnseg 段拼好的缓冲区**跑一遍链**，再按段把命中写回。')
MACRO.append('//   链与基链五步逐字同序（Add->Mul->Add->Mul->Add），py 里存 -y ⇒ `Add(px, py)` 与')
MACRO.append('//   `Adds(d, c0, -yy)` 是同一次 fp32 加法 ⇒ 逐位相同（超集性另行成立，见 pack.md §4.3）。')
MACRO.append('//   毒化放在**冲刷之后**（给下一批用）：pad lane 的 px = GRID_FAR、py 是有限值')
MACRO.append('//   ⇒ (FAR-y)^2 溢出成 inf ⇒ 永不命中（与 L1133-1137 官方同形态的挡法一致）。')
MACRO.append('#define RP_FLUSH()                                                                   \\')
MACRO.append('    do {                                                                          \\')
MACRO.append('        const uint32_t rale = pnseg * 128u;                                        \\')
MACRO.append('        PipeBarrier<PIPE_V>();                                                    \\')
MACRO.append('        Add(d2, px0, py0, rale);                                                  \\')
MACRO.append('        Mul(d2, d2, d2, rale);                                                    \\')
MACRO.append('        Add(tt, px1, py1, rale);                                                  \\')
MACRO.append('        Mul(tt, tt, tt, rale);                                                    \\')
MACRO.append('        Add(d2, d2, tt, rale);                                                    \\')
MACRO.append('        PipeBarrier<PIPE_V>();                                                    \\')
MACRO.append('        CompareScalar(mk8, d2, a.r2, CMPMODE::LE, rale);                          \\')
MACRO.append('        PipeBarrier<PIPE_V>();                                                    \\')
MACRO.append('        uint64_t fsv = 0;                                                         \\')
MACRO.append('        GatherMask(sel, ixs, mk8.ReinterpretCast<uint32_t>(), true, rale, {1, 1, 0, 0}, fsv); \\')
MACRO.append('        PipeBarrier<PIPE_ALL>();                                                  \\')
MACRO.append('        int64_t fnh = (int64_t)fsv;                                               \\')
MACRO.append('        if (fnh > (int64_t)NB) { fnh = (int64_t)NB; }                             \\')
MACRO.append('        uint32_t fsg = 0u;                                                        \\')
MACRO.append('        for (int64_t fr = 0; fr < fnh; ++fr) {                                    \\')
MACRO.append('            const int64_t fi2 = (int64_t)((uint32_t)sel.GetValue((uint32_t)fr) >> 2); \\')
MACRO.append('            while (((fsg + 1u) < pnseg) && (fi2 >= (int64_t)((fsg + 1u) * 128u))) { ++fsg; } \\')
MACRO.append('            const int64_t fq  = (int64_t)mta.GetValue(4u * fsg + 0u);              \\')
MACRO.append('            const int64_t fnb = (int64_t)mta.GetValue(4u * fsg + 1u);              \\')
MACRO.append('            const int64_t fg  = fnb + (int64_t)((uint32_t)pj.GetValue((uint32_t)fi2) / (uint32_t)(DD * 4)); \\')
MACRO.append('            int64_t fc = (int64_t)qct.GetValue((uint32_t)fq);                      \\')
MACRO.append('            if (fc >= kk) { continue; }                                           \\')
MACRO.append('            if (!(a.ignSame && fg == qbase + fq)) {                               \\')
MACRO.append('                RadiusPut(a.o0, a.o1, (qbase + fq) * kk + fc, qbase + fq, fg, a0, b0, a1, b1); \\')
MACRO.append('                ++fc;                                                              \\')
MACRO.append('                qct.SetValue((uint32_t)fq, (uint32_t)fc);                          \\')
MACRO.append('                if (fc >= kk) { qfl.SetValue((uint32_t)fq, 1u); --remain; }        \\')
MACRO.append('            }                                                                     \\')
MACRO.append('        }                                                                         \\')
MACRO.append('        pnseg = 0u;                                                               \\')
MACRO.append('        PipeBarrier<PIPE_V>();                                                    \\')
MACRO.append('        Duplicate(px0, GRID_FAR, (uint32_t)NB);                                   \\')
MACRO.append('        Duplicate(px1, GRID_FAR, (uint32_t)NB);                                   \\')
MACRO.append('    } while (0)')
MACRO.append('')
ANCHOR = '// [v361] `FP16` 是编译期常量：块载入那一段按它二选一，其余逐字同 fp32 版。'
sub1(ANCHOR, '\n'.join(MACRO) + '\n' + ANCHOR, '6 两条宏')

# ---------------------------------------------------------------- 7) 初值 + pnseg
OLD = """    for (uint32_t e = 0; e < ntab; ++e) { ixs.SetValue(e, (int32_t)(e * 4u)); }

    for (int64_t qbase = qs0; qbase < qs1; qbase += QM) {"""
NEW = """    for (uint32_t e = 0; e < ntab; ++e) { ixs.SetValue(e, (int32_t)(e * 4u)); }

    // [v379] 批打包状态 + 首批判毒（px 的 pad lane 必须是 GRID_FAR，否则上一批的残值会假命中）
    uint32_t pnseg = 0u;
    if (DD == 2) {
        Duplicate(px0, GRID_FAR, (uint32_t)NB);
        Duplicate(px1, GRID_FAR, (uint32_t)NB);
        PipeBarrier<PIPE_V>();
    }

    for (int64_t qbase = qs0; qbase < qs1; qbase += QM) {"""
sub1(OLD, NEW, '7 初值 + pnseg')

# ---------------------------------------------------------------- 8) 打包块
OLD = """                const float yy2 = (DD == 3) ? qy2.GetValue((uint32_t)q) : 0.0f;
"""
NEW = """                const float yy2 = (DD == 3) ? qy2.GetValue((uint32_t)q) : 0.0f;

                // ===== [v379 · 本炮唯一变量] D=2：x0 预筛 -> 候选拼进批 =====
                // 为什么这样绕开 L4：链的 repeat 数不变（还是 32 = 满宽、issue-bound），
                //   但这一次它覆盖 **Q 个对** ⇒ 每对只摊到 链/Q（推导见 pack.md §4.6）。
                // 每对只付：预筛 3 条(96) + GatherMask(32) + 3 Gather + 2 Duplicate + 3 元数据 ≈ 142 cycle。
                // `nvu >= 1024` 是第一道门：小块（尾块、以及 c1/c7 那种 n<2048 的形状）**零代价**直落基链。
#if !NRC_GM_PLANE
                if (DD == 2 && nvu >= 1024u) {
                    Adds(tt, c0, -yy0, al);
                    Mul(tt, tt, tt, al);
                    PipeBarrier<PIPE_V>();
                    CompareScalar(mk8, tt, a.r2, CMPMODE::LE, al);
                    PipeBarrier<PIPE_V>();
                    uint64_t psv = 0;
                    GatherMask(sel, ixs, mk8.ReinterpretCast<uint32_t>(), true, nvu, {1, 1, 0, 0}, psv);
                    PipeBarrier<PIPE_ALL>();
                    uint32_t cw = (uint32_t)psv;
                    if (cw > nvu) { cw = nvu; }   // 防御：出参异常时不越读
                    if (cw == 0u) { continue; }   // 无候选 ⇒ 写回恒为空，与基链逐位同结果
                    if (cw <= 128u) {
                        // 槽宽 128（= 512 B，32 B 写粒度的整数倍）：c_q 的期望 51、sd 7 ⇒ 8 倍余量
                        const float nyy0 = 0.0f - yy0;
                        const float nyy1 = 0.0f - yy1;
                        switch (pnseg) {
                            RP_SLOT(0)  RP_SLOT(1)  RP_SLOT(2)  RP_SLOT(3)
                            RP_SLOT(4)  RP_SLOT(5)  RP_SLOT(6)  RP_SLOT(7)
                            RP_SLOT(8)  RP_SLOT(9)  RP_SLOT(10) RP_SLOT(11)
                            RP_SLOT(12) RP_SLOT(13) RP_SLOT(14) RP_SLOT(15)
                            default: break;
                        }
                        PipeBarrier<PIPE_V>();
                        mta.SetValue(4u * pnseg + 0u, (int32_t)q);
                        mta.SetValue(4u * pnseg + 1u, (int32_t)nbase);
                        mta.SetValue(4u * pnseg + 2u, (int32_t)cw);
                        ++pnseg;
                        if (pnseg >= 16u) { RP_FLUSH(); }
                        continue;   // 命中写回延到冲刷（段序 = 块升序 + 查询升序 ⇒ 仍是全局 j 升序）
                    }
                    // cw > 槽宽（r 极大的退化：每对的候选装不进一个槽）：
                    //   先冲掉挂起的批，**保证写序**，然后这一对走下面的基链。
                    if (pnseg > 0u) { RP_FLUSH(); }
                }
#endif
"""
sub1(OLD, NEW, '8 打包块')

# ---------------------------------------------------------------- 9) 收尾冲刷
OLD = """            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE2>(1);
            WaitFlag<HardEvent::V_MTE2>(1);
        }

        // ---- 空槽收尾：(-1,-1)（第 125 炮定案，v332 同口径）----"""
NEW = """            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE2>(1);
            WaitFlag<HardEvent::V_MTE2>(1);
        }

        // [v379] 冲掉最后一批：**必须在空槽收尾之前**（尾段从 `qct` 读起点）
        if (pnseg > 0u) { RP_FLUSH(); }

        // ---- 空槽收尾：(-1,-1)（第 125 炮定案，v332 同口径）----"""
sub1(OLD, NEW, '9 收尾冲刷')

# ---------------------------------------------------------------- 落盘
t = t.replace('\r\n', '\n')
assert '\r' not in t
b = t.encode('utf-8')
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('\n--- %s' % P)
print('chars %d -> %d  (+%d)' % (orig_len, len(t), len(t) - orig_len))
print('bytes = %d  lines = %d  crlf = %d' % (len(b), t.count('\n'), t.count('\r\n')))
