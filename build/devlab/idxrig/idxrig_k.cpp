// idxrig kernel -- micro-benchmark shell for the IDEAL-FULLSCAN question
// (lead 2026-11-21).  One kernel, ten modes, all selected at run time from the
// `par` int32 GM tensor, so every mode pays the identical launch/entry cost and
// the only difference between two modes is the probe body.
//
//   par[0] = mode   par[1] = nq (queries to scan)   par[2] = iters (unused)
//
// Modes (all iterate exactly nq * nb block-units, nb = ceil(n/2048)):
//   0 BASE         prologue only (DMA + digest + GM writes)
//   1 I1_AoS_GM    "current structure": AoS 16 KB load, Duplicate+Gather
//                  de-interleave, 5-pass d2 (fp32), CompareScalar, GatherMask
//   2 I2_AoS_noGM  I1 minus GatherMask                -> prices GatherMask
//   3 I3_SoA_GM    SoA 2x8 KB load (no de-interleave), 5-pass, CS, GatherMask
//   4 I4_SoA_noGM  I3 minus GatherMask
//   5 I5_SoA_only  I3 minus CS and GatherMask         -> pure 5-op d2 chain
//   6 I6_MUL       one in-place Mul per block         -> unit price of 1 op
//   7 I7_SoA_reuse I3 with the block loaded once and reused over all nq queries
//   8 I8_GM_only   GatherMask alone (mask prebuilt)   -> unit price
//   9 I9_CS_only   CompareScalar alone                -> unit price
//
// The semantic part (`out[0..7]`) is computed in the prologue and is IDENTICAL
// in every mode; `out[8..11]` is a per-mode stamp that proves the probe really
// executed (a failed-closed gate would leave it 0).
#include "kernel_operator.h"
#include "idxrig_tiling.h"

using namespace AscendC;

namespace {

constexpr uint32_t LANE = 2048;
constexpr uint32_t RAWFL = 4096;         // AoS chunk: 2048 points x 2 floats

__aicore__ inline void IdxRigBody(const IdxRigTiling &td, GM_ADDR x, GM_ADDR xs,
                                  GM_ADDR par, GM_ADDR out)
{
    const int64_t n = (int64_t)td.n;
    if (n <= 0) { return; }
    __gm__ int32_t *pp = reinterpret_cast<__gm__ int32_t *>(par);
    const int32_t mode = pp[0];
    int32_t nq = pp[1];
    if (nq <= 0) { nq = 1; }
    __gm__ float *xao = reinterpret_cast<__gm__ float *>(x);      // (n,2) interleaved
    __gm__ float *xsx = reinterpret_cast<__gm__ float *>(xs);      // SoA: x plane
    __gm__ float *xsy = xsx + n;                                   //      y plane

    // ---- UB layout (byte offsets, 64 B aligned) ----
    uint32_t cur = 0u;
    const uint32_t oRAW = cur; cur = ((cur + RAWFL * 4u) + 63u) & ~63u;
    const uint32_t oCX  = cur; cur = ((cur + LANE * 4u) + 63u) & ~63u;
    const uint32_t oCY  = cur; cur = ((cur + LANE * 4u) + 63u) & ~63u;
    const uint32_t oD2  = cur; cur = ((cur + LANE * 4u) + 63u) & ~63u;
    const uint32_t oTT  = cur; cur = ((cur + LANE * 4u) + 63u) & ~63u;
    const uint32_t oSEL = cur; cur = ((cur + LANE * 4u) + 63u) & ~63u;
    const uint32_t oIXS = cur; cur = ((cur + LANE * 4u) + 63u) & ~63u;
    const uint32_t oIX  = cur; cur = ((cur + LANE * 4u) + 63u) & ~63u;
    const uint32_t oMK  = cur; cur = ((cur + 320u) + 63u) & ~63u;
    const uint32_t ubEnd = cur;
    if (ubEnd > (188u * 1024u)) { return; }

    LocalTensor<float>    ra (TPosition::VECCALC, oRAW, (uint32_t)RAWFL);
    LocalTensor<float>    cx (TPosition::VECCALC, oCX,  (uint32_t)LANE);
    LocalTensor<float>    cy (TPosition::VECCALC, oCY,  (uint32_t)LANE);
    LocalTensor<float>    d2t(TPosition::VECCALC, oD2,  (uint32_t)LANE);
    LocalTensor<float>    tt (TPosition::VECCALC, oTT,  (uint32_t)LANE);
    LocalTensor<int32_t>  sel(TPosition::VECCALC, oSEL, (uint32_t)LANE);
    LocalTensor<int32_t>  ixs(TPosition::VECCALC, oIXS, (uint32_t)LANE);
    LocalTensor<uint32_t> ix (TPosition::VECCALC, oIX,  (uint32_t)LANE);
    LocalTensor<uint8_t>  mk (TPosition::VECCALC, oMK,  (uint32_t)320);

    GlobalTensor<float> gxa;
    gxa.SetGlobalBuffer(xao);
    GlobalTensor<float> gxs;
    gxs.SetGlobalBuffer(xsx);
    GlobalTensor<int32_t> gout;
    gout.SetGlobalBuffer(reinterpret_cast<__gm__ int32_t *>(out));

    // ---- prologue: one real 16 KB AoS DMA + a 64-point digest (identical in
    //      every mode, so it cancels in mode-vs-BASE differences) ----
    const uint32_t nf8 = (uint32_t)(((n * 2 < (int64_t)RAWFL ? (uint32_t)(n * 2) : RAWFL) + 7) & ~7);
    if (nf8 > 0u) {
        DataCopy(ra, gxa[0], nf8);
        SetFlag<HardEvent::MTE2_V>(0);
        WaitFlag<HardEvent::MTE2_V>(0);
    }
    PipeBarrier<PIPE_ALL>();
    uint32_t acc = 0u;
    for (uint32_t e = 0; e < 64u; ++e) {
        const float v0 = ra.GetValue(e * 64u);
        const float v1 = ra.GetValue(e * 64u + 1u);
        acc = acc * 31u + (uint32_t)(int32_t)(v0 * 1000.0f);
        acc = acc * 31u + (uint32_t)(int32_t)(v1 * 1000.0f);
    }
    // identity table for GatherMask + byte-offset table for Gather (AoS, D=2)
    for (uint32_t e = 0; e < LANE; ++e) {
        ixs.SetValue(e, (int32_t)e);
        ix.SetValue(e, (uint32_t)(e * 8u));
    }
    PipeBarrier<PIPE_ALL>();
    // prebuilt all-ones-ish mask (every 4th point) so mode 8 has a real mask
    for (uint32_t e = 0; e < (uint32_t)320; ++e) { mk.SetValue(e, (uint8_t)((e & 3u) ? 1u : 0u)); }
    Duplicate(cx, 1.0f, (uint32_t)LANE);
    Duplicate(cy, 2.0f, (uint32_t)LANE);
    PipeBarrier<PIPE_ALL>();

    const int64_t nb = (n + (int64_t)LANE - 1) / (int64_t)LANE;
    const float FARV = 1.0e30f;
    const float r2v  = 5.75e-3f;   // r=0.0758 on unit-square data => 1.8% hits
    uint32_t stamp = 0u;
    uint64_t selv = 0u;
    // in-kernel SYS_CNT rig (modes 10..13)
    uint64_t acc2 = 1469598103934665603ull;
    int32_t cycp = 0, cyc1p = 0, cyc100p = 0, resp = 0;

    if (mode == 1 || mode == 2) {
        // ---- I1/I2: AoS load + de-interleave via Gather, per (query, block) ----
        for (int32_t q = 0; q < nq; ++q) {
            const float y0 = xao[2 * (int64_t)q];
            const float y1 = xao[2 * (int64_t)q + 1];
            for (int64_t b = 0; b < nb; ++b) {
                const int64_t nbase = b * (int64_t)LANE;
                const int64_t valid = ((n - nbase) < (int64_t)LANE) ? (n - nbase) : (int64_t)LANE;
                const uint32_t nvu = (uint32_t)valid;
                const uint32_t al = (uint32_t)(((valid + 63) / 64) * 64);
                const uint32_t nf = (uint32_t)(((valid * 2) + 7) & ~((int64_t)7));
                DataCopy(ra, gxa[(uint32_t)(nbase * 2)], nf);
                SetFlag<HardEvent::MTE2_V>(0);
                WaitFlag<HardEvent::MTE2_V>(0);
                Duplicate(cx, FARV, (uint32_t)LANE);
                Duplicate(cy, FARV, (uint32_t)LANE);
                PipeBarrier<PIPE_V>();
                Gather(cx, ra, ix, 0u, nvu);
                Gather(cy, ra, ix, 4u, nvu);
                PipeBarrier<PIPE_V>();
                Adds(d2t, cx, -y0, al);
                Mul(d2t, d2t, d2t, al);
                Adds(tt, cy, -y1, al);
                Mul(tt, tt, tt, al);
                Add(d2t, d2t, tt, al);
                PipeBarrier<PIPE_V>();
                CompareScalar(mk, d2t, r2v, CMPMODE::LE, al);
                if (mode == 1) {
                    PipeBarrier<PIPE_V>();
                    sel = sel;   // keep the buffer alive in mode 2 as well
                    GatherMask(sel, ixs, mk.ReinterpretCast<uint32_t>(), true, nvu,
                               {1, 1, 0, 0}, selv);
                    PipeBarrier<PIPE_ALL>();
                    stamp += (uint32_t)selv + (uint32_t)sel.GetValue(0) + (uint32_t)sel.GetValue(512)
                     + (uint32_t)sel.GetValue(1024) + (uint32_t)sel.GetValue(2047);
                } else {
                    PipeBarrier<PIPE_ALL>();
                    stamp += 1u + (uint32_t)mk.GetValue(0) + (uint32_t)mk.GetValue(64)
                     + (uint32_t)mk.GetValue(160) + (uint32_t)mk.GetValue(300);
                }
            }
        }
    } else if (mode == 3 || mode == 4 || mode == 5 || mode == 6) {
        // ---- I3/I4/I5/I6: SoA load (2 planes), per (query, block) ----
        for (int32_t q = 0; q < nq; ++q) {
            const float y0 = xao[2 * (int64_t)q];
            const float y1 = xao[2 * (int64_t)q + 1];
            for (int64_t b = 0; b < nb; ++b) {
                const int64_t nbase = b * (int64_t)LANE;
                const int64_t valid = ((n - nbase) < (int64_t)LANE) ? (n - nbase) : (int64_t)LANE;
                const uint32_t nvu = (uint32_t)valid;
                const uint32_t al = (uint32_t)(((valid + 63) / 64) * 64);
                const uint32_t nf = (uint32_t)((valid + 7) & ~((int64_t)7));
                DataCopy(cx, gxs[(uint32_t)nbase], nf);
                DataCopy(cy, gxs[(uint32_t)(n + nbase)], nf);
                SetFlag<HardEvent::MTE2_V>(0);
                WaitFlag<HardEvent::MTE2_V>(0);
                PipeBarrier<PIPE_V>();
                Adds(d2t, cx, -y0, al);
                Mul(d2t, d2t, d2t, al);
                Adds(tt, cy, -y1, al);
                if (mode != 6) {
                    Mul(tt, tt, tt, al);
                    Add(d2t, d2t, tt, al);
                }
                PipeBarrier<PIPE_V>();
                if (mode == 5) {
                    PipeBarrier<PIPE_ALL>();
                    stamp += (uint32_t)(int32_t)d2t.GetValue(0) + (uint32_t)(int32_t)d2t.GetValue(512)
                     + (uint32_t)(int32_t)d2t.GetValue(1024)
                     + (uint32_t)(int32_t)d2t.GetValue(2047);
                } else if (mode == 6) {
                    PipeBarrier<PIPE_ALL>();
                    stamp += (uint32_t)(int32_t)tt.GetValue(0) + (uint32_t)(int32_t)tt.GetValue(512)
                     + (uint32_t)(int32_t)tt.GetValue(1024)
                     + (uint32_t)(int32_t)tt.GetValue(2047);
                } else {
                    CompareScalar(mk, d2t, r2v, CMPMODE::LE, al);
                    if (mode == 3) {
                        PipeBarrier<PIPE_V>();
                        GatherMask(sel, ixs, mk.ReinterpretCast<uint32_t>(), true, nvu,
                                   {1, 1, 0, 0}, selv);
                        PipeBarrier<PIPE_ALL>();
                        stamp += (uint32_t)selv + (uint32_t)sel.GetValue(0) + (uint32_t)sel.GetValue(512)
                     + (uint32_t)sel.GetValue(1024) + (uint32_t)sel.GetValue(2047);
                    } else {
                        PipeBarrier<PIPE_ALL>();
                        stamp += 1u + (uint32_t)mk.GetValue(0) + (uint32_t)mk.GetValue(64)
                     + (uint32_t)mk.GetValue(160) + (uint32_t)mk.GetValue(300);
                    }
                }
            }
        }
    } else if (mode == 7) {
        // ---- I7: same work as I3, but each block is loaded ONCE and reused
        //      over all nq queries (block-reuse nest = "ideal" ordering) ----
        for (int64_t b = 0; b < nb; ++b) {
            const int64_t nbase = b * (int64_t)LANE;
            const int64_t valid = ((n - nbase) < (int64_t)LANE) ? (n - nbase) : (int64_t)LANE;
            const uint32_t nvu = (uint32_t)valid;
            const uint32_t al = (uint32_t)(((valid + 63) / 64) * 64);
            const uint32_t nf = (uint32_t)((valid + 7) & ~((int64_t)7));
            DataCopy(cx, gxs[(uint32_t)nbase], nf);
            DataCopy(cy, gxs[(uint32_t)(n + nbase)], nf);
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
            PipeBarrier<PIPE_V>();
            for (int32_t q = 0; q < nq; ++q) {
                const float y0 = xao[2 * (int64_t)q];
                const float y1 = xao[2 * (int64_t)q + 1];
                Adds(d2t, cx, -y0, al);
                Mul(d2t, d2t, d2t, al);
                Adds(tt, cy, -y1, al);
                Mul(tt, tt, tt, al);
                Add(d2t, d2t, tt, al);
                PipeBarrier<PIPE_V>();
                CompareScalar(mk, d2t, r2v, CMPMODE::LE, al);
                PipeBarrier<PIPE_V>();
                GatherMask(sel, ixs, mk.ReinterpretCast<uint32_t>(), true, nvu,
                           {1, 1, 0, 0}, selv);
                PipeBarrier<PIPE_ALL>();
                stamp += (uint32_t)selv + (uint32_t)sel.GetValue(0) + (uint32_t)sel.GetValue(512)
                     + (uint32_t)sel.GetValue(1024) + (uint32_t)sel.GetValue(2047);
            }
        }
    } else if (mode == 8) {
        for (int32_t q = 0; q < nq; ++q) {
            for (int64_t b = 0; b < nb; ++b) {
                GatherMask(sel, ixs, mk.ReinterpretCast<uint32_t>(), true, (uint32_t)LANE,
                           {1, 1, 0, 0}, selv);
                PipeBarrier<PIPE_ALL>();
                stamp += (uint32_t)selv + (uint32_t)sel.GetValue(0) + (uint32_t)sel.GetValue(512)
                     + (uint32_t)sel.GetValue(1024) + (uint32_t)sel.GetValue(2047);
            }
        }
    } else if (mode == 9) {
        for (int32_t q = 0; q < nq; ++q) {
            for (int64_t b = 0; b < nb; ++b) {
                CompareScalar(mk, d2t, r2v, CMPMODE::LE, (uint32_t)LANE);
                PipeBarrier<PIPE_ALL>();
                stamp += 1u + (uint32_t)mk.GetValue(0) + (uint32_t)mk.GetValue(64)
                     + (uint32_t)mk.GetValue(160) + (uint32_t)mk.GetValue(300);
            }
        }
    } else if (mode >= 10 && mode <= 14) {
        // ---- in-kernel SYS_CNT rig: same launch, M=1 vs M=100 differencing ----
        // mode 10 = I1 with consumer, 11 = I1 WITHOUT consumer (DCE control),
        // mode 12 = I4 with consumer, 13 = I4 WITHOUT consumer.
        // core / (query, block) = (c100 - c1) / 99
#define I1_UNIT(qi, bi, CONS)                                                          \
        {                                                                              \
            const int64_t b_ = (bi) % nb;                                              \
            const int64_t nbase_ = b_ * (int64_t)LANE;                                 \
            const int64_t valid_ = ((n - nbase_) < (int64_t)LANE) ? (n - nbase_)       \
                                                                  : (int64_t)LANE;     \
            const uint32_t nvu_ = (uint32_t)valid_;                                     \
            const uint32_t al_ = (uint32_t)(((valid_ + 63) / 64) * 64);                 \
            const uint32_t nf_ = (uint32_t)((((valid_) * 2) + 7) & ~((int64_t)7));      \
            const float y0_ = xao[2 * (int64_t)(qi)];                                   \
            const float y1_ = xao[2 * (int64_t)(qi) + 1];                               \
            DataCopy(ra, gxa[(uint32_t)(nbase_ * 2)], nf_);                             \
            SetFlag<HardEvent::MTE2_V>(0);                                              \
            WaitFlag<HardEvent::MTE2_V>(0);                                             \
            Duplicate(cx, FARV, (uint32_t)LANE);                                        \
            Duplicate(cy, FARV, (uint32_t)LANE);                                        \
            PipeBarrier<PIPE_V>();                                                      \
            Gather(cx, ra, ix, 0u, nvu_);                                               \
            Gather(cy, ra, ix, 4u, nvu_);                                               \
            PipeBarrier<PIPE_V>();                                                      \
            Adds(d2t, cx, -y0_, al_);                                                   \
            Mul(d2t, d2t, d2t, al_);                                                    \
            Adds(tt, cy, -y1_, al_);                                                    \
            Mul(tt, tt, tt, al_);                                                       \
            Add(d2t, d2t, tt, al_);                                                     \
            PipeBarrier<PIPE_V>();                                                      \
            CompareScalar(mk, d2t, r2v, CMPMODE::LE, al_);                              \
            PipeBarrier<PIPE_V>();                                                      \
            GatherMask(sel, ixs, mk.ReinterpretCast<uint32_t>(), true, nvu_,            \
                       {1, 1, 0, 0}, selv);                                             \
            PipeBarrier<PIPE_ALL>();                                                    \
            if (CONS) {                                                                 \
                acc2 = acc2 * 31u + (uint64_t)selv + (uint64_t)sel.GetValue(0)           \
                       + (uint64_t)sel.GetValue(512) + (uint64_t)sel.GetValue(1024)      \
                       + (uint64_t)sel.GetValue(2047);                                  \
            } else {                                                                    \
                acc2 += (uint64_t)selv;                                                 \
            }                                                                           \
        }
#define I4_UNIT(qi, bi, CONS)                                                          \
        {                                                                              \
            const int64_t b_ = (bi) % nb;                                              \
            const int64_t nbase_ = b_ * (int64_t)LANE;                                 \
            const int64_t valid_ = ((n - nbase_) < (int64_t)LANE) ? (n - nbase_)       \
                                                                  : (int64_t)LANE;     \
            const uint32_t al_ = (uint32_t)(((valid_ + 63) / 64) * 64);                 \
            const uint32_t nf_ = (uint32_t)(((valid_) + 7) & ~((int64_t)7));            \
            const float y0_ = xao[2 * (int64_t)(qi)];                                   \
            const float y1_ = xao[2 * (int64_t)(qi) + 1];                               \
            DataCopy(cx, gxs[(uint32_t)nbase_], nf_);                                   \
            DataCopy(cy, gxs[(uint32_t)(n + nbase_)], nf_);                             \
            SetFlag<HardEvent::MTE2_V>(0);                                              \
            WaitFlag<HardEvent::MTE2_V>(0);                                             \
            PipeBarrier<PIPE_V>();                                                      \
            Adds(d2t, cx, -y0_, al_);                                                   \
            Mul(d2t, d2t, d2t, al_);                                                    \
            Adds(tt, cy, -y1_, al_);                                                    \
            Mul(tt, tt, tt, al_);                                                       \
            Add(d2t, d2t, tt, al_);                                                     \
            PipeBarrier<PIPE_V>();                                                      \
            CompareScalar(mk, d2t, r2v, CMPMODE::LE, al_);                              \
            PipeBarrier<PIPE_ALL>();                                                    \
            if (CONS) {                                                                 \
                acc2 = acc2 * 31u + (uint64_t)mk.GetValue(0) + (uint64_t)mk.GetValue(64)  \
                       + (uint64_t)mk.GetValue(160)                                     \
                       + (uint64_t)(uint32_t)(int32_t)d2t.GetValue(1024)                 \
                       + (uint64_t)(uint32_t)(int32_t)d2t.GetValue(2047);                \
            } else {                                                                    \
                acc2 += 1u;                                                             \
            }                                                                           \
        }
        int64_t r0 = GetSystemCycle();
        int64_t ldummy = 0;
        for (int32_t z = 0; z < 1000; ++z) { ldummy += (int64_t)z; }
        int64_t r1 = GetSystemCycle();
        int64_t a0 = 0, a1 = 0, a2 = 0;
        if (mode == 10) {
            a0 = GetSystemCycle(); I1_UNIT(0, 0, 1); a1 = GetSystemCycle();
            for (int32_t i = 0; i < 100; ++i) { I1_UNIT((i & 63), i, 1); }
            a2 = GetSystemCycle();
        } else if (mode == 11) {
            a0 = GetSystemCycle(); I1_UNIT(0, 0, 0); a1 = GetSystemCycle();
            for (int32_t i = 0; i < 100; ++i) { I1_UNIT((i & 63), i, 0); }
            a2 = GetSystemCycle();
        } else if (mode == 12) {
            a0 = GetSystemCycle(); I4_UNIT(0, 0, 1); a1 = GetSystemCycle();
            for (int32_t i = 0; i < 100; ++i) { I4_UNIT((i & 63), i, 1); }
            a2 = GetSystemCycle();
        } else if (mode == 13) {
            a0 = GetSystemCycle(); I4_UNIT(0, 0, 0); a1 = GetSystemCycle();
            for (int32_t i = 0; i < 100; ++i) { I4_UNIT((i & 63), i, 0); }
            a2 = GetSystemCycle();
        } else {
            // mode 14: TICK CLOCK CALIBRATION.  nq = how many I1 units to run;
            // out[10] = tick delta of the first unit, out[11] = tick delta of all nq.
            a0 = GetSystemCycle(); I1_UNIT(0, 0, 1); a1 = GetSystemCycle();
            for (int32_t i = 0; i < nq; ++i) { I1_UNIT((i & 63), i, 1); }
            a2 = GetSystemCycle();
        }
        const int64_t c1v = a1 - a0;
        const int64_t c100v = a2 - a1;
        const int32_t mdiv = (mode == 14) ? ((nq > 1) ? (nq - 1) : 1) : 99;
        stamp = (uint32_t)((uint32_t)(c1v) ^ (uint32_t)(c100v));
        cycp = (int32_t)((c100v - c1v) / (int64_t)mdiv);
        cyc1p = (int32_t)c1v;
        cyc100p = (int32_t)c100v;
        resp = (int32_t)(r1 - r0);
        acc2 ^= (uint64_t)ldummy;
    }

    gout.SetValue(0, (int32_t)acc);
    gout.SetValue(1, (int32_t)n);
    gout.SetValue(2, (int32_t)mode);
    gout.SetValue(3, (int32_t)nb);
    gout.SetValue(4, (int32_t)nq);
    gout.SetValue(5, 0);
    gout.SetValue(6, 0);
    gout.SetValue(7, 0);
    gout.SetValue(8, (int32_t)stamp);
    gout.SetValue(9, cycp);
    gout.SetValue(10, cyc1p);
    gout.SetValue(11, cyc100p);
    gout.SetValue(12, resp);
}

}  // namespace

extern "C" __global__ __aicore__ void idx_rig(GM_ADDR x, GM_ADDR xs, GM_ADDR par,
                                             GM_ADDR out, GM_ADDR workspace,
                                             GM_ADDR tiling)
{
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
    (void)workspace;
    REGISTER_TILING_DEFAULT(IdxRigTiling);
    GET_TILING_DATA_WITH_STRUCT(IdxRigTiling, td, tiling);
    IdxRigBody(td, x, xs, par, out);
}
