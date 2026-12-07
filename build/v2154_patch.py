# -*- coding: utf-8 -*-
"""v2154-us4-turbo 落地脚本：把 v2136 的 `RadiusSmallDirect` 按 4 刀改写。

只改 **新建** 包 `ops/radius/v2154-us4-turbo/op_kernel/radius.cpp`（v2136 原件一字不动）。
所有替换都在 `RadiusSmallDirect` 函数体内做，且每条替换断言命中次数，任一条落空即报错退出。
换行一律 LF（newline='\n'）。
"""
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
P = os.path.join(ROOT, 'ops', 'radius', 'v2154-us4-turbo', 'op_kernel', 'radius.cpp')
sys.stdout.reconfigure(encoding='utf-8')

with io.open(P, encoding='utf-8', newline='') as f:
    SRC = f.read()
assert '\r\n' not in SRC, '输入含 CRLF'

# ---- 定位函数区（所有手术都在这里做）----
i0 = SRC.index('inline bool RadiusSmallDirect(')
j = SRC.rfind('\ntemplate', 0, i0)
i0 = j + 1
i1 = SRC.index('#endif  // RADIUS_HAVE_VEC', i0)
head, body, tail = SRC[:i0], SRC[i0:i1], SRC[i1:]


def rep(old, new, cnt=1):
    global body
    n = body.count(old)
    assert n == cnt, '锚点命中 %d 次（期望 %d）: %r' % (n, cnt, old[:90])
    body = body.replace(old, new)


# ================= 刀 0：本地门禁用 `Or` 桩（平台侧宏不存在 ⇒ 不参与平台编译）=================
rep('template <int DD, bool FP16>\n__aicore__ inline bool RadiusSmallDirect(',
    '''//   ===== [v2154 · 仅本地门禁] `Or` 的桩 =====
//   真机侧 `Or` 是 AscendC 原生 API（本仓真机先例：
//   build/research/eigh-distill/extract/hit_lasth0pe/eigh/op_kernel/eigh_secular_common_b.h:46
//   逐字 `AscendC::Or(lt_num_u16, lt_num_u16, lt_eye64_u16, tot_u16);`），但 `build/research/2dtile/shim2dt.h`
//   （`_suite_vec.py` 用的冻结桩）没有实现它 ⇒ 本地 29/29 会「找不到 Or」。此块只为让本地门禁编得动，
//   平台侧 `GATE_B_OFF`/`SHIM_LOOSE_IDX` 都不存在 ⇒ **整块被预处理器丢掉，0 字节、不进编译面**。
#if defined(GATE_B_OFF) || defined(SHIM_LOOSE_IDX)
namespace AscendC {
template <class T>
inline void Or(LocalTensor<T> dst, const LocalTensor<T> &s0, const LocalTensor<T> &s1, uint32_t cnt) {
    for (uint32_t i = 0; i < cnt; ++i) {
        dst.SetValue(i, (T)(s0.GetValue(i) | s1.GetValue(i)));
    }
}
}   // namespace AscendC
#endif

template <int DD, bool FP16>
__aicore__ inline bool RadiusSmallDirect(''')

# ================= 刀 1：发布/收尾链整段 int32 =================
# ① 恒等表换成 int32（`Adds<int32_t>` 已有真机先例 v719-tabdouble）
rep('        ixf.SetValue((uint32_t)j, (float)j);',
    '        ixi32.SetValue((uint32_t)j, j);          // [v2154 · 刀 1] int32 恒等表（同缓冲、同字节数）')
rep('        Adds(ixf[sp], ixf, (float)(int32_t)sp,    c8);   // AICore 禁 `(float)<unsigned>` ⇒ 必须过 int32_t 中转',
    '        Adds(ixi32[sp], ixi32, (int32_t)sp,      c8);   // [v2154 · 刀 1] int32 倍长造表（`Adds<int32_t>` 已真机验证）')

# ② 新增 int32 张量
rep('    LocalTensor<int32_t>  pmsk (TPosition::VECCALC, oIX,   256u);',
    '''    LocalTensor<int32_t>  pmsk (TPosition::VECCALC, oIX,   256u);
    //   ===== [v2154 · 刀 1] int32 收尾链的三个新张量 =====
    LocalTensor<int32_t>  ixi32(TPosition::VECCALC, oIXI, 2048u);        // `ixf` 的 int32 版（同一缓冲，语义 = 0..n-1）
    LocalTensor<int32_t>  qvi  (TPosition::VECCALC, oIX + 4096u, 1024u); // 每查询 `qi`（int32；`qv` 的同址 int32 视图）''')
rep('    LocalTensor<float> qv  (TPosition::VECCALC, oIX + 4096u, 1024u);',
    '''    LocalTensor<float> qv  (TPosition::VECCALC, oIX + 4096u, 1024u);
    LocalTensor<int32_t> tmpi(TPosition::VECCALC, oTT, NBB);   // [v2154] 压实缓冲 int32 版（与 `tt`/`tmpf` 复用）
    LocalTensor<int32_t> fti (TPosition::VECCALC, oD2, NBB);   // [v2154] `Mins` 结果（0 / -1），与 `d2`/`ft` 复用''')

# ③ 刀 3：`qvi` 与 `mkp` 初始化提到 `MTE2_V` 之前（与 x/y DMA 重叠）
rep('''        PipeBarrier<PIPE_V>();
    }

    SetFlag<HardEvent::MTE2_V>(0);
    WaitFlag<HardEvent::MTE2_V>(0);
    if (FP16) {''',
    '''        PipeBarrier<PIPE_V>();
    }

    //   ===== [v2154 · 刀 3] 两段纯初始化提前到 `MTE2_V` 之前 ⇒ 与在飞的 x/y DMA 完全重叠 =====
    //   ① `qvi`：每查询一个 `qi`（int32），刀 1 的 `Or` 源；原位置在「整批收紧之后」的关键路径上。
    //   ② `k % 8 != 0` 的写回掩码 `mkp`：原位置 = `Duplicate + V_S + nq 次 SetValue + S_V`（两次流水线排干）。
    //      条件 `(kk & 7) != 0` 与它的真实使用条件**逐字等价**（`kk8 == kk` 那一支在用到它之前就 return 了）
    //      ⇒ `kk % 8 == 0` 的格（c1/c7/c2）连这段都不发。
    for (int64_t q = 0; q < nq; ++q) {
        Duplicate(qvi[(uint32_t)(q * kk8)], (int32_t)(qs0 + q), (uint32_t)kk8i);
    }
    if ((kk & 7) != 0) {
        Duplicate(mkpi, (int32_t)-1, 32u);
        SetFlag<HardEvent::V_S>(1);
        WaitFlag<HardEvent::V_S>(1);
        const uint32_t prowl  = (uint32_t)kk8 >> 3;                  // 每行掩码字节数
        const uint8_t  lastbl = (uint8_t)((1u << ((uint32_t)kk & 7u)) - 1u);
        for (uint32_t r = 0; r < (uint32_t)nq; ++r) {
            mkp.SetValue(r * prowl + prowl - 1u, lastbl);
        }
        SetFlag<HardEvent::S_V>(1);
        WaitFlag<HardEvent::S_V>(1);
    }

    SetFlag<HardEvent::MTE2_V>(0);
    WaitFlag<HardEvent::MTE2_V>(0);
    if (FP16) {''')

# ④ 刀 1：`!segA` 的预填改 int32；`segA` 的预填改落 `o1i`
rep('''            if (!segA) {
                Duplicate(tmpf[t * asw], -1.0f, kk8i);   // 尾部空槽 -1（只 kk8 格，1 repeat/查询）
            } else {
                // [v2136] 三区序要重排，-1 的预填必须落在**发布行** `cS` 上（`tmpf` 在这一支不用）
                Duplicate(cS[(uint32_t)((q0 + (int64_t)t) * kk8)], -1.0f, kk8i);
            }''',
    '''            if (!segA) {
                Duplicate(tmpi[t * asw], (int32_t)-1, kk8i);   // [v2154 · 刀 1] 空槽 = -1 = 0xFFFFFFFF
            } else {
                // [v2136] 三区序要重排，-1 的预填必须落在**发布行**上（`tmpf` 在这一支不用）
                // [v2154 · 刀 1] 发布行直接就是 `o1i` 的 int32 行（`cS` 整块退役）
                Duplicate(o1i[(uint32_t)((q0 + (int64_t)t) * kk8)], (int32_t)-1, kk8i);
            }''')

# ⑤ 刀 1：`!segA` 压实 → `o1i`（0 次 Cast）
rep('''        if (!segA) {
        PipeBarrier<PIPE_V>();                       // 预填 → GatherMask
        for (int32_t t = 0; t < rem; ++t) {
            const uint32_t mOff = batchMask ? (uint32_t)((t * asw) >> 5u) : 0u;
            uint64_t selv = 0;                       // 只作 GatherMask 的引用左值，**永不读**
            GatherMask(tmpf[t * asw].template ReinterpretCast<int32_t>(),
                       ixf.template ReinterpretCast<int32_t>(),
                       mk8U[mOff], true, nvu, {1, 1, 0, 0}, selv);
        }
        PipeBarrier<PIPE_V>();                       // GatherMask → Adds
        for (int32_t t = 0; t < rem; ++t) {
            const uint32_t rowOff = (uint32_t)((q0 + (int64_t)t) * kk8);
            Adds(cS[rowOff], tmpf[t * asw], 0.0f, kk8i);      // 发布前 kk8 个浮点点号（纯拷贝）
        }
        PipeBarrier<PIPE_V>();                       // 读 tmpf ⇒ 下一轮 Duplicate 覆写它（WAR）
        } else {''',
    '''        if (!segA) {
        PipeBarrier<PIPE_V>();                       // 预填 → GatherMask
        for (int32_t t = 0; t < rem; ++t) {
            const uint32_t mOff = batchMask ? (uint32_t)((t * asw) >> 5u) : 0u;
            uint64_t selv = 0;                       // 只作 GatherMask 的引用左值，**永不读**
            GatherMask(tmpi[t * asw], ixi32, mk8U[mOff], true, nvu, {1, 1, 0, 0}, selv);
        }
        PipeBarrier<PIPE_V>();                       // GatherMask → Adds
        for (int32_t t = 0; t < rem; ++t) {
            const uint32_t rowOff = (uint32_t)((q0 + (int64_t)t) * kk8);
            // [v2154 · 刀 1] int32 纯拷贝 ⇒ 直接发布成 `o1i` 行（命中 = j，空槽 = -1），**0 次 `Cast`**
            Adds(o1i[rowOff], tmpi[t * asw], (int32_t)0, kk8i);
        }
        if (q0 + (int64_t)Tb < qseg) {
            PipeBarrier<PIPE_V>();                   // [v2154 · 刀 4] 只有还有下一批时才要这道 WAR 屏障
        }
        } else {''')

# ⑥ 刀 2：`segA` 的 rem 次 `GatherMask` 只留 1 道 V→S（原来每查询 1 道 `PIPE_V` + 1 次 rsvdCnt 回读）
rep('''        int64_t selCnt[4] = {0, 0, 0, 0};
        for (int32_t t = 0; t < rem; ++t) {
            const uint32_t mOff = batchMask ? (uint32_t)((t * asw) >> 5u) : 0u;
            uint64_t selv = 0;
            GatherMask(d2[t * asw].template ReinterpretCast<int32_t>(),
                       ixf.template ReinterpretCast<int32_t>(),
                       mk8U[mOff], true, nvu, {1, 1, 0, 0}, selv);
            selCnt[t] = (int64_t)selv;
            PipeBarrier<PIPE_V>();
        }
        SetFlag<HardEvent::V_S>(0);
        WaitFlag<HardEvent::V_S>(0);                 // V(压实) → S(下面标量读表)''',
    '''        //   [v2154 · 刀 2] 原来每查询 = `GatherMask` + `selCnt[t]=selv`(V→S 硬等) + `PipeBarrier<PIPE_V>`。
        //   `rem` 次干净地拆成两段：先发完全部 `GatherMask`（落点 `d2[t*asw]` 互不相交、同 V pipe 保序），
        //   再用**一道** `V_S` 一次性覆盖「压实写完 + rsvdCnt 就绪」⇒ rem 次 V→S 降成 1 次。
        uint64_t svA[4] = {0, 0, 0, 0};
        for (int32_t t = 0; t < rem; ++t) {
            const uint32_t mOff = batchMask ? (uint32_t)((t * asw) >> 5u) : 0u;
            GatherMask(d2[t * asw].template ReinterpretCast<int32_t>(),
                       ixi32, mk8U[mOff], true, nvu, {1, 1, 0, 0}, svA[t]);
        }
        int64_t selCnt[4] = {0, 0, 0, 0};
        SetFlag<HardEvent::V_S>(0);
        WaitFlag<HardEvent::V_S>(0);                 // V(压实 + rsvdCnt) → S(下面标量读表)
        for (int32_t t = 0; t < rem; ++t) { selCnt[t] = (int64_t)svA[t]; }''')

# ⑦ 刀 2：`px`/`py` 的标量 GM 读按 y 批号缓存（≈73 cycle/次）
rep('''        for (int32_t t = 0; t < rem; ++t) {
            const int64_t qi = qs0 + q0 + (int64_t)t;
            while ((scB + 1) < a.by && a.py[scB + 1] <= qi) { ++scB; }   // 与标量支 L3263 同式
            int64_t xb = 0;
            int64_t xbe = 0;
            if (scB < a.bx) {
                xb  = a.px[scB];
                xbe = a.px[scB + 1];
            } else {
                scB = a.bx - 1;                      // 与标量支 L3276 同式（host 已保证 bx >= 1）
                xb  = a.px[scB];
                xbe = a.px[scB + 1];
            }''',
    '''        //   [v2154 · 刀 2] `px`/`py` 是 **GM 标量读**（≈73 cycle/次）。同一 y 批内的连续查询
        //   `xb`/`xbe` 逐字相同 ⇒ 只在 y 批号 `scB` 变化时读一次，省掉每查询 2 次 GM 读。
        int64_t lastB = -1;
        int64_t cxb = 0;
        int64_t cxbe = 0;
        for (int32_t t = 0; t < rem; ++t) {
            const int64_t qi = qs0 + q0 + (int64_t)t;
            while ((scB + 1) < a.by && a.py[scB + 1] <= qi) { ++scB; }   // 与标量支 L3263 同式
            if (scB >= a.bx) { scB = a.bx - 1; }     // 与标量支 L3276 同式（host 已保证 bx >= 1）
            if (scB != lastB) {
                cxb  = a.px[scB];
                cxbe = a.px[scB + 1];
                lastB = scB;
            }
            const int64_t xb  = cxb;
            const int64_t xbe = cxbe;''')

# ⑧ 刀 1：`segA` 的标量发布落 `o1i`（int32），语义与 v2136 的三区序**逐槽等价**
rep('''                    cS.SetValue(rowOff + (uint32_t)nSl, d2.GetValue(base + (uint32_t)s));''',
    '''                    o1i.SetValue(rowOff + (uint32_t)nSl, (int32_t)d2.GetValue(base + (uint32_t)s));''')
rep('''                cS.SetValue(rowOff + (uint32_t)nSl, d2.GetValue(base + (uint32_t)s));''',
    '''                o1i.SetValue(rowOff + (uint32_t)nSl, (int32_t)d2.GetValue(base + (uint32_t)s));''', 2)
rep('''        SetFlag<HardEvent::S_V>(0);
        WaitFlag<HardEvent::S_V>(0);                 // S(标量写 cS) → V(下面魔数链读 cS)''',
    '''        SetFlag<HardEvent::S_V>(0);
        WaitFlag<HardEvent::S_V>(0);                 // S(标量写 `o1i`) → V(下面 `Mins`/`Or` 读 `o1i`)''')

# ⑨ 刀 1 + 刀 3：6 条 float 魔数链 → 2 条 int32 指令
rep('''    //   ===== [v1998] 整批浮点魔数链（原"每查询 5 条串行 op + 5 道屏障"）=====
    for (int64_t q = 0; q < nq; ++q) {
        Duplicate(qv[(uint32_t)(q * kk8)], (float)(int32_t)(qs0 + q + 1), (uint32_t)kk8i);
    }
    PipeBarrier<PIPE_V>();
    Cast(o1i, cS, RoundMode::CAST_ROUND, tot8i);   // o1 行：命中 -> j，空槽 -> -1（整批 1 条）
    Mins(ft, cS, 0.0f, tot8i);                     // 魔数链①：命中 0   / 空槽 -1
    PipeBarrier<PIPE_V>();
    Adds(ft, ft, 1.0f, tot8i);                     // 魔数链②：命中 1   / 空槽 0
    PipeBarrier<PIPE_V>();
    Mul(ft, ft, qv, (uint32_t)tot8i);              // 魔数链③：命中 qi+1 / 空槽 0（逐 lane 乘 qv）
    PipeBarrier<PIPE_V>();
    Adds(ft, ft, -1.0f, tot8i);                    // 魔数链④：命中 qi   / 空槽 -1
    PipeBarrier<PIPE_V>();
    Cast(o0i, ft, RoundMode::CAST_ROUND, tot8i);   // o0 行：命中 -> qi，空槽 -> -1（整批 1 条）
    PipeBarrier<PIPE_V>();''',
    '''    //   ===== [v2154 · 刀 1] `o0i` 的生成：6 条 float 指令 + 5 道屏障 → 2 条 int32 指令 + 1 道屏障 =====
    //   进这一段时 `o1i` 已经是 int32 语义：命中 = j (>= 0)，空槽 = -1 (0xFFFFFFFF)。
    //     ① `Mins<int32_t>(fti, o1i, 0)`：有符号 min ⇒ 命中 -> 0，空槽 -> -1（`-1 < 0`）；
    //     ② `Or<uint16_t>(o0i, fti, qvi, 2*tot8)`：命中 `0 | qi = qi`，空槽 `0xFFFFFFFF | qi = -1`。
    //   位或取 16 bit 两两并行（`Or<int32_t>` 不在 AICore 支持面内；2×uint16 = 同一字节数，
    //   真机先例 `build/research/eigh-distill/extract/hit_lasth0pe/eigh/op_kernel/eigh_secular_common_b.h:46`）。
    //   `qvi` 已在 `MTE2_V` 之前填好（刀 3）⇒ 本段在关键路径上**只多 0 条**、比 v2136 少 4 条 + 4 道屏障。
    //   入口已闸 `m <= 65535` ⇒ `qi` 高 16 位恒 0 ⇒ 空槽 `0xFFFFFFFF | qi` 严格等于 `-1`（不是 `qi-1`）。
    Mins(fti, o1i, (int32_t)0, tot8i);
    PipeBarrier<PIPE_V>();
    Or(o0i.template ReinterpretCast<uint16_t>(), fti.template ReinterpretCast<uint16_t>(),
       qvi.template ReinterpretCast<uint16_t>(), (uint32_t)tot8i * 2u);
    PipeBarrier<PIPE_V>();''')

# ⑩ 刀 3：`mkp` 的初始化已提前 ⇒ 这里只剩注释
rep('''    Duplicate(mkpi, (int32_t)-1, 32u);
    SetFlag<HardEvent::V_S>(0);        // [v2098] V(掩码初值) → S(逐行改写末字节)
    WaitFlag<HardEvent::V_S>(0);
    for (uint32_t r = 0; r < (uint32_t)nq; ++r) {
        mkp.SetValue(r * prow + prow - 1u, lastb);
    }
    SetFlag<HardEvent::S_V>(0);        // [v2098] S(掩码) → V(`GatherMask` 读掩码)
    WaitFlag<HardEvent::S_V>(0);''',
    '''    //   ===== [v2154 · 刀 3] `mkp` 的整段初始化已提到 `MTE2_V` 之前（与 x/y DMA 重叠）=====
    //   原位置 = `Duplicate + V_S + nq 次 SetValue + S_V`（= 两次流水线排干，正好压在两条 `GatherMask` 之前）；
    //   本处不再发任何指令，`prow`/`lastb` 只留作下面注释的阅读锚点（未使用，编译器会静默丢弃）。
    (void)prow;
    (void)lastb;''')

# ⑪ 入口闸：`Or` 的空槽 `-1` 依赖 `qi` 高 16 位为 0
rep('a.m >= 16777215',
    'a.m >= 16777215 || a.m > 65535   // [v2154 · 刀 1] `Or<uint16_t>` 要求 `qi` 高 16 位为 0')

out = head + body + tail
assert '\r\n' not in out
with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(out)
print('OK  写入 %s  (%d B)' % (P, len(out.encode('utf-8'))))
