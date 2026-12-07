# -*- coding: utf-8 -*-
"""s8_apply · 把 `RadiusSmallDirect<DD,FP16>` 的查询级交错路数 4 -> 8（v2354-ubal -> v2358-s8）。

唯一改写的文件 = `ops/radius/v2358-s8/op_kernel/radius.cpp`（整目录已从 v2354-ubal 复制）。
每一处替换都断言“原文恰好出现 1 次”，并打印 unified diff / md5 / CRLF 体检。

跑法：python -X utf8 -B build/s8_apply.py
"""
import difflib
import hashlib
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
PKG = 'ops/radius/v2358-s8'
F = PKG + '/op_kernel/radius.cpp'

R = []   # (名字, old, new)


def add(name, old, new):
    R.append((name, old, new))


add('A 常量块',
    """    //   编译期上限 NB/NBB 仍保留，只用于 `uCap` 的 static_assert（不再决定偏移）。
    //   ⇒ µs 四格（n <= 2048）的实需远小于 166 016 B；ms 四格 `SMALL_US=0` ⇒ 本函数不实例化。
    constexpr uint32_t NB  = 2048u;                        // 点平面编译期上限（只进 static_assert）
    constexpr uint32_t NBB = 4096u;                        // [v1998] 批处理 float/bit 容量上限
    constexpr uint32_t YN  = 384u;                         // y 批量 DMA 槽（fp32 元素数）
""",
    """    //   编译期上限 NB 仍保留，只用于 static_assert（不再决定偏移）。
    //   [v2358-s8] 旧的 `NBB = 4096`（批缓冲 = 4096 float / 4096 bit 掩码）**已删除**：
    //   批宽不再由它决定，而由 UB / 255-repeat / `nq` 三条真实上界反算（见下面的 `Sb`）。
    //   ⇒ µs 四格（n <= 2048）的实需远小于 166 016 B；ms 四格 `SMALL_US=0` ⇒ 本函数不实例化。
    constexpr uint32_t NB  = 2048u;                        // 点平面编译期上限（只进 static_assert）
    constexpr uint32_t YN  = 384u;                         // y 批量 DMA 槽（fp32 元素数）
    //   ===== [v2358-s8 · 唯一变量] 查询级交错路数：4 -> 8 =====
    constexpr uint32_t SM     = 8u;                        // 每批最多同时展开的查询数
    constexpr uint32_t uLine  = 188u * 1024u;              // UB 硬线（原为散落两处的字面量 188u*1024u）
    //   单条向量指令的 repeat 上限 = 255 ⇒ fp32 64 lane/repeat ⇒ 一条指令最多 `255*64 = 16320` lane。
    //   ⚠️ 这是**硬件**约束（不是 UB）：n=2048（as=2048）时它把 S=8 压到 7。逐格取值见 `build/s8_ub.py`。
    constexpr uint32_t CAP_TL = 255u * 64u;                // = 16320 lane
""")

add('B 尺寸块 + 批宽 Sb',
    """    const uint32_t TbL   = ((NBB / as) > 4u) ? 4u : (NBB / as);
    const uint32_t tlm   = (((uint32_t)nq < TbL) ? (uint32_t)nq : TbL) * as;  // d2/tt 实需 lane
    const uint32_t szAl  = (al * 4u + 31u) & ~31u;
    const uint32_t szTlm = (tlm * 4u + 31u) & ~31u;
    const uint32_t szTu4 = (tu * 4u + 31u) & ~31u;
    const uint32_t szTu8 = (tu * 8u + 31u) & ~31u;
    const uint32_t szRaw = (al * (uint32_t)DD * 4u + 31u) & ~31u;
    const uint32_t szRawH= (al * (uint32_t)DD * 2u + 31u) & ~31u;
    const uint32_t szCQ  = (2u * tu * 4u + 31u) & ~31u;    // cS + qv（oIX 内复用）
""",
    """    const uint32_t szAl  = (al * 4u + 31u) & ~31u;
    const uint32_t szTu4 = (tu * 4u + 31u) & ~31u;
    const uint32_t szTu8 = (tu * 8u + 31u) & ~31u;
    const uint32_t szRaw = (al * (uint32_t)DD * 4u + 31u) & ~31u;
    const uint32_t szRawH= (al * (uint32_t)DD * 2u + 31u) & ~31u;
    const uint32_t szCQ  = (2u * tu * 4u + 31u) & ~31u;    // cS + qv（oIX 内复用）
    //   [v2358-s8] `szIx` 上移到尺寸块（它只依赖 `szAl`/`szCQ`，与 `tlm` 无关）。
    const uint32_t szIx  = ((DD == 3) ? ((szAl > szCQ) ? szAl : szCQ)
                                      : ((1024u > szCQ) ? 1024u : szCQ));

    //   ===== [v2358-s8 · 唯一变量] 批宽 `Sb`：4 路 -> 8 路（三条上界，任何形状都能退回 1..8）=====
    //   旧式 `Tb = min(4, NBB/as)` 把批宽钉死在 4，且被**固定 512 B 掩码**（4096 bit）二次卡死；
    //   本包把掩码按实际 lane 数分配（`szMK` 见下），于是批宽只受三条**真实**约束：
    //     ① UB：每个查询 slot 的增量 = `d2(as*4) + tt(as*4) + 掩码(as/8)` = `8*as + as/8` B（精确，无舍入）；
    //     ② 255 repeat：`Sb*as <= CAP_TL`；
    //     ③ 本核实际查询数 `nq`。
    //   `Sb` 同时决定 `tlm`（d2/tt/掩码的 lane 数）⇒ **排布与循环宽度是同一个变量**，不可能脱钩。
    //   `Sb = 1` 是该式的最小值（等价于逐查询批 = 旧 `batchMask = false` 路径），语义不变。
    const uint32_t szFix = 2u * szAl + ((DD == 3) ? szAl : 0u) + szIx + szAl + szRaw +
                           (FP16 ? ((szRawH > (YN * 4u)) ? szRawH : (YN * 4u)) : 0u) +
                           3u * szTu4 + 2u * szTu8 + 128u + szTu4 + 1536u;   // 与 tlm 无关的全部字节
    const uint32_t perSlot = 8u * as + (as >> 3u);         // 每 slot 的 UB 增量（as%256==0 ⇒ 精确）
    const uint32_t room    = (uLine > szFix) ? (uLine - szFix) : 0u;
    uint32_t Sb = room / perSlot;
    if (Sb > SM)            { Sb = SM; }
    if (Sb > (uint32_t)nq)  { Sb = (uint32_t)nq; }
    if (Sb > (CAP_TL / as)) { Sb = CAP_TL / as; }
    if (Sb < 1u)            { Sb = 1u; }
    const uint32_t TbL   = Sb;
    const uint32_t tlm   = TbL * as;                       // d2/tt/掩码 实需 lane（<= CAP_TL）
    const uint32_t szTlm = (tlm * 4u + 31u) & ~31u;
    const uint32_t szMK  = ((tlm >> 3u) + 31u) & ~31u;     // 掩码字节数 = tlm bit，32 B 对齐
""")

add('C oMK/cur（删掉 szIx 的旧声明）',
    """    //   ---- 运行时偏移（32 B 对齐；同一张量被多视图复用的关系逐项保持原样）----
    const uint32_t oMK   = 0u;                             // 512 B：4096 bit 掩码（tl <= 4096）
    uint32_t cur = 512u;
""",
    """    //   ---- 运行时偏移（32 B 对齐；同一张量被多视图复用的关系逐项保持原样）----
    const uint32_t oMK   = 0u;                             // szMK B：tlm bit 掩码（tlm <= CAP_TL）
    uint32_t cur = szMK;                                   // [v2358-s8] 原固定 512u -> 实需掩码字节数
""")

add('D 删旧 szIx 声明（保留 oIX）',
    """    //   ixs(al*4，仅 D=3 造) / pmsk(1 KB) / cS+qv(2*tu*4) 三者按"最大者"取槽（时序复用关系不变）
    const uint32_t szIx  = ((DD == 3) ? ((szAl > szCQ) ? szAl : szCQ)
                                      : ((1024u > szCQ) ? 1024u : szCQ));
    const uint32_t oIX   = cur; cur += szIx;
""",
    """    //   ixs(al*4，仅 D=3 造) / pmsk(1 KB) / cS+qv(2*tu*4) 三者按"最大者"取槽（时序复用关系不变）
    const uint32_t oIX   = cur; cur += szIx;               // szIx 见上（v2358 上移到尺寸块）
""")

add('E 编译期自检',
    """    //   ---- 编译期最坏情况（al=2048 / tu=1024 / tlm=4096 / FP16&D=3）+ 运行时自检 ----
    constexpr uint32_t CAP_AL   = (NB * 4u + 31u) & ~31u;
    constexpr uint32_t CAP_TLM  = (NBB * 4u + 31u) & ~31u;
    constexpr uint32_t CAP_TU4  = (1024u * 4u + 31u) & ~31u;
    constexpr uint32_t CAP_TU8  = (1024u * 8u + 31u) & ~31u;
    constexpr uint32_t CAP_RAW  = (NB * (uint32_t)DD * 4u + 31u) & ~31u;
    constexpr uint32_t CAP_RAWH = (NB * (uint32_t)DD * 2u + 31u) & ~31u;
    constexpr uint32_t CAP_IX   = (CAP_AL > (2u * 1024u * 4u)) ? CAP_AL : (2u * 1024u * 4u);
    constexpr uint32_t uCap =
        512u + 2u * CAP_AL + ((DD == 3) ? CAP_AL : 0u) + 2u * CAP_TLM + CAP_IX + CAP_AL +
        CAP_RAW + (FP16 ? ((CAP_RAWH > (YN * 4u)) ? CAP_RAWH : (YN * 4u)) : 0u) +
        3u * CAP_TU4 + 2u * CAP_TU8 + 128u + CAP_TU4 + 1536u;
    static_assert(uCap <= 188u * 1024u, "v2354: RadiusSmallDirect UB 最坏情况越界");
    if (uEnd > 188u * 1024u) { return false; }             // 运行时兜底：与静态上限同界
    static_assert(NBB * 4u == 16384u, "v1998: oD2/oTT 各 16 KB = 4096 float");
    static_assert((NBB >> 5u) * 4u == 512u, "v1998: oMK 512 B = 4096 bit 掩码");
    static_assert(NBB <= NB * 2u, "v1998: 批缓冲不得越过 4096");
""",
    """    //   ---- [v2358-s8] 编译期自检 ----
    //   `Sb` 由 `room / perSlot` 反算 ⇒ `uEnd = szFix + Sb*perSlot <= uLine` **由构造保证**
    //   （不再是"逐个上限相乘"的静态最坏情况：那个乘积在 S=8 下必然超线，因为 al=2048 与 tlm=16320
    //    不可能同时出现）。这里只 assert 兜底路径：连 `Sb = 1`（一个 slot）都放得下
    //   ⇒ 本函数永不因 UB 不足而退回厚路径。
    constexpr uint32_t CAP_AL   = (NB * 4u + 31u) & ~31u;
    constexpr uint32_t CAP_TU4  = (1024u * 4u + 31u) & ~31u;
    constexpr uint32_t CAP_TU8  = (1024u * 8u + 31u) & ~31u;
    constexpr uint32_t CAP_RAW  = (NB * (uint32_t)DD * 4u + 31u) & ~31u;
    constexpr uint32_t CAP_RAWH = (NB * (uint32_t)DD * 2u + 31u) & ~31u;
    constexpr uint32_t CAP_IX   = (CAP_AL > (2u * 1024u * 4u)) ? CAP_AL : (2u * 1024u * 4u);
    constexpr uint32_t CAP_FIX =
        2u * CAP_AL + ((DD == 3) ? CAP_AL : 0u) + CAP_IX + CAP_AL +
        CAP_RAW + (FP16 ? ((CAP_RAWH > (YN * 4u)) ? CAP_RAWH : (YN * 4u)) : 0u) +
        3u * CAP_TU4 + 2u * CAP_TU8 + 128u + CAP_TU4 + 1536u;
    constexpr uint32_t CAP_PER1 = 8u * NB + (NB >> 3u);    // 一个 slot 的最大字节（as = NB = 2048）
    static_assert(CAP_FIX + CAP_PER1 <= uLine, "v2358: 连 Sb=1 都放不下 ⇒ 布局必须重排");
    static_assert(CAP_TL == 16320u, "v2358: CAP_TL 必须等于 255 repeat x 64 lane");
    if (uEnd > uLine) { return false; }                    // 运行时兜底（构造上不可达，留作双保险）
""")

add('F mk8 尺寸',
    """    LocalTensor<uint8_t>  mk8  (TPosition::VECCALC, oMK,   512u);""",
    """    LocalTensor<uint8_t>  mk8  (TPosition::VECCALC, oMK,   szMK);""")

add('G d2/tt 容量',
    """    LocalTensor<float>    d2   (TPosition::VECCALC, oD2,   NBB);
    LocalTensor<float>    tt   (TPosition::VECCALC, oTT,   NBB);""",
    """    LocalTensor<float>    d2   (TPosition::VECCALC, oD2,   CAP_TL);
    LocalTensor<float>    tt   (TPosition::VECCALC, oTT,   CAP_TL);""")

add('H tmpf/ft 容量 + mk8U 注释',
    """    LocalTensor<float> tmpf(TPosition::VECCALC, oTT, NBB);   // 压实缓冲（容量 NBB >= nvu）
    LocalTensor<float> ft  (TPosition::VECCALC, oD2, NBB);   // 魔数链累加器（整批，前 tot8 lane）""",
    """    LocalTensor<float> tmpf(TPosition::VECCALC, oTT, CAP_TL);   // 压实缓冲（容量 CAP_TL >= nvu）
    LocalTensor<float> ft  (TPosition::VECCALC, oD2, CAP_TL);   // 魔数链累加器（整批，前 tot8 lane）""")

add('I mk8U 注释',
    """    LocalTensor<uint32_t> mk8U = mk8.template ReinterpretCast<uint32_t>();   // 128 个 32-bit 掩码字 = 4096 bit""",
    """    LocalTensor<uint32_t> mk8U = mk8.template ReinterpretCast<uint32_t>();   // szMK/4 个掩码字 = tlm bit""")

add('J Tb',
    """    //   ===== [v2006 · 动作 2/3] 批量宽度 `Tb = min(4, 4096 / as)` =====
    const int32_t Tb = ((int32_t)(NBB / as) > 4) ? 4 : (int32_t)(NBB / as);""",
    """    //   ===== [v2358-s8] 批量宽度 = 上面反算出的 `Sb`（1..8；旧式是 `min(4, 4096/as)`）=====
    const int32_t Tb = (int32_t)TbL;""")

add('K tl 注释 + yy 数组',
    """        const int32_t tl  = rem * (int32_t)as;       // 一批的 lane 数 = 掩码 bit 数 <= 4096
        const int32_t asw = (int32_t)as;             // 段步长（与 `as` 同值，只为写法短）
        float yy0[4], yy1[4], yy2[4];""",
    """        const int32_t tl  = rem * (int32_t)as;       // 一批的 lane 数 = 掩码 bit 数 <= CAP_TL
        const int32_t asw = (int32_t)as;             // 段步长（与 `as` 同值，只为写法短）
        //   [v2358-s8] 4 -> SM：`float yy0[4],yy1[4],yy2[4]` 这道墙拆掉（每批最多 SM 条查询的 y 分量，
        //   3*SM*4 = 96 B 栈；下标恒 `t < rem <= Sb <= SM`，且 rem 由 `qseg-q0` 与 Tb 双重夹住）。
        float yy0[SM], yy1[SM], yy2[SM];""")

add('L selCnt',
    """        int64_t selCnt[4] = {0, 0, 0, 0};""",
    """        int64_t selCnt[SM] = {};                     // [v2358-s8] 4 -> SM（下标 t < rem <= SM）""")


def main():
    raw = open(F, 'rb').read()
    src = raw.decode('utf-8')
    print('before: %d B  md5=%s' % (len(raw), hashlib.md5(raw).hexdigest()))
    out = src
    for name, old, new in R:
        n = out.count(old)
        print('  [%s] occurrences=%d' % (name, n))
        if n != 1:
            raise SystemExit('FAIL: 替换锚点 [%s] 命中 %d 次（要求 1）' % (name, n))
        out = out.replace(old, new, 1)

    # 断言语义：旧的 4 路墙必须全部消失；旧名只允许出现在注释里（记录"它被删了"）
    for i, l in enumerate(out.splitlines(), 1):
        if l.lstrip().startswith('//'):
            continue
        for bad in ('yy0[4]', 'yy1[4]', 'yy2[4]', 'selCnt[4]', 'uCap', 'NBB'):
            if bad in l:
                raise SystemExit('FAIL: L%d 代码里仍残留 `%s`：%s' % (i, bad, l.strip()))
    for need in ('constexpr uint32_t SM     = 8u;', 'float yy0[SM], yy1[SM], yy2[SM];',
                 'int64_t selCnt[SM] = {};', 'const uint32_t szMK  = ((tlm >> 3u) + 31u) & ~31u;'):
        if need not in out:
            raise SystemExit('FAIL: 改完后缺少 `%s`' % need)

    data = out.encode('utf-8')
    if b'\r' in data:
        raise SystemExit('FAIL: 产出含 CR（必须 LF-only）')
    open(F, 'wb').write(data)
    print('after : %d B  md5=%s' % (len(data), hashlib.md5(data).hexdigest()))

    d = list(difflib.unified_diff(src.splitlines(), out.splitlines(),
                                  'v2354-ubal/op_kernel/radius.cpp',
                                  'v2358-s8/op_kernel/radius.cpp', lineterm='', n=2))
    open('build/s8_diff.txt', 'w', encoding='utf-8', newline='\n').write('\n'.join(d) + '\n')
    print('diff: %d 行 -> build/s8_diff.txt（hunk 数 = %d）'
          % (len(d), sum(1 for x in d if x.startswith('@@'))))


if __name__ == '__main__':
    main()
