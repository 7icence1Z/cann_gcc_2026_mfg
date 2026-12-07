import shutil
from pathlib import Path

src = Path('ops/radius/v1983-c6-1pass')
dst = Path('ops/radius/v1984-c3-zero-vs')
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)

kpath = dst / 'op_kernel/radius.cpp'
s = kpath.read_text(encoding='utf-8')

fn_anchor = '#endif  // RADIUS_HAVE_VEC\n\ntemplate <int DD, bool FP16, bool SMALL_US = false>'
assert s.count(fn_anchor) == 1

c3_fn = r'''
// ===== [v1984 · c3 专用两阶段零-V->S 掩码矩阵臂] RadiusC3MaskMatrix<DD, FP16> =====
//   针对 c3 (D=2, fp16, !seg, n<=16384, m<=1023, k<=64 && k%8==0, ignSame=0, bn=40 => nq<=28)
//   Phase 1: NB=2048 流式扫 x，为每条查询产出完整掩码行 mkAll[q * 2048 B] (0 次 GatherMask / 0 次 V->S)
//   Phase 2: UB 复用 [56K, 186K) 放 ixf[16384] + tmpf[16384]，每查询 1 次零 V->S GatherMask + 魔数链 + DataCopyPad
template <int DD, bool FP16>
__aicore__ inline bool RadiusC3MaskMatrix(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                          int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    if constexpr (DD == 2 && FP16) {
        if (a.seg || a.bx != 1 || a.by != 1 || a.ignSame) { return false; }
        if (a.n0 != 0 || a.head != 0) { return false; }
        const int64_t n  = a.n;
        const int64_t kk = a.k;
        const int64_t nq = qs1 - qs0;
        if (n < 2048 || n > 16384) { return false; }
        if (kk < 8 || kk > 64 || (kk & 7) != 0) { return false; }
        if (nq <= 0 || nq > 28) { return false; }
        if (a.m <= 0 || a.m >= 16777215) { return false; }
        if (!(a.r > 0.0f) || !(a.r2 >= 0.0f) || !(a.r2 <= 3.402823466e38f)) { return false; }
        const int64_t sbase = qs0 * kk;
        const int64_t nslot = nq * kk;
        if (sbase < a0 || sbase + nslot > b0) { return false; }
        if (sbase < a1 || sbase + nslot > b1) { return false; }
        __gm__ int64_t *const p0 = &a.o0[sbase];
        __gm__ int64_t *const p1 = &a.o1[sbase];
        if ((((uint64_t)(uintptr_t)a.x) & 31u) != 0u) { return false; }
        if ((((uint64_t)(uintptr_t)p0)  & 31u) != 0u) { return false; }
        if ((((uint64_t)(uintptr_t)p1)  & 31u) != 0u) { return false; }

        constexpr uint32_t C3_NB   = 2048u;
        constexpr uint32_t C3_QMAX = 28u;
        constexpr uint32_t C3_NMAX = 16384u;

        // ---- 静态 UB 布局（Phase 1 <= 120 KB，Phase 2 <= 185.75 KB <= 188 KB）----
        constexpr uint32_t oMK_ALL = 0u;                           // 56 KB (28 * 2048 B)
        // Phase 1 区：[56 KB, 120 KB)
        constexpr uint32_t oC0     = oMK_ALL + C3_QMAX * 2048u;    // 8 KB
        constexpr uint32_t oC1     = oC0   + 8192u;                // 8 KB
        constexpr uint32_t oD2     = oC1   + 8192u;                // 8 KB
        constexpr uint32_t oTT     = oD2   + 8192u;                // 8 KB
        constexpr uint32_t oIXT    = oTT   + 8192u;                // 8 KB
        constexpr uint32_t oRAW    = oIXT  + 8192u;                // 16 KB
        constexpr uint32_t oRAWH   = oRAW  + 16384u;               // 8 KB
        constexpr uint32_t p1End   = oRAWH + 8192u;                // 120 KB
        static_assert(p1End <= 188u * 1024u, "RadiusC3MaskMatrix P1 UB overflow");

        // Phase 2 区（Phase 1 结束后 c0..rawH 全死）：[56 KB, 185.75 KB)
        constexpr uint32_t oIXF    = oMK_ALL + C3_QMAX * 2048u;    // 64 KB (16384 float)
        constexpr uint32_t oTMPF   = oIXF  + C3_NMAX * 4u;         // 64 KB (16384 float)
        constexpr uint32_t oFT     = oTMPF + C3_NMAX * 4u;         // 256 B (64 float)
        constexpr uint32_t oO0I    = oFT   + 256u;                 // 256 B (64 int32)
        constexpr uint32_t oO1I    = oO0I  + 256u;                 // 256 B (64 int32)
        constexpr uint32_t oO0L    = oO1I  + 256u;                 // 512 B (64 int64)
        constexpr uint32_t oO1L    = oO0L  + 512u;                 // 512 B (64 int64)
        constexpr uint32_t p2End   = oO1L  + 512u;                 // 185.75 KB
        static_assert(p2End <= 188u * 1024u, "RadiusC3MaskMatrix P2 UB overflow");

        LocalTensor<uint8_t>  mkAll (TPosition::VECCALC, oMK_ALL, C3_QMAX * 2048u);
        LocalTensor<float>    c0    (TPosition::VECCALC, oC0,     C3_NB);
        LocalTensor<float>    c1    (TPosition::VECCALC, oC1,     C3_NB);
        LocalTensor<float>    d2    (TPosition::VECCALC, oD2,     C3_NB);
        LocalTensor<float>    tt    (TPosition::VECCALC, oTT,     C3_NB);
        LocalTensor<int32_t>  ixt   (TPosition::VECCALC, oIXT,    C3_NB);
        LocalTensor<uint32_t> ixtu  (TPosition::VECCALC, oIXT,    C3_NB);
        LocalTensor<float>    raw   (TPosition::VECCALC, oRAW,    C3_NB * 2u);
        LocalTensor<half>     rawH  (TPosition::VECCALC, oRAWH,   C3_NB * 2u);

        float yv0[C3_QMAX];
        float yv1[C3_QMAX];
        {
            float dummy = 0.0f;
            for (int64_t q = 0; q < nq; ++q) {
                RadiusLoadPoint<2, true>(a.y, qs0 + q, yv0[q], yv1[q], dummy);
            }
        }

        // Phase 1a: 向量倍增建 Gather 字节偏移表 ixt (0, 8, 16, ...)
        for (int32_t j = 0; j < 8; ++j) { ixt.SetValue((uint32_t)j, j * 8); }
        PipeBarrier<PIPE_ALL>();
        for (uint32_t sp = 8u; sp < C3_NB; sp <<= 1u) {
            const uint32_t rem = C3_NB - sp;
            const uint32_t cnt = (rem < sp) ? rem : sp;
            const int32_t  c8  = (int32_t)((cnt + 7u) & ~7u);
            Adds(ixt[sp], ixt, (int32_t)(sp * 8u), c8);
            PipeBarrier<PIPE_V>();
        }

        // Phase 1b: 流式扫 x (NB=2048)，为每条查询写 mkAll[q * 2048 + (nbase >> 3)]
        GlobalTensor<half> gxh;
        gxh.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(a.x));
        for (int64_t nbase = 0; nbase < n; nbase += (int64_t)C3_NB) {
            const int64_t  valid = ((n - nbase) < (int64_t)C3_NB) ? (n - nbase) : (int64_t)C3_NB;
            const uint32_t nvu   = (uint32_t)valid;
            const uint32_t al    = (uint32_t)(((valid + 63) / 64) * 64);
            const uint32_t nfh   = (uint32_t)(((valid * 2) + 15) & ~((int64_t)15));
            DataCopy(rawH, gxh[(uint32_t)(nbase * 2)], nfh);
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
            Cast(raw, rawH, RoundMode::CAST_NONE, (int32_t)(al * 2u));
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE2>(0);
            WaitFlag<HardEvent::V_MTE2>(0);
            const uint32_t pf  = (uint32_t)((nvu / 64u) * 64u);
            const uint32_t pfl = (uint32_t)(al - pf);
            if (pfl > 0u) {
                Duplicate(c0[pf], GRID_FAR, pfl);
                Duplicate(c1[pf], GRID_FAR, pfl);
                PipeBarrier<PIPE_V>();
            }
            Gather(c0, raw, ixtu, 0u, nvu);
            Gather(c1, raw, ixtu, 4u, nvu);
            PipeBarrier<PIPE_V>();
            const uint32_t mkOff = (uint32_t)(nbase >> 3);
            for (int64_t q = 0; q < nq; ++q) {
                Adds(d2, c0, -yv0[q], al);
                PipeBarrier<PIPE_V>();
                Mul(d2, d2, d2, al);
                PipeBarrier<PIPE_V>();
                Adds(tt, c1, -yv1[q], al);
                PipeBarrier<PIPE_V>();
                Mul(tt, tt, tt, al);
                PipeBarrier<PIPE_V>();
                Add(d2, d2, tt, al);
                PipeBarrier<PIPE_V>();
                CompareScalar(mkAll[(uint32_t)q * 2048u + mkOff], d2, a.r2, CMPMODE::LE, al);
                PipeBarrier<PIPE_V>();
            }
        }

        // Phase 2: 建 float 恒等表 ixf[0..alN-1]，每查询 1 次零 V->S GatherMask + 魔数链 + DataCopyPad
        const uint32_t alN = (uint32_t)(((n + 63) / 64) * 64);
        LocalTensor<float>   ixf  (TPosition::VECCALC, oIXF,  alN);
        LocalTensor<float>   tmpf (TPosition::VECCALC, oTMPF, C3_NMAX);
        LocalTensor<float>   ft   (TPosition::VECCALC, oFT,   64u);
        LocalTensor<int32_t> o0i  (TPosition::VECCALC, oO0I,  64u);
        LocalTensor<int32_t> o1i  (TPosition::VECCALC, oO1I,  64u);
        LocalTensor<int64_t> o0l  (TPosition::VECCALC, oO0L,  64u);
        LocalTensor<int64_t> o1l  (TPosition::VECCALC, oO1L,  64u);
        LocalTensor<uint32_t> mkAllU = mkAll.ReinterpretCast<uint32_t>();

        PipeBarrier<PIPE_ALL>();
        for (int32_t j = 0; j < 8; ++j) { ixf.SetValue((uint32_t)j, (float)j); }
        PipeBarrier<PIPE_ALL>();
        for (uint32_t sp = 8u; sp < alN; sp <<= 1u) {
            const uint32_t cnt = ((alN - sp) < sp) ? (alN - sp) : sp;
            const int32_t  c8  = (int32_t)((cnt + 7u) & ~7u);
            Adds(ixf[sp], ixf, (float)(int32_t)sp, c8);
            PipeBarrier<PIPE_V>();
        }

        GlobalTensor<int64_t> g0;
        GlobalTensor<int64_t> g1;
        g0.SetGlobalBuffer(p0);
        g1.SetGlobalBuffer(p1);
        const int32_t kki = (int32_t)kk;
        const uint32_t kku = (uint32_t)kk;
        const uint32_t rowBytes = kku * 8u;

        for (int64_t q = 0; q < nq; ++q) {
            const int64_t qi = qs0 + q;
            Duplicate(tmpf, -1.0f, kku);
            PipeBarrier<PIPE_V>();
            uint64_t selv = 0;
            GatherMask(tmpf.ReinterpretCast<int32_t>(), ixf.ReinterpretCast<int32_t>(),
                       mkAllU[(uint32_t)q * 512u], true, (uint32_t)n, {1, 1, 0, 0}, selv);
            PipeBarrier<PIPE_V>();
            Cast(o1i, tmpf, RoundMode::CAST_ROUND, kki);
            Mins(ft, tmpf, 0.0f, kku);
            PipeBarrier<PIPE_V>();
            Adds(ft, ft, 1.0f, kku);
            PipeBarrier<PIPE_V>();
            Muls(ft, ft, (float)(int32_t)(qi + 1), kku);
            PipeBarrier<PIPE_V>();
            Adds(ft, ft, -1.0f, kku);
            PipeBarrier<PIPE_V>();
            Cast(o0i, ft, RoundMode::CAST_ROUND, kki);
            PipeBarrier<PIPE_V>();
            Cast(o0l, o0i, RoundMode::CAST_NONE, kki);
            Cast(o1l, o1i, RoundMode::CAST_NONE, kki);
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE3>(0);
            WaitFlag<HardEvent::V_MTE3>(0);
            DataCopyPad(g0[(uint32_t)(q * kk)], o0l, {1, rowBytes, 0, 0, 0});
            DataCopyPad(g1[(uint32_t)(q * kk)], o1l, {1, rowBytes, 0, 0, 0});
            SetFlag<HardEvent::MTE3_V>(0);
            WaitFlag<HardEvent::MTE3_V>(0);
        }
        return true;
    } else {
        return false;
    }
}
'''

call_anchor = '        if (a.n >= 256) {\n            if (RadiusGridScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n        }'
assert s.count(call_anchor) == 1
call_repl = '''        if constexpr (!SMALL_US && DD == 2 && FP16) {
            if (RadiusC3MaskMatrix<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
        }
        if (a.n >= 256) {
            if (RadiusGridScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
        }'''

s2 = s.replace(fn_anchor, c3_fn + '\n' + fn_anchor, 1).replace(call_anchor, call_repl, 1)
kpath.write_bytes(s2.replace('\r\n', '\n').encode('utf-8'))
(dst / 'NOTES.md').write_bytes(
    '# v1984-c3-zero-vs\n\n'
    '- Base: `ops/radius/v1983-c6-1pass` (includes v1965 us4 + v1977 c4/c5 Tb + v1983 c6 2048-lane 1-pass zero-VS)\n'
    '- New: `RadiusC3MaskMatrix<2, true>` two-phase zero-V->S mask matrix arm for c3 (P1<=120KB, P2<=185.75KB<=188KB).\n'
    '- sid = 未发\n'.encode('utf-8')
)
print('Wrote v1984-c3-zero-vs:', len(s2), 'CRLF:', s2.count('\r\n'))
