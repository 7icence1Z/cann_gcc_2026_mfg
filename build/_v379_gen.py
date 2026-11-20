# -*- coding: utf-8 -*-
"""v379-c3pack 生成器（单次插入，从 v373-ntab 起）。

唯一变量：`RadiusGridScan` 里 D=2 的**逐对全宽扫描**被替换成**按查询维批打包**。
  链的 repeat 数不变（32 = 满宽、issue-bound），但一次覆盖 Q 个对 ⇒ 每对只摊 链/Q。
  这不是"缩短"，是"变宽"（L4：R < L 时链延时由 L 决定，缩短不省时间）。

设计要点（详细账在 build/research/speed2/pack.md）：
  · 平面只有 3 块：px0/px1（打包后的 x-y，**在槽里就地把 y 减掉**）+ pj（块内下标）。
    减 y 与基链 `Adds(d2, c0, -yy0)` 是**同一次 fp32 加法** ⇒ 逐位相同；本仓从无 `Sub` 形态。
  · pad lane 不做毒化：命中侧用**精确标量闸** `lane < ofs` 过滤（每个命中多 3 条标量，换掉
    每批 64 cycle 的毒化与"inf 挡法"这一层未经真机验的语义）。
  · 固定等宽槽（W=128 lane / 512 B）⇒ 段号 = lane>>7 可整除得来，不需要单调指针；
    偏移全部是编译期常量 ⇒ 只用本函数开头那种 `LocalTensor<T>(VECCALC, oXXX, len)` 声明形态，
    不用 `GetWithOffset`（本仓 0 处）也不用运行时 `for` 的运行时目的偏移。
  · 溢出闸：`cw > 128` 的对**落回原基链**（先冲刷保证写序）⇒ 最坏 r 巨时退化成 1.00× 而不是负收益。
"""
import io
import sys
sys.stdout.reconfigure(encoding='utf-8')

SRC = r'ops\radius\v373-ntab\op_kernel\radius.cpp'
DST = r'ops\radius\v379-c3pack\op_kernel\radius.cpp'

t = io.open(SRC, encoding='utf-8', newline='').read()
base_bytes = len(t.encode('utf-8'))


def sub1(old, new, tag):
    global t
    n = t.count(old)
    assert n == 1, '%s: 锚点 %d 次' % (tag, n)
    t = t.replace(old, new)
    print('  %-18s %+7d B' % (tag, len(new.encode('utf-8')) - len(old.encode('utf-8'))))


# ---------------------------------------------------------------- 1) UB 槽位
sub1("""    const uint32_t oQFL = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    const uint32_t ubEnd = cur;""",
     """    const uint32_t oQFL = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    // [v379] 批打包平板；只在 DD == 2 实体化（D=3 的 ubEnd 不变）
    const uint32_t oPX0 = cur; cur = ((cur + (uint32_t)((DD == 2 ? NB : 1) * 4) + 63u) & ~63u);
    const uint32_t oPX1 = cur; cur = ((cur + (uint32_t)((DD == 2 ? NB : 1) * 4) + 63u) & ~63u);
    const uint32_t oPIX = cur; cur = ((cur + (uint32_t)((DD == 2 ? NB : 1) * 4) + 63u) & ~63u);
    const uint32_t oMTA = cur; cur = ((cur + (uint32_t)((DD == 2 ? 64u : 4u)) + 63u) & ~63u);
    const uint32_t ubEnd = cur;""", '1 UB 槽位')

# ---------------------------------------------------------------- 2) 张量声明
sub1("""    LocalTensor<uint32_t> qfl (TPosition::VECCALC, oQFL, (uint32_t)QM);""",
     """    LocalTensor<uint32_t> qfl (TPosition::VECCALC, oQFL, (uint32_t)QM);
    // [v379] px0/px1 = 打包后的 (x-y)；pj = 下标*(DD*4)；mta = 每段 {q,nbase,ofs}
    const uint32_t pvl = (uint32_t)(DD == 2 ? NB : 1);
    LocalTensor<float>    px0 (TPosition::VECCALC, oPX0, pvl);
    LocalTensor<float>    px1 (TPosition::VECCALC, oPX1, pvl);
    LocalTensor<uint32_t> pj  (TPosition::VECCALC, oPIX, pvl);
    LocalTensor<int32_t>  mta (TPosition::VECCALC, oMTA, (uint32_t)(DD == 2 ? 64u : 4u));""", '2 张量声明')

# ---------------------------------------------------------------- 3) 造表值
sub1("""    // [v358] 恒等表 ixs[e] = e（GatherMask 的 src）。标量建表 = v327 的真机形态；
    //   一次性、每核 2048 次 SetValue，相对稠密扫的 M·n 成本可忽略。
    for (uint32_t e = 0; e < ntab; ++e) { ixs.SetValue(e, (int32_t)e); }""",
     """    // [v358] 恒等表（GatherMask 的 src）；标量建表 = v327 真机形态，一次性。
    // [v379] 值改 4e（同一循环，零新增开销）：基链改读 `>> 2`；打包路径直接当 `Gather` 的字节偏移用。
    for (uint32_t e = 0; e < ntab; ++e) { ixs.SetValue(e, (int32_t)(e * 4u)); }""", '3 造表值')

# ---------------------------------------------------------------- 4) 基链读点
sub1("""                    const int64_t g = nbase + (int64_t)sel.GetValue((uint32_t)r);""",
     """                    const int64_t g = nbase + (int64_t)((uint32_t)sel.GetValue((uint32_t)r) >> 2);  // [v379] sel 是 4e""",
     '4 基链读点')

# ---------------------------------------------------------------- 5) sel 注释
sub1("""                //   src0 = ixs（恒等表）⇒ sel[r] = 第 r 个命中的**块内**下标（升序，掩码序 = 扫描序）。""",
     """                //   src0 = ixs（[v379] 起值 4e）⇒ sel[r] = 第 r 个命中的字节偏移；下标 = sel[r] >> 2。""", '5 sel 注释')

# ---------------------------------------------------------------- 6) 两条宏
MAC = r"""// ===== [v379] 批打包：目的偏移必须是编译期常量 ⇒ 16 个 case 展开成宏 =====
// `sel` = 字节偏移 4j。⚠️ 假命中必须先毒掉（见打包块），否则 n<2048 时 ixs 尾段未填 ⇒ sel 取 0。
#define RP_SLOT(S)                                                                      \
    case (S): {                                                                         \
        LocalTensor<float> sx0(TPosition::VECCALC, oPX0 + (S) * 512u, 128u); \
        LocalTensor<float> sx1(TPosition::VECCALC, oPX1 + (S) * 512u, 128u); \
        LocalTensor<uint32_t> six(TPosition::VECCALC, oPIX + (S) * 512u, 128u); \
        Gather(sx0, c0, sel.ReinterpretCast<uint32_t>(), 0u, cw);                        \
        Gather(sx1, c1, sel.ReinterpretCast<uint32_t>(), 0u, cw);                        \
        Gather(six, ix, sel.ReinterpretCast<uint32_t>(), 0u, cw);                        \
        Adds(sx0, sx0, -yy0, cw);                                                        \
        Adds(sx1, sx1, -yy1, cw);                                                        \
        break;                                                                           \
    }

// 冲刷：整批跑一遍链（与基链 fp32 运算逐个相同 ⇒ 逐位相同），再按段写回；段号 = lane>>7。
#define RP_FLUSH()                                                                      \
    do {                                                                                \
        const uint32_t rale = pnseg * 128u;                                             \
        PipeBarrier<PIPE_V>();                                                          \
        Mul(d2, px0, px0, rale);                                                        \
        Mul(tt, px1, px1, rale);                                                        \
        Add(d2, d2, tt, rale);                                                          \
        PipeBarrier<PIPE_V>();                                                          \
        CompareScalar(mk8, d2, a.r2, CMPMODE::LE, rale);                                 \
        PipeBarrier<PIPE_V>();                                                          \
        uint64_t fsv = 0;                                                               \
        GatherMask(sel, ixs, mk8.ReinterpretCast<uint32_t>(), true, rale, {1, 1, 0, 0}, fsv); \
        PipeBarrier<PIPE_ALL>();                                                        \
        int64_t fnh = (int64_t)fsv;                                                     \
        if (fnh > (int64_t)NB) { fnh = (int64_t)NB; }                                   \
        for (int64_t fr = 0; fr < fnh; ++fr) {                                          \
            const int64_t fi2 = (int64_t)((uint32_t)sel.GetValue((uint32_t)fr) >> 2);    \
            const uint32_t fsg = (uint32_t)(fi2 >> 7);                                  \
            const int64_t fq  = (int64_t)mta.GetValue(4u * fsg + 0u);                    \
            const int64_t fnb = (int64_t)mta.GetValue(4u * fsg + 1u);                    \
            const int64_t fof = (int64_t)mta.GetValue(4u * fsg + 2u);                    \
            if ((fi2 - ((int64_t)fsg << 7)) >= fof) { continue; }                        \
            const int64_t fg = fnb + (int64_t)((uint32_t)pj.GetValue((uint32_t)fi2) / (uint32_t)(DD * 4)); \
            int64_t fc = (int64_t)qct.GetValue((uint32_t)fq);                            \
            if (fc >= kk) { continue; }                                                 \
            if (!(a.ignSame && fg == qbase + fq)) {                                     \
                RadiusPut(a.o0, a.o1, (qbase + fq) * kk + fc, qbase + fq, fg, a0, b0, a1, b1); \
                ++fc;                                                                    \
                qct.SetValue((uint32_t)fq, (uint32_t)fc);                                \
                if (fc >= kk) { qfl.SetValue((uint32_t)fq, 1u); --remain; }              \
            }                                                                            \
        }                                                                                \
        pnseg = 0u;                                                                     \
    } while (0)

"""
sub1('// [v361] `FP16` 是编译期常量：块载入那一段按它二选一，其余逐字同 fp32 版。',
     MAC + '// [v361] `FP16` 是编译期常量：块载入那一段按它二选一，其余逐字同 fp32 版。', '6 两条宏')

# ---------------------------------------------------------------- 7) pnseg 初值
sub1("""    for (uint32_t e = 0; e < ntab; ++e) { ixs.SetValue(e, (int32_t)(e * 4u)); }

    for (int64_t qbase = qs0; qbase < qs1; qbase += QM) {""",
     """    for (uint32_t e = 0; e < ntab; ++e) { ixs.SetValue(e, (int32_t)(e * 4u)); }

    uint32_t pnseg = 0u;   // [v379] 本批段数（冲刷归零）

    for (int64_t qbase = qs0; qbase < qs1; qbase += QM) {""", '7 pnseg')

# ---------------------------------------------------------------- 8) 打包块
sub1("""                const float yy2 = (DD == 3) ? qy2.GetValue((uint32_t)q) : 0.0f;
""",
     """                const float yy2 = (DD == 3) ? qy2.GetValue((uint32_t)q) : 0.0f;

                // ===== [v379] D=2：x0 预筛 -> 候选拼进批（"变宽"而不是"缩短"）=====
                // 每对 ≈145 cycle；每批 链3+CompareScalar+GatherMask = 160 cycle（被 Q 除）。
                // `nvu >= 1024` 是第一道门：尾块与 c1/c7 零代价直落基链。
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
                    if (cw > nvu) { cw = nvu; }
                    if (cw == 0u) { continue; }      // 无候选 ⇒ 与基链逐位同结果
                    if (pnseg == 0u) {
                        // [v379] 批首铺毒（判据是像素和 ⇒ 一个平面够）：假命中归零，否则 pad lane 的
                        //   d2=0 被判命中，n<2048 时 ixs[min(NB,n)..] 未填 ⇒ sel 取 0、反复写第 0 个命中。
                        Duplicate(px1, GRID_FAR, (uint32_t)NB);
                        PipeBarrier<PIPE_V>();
                    }
                    if (cw <= 128u) {
                        switch (pnseg) {             // 槽宽 128 lane = 512 B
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
                        if (pnseg >= qlim) { RP_FLUSH(); }
                        continue;   // 写回延到冲刷；段序 = 块升序+查询升序 ⇒ 仍全局 j 升序
                    }
                    // cw > 槽宽（r 极大）：先冲刷**保证写序**，再让这一对走基链。
                    if (pnseg > 0u) { RP_FLUSH(); }
                }
#endif
""", '8 打包块')

# ---------------------------------------------------------------- 10) 批宽上限
sub1("""            const uint32_t al  = (uint32_t)(((valid + 63) / 64) * 64);   // CompareScalar 要 64 对齐""",
     """            const uint32_t al  = (uint32_t)(((valid + 63) / 64) * 64);   // CompareScalar 要 64 对齐
            const uint32_t qlim = (nvu >= (uint32_t)NB) ? 16u : (uint32_t)(nvu >> 7);  // 128*Q <= nvu <= ntab""", '10 批宽')

# ---------------------------------------------------------------- 9) 收尾冲刷
sub1("""            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE2>(1);
            WaitFlag<HardEvent::V_MTE2>(1);
        }

        // ---- 空槽收尾：(-1,-1)（第 125 炮定案，v332 同口径）----""",
     """            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE2>(1);
            WaitFlag<HardEvent::V_MTE2>(1);
        }

        if (pnseg > 0u) { RP_FLUSH(); }   // [v379] 必须早于空槽收尾（尾段读 qct）

        // ---- 空槽收尾：(-1,-1)（第 125 炮定案，v332 同口径）----""", '9 收尾冲刷')

t = t.replace('\r\n', '\n')
assert '\r' not in t
io.open(DST, 'w', encoding='utf-8', newline='\n').write(t)
b = len(t.encode('utf-8'))
print('\nv373 %d B -> v379 %d B   %+d B  (lead 上限 +8192)  lines %d  crlf %d'
      % (base_bytes, b, b - base_bytes, t.count('\n'), t.count('\r\n')))
assert b - base_bytes <= 8192, '超出 +8 KB 上限'
