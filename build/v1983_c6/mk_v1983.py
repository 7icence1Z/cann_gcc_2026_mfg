import shutil
from pathlib import Path

src = Path('ops/radius/v1982-all8-record')
dst = Path('ops/radius/v1983-c6-1pass')
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)

kpath = dst / 'op_kernel/radius.cpp'
s = kpath.read_text(encoding='utf-8')

old_fn_start = s.index('template <int DD, bool FP16>\n__aicore__ inline bool RadiusUbDirect(')
old_fn_end = s.index('#endif  // RADIUS_HAVE_VEC\n\ntemplate <int DD, bool FP16, bool SMALL_US = false>', old_fn_start)

new_fn = r'''template <int DD, bool FP16>
__aicore__ inline bool RadiusUbDirect(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    if (DD != 2) { return false; }
    if (FP16) { return false; }
    if ((reinterpret_cast<uint64_t>(a.x) & 31u) != 0u) { return false; }
    if (((reinterpret_cast<uint64_t>(a.o0) & 63u) != 0u) ||
        ((reinterpret_cast<uint64_t>(a.o1) & 63u) != 0u)) { return false; }
    if (a.seg || a.bx != 1 || a.by != 1) { return false; }
    if (a.ignSame) { return false; }
    if (!(a.r > 0.0f) || !(a.r2 < 1.0e29f)) { return false; }
    const int64_t n  = a.n;
    const int64_t kk = a.k;
    const int64_t mm = a.m;
    if (n < 512 || n > 8192) { return false; }
    if (kk <= 0 || kk > 32) { return false; }
    if (mm <= 0 || mm >= 16777215) { return false; }
    (void)qs0; (void)qs1; (void)a1; (void)b1;
    if (a0 == 0 && b0 == 0) { return true; }
    if ((kk & 7) == 0) { return false; }

    const int32_t kk32 = (int32_t)kk;
    const int32_t kpad = ((kk32 + 7) >> 3) << 3;
    const int32_t qa = ((kk32 & 7) == 0) ? 1 : (((kk32 & 3) == 0) ? 2 : (((kk32 & 1) == 0) ? 4 : 8));
    const int64_t bn_u  = a.bn;
    const int64_t bid_u = a.bid;
    if (bn_u <= 0 || bid_u < 0 || bid_u >= bn_u) { return false; }
    if ((mm / bn_u) * (int64_t)kk <= 7) { return false; }
    const int64_t raw0 = mm * bid_u / bn_u;
    const int64_t raw1 = mm * (bid_u + 1) / bn_u;
    int64_t q0 = ((raw0 + qa - 1) / qa) * qa;
    int64_t q1 = ((raw1 + qa - 1) / qa) * qa;
    if (q1 > mm) { q1 = mm; }
    if (q1 <= q0) { return true; }
    const int64_t nq = q1 - q0;

    const uint32_t alN = (uint32_t)(((n + 63) / 64) * 64);   // 64 的倍数，<= 8192

    // ---- UB 布局（v1983 单遍 2048-lane 零 V->S，峰值 159.5 KB < 188 KB）----
    const int32_t uMK   = 0;        // 1024   命中掩码（alN 位 <= 8192 bit）
    const int32_t uIXF  = 1024;     // 32896  float 恒等表 0.0f..(alN-1).0f
    const int32_t uC0   = 33920;    // 32768  x0 [8192]
    const int32_t uC1   = 66688;    // 32768  x1 [8192]
    const int32_t uRAW  = 99456;    // 32768  载入期 = raw [4096*2]；查询期复用 = tmpf [8192]
    const int32_t uIXC  = 132224;   // 16384  载入期 = ixc [4096]；查询期复用 = d2 [2048] + tt [2048]
    const int32_t uROWA = 148608;   // 2048   rowI [512]
    const int32_t uROWB = 150656;   // 2048   rowJ [512]
    const int32_t uMKB  = 152704;   // 128    静态重排掩码 mkp
    const int32_t uPK32 = 152832;   // 2048   pk32 [512]
    const int32_t uPK64 = 154880;   // 4096   pk64 [512]
    const int32_t uYI   = 158976;   // 256    yi [32]
    const int32_t uFT   = 159232;   // 256    ft [64] 魔数链累加器
    const int32_t uEnd  = 159488;
    static_assert(uEnd <= 188 * 1024, "v1983 UB budget violated");

    constexpr int32_t CH  = 4096;
    constexpr int32_t GRP = 16;

    LocalTensor<uint8_t> mk  (TPosition::VECCALC, uMK,  1024u);
    LocalTensor<float>   ixf (TPosition::VECCALC, uIXF, (uint32_t)alN);
    LocalTensor<float>   c0  (TPosition::VECCALC, uC0,  (uint32_t)alN);
    LocalTensor<float>   c1  (TPosition::VECCALC, uC1,  (uint32_t)alN);
    LocalTensor<float>   raw (TPosition::VECCALC, uRAW, (uint32_t)(CH * DD));
    LocalTensor<float>   tmpf(TPosition::VECCALC, uRAW, 8192u);
    LocalTensor<int32_t> ixc (TPosition::VECCALC, uIXC, (uint32_t)CH);
    LocalTensor<uint32_t> ixcU = ixc.ReinterpretCast<uint32_t>();
    LocalTensor<float>   d2  (TPosition::VECCALC, uIXC, 2048u);
    LocalTensor<float>   tt  (TPosition::VECCALC, uIXC + 8192, 2048u);

    // 1. float 恒等表 ixf（0..alN-1）：8 标量种 + 纯 float Adds 倍增（0 处无符号转浮点）
    for (int32_t j = 0; j < 8; ++j) { ixf.SetValue((uint32_t)j, (float)j); }
    PipeBarrier<PIPE_ALL>();
    for (uint32_t sp = 8u; sp < alN; sp <<= 1) {
        const uint32_t cnt = ((alN - sp) < sp) ? (alN - sp) : sp;
        const int32_t  c8  = (int32_t)((cnt + 7u) & ~7u);
        Adds(ixf[sp], ixf, (float)(int32_t)sp, c8);
        PipeBarrier<PIPE_V>();
    }

    // 2. 点集分块 DMA + 尾部毒化 + Gather 解交错
    {
        GlobalTensor<float> gx;
        gx.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.x));
        for (int32_t j = 0; j < 8; ++j) { ixc.SetValue((uint32_t)j, j * (int32_t)(DD * 4)); }
        PipeBarrier<PIPE_ALL>();
        for (uint32_t sp = 8u; sp < (uint32_t)CH; sp <<= 1) {
            const uint32_t cnt = (((uint32_t)CH - sp) < sp) ? ((uint32_t)CH - sp) : sp;
            const int32_t  c8  = (int32_t)((cnt + 7u) & ~7u);
            Adds(ixc[sp], ixc, (int32_t)sp * (int32_t)(DD * 4), c8);
            PipeBarrier<PIPE_V>();
        }
        PipeBarrier<PIPE_V>();
        for (int64_t base = 0; base < n; base += CH) {
            const int64_t left = n - base;
            const int64_t cnt  = (left < CH) ? left : CH;
            const uint32_t nf  = (uint32_t)(((cnt * DD) + 7) & ~((int64_t)7));
            DataCopy(raw, gx[(uint32_t)(base * DD)], nf);
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
            if (base + cnt >= n) {
                const uint32_t pf  = (uint32_t)((n >> 6) << 6);
                const uint32_t pfl = (uint32_t)(alN - pf);
                if (pfl > 0u) {
                    Duplicate(c0[pf], GRID_FAR, pfl);
                    Duplicate(c1[pf], GRID_FAR, pfl);
                    PipeBarrier<PIPE_V>();
                }
            }
            Gather(c0[(uint32_t)base], raw, ixcU, 0u, (uint32_t)cnt);
            Gather(c1[(uint32_t)base], raw, ixcU, 4u, (uint32_t)cnt);
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE2>(0);
            WaitFlag<HardEvent::V_MTE2>(0);
        }
    }

    // 3. 静态重排掩码 mkp（整 128 B 满铺 + 精确按字节清位）
    LocalTensor<uint8_t> mkp (TPosition::VECCALC, uMKB, 128u);
    if (kpad != kk32) {
        Duplicate(mkp.ReinterpretCast<int32_t>(), (int32_t)-1, 32u);
        PipeBarrier<PIPE_ALL>();
        for (int32_t r = 0; r < GRP; ++r) {
            for (int32_t t = (r * kpad + kk32); t < (r * kpad + kpad); ++t) {
                const uint32_t b = (uint32_t)(t >> 3);
                uint8_t v = mkp.GetValue(b);
                v = (uint8_t)(v & (uint8_t)(~((uint32_t)1u << (uint32_t)(t & 7))));
                mkp.SetValue(b, v);
            }
        }
        PipeBarrier<PIPE_ALL>();
    }

    LocalTensor<int32_t> rowI(TPosition::VECCALC, uROWA, (uint32_t)(GRP * kpad));
    LocalTensor<int32_t> rowJ(TPosition::VECCALC, uROWB, (uint32_t)(GRP * kpad));
    LocalTensor<int32_t> pk32(TPosition::VECCALC, uPK32, (uint32_t)(GRP * kpad));
    LocalTensor<int64_t> pk64(TPosition::VECCALC, uPK64, (uint32_t)(GRP * kpad));
    LocalTensor<float>   yi  (TPosition::VECCALC, uYI,   (uint32_t)(GRP * DD));
    LocalTensor<float>   ft  (TPosition::VECCALC, uFT,   64u);

    // 4. 逐组（GRP=16 条查询）：y 搬运 → 2048-lane 单遍零 V->S → 压缩落盘
    for (int64_t gb = 0; gb < nq; gb += GRP) {
        const int64_t qg = q0 + gb;
        const int64_t gn = ((nq - gb) < GRP) ? (nq - gb) : GRP;
        {
            const uint32_t nf = (uint32_t)(((gn * DD) + 7) & ~((int64_t)7));
            if (((reinterpret_cast<uint64_t>(a.y) & 31u) == 0u) && (((qg * DD) & 7) == 0)) {
                GlobalTensor<float> gy;
                gy.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.y));
                DataCopy(yi, gy[(uint32_t)(qg * DD)], nf);
                SetFlag<HardEvent::MTE2_V>(0);
                WaitFlag<HardEvent::MTE2_V>(0);
                PipeBarrier<PIPE_ALL>();
            } else {
                for (int64_t t = 0; t < gn; ++t) {
                    float y0 = 0.0f, y1 = 0.0f, y2 = 0.0f;
                    RadiusLoadPoint<2, false>(a.y, qg + t, y0, y1, y2);
                    yi.SetValue((uint32_t)(t * DD), y0);
                    yi.SetValue((uint32_t)(t * DD + 1), y1);
                }
                PipeBarrier<PIPE_ALL>();
            }
        }
        for (int64_t qq = 0; qq < gn; ++qq) {
            const int64_t qi = qg + qq;
            const float yy0 = yi.GetValue((uint32_t)(qq * DD));
            const float yy1 = yi.GetValue((uint32_t)(qq * DD + 1));
            const uint32_t rof = (uint32_t)(qq * kpad);
            // 2048-lane 分块算 d2 + CompareScalar（每两条同张量 op 之间全补 PIPE_V）
            for (uint32_t uof = 0u; uof < alN; uof += 2048u) {
                const uint32_t clen = ((alN - uof) < 2048u) ? (alN - uof) : 2048u;
                Adds(d2, c0[uof], -yy0, clen);
                PipeBarrier<PIPE_V>();
                Mul(d2, d2, d2, clen);
                PipeBarrier<PIPE_V>();
                Adds(tt, c1[uof], -yy1, clen);
                PipeBarrier<PIPE_V>();
                Mul(tt, tt, tt, clen);
                PipeBarrier<PIPE_V>();
                Add(d2, d2, tt, clen);
                PipeBarrier<PIPE_V>();
                CompareScalar(mk[uof >> 3], d2, a.r2, CMPMODE::LE, clen);
                PipeBarrier<PIPE_V>();
            }
            // 唯一一次零 V->S GatherMask + 32-lane 浮点魔数链
            Duplicate(tmpf, -1.0f, (uint32_t)kpad);
            PipeBarrier<PIPE_V>();
            uint64_t selv = 0;
            GatherMask(tmpf.ReinterpretCast<int32_t>(), ixf.ReinterpretCast<int32_t>(),
                       mk.ReinterpretCast<uint32_t>(), true, (uint32_t)n, {1, 1, 0, 0}, selv);
            PipeBarrier<PIPE_V>();
            Cast(rowJ[rof], tmpf, RoundMode::CAST_ROUND, (int32_t)kpad);
            Mins(ft, tmpf, 0.0f, (uint32_t)kpad);
            PipeBarrier<PIPE_V>();
            Adds(ft, ft, 1.0f, (uint32_t)kpad);
            PipeBarrier<PIPE_V>();
            Muls(ft, ft, (float)(int32_t)(qi + 1), (uint32_t)kpad);
            PipeBarrier<PIPE_V>();
            Adds(ft, ft, -1.0f, (uint32_t)kpad);
            PipeBarrier<PIPE_V>();
            Cast(rowI[rof], ft, RoundMode::CAST_ROUND, (int32_t)kpad);
            PipeBarrier<PIPE_V>();
        }
        // 5. 压缩 + 落盘（保留全部 V_MTE3 / MTE3_V 同步与 gdma8 对齐）
        const uint32_t gtot = (uint32_t)(gn * kk);
        const uint32_t gdma = (uint32_t)((gtot >> 2) << 2);
        const uint32_t gdma8 = (gdma + 7u) & ~7u;
        if (gdma > 0u) {
            PipeBarrier<PIPE_ALL>();
            if (kpad == kk32) {
                Cast(pk64, rowI, RoundMode::CAST_NONE, (int32_t)gdma8);
            } else {
                uint64_t svp = 0;
                GatherMask(pk32, rowI, mkp.ReinterpretCast<uint32_t>(), true, (uint32_t)(gn * kpad),
                           {1, 1, 0, 0}, svp);
                PipeBarrier<PIPE_V>();
                Cast(pk64, pk32, RoundMode::CAST_NONE, (int32_t)gdma8);
            }
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE3>(0);
            WaitFlag<HardEvent::V_MTE3>(0);
            {
                GlobalTensor<int64_t> g0;
                g0.SetGlobalBuffer(a.o0);
                DataCopyPad(g0[(uint32_t)(qg * kk)], pk64, {1, (uint32_t)(gdma * 8), 0, 0, 0});
            }
            SetFlag<HardEvent::MTE3_V>(0);
            WaitFlag<HardEvent::MTE3_V>(0);
            PipeBarrier<PIPE_ALL>();
            if (kpad == kk32) {
                Cast(pk64, rowJ, RoundMode::CAST_NONE, (int32_t)gdma8);
            } else {
                uint64_t svp2 = 0;
                GatherMask(pk32, rowJ, mkp.ReinterpretCast<uint32_t>(), true, (uint32_t)(gn * kpad),
                           {1, 1, 0, 0}, svp2);
                PipeBarrier<PIPE_V>();
                Cast(pk64, pk32, RoundMode::CAST_NONE, (int32_t)gdma8);
            }
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE3>(0);
            WaitFlag<HardEvent::V_MTE3>(0);
            {
                GlobalTensor<int64_t> g1;
                g1.SetGlobalBuffer(a.o1);
                DataCopyPad(g1[(uint32_t)(qg * kk)], pk64, {1, (uint32_t)(gdma * 8), 0, 0, 0});
            }
            SetFlag<HardEvent::MTE3_V>(0);
            WaitFlag<HardEvent::MTE3_V>(0);
        }
        if (gdma < gtot) {
            PipeBarrier<PIPE_ALL>();
            for (uint32_t s = gdma; s < gtot; ++s) {
                const int32_t r = (int32_t)(s / (uint32_t)kk);
                const int32_t t = (int32_t)(s % (uint32_t)kk);
                __gm__ int64_t *p0 = a.o0 + (qg * kk + (int64_t)s);
                __gm__ int64_t *p1 = a.o1 + (qg * kk + (int64_t)s);
                *p0 = (int64_t)rowI.GetValue((uint32_t)(r * kpad + t));
                *p1 = (int64_t)rowJ.GetValue((uint32_t)(r * kpad + t));
            }
        }
    }
    return true;
}
'''

s2 = s[:old_fn_start] + new_fn + s[old_fn_end:]
kpath.write_bytes(s2.replace('\r\n', '\n').encode('utf-8'))
notes = dst / 'NOTES.md'
notes.write_bytes(
    '# v1983-c6-1pass\n\n'
    '- Base: `ops/radius/v1982-all8-record`\n'
    '- Only change: `RadiusUbDirect` upgraded to 2048-lane single-pass zero-V->S GatherMask + 32-lane float magic chain (UB peak 159.5 KB <= 188 KB).\n'
    '- sid = 未发\n'.encode('utf-8')
)
print('Wrote v1983-c6-1pass/op_kernel/radius.cpp:', len(s2), 'CRLF:', s2.count('\r\n'))
