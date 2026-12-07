import io, sys

p = r'D:\cann_gcc_2026_mfg\ops\radius\v2445-uslean8\op_kernel\radius.cpp'
with io.open(p, encoding='utf-8', newline='') as f:
    src = f.read()

assert '\r\n' not in src, 'source already has CRLF'

LEAN = r'''// ═══════════════════════════════════════════════════════════════════════════════════════════════
//  [v2445-uslean8] `RadiusSmallLean` —— D∈{2,3} 小形状专用机身。**从零写**：
//    不复制、不改写、不调用父包任何一条臂（`RadiusSmallDirect` / `RadiusGridScan` /
//    `RadiusVecGateScan*` / `RadiusScanQuery` 全部一个字节不动）。
//    它要交付的东西不是"更快的臂"，是"**不需要 prep 的臂**"：没有造表循环、没有点池、
//    没有 3×3 邻域、没有 `Sort32`/`MrgSort`、没有直方图、没有每查询索引表。
//    ★ 唯一的"表"是两张**常数掩码**（D=2，`Duplicate` 2 条 op）或一张**字节偏移表**
//      （D=3，8 个 seed + 7 条倍长 `Adds<int32>`，即 `Arange` 的展开式）；
//      两者都**全核建一次、与查询无关、所有块所有查询复用**。
//    ★ 语义唯一依据 = 本文件 L197–L300 的 verified 标量链（八格 8/8 的 A 侧）：
//      逐查询按 `RadiusScanQuery` 的**同一个**段顺序扫描，凑满 k 立刻停；空槽 `(-1,-1)`；
//      `ignore_same_index` 比**全局号**；`v313`（`probe && xbe > xb`）的"先数窗口、再全扫、
//      再 [xbe,n)、再 [0,xb)"三条段**逐条照搬**（c2 走的就是这条）。
//    ★ 落盘用逐槽标量 `int64` 存（判题机口径 2 存/命中只值 39.3 cycle/查询）⇒ **不需要
//      `off == 0`**，也不受 32 B 行对齐约束；因此本臂一旦进闸门必然成功，不会把
//      `blockDim` 已经改小的核数留给父包的厚路径。
// ═══════════════════════════════════════════════════════════════════════════════════════════════

static long long g_v2445_lean = 0;   // 进入本臂的次数（每核一次；bn=40 ⇒ 应为 40）

//   闸门：只读"直接读到的量"（`a.m` / `a.k` / `a.n` / `a.r` / `a.r2`）+ 编译期 `DD`/`FP16`。
//   `a.m <= 128` 精确排除 ms 四格（c3 m=346、c4/c5 m ≫ 10³、c6 m ≥ 512），
//   `a.n <= 8192` 再从 `n` 侧挡一次；`a.k <= 64` 覆盖四格的 8/32。
template <int DD, bool FP16>
__aicore__ inline bool RadiusSmallLeanGate(const RadiusCoreArgs &a) {
    return (a.m <= 128) && (a.k >= 1) && (a.k <= 64) &&
           (a.n >= 64) && (a.n <= 8192) &&
           (a.r > 0.0f) && (a.r2 <= 3.402823466e38f);
}

template <int DD, bool FP16>
__aicore__ inline void RadiusSmallLean(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1) {
    constexpr uint32_t NCH  = 1024u;                       // 每块 lane 数
    constexpr uint32_t ABL  = FP16 ? 16u : 8u;             // 32 B = 多少元素
    constexpr uint32_t oRAW = 0u;                          // 交错原始块（float 落点）
    constexpr uint32_t oRAWH = oRAW + NCH * 3u * 4u;       // 交错原始块（half 落点，fp16 用）
    constexpr uint32_t oPL  = oRAWH + NCH * 3u * 2u;       // 3 个坐标平面
    constexpr uint32_t oD2  = oPL + NCH * 3u * 4u;         // d²
    constexpr uint32_t oTT  = oD2 + NCH * 4u;              // 临时平面
    constexpr uint32_t oMK  = oTT + NCH * 4u;              // 位压缩掩码（NCH/8 字节）
    constexpr uint32_t oMKS = oMK + NCH / 8u;              // 两张常数掩码（各 NCH/8 字节）
    constexpr uint32_t oTAB = oMKS + 2u * (NCH / 8u);      // D=3 的字节偏移表
    constexpr uint32_t oEND = oTAB + NCH * 4u;
    static_assert(oEND <= 96u * 1024u, "RadiusSmallLean: UB 越界");
    //   GM 起点对齐：块首 `c0` 必须让 `c0*DD*sizeof(T)` 落在 32 B 上
    constexpr int64_t ALD = FP16 ? ((DD == 2) ? 8 : 16) : ((DD == 2) ? 4 : 8);

    LocalTensor<float>    raw (TPosition::VECCALC, oRAW,  (uint32_t)(NCH * (uint32_t)DD));
    LocalTensor<half>     rwh (TPosition::VECCALC, oRAWH, (uint32_t)(NCH * (uint32_t)DD));
    LocalTensor<float>    px0 (TPosition::VECCALC, oPL,                NCH);
    LocalTensor<float>    px1 (TPosition::VECCALC, oPL + NCH * 4u,     NCH);
    LocalTensor<float>    px2 (TPosition::VECCALC, oPL + NCH * 8u,     NCH);
    LocalTensor<float>    dd2 (TPosition::VECCALC, oD2,                NCH);
    LocalTensor<float>    dtt (TPosition::VECCALC, oTT,                NCH);
    LocalTensor<uint8_t>  mkb (TPosition::VECCALC, oMK,  (uint32_t)(NCH / 8u));
    LocalTensor<int32_t>  mk1 (TPosition::VECCALC, oMKS,                 (uint32_t)(NCH / 32u));
    LocalTensor<int32_t>  mk2 (TPosition::VECCALC, oMKS + NCH / 8u,      (uint32_t)(NCH / 32u));
    LocalTensor<int32_t>  tb0 (TPosition::VECCALC, oTAB,  NCH);
    LocalTensor<uint32_t> tbU (TPosition::VECCALC, oTAB,  NCH);

    GlobalTensor<float> gxf;
    GlobalTensor<half>  gxh;
    gxf.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.x));
    gxh.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(a.x));

    // ── 全核建一次：与查询无关、与块无关、所有查询所有块复用 ──────────────────────────────
    const uint32_t nw = NCH / 32u;
    if constexpr (DD == 2) {
        //   偶 lane = x、奇 lane = y 的常数位模式（真机形态 v2006 · 动作 4）
        Duplicate(mk1, (int32_t)0x55555555, (int32_t)nw);
        Duplicate(mk2, (int32_t)0xAAAAAAAA, (int32_t)nw);
        PipeBarrier<PIPE_V>();
    } else {
        //   `Arange(0, DD, NCH)` 的展开式 = 8 个 seed + 7 条倍长 `Adds<int32>`（真机唯一活形态）
        tb0.SetValue(0u, (int32_t)0);
        tb0.SetValue(1u, (int32_t)((uint32_t)DD * 4u));
        tb0.SetValue(2u, (int32_t)(2u * (uint32_t)DD * 4u));
        tb0.SetValue(3u, (int32_t)(3u * (uint32_t)DD * 4u));
        tb0.SetValue(4u, (int32_t)(4u * (uint32_t)DD * 4u));
        tb0.SetValue(5u, (int32_t)(5u * (uint32_t)DD * 4u));
        tb0.SetValue(6u, (int32_t)(6u * (uint32_t)DD * 4u));
        tb0.SetValue(7u, (int32_t)(7u * (uint32_t)DD * 4u));
        PipeBarrier<PIPE_ALL>();
        for (uint32_t sp = 8u; sp < NCH; sp <<= 1u) {
            const uint32_t rest = NCH - sp;
            const uint32_t cnn  = (rest < sp) ? rest : sp;
            const uint32_t c8   = (cnn + 7u) & ~7u;
            Adds(tb0[(int32_t)sp], tb0, (int32_t)(sp * (uint32_t)DD * 4u), (int32_t)c8);
            PipeBarrier<PIPE_V>();
        }
    }

    const int64_t kk = a.k;
    int64_t b = 0;
    if (a.by > 0) {
        int64_t blo = 0;
        int64_t bhi = a.by - 1;
        while (blo < bhi) {
            const int64_t mid = (blo + bhi + 1) >> 1;
            if (a.py[mid] <= qs0) { blo = mid; } else { bhi = mid - 1; }
        }
        b = blo;
    }
    int64_t pyb1 = ((b + 1) < a.by) ? a.py[b + 1] : 0x7FFFFFFFFFFFFFFFLL;

    for (int64_t qi = qs0; qi < qs1; ++qi) {
        while (((b + 1) < a.by) && (pyb1 <= qi)) {
            ++b;
            pyb1 = ((b + 1) < a.by) ? a.py[b + 1] : 0x7FFFFFFFFFFFFFFFLL;
        }
        float qx = 0.0f;
        float qy = 0.0f;
        float qz = 0.0f;
        if constexpr (FP16) {
            __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + qi * DD;
            qx = RadiusHalf2Float(yh[0]);
            qy = RadiusHalf2Float(yh[1]);
            if (DD == 3) { qz = RadiusHalf2Float(yh[2]); }
        } else {
            __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + qi * DD;
            qx = yf[0];
            qy = yf[1];
            if (DD == 3) { qz = yf[2]; }
        }
        int64_t xb = 0;
        int64_t xbe = 0;
        if (a.seg) {
            if (b < a.bx) {
                xb = a.px[b];
                xbe = a.px[b + 1];
            } else {
                b = a.bx - 1;
                xb = a.px[b];
                xbe = a.px[b + 1];
            }
        }
        const bool v313 = a.probe && (xbe > xb) && (a.n > 0);

        // ── 段表：v313 是 3 段（先全扫并数窗口命中 → 不足 k 时补 [xbe,n) 与 [0,xb)），
        //           其余是 2 段（`bhead` 决定第一段右端；c8/c1/c7 都退化成"全扫 + 早退"）──
        int64_t slo[3];
        int64_t shi[3];
        int32_t nsg = 2;
        int64_t cnt = 0;
        int64_t winC = 0;
        if (v313) {
            slo[0] = 0;     shi[0] = a.n;
            slo[1] = xbe;   shi[1] = a.n;
            slo[2] = 0;     shi[2] = xb;
            nsg = 3;
        } else {
            slo[0] = xb;    shi[0] = a.bhead ? xbe : a.n;
            slo[1] = 0;     shi[1] = a.bhead ? a.n  : xb;
        }

        for (int32_t sg = 0; sg < nsg; ++sg) {
            if ((sg > 0) && (cnt >= kk)) { break; }
            const bool cntWin = v313 && (sg == 0);
            if (slo[sg] >= shi[sg]) {
                if (cntWin && (winC < kk)) { cnt = winC; }
                continue;
            }
            for (int64_t c0 = slo[sg] - (slo[sg] % ALD); c0 < shi[sg]; c0 += (int64_t)NCH) {
                if ((!cntWin) && (cnt >= kk)) { break; }
                int64_t len = shi[sg] - c0;
                if (len > (int64_t)NCH) { len = (int64_t)NCH; }
                const uint32_t lenv = (uint32_t)len;
                uint32_t dv = (uint32_t)((((uint64_t)lenv * (uint32_t)DD) + ABL - 1u) & ~(ABL - 1u));
                if (dv > (uint32_t)(NCH * (uint32_t)DD)) { dv = (uint32_t)(NCH * (uint32_t)DD); }
                //   ── 点块：交错原样搬进 UB（`(N,D)` 行主序 ⇒ x0,y0,x1,y1,…）──
                if constexpr (FP16) {
                    DataCopy(rwh, gxh[(uint32_t)(c0 * (int64_t)DD)], dv);
                    SetFlag<HardEvent::MTE2_V>(0);
                    WaitFlag<HardEvent::MTE2_V>(0);
                    Cast(raw, rwh, RoundMode::CAST_NONE, (int32_t)dv);
                } else {
                    DataCopy(raw, gxf[(uint32_t)(c0 * (int64_t)DD)], dv);
                    SetFlag<HardEvent::MTE2_V>(0);
                    WaitFlag<HardEvent::MTE2_V>(0);
                }
                PipeBarrier<PIPE_V>();
                //   ── 解交错：D=2 两张常数掩码 → 2 条 `GatherMask`；D=3 一张偏移表 → 3 条 `Gather`
                if constexpr (DD == 2) {
                    uint64_t rsv = 0;
                    GatherMask(px0.ReinterpretCast<int32_t>(), raw.ReinterpretCast<int32_t>(),
                               mk1.ReinterpretCast<uint32_t>(), true, lenv * 2u, {1, 1, 0, 0}, rsv);
                    GatherMask(px1.ReinterpretCast<int32_t>(), raw.ReinterpretCast<int32_t>(),
                               mk2.ReinterpretCast<uint32_t>(), true, lenv * 2u, {1, 1, 0, 0}, rsv);
                } else {
                    Gather(px0, raw, tbU, 0u, lenv);
                    Gather(px1, raw, tbU, 4u, lenv);
                    Gather(px2, raw, tbU, 8u, lenv);
                }
                PipeBarrier<PIPE_V>();
                //   ── 5 条算术（**不用 FMA**：两次舍入，与 golden 的 `d2 += a*a` 逐位同）──
                const uint32_t vl = (uint32_t)(((uint32_t)lenv + 7u) & ~7u);
                Adds(dd2, px0, 0.0f - qx, (int32_t)vl);
                PipeBarrier<PIPE_V>();
                Mul(dd2, dd2, dd2, (int32_t)vl);
                PipeBarrier<PIPE_V>();
                Adds(dtt, px1, 0.0f - qy, (int32_t)vl);
                PipeBarrier<PIPE_V>();
                Mul(dtt, dtt, dtt, (int32_t)vl);
                PipeBarrier<PIPE_V>();
                Add(dd2, dd2, dtt, (int32_t)vl);
                if constexpr (DD == 3) {
                    PipeBarrier<PIPE_V>();
                    Adds(dtt, px2, 0.0f - qz, (int32_t)vl);
                    PipeBarrier<PIPE_V>();
                    Mul(dtt, dtt, dtt, (int32_t)vl);
                    PipeBarrier<PIPE_V>();
                    Add(dd2, dd2, dtt, (int32_t)vl);
                }
                PipeBarrier<PIPE_V>();
                CompareScalar(mkb, dd2, a.r2, CMPMODE::LE, (uint32_t)vl);
                PipeBarrier<PIPE_ALL>();
                //   ── 掩码 → 命中（LSB-first：bit b of word w = lane 32w+b）→ 升序落盘 ──
                LocalTensor<uint32_t> mkw = mkb.ReinterpretCast<uint32_t>();
                const uint32_t nwd = vl >> 5u;
                for (uint32_t w = 0; w < nwd; ++w) {
                    if (((!cntWin) && (cnt >= kk))) { break; }
                    uint32_t wd = mkw.GetValue(w);
                    uint32_t sh = 0u;
                    while (wd != 0u) {
                        if ((wd & 1u) == 0u) { wd >>= 1u; ++sh; continue; }
                        wd >>= 1u;
                        const int64_t j = c0 + (int64_t)(w * 32u) + (int64_t)sh;
                        ++sh;
                        if ((j < slo[sg]) || (j >= shi[sg])) { continue; }
                        if (a.ignSame && (j == qi)) { continue; }
                        if (cntWin) {
                            if ((j >= xb) && (j < xbe)) { ++winC; }
                        }
                        if (cnt < kk) {
                            RadiusPut(a.o0, a.o1, qi * kk + cnt, qi, j,
                                      0, 0x7FFFFFFFFFFFFFFFLL, 0, 0x7FFFFFFFFFFFFFFFLL);
                            ++cnt;
                        }
                    }
                }
            }
            //   v313 的第一段扫完：窗口命中不足 k ⇒ 只保留 winC 个，再补后两段
            if (cntWin && (winC < kk)) { cnt = winC; }
        }
        //   ── 剩余槽位 (-1, -1) ──
        for (int64_t c = cnt; c < kk; ++c) {
            RadiusPut(a.o0, a.o1, qi * kk + c, -1, -1,
                      0, 0x7FFFFFFFFFFFFFFFLL, 0, 0x7FFFFFFFFFFFFFFFLL);
        }
    }
}

'''

GATE_BODY = '''    //   [v2445-uslean8] 小形状精简机身：命中闸门 ⇒ 本函数**整体接管并 return**，不回落到任何既有臂。
    //   放在这里（而不是更晚）是刻意的：既有的快路径 `RadiusSmallDirect` / 厚路径 / CSR 路径
    //   都在这道闸门之后，一个字节都不执行，也就一个字节都不受影响。
    if constexpr (DD == 2 || DD == 3) {
        if (RadiusSmallLeanGate<DD, FP16>(a)) {
            ++g_v2445_lean;
            RadiusSmallLean<DD, FP16>(a, a.q0, a.q1);
            return;
        }
    }
'''

ANCHOR = '''template <int DD, bool FP16, bool SMALL_US = false, bool USE_CSR = false>
__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
    RadiusRunRange<DD, FP16, SMALL_US, USE_CSR>(a, a.q0, a.q1, 0, 0x7FFFFFFFFFFFFFFFLL, 0, 0x7FFFFFFFFFFFFFFFLL);
}
'''
assert src.count(ANCHOR) == 1, src.count(ANCHOR)

NEW = LEAN + '''template <int DD, bool FP16, bool SMALL_US = false, bool USE_CSR = false>
__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
''' + GATE_BODY + '''    RadiusRunRange<DD, FP16, SMALL_US, USE_CSR>(a, a.q0, a.q1, 0, 0x7FFFFFFFFFFFFFFFLL, 0, 0x7FFFFFFFFFFFFFFFLL);
}
'''
src = src.replace(ANCHOR, NEW, 1)

# ---- Process() 入口闸门（真机跑的就是这条；与 RadiusRunRange 的闸门同式同函数）----
PANCHOR = '''    if (off == 0 && (kk & 7) == 0) {
        const int64_t q0 = m * bid / bn;'''
assert src.count(PANCHOR) == 1, src.count(PANCHOR)
PNEW = '''    //   [v2445-uslean8] 与 `RadiusRunRange` 同式的入口闸门：小形状走精简机身并 return。
    //   `kLd` 只在运行期读一次 `td_.d`，`FP16` 是编译期量 ⇒ 与模板实参一一对应。
    {
        const bool leanD2 = (td_.d == 2u) && RadiusSmallLeanGate<2, (sizeof(DT_X) == 2u)>(args_);
        const bool leanD3 = (td_.d == 3u) && RadiusSmallLeanGate<3, (sizeof(DT_X) == 2u)>(args_);
        if (leanD2 || leanD3) {
            const int64_t lq0 = m * bid / bn;
            const int64_t lq1 = m * (bid + 1) / bn;
            args_.q0 = lq0;
            args_.q1 = lq1;
            ++g_v2445_lean;
            if (lq0 < lq1) {
                if (leanD2) {
                    RadiusSmallLean<2, (sizeof(DT_X) == 2u)>(args_, lq0, lq1);
                } else {
                    RadiusSmallLean<3, (sizeof(DT_X) == 2u)>(args_, lq0, lq1);
                }
            }
            return;
        }
    }
    if (off == 0 && (kk & 7) == 0) {
        const int64_t q0 = m * bid / bn;'''
src = src.replace(PANCHOR, PNEW, 1)

with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
    f.write(src)
print('written', len(src.encode('utf-8')), 'bytes; CRLF=', src.count('\r\n'))
