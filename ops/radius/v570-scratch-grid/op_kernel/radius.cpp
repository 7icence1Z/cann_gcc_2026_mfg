/*
 * v570-scratch-grid — Radius, from-scratch implementation.
 *
 * FAMILY: block / tile grid. The (query x point) plane is tiled:
 *   - x is streamed into UB in tiles of `tile` points and de-interleaved into D planes;
 *   - a query tile of <= QMAX queries is de-interleaved once as well;
 *   - the inner work unit is a CHUNK of 512 (or 256) points evaluated with
 *     D Adds + D Mul + (D-1) Add + CompareScalar;
 *   - the surviving lane ids are then read out of the compare mask ONE 32-bit
 *     MASK WORD AT A TIME and appended straight to GM with scalar 8 B stores.
 *
 * Why the mask is decoded by hand instead of by GatherMask: on CANN 9.2.1 the
 * only compacting primitive (GatherMask) leaves three things undocumented --
 * whether the pattern tensor is per-element or per-32B-block, what `reduceMode`
 * really means, and what the `mask` argument counts. Our own research file
 * lists all three as "no official sample, needs a probe"
 * (docs/research/vector_api.md §6 items 1-2). A probe needs a judge run, which
 * this package does not have, so the engine instead *measures the convention at
 * run time* (`CalibrateMask`, once per core, ~6 instructions) and then decodes
 * the mask itself. Cost of that decision: ~16 scalar UB reads per 512 points
 * (~0.09 ns/point), i.e. cheap insurance against a silent Wrong Answer.
 *
 * No per-core index-table rebuild, no DMA on the write end, no workspace, no
 * per-core unconditional scalar loop except the one-shot table + calibration.
 * See NOTES.md §2 for why those deletions are the whole point of the rewrite.
 *
 * Order is free: mask words are consumed in ascending lane order, tiles ascend,
 * and a multi-batch pass is the list order itself (B, then A, then C).
 */
#include "kernel_operator.h"
#include "radius_tiling.h"

using namespace AscendC;

namespace {

constexpr uint32_t LMAX  = 512;  // max vector lanes per chunk (buffer sizing)
constexpr uint32_t QMAX  = 256;  // max queries resident per pass
constexpr uint32_t ALIGN = 512;  // every UB slab starts on a 512 B boundary

__aicore__ inline uint32_t Up(uint32_t v, uint32_t a)
{
    return (v + a - 1u) / a * a;
}

template <int DD, bool HF>
class RadiusEngine {
public:
    __aicore__ inline void Init(GM_ADDR x, GM_ADDR y, GM_ADDR ptrx, GM_ADDR ptry,
                                GM_ADDR out, const RadiusTilingData *td);
    __aicore__ inline void Run();

private:
    // ---- GM views ----
    GlobalTensor<float> xgt_, ygt_;
    GlobalTensor<half>  xgh_, ygh_;
    __gm__ int64_t *pxg_;
    __gm__ int64_t *pyg_;
    __gm__ int64_t *og_;

    // ---- UB slabs ----
    LocalTensor<half>    xh_;             // fp16 staging of the point tile
    LocalTensor<float>   xr_;             // fp32 interleaved point tile
    LocalTensor<float>   p0_, p1_, p2_;   // de-interleaved point planes
    LocalTensor<half>    yh_;             // fp16 staging of the query tile
    LocalTensor<float>   yr_;             // fp32 interleaved query tile
    LocalTensor<float>   q0_, q1_, q2_;   // de-interleaved query planes
    LocalTensor<int32_t> tabi_;           // de-interleave byte offsets j*DD*4
    LocalTensor<float>   d2_, ta_, tb_;
    LocalTensor<uint8_t> msk_;            // compare mask, one shot per chunk
    LocalTensor<uint32_t> cnt_, lim_, cst_, xbs_, xes_;

    // ---- shape / attrs ----
    RadiusTilingData td_;
    uint32_t n_, m_, d_, k_, bx_, by_, chunk_, tile_, pad_;
    bool ign_, multi_;
    float r2_;
    uint64_t e2_;            // row stride of `out` = m * k
    uint32_t qbase_, gqi_;   // first global query of the pass, current query
    uint32_t tLo_, tHi_;     // global point range of the resident tile
    uint32_t bid_, bnum_, q0r_, q1r_, bCur_;
    uint32_t fmt_;           // mask convention, measured once: 0=bit LSB, 1=bit MSB, 2=byte
    float y0_, y1_, y2_;

    __aicore__ inline void BuildTables();
    __aicore__ inline void CalibrateMask();
    __aicore__ inline void LoadTile();
    __aicore__ inline void LoadQueries(uint32_t gq0, uint32_t nb);
    __aicore__ inline void ReadY(uint32_t u);
    __aicore__ inline void ComputeD2(uint32_t off);
    __aicore__ inline uint32_t ScanRange(uint32_t lo, uint32_t hi, uint32_t lim,
                                         bool countOnly, uint32_t cur);
    __aicore__ inline void PutSlot(uint32_t i, uint32_t j, uint32_t slot);
    __aicore__ inline void ResolveWindows(uint32_t nb);
    __aicore__ inline void FinishSlots(uint32_t nb);
    __aicore__ inline void CountWin(uint32_t nb);
    __aicore__ inline void RunSingle(uint32_t nb);
    __aicore__ inline void RunMulti(uint32_t nb);
    // WHICH: 0 = batch window, 1 = [0,xb), 2 = [xbe,n), 3 = [0,n)
    template <int WHICH>
    __aicore__ inline void PassWrite(uint32_t nb);
};

/* ================================================================== */
template <int DD, bool HF>
__aicore__ inline void RadiusEngine<DD, HF>::Init(GM_ADDR x, GM_ADDR y, GM_ADDR ptrx,
                                                  GM_ADDR ptry, GM_ADDR out,
                                                  const RadiusTilingData *td)
{
    td_ = *td;
    n_ = td_.n;
    m_ = td_.m;
    d_ = td_.d;
    k_ = td_.k;
    bx_ = td_.bx;
    by_ = td_.by;
    ign_ = (td_.ignoreSame != 0u);
    r2_ = td_.r2;
    chunk_ = td_.chunk;
    if (chunk_ == 0u || chunk_ > LMAX) {
        chunk_ = LMAX;
    }
    tile_ = td_.tile;
    if (tile_ == 0u || tile_ > n_) {
        tile_ = n_;
    }
    if (tile_ == 0u) {
        tile_ = 1u;
    }
    pad_ = Up(tile_, LMAX);
    e2_ = (uint64_t)m_ * (uint64_t)k_;
    multi_ = (bx_ > 1u);
    bCur_ = 0u;
    qbase_ = 0u;
    gqi_ = 0u;
    y0_ = 0.0f;
    y1_ = 0.0f;
    y2_ = 0.0f;
    fmt_ = 0u;   // replaced by the measured convention in CalibrateMask()

    xgt_.SetGlobalBuffer((__gm__ float *)x, (uint64_t)n_ * (uint64_t)d_);
    ygt_.SetGlobalBuffer((__gm__ float *)y, (uint64_t)m_ * (uint64_t)d_);
    if (HF) {
        xgh_.SetGlobalBuffer((__gm__ half *)x, (uint64_t)n_ * (uint64_t)d_);
        ygh_.SetGlobalBuffer((__gm__ half *)y, (uint64_t)m_ * (uint64_t)d_);
    }
    pxg_ = (__gm__ int64_t *)ptrx;
    pyg_ = (__gm__ int64_t *)ptry;
    og_ = (__gm__ int64_t *)out;

    // ---- UB budget: D=3 => tile <= 2048, D=2 => tile <= 4096, so any path
    //      stays under ~100 KB; every slab is 512 B aligned on purpose. ----
    uint32_t off = 0u;
    if (HF) {
        xh_ = LocalTensor<half>(TPosition::VECCALC, off, pad_ * (uint32_t)DD);
        off += Up(pad_ * (uint32_t)DD * 2u, ALIGN);
    }
    xr_ = LocalTensor<float>(TPosition::VECCALC, off, pad_ * (uint32_t)DD);
    off += Up(pad_ * (uint32_t)DD * 4u, ALIGN);
    p0_ = LocalTensor<float>(TPosition::VECCALC, off, pad_);
    off += Up(pad_ * 4u, ALIGN);
    p1_ = LocalTensor<float>(TPosition::VECCALC, off, pad_);
    off += Up(pad_ * 4u, ALIGN);
    if (DD == 3) {
        p2_ = LocalTensor<float>(TPosition::VECCALC, off, pad_);
        off += Up(pad_ * 4u, ALIGN);
    }
    if (HF) {
        yh_ = LocalTensor<half>(TPosition::VECCALC, off, LMAX * (uint32_t)DD);
        off += Up(LMAX * (uint32_t)DD * 2u, ALIGN);
    }
    yr_ = LocalTensor<float>(TPosition::VECCALC, off, LMAX * (uint32_t)DD);
    off += Up(LMAX * (uint32_t)DD * 4u, ALIGN);
    q0_ = LocalTensor<float>(TPosition::VECCALC, off, LMAX);
    off += Up(LMAX * 4u, ALIGN);
    q1_ = LocalTensor<float>(TPosition::VECCALC, off, LMAX);
    off += Up(LMAX * 4u, ALIGN);
    if (DD == 3) {
        q2_ = LocalTensor<float>(TPosition::VECCALC, off, LMAX);
        off += Up(LMAX * 4u, ALIGN);
    }
    tabi_ = LocalTensor<int32_t>(TPosition::VECCALC, off, LMAX);
    off += Up(LMAX * 4u, ALIGN);
    ta_ = LocalTensor<float>(TPosition::VECCALC, off, LMAX);
    off += Up(LMAX * 4u, ALIGN);
    tb_ = LocalTensor<float>(TPosition::VECCALC, off, LMAX);
    off += Up(LMAX * 4u, ALIGN);
    d2_ = LocalTensor<float>(TPosition::VECCALC, off, LMAX);
    off += Up(LMAX * 4u, ALIGN);
    // LMAX *bytes*, not LMAX/8: if the measured convention turns out to be one
    // byte per lane instead of one bit, the slab still has room for the whole
    // chunk and CalibrateMask needs no re-layout.
    msk_ = LocalTensor<uint8_t>(TPosition::VECCALC, off, LMAX);
    off += Up(LMAX, ALIGN);
    cnt_ = LocalTensor<uint32_t>(TPosition::VECCALC, off, QMAX);
    off += Up(QMAX * 4u, ALIGN);
    lim_ = LocalTensor<uint32_t>(TPosition::VECCALC, off, QMAX);
    off += Up(QMAX * 4u, ALIGN);
    cst_ = LocalTensor<uint32_t>(TPosition::VECCALC, off, QMAX);
    off += Up(QMAX * 4u, ALIGN);
    xbs_ = LocalTensor<uint32_t>(TPosition::VECCALC, off, QMAX);
    off += Up(QMAX * 4u, ALIGN);
    xes_ = LocalTensor<uint32_t>(TPosition::VECCALC, off, QMAX);
    off += Up(QMAX * 4u, ALIGN);
    (void)off;
}

/* ------------------------------------------------------------------ */
/* Tables are built ONCE per core and never rebuilt inside a tile loop. */
/* ------------------------------------------------------------------ */
template <int DD, bool HF>
__aicore__ inline void RadiusEngine<DD, HF>::BuildTables()
{
#ifdef RADIUS_TABLE_SCALAR
    for (uint32_t j = 0u; j < LMAX; ++j) {
        tabi_.SetValue(j, (int32_t)(j * (uint32_t)DD * 4u));
    }
#else
    /* v372 (best shot in project history, 8/8 Pass) already executed
       ArithProgression on the real machine; it removes LMAX scalar SetValue
       calls per core. Fallback: compile with -DRADIUS_TABLE_SCALAR. */
    ArithProgression<int32_t>(tabi_, (int32_t)0, (int32_t)((uint32_t)DD * 4u), (int32_t)LMAX);
#endif
    CalibrateMask();
}

/* ------------------------------------------------------------------ */
/* Measure the compare-mask convention instead of assuming it.          */
/*                                                                     */
/* Lanes 0 and 1 are set to a value that passes, everything else fails, */
/* so exactly two mask elements must be set. The first 32-bit word then */
/* identifies the convention:                                          */
/*   bit-packed, lane 0 = bit 0   -> 0x00000003                         */
/*   bit-packed, lane 0 = bit 31  -> 0xC0000000                         */
/*   one byte per lane            -> 0x00000101 (reads as 1,1,0,0 B)    */
/* Anything else falls back to the documented bit/LSB convention and is */
/* recorded as such in NOTES.md §4.3 -- the engine never guesses silently. */
/* ------------------------------------------------------------------ */
template <int DD, bool HF>
__aicore__ inline void RadiusEngine<DD, HF>::CalibrateMask()
{
    Duplicate(d2_, 0.0f, (int32_t)chunk_);
    SetFlag<HardEvent::V_S>(0);
    WaitFlag<HardEvent::V_S>(0);
    d2_.SetValue(0u, 9.0f);
    if (chunk_ > 1u) {
        d2_.SetValue(1u, 9.0f);
    }
    SetFlag<HardEvent::S_V>(0);
    WaitFlag<HardEvent::S_V>(0);
    CompareScalar(msk_, d2_, 5.0f, CMPMODE::GE, chunk_);
    SetFlag<HardEvent::V_S>(0);
    WaitFlag<HardEvent::V_S>(0);
    uint32_t w0 = msk_.ReinterpretCast<uint32_t>().GetValue(0u);
    if (w0 == 0x00000003u) {
        fmt_ = 0u;
    } else if (w0 == 0xC0000000u) {
        fmt_ = 1u;
    } else if (((w0 & 0x000000FFu) == 0x00000001u) && ((w0 & 0x0000FF00u) == 0x00000100u)) {
        fmt_ = 2u;
    } else {
        fmt_ = 0u;
    }
}

/* ------------------------------------------------------------------ */
template <int DD, bool HF>
__aicore__ inline void RadiusEngine<DD, HF>::LoadTile()
{
    uint32_t cnt = tHi_ - tLo_;
    uint32_t els = cnt * (uint32_t)DD;
    // the previous tile's Gather/Cast must have finished reading xh_/xr_ before
    // the next DMA overwrites them
    SetFlag<HardEvent::V_MTE2>(0);
    WaitFlag<HardEvent::V_MTE2>(0);
    if (HF) {
        DataCopyPad(xh_, xgh_[(uint64_t)tLo_ * (uint32_t)DD],
                    DataCopyExtParams{1, els * 2u, 0u, 0u, 0u},
                    DataCopyPadExtParams<half>{false, 0, 0, (half)0});
        SetFlag<HardEvent::MTE2_V>(0);
        WaitFlag<HardEvent::MTE2_V>(0);
        Cast(xr_, xh_, RoundMode::CAST_NONE, (int32_t)els);
    } else {
        DataCopyPad(xr_, xgt_[(uint64_t)tLo_ * (uint32_t)DD],
                    DataCopyExtParams{1, els * 4u, 0u, 0u, 0u},
                    DataCopyPadExtParams<float>{false, 0, 0, 0.0f});
        SetFlag<HardEvent::MTE2_V>(0);
        WaitFlag<HardEvent::MTE2_V>(0);
    }
    LocalTensor<uint32_t> tabu = tabi_.ReinterpretCast<uint32_t>();
    for (uint32_t g = 0u; g < cnt; g += LMAX) {
        uint32_t base = g * (uint32_t)DD * 4u;
        Gather(p0_[g], xr_, tabu, base + 0u, LMAX);
        Gather(p1_[g], xr_, tabu, base + 4u, LMAX);
        if (DD == 3) {
            Gather(p2_[g], xr_, tabu, base + 8u, LMAX);
        }
    }
}

template <int DD, bool HF>
__aicore__ inline void RadiusEngine<DD, HF>::LoadQueries(uint32_t gq0, uint32_t nb)
{
    uint32_t els = nb * (uint32_t)DD;
    SetFlag<HardEvent::V_MTE2>(0);
    WaitFlag<HardEvent::V_MTE2>(0);
    if (HF) {
        DataCopyPad(yh_, ygh_[(uint64_t)gq0 * (uint32_t)DD],
                    DataCopyExtParams{1, els * 2u, 0u, 0u, 0u},
                    DataCopyPadExtParams<half>{false, 0, 0, (half)0});
        SetFlag<HardEvent::MTE2_V>(0);
        WaitFlag<HardEvent::MTE2_V>(0);
        Cast(yr_, yh_, RoundMode::CAST_NONE, (int32_t)els);
    } else {
        DataCopyPad(yr_, ygt_[(uint64_t)gq0 * (uint32_t)DD],
                    DataCopyExtParams{1, els * 4u, 0u, 0u, 0u},
                    DataCopyPadExtParams<float>{false, 0, 0, 0.0f});
        SetFlag<HardEvent::MTE2_V>(0);
        WaitFlag<HardEvent::MTE2_V>(0);
    }
    LocalTensor<uint32_t> tabu = tabi_.ReinterpretCast<uint32_t>();
    (void)els;
    Gather(q0_, yr_, tabu, 0u, LMAX);
    Gather(q1_, yr_, tabu, 4u, LMAX);
    if (DD == 3) {
        Gather(q2_, yr_, tabu, 8u, LMAX);
    }
    // the per-query coordinates are read by the scalar unit; order V before S once
    SetFlag<HardEvent::V_S>(0);
    WaitFlag<HardEvent::V_S>(0);
}

template <int DD, bool HF>
__aicore__ inline void RadiusEngine<DD, HF>::ReadY(uint32_t u)
{
    y0_ = q0_.GetValue(u);
    y1_ = q1_.GetValue(u);
    if (DD == 3) {
        y2_ = q2_.GetValue(u);
    }
}

template <int DD, bool HF>
__aicore__ inline void RadiusEngine<DD, HF>::ComputeD2(uint32_t off)
{
    Adds(ta_, p0_[off], -y0_, chunk_);
    Mul(ta_, ta_, ta_, chunk_);
    Adds(tb_, p1_[off], -y1_, chunk_);
    Mul(tb_, tb_, tb_, chunk_);
    Add(d2_, ta_, tb_, chunk_);
    if (DD == 3) {
        Adds(ta_, p2_[off], -y2_, chunk_);
        Mul(ta_, ta_, ta_, chunk_);
        Add(d2_, d2_, ta_, chunk_);
    }
}

/* ------------------------------------------------------------------ */
/* Core kernel: scan [lo,hi) of the resident tile for query gqi_.       */
/* countOnly = true  -> return hit count (capped at lim)               */
/* countOnly = false -> append hits to the output slots, return new cur */
/* ------------------------------------------------------------------ */
template <int DD, bool HF>
__aicore__ inline uint32_t RadiusEngine<DD, HF>::ScanRange(uint32_t lo, uint32_t hi,
                                                           uint32_t lim, bool countOnly,
                                                           uint32_t cur)
{
    uint32_t a = (lo > tLo_) ? lo : tLo_;
    uint32_t b = (hi < tHi_) ? hi : tHi_;
    if (a >= b) {
        return cur;
    }
    uint32_t alo = a - tLo_;
    uint32_t bhi = b - tLo_;
    uint32_t start = alo / chunk_ * chunk_;
    // how many lanes one 32-bit mask word stands for, per measured convention
    uint32_t per = (fmt_ == 2u) ? 4u : 32u;
    uint32_t nw = (chunk_ + per - 1u) / per;
    LocalTensor<uint32_t> mw = msk_.ReinterpretCast<uint32_t>();
    for (uint32_t off = start; off < bhi; off += chunk_) {
        if (cur >= lim) {
            return cur;
        }
        ComputeD2(off);
        CompareScalar(msk_, d2_, r2_, CMPMODE::LE, chunk_);
        // the mask is written by the vector pipe and is about to be read by the
        // scalar unit -- this is the one place that needs an explicit V->S order
        SetFlag<HardEvent::V_S>(0);
        WaitFlag<HardEvent::V_S>(0);
        uint32_t gb = tLo_ + off;
        bool full = (gb >= a) && ((gb + chunk_) <= b);
        // counting only ever runs on chunks wholly inside [a,b): padding lanes
        // of the last tile can hold stale compare results, and this is the only
        // place they could leak into the answer.
        bool counting = countOnly && full && !ign_;
        for (uint32_t w = 0u; w < nw; ++w) {
            uint32_t bits = mw.GetValue(w);
            uint32_t lane0 = w * per;
            if (counting) {
                if (fmt_ == 2u) {
                    for (uint32_t q = 0u; q < 4u; ++q) {
                        if (((bits >> (q * 8u)) & 0xFFu) != 0u) {
                            ++cur;
                        }
                    }
                } else {
                    cur += (uint32_t)__builtin_popcount(bits);
                }
                if (cur >= lim) {
                    return lim;
                }
                continue;
            }
            if (bits == 0u) {
                continue;
            }
            if (fmt_ == 2u) {
                for (uint32_t q = 0u; q < 4u; ++q) {
                    if (((bits >> (q * 8u)) & 0xFFu) == 0u) {
                        continue;
                    }
                    uint32_t j = gb + lane0 + q;
                    if (j >= tHi_) {
                        break;
                    }
                    if ((!full) && ((j < a) || (j >= b))) {
                        continue;
                    }
                    if (ign_ && (j == gqi_)) {
                        continue;
                    }
                    if (cur >= lim) {
                        return cur;
                    }
                    if (!countOnly) {
                        PutSlot(gqi_, j, cur);
                    }
                    ++cur;
                }
                continue;
            }
            while (bits != 0u) {
                uint32_t bit;
                if (fmt_ == 1u) {
                    bit = 31u - (uint32_t)__builtin_clz(bits);
                    bits &= ~(1u << bit);
                } else {
                    bit = (uint32_t)__builtin_ctz(bits);
                    bits &= (bits - 1u);
                }
                uint32_t j = gb + lane0 + bit;
                if (j >= tHi_) {
                    break;          // padding lanes of the last tile
                }
                if ((!full) && ((j < a) || (j >= b))) {
                    continue;
                }
                if (ign_ && (j == gqi_)) {
                    continue;
                }
                if (cur >= lim) {
                    return cur;
                }
                if (!countOnly) {
                    PutSlot(gqi_, j, cur);
                }
                ++cur;
            }
        }
    }
    return cur;
}

template <int DD, bool HF>
__aicore__ inline void RadiusEngine<DD, HF>::PutSlot(uint32_t i, uint32_t j, uint32_t slot)
{
    uint64_t base = (uint64_t)i * (uint64_t)k_ + (uint64_t)slot;
    og_[base] = (int64_t)i;
    og_[e2_ + base] = (int64_t)j;
}

/* ------------------------------------------------------------------ */
/* batch resolution: b = max{b : py[b] <= i}, monotone, cached          */
/* ------------------------------------------------------------------ */
template <int DD, bool HF>
__aicore__ inline void RadiusEngine<DD, HF>::ResolveWindows(uint32_t nb)
{
    for (uint32_t u = 0u; u < nb; ++u) {
        uint32_t gq = qbase_ + u;
        while ((bCur_ + 1u < by_) && (pyg_[bCur_ + 1u] <= (int64_t)gq)) {
            ++bCur_;
        }
        uint32_t xb = 0u;
        uint32_t xe = n_;
        if ((bx_ > 1u) && (bCur_ < bx_)) {
            int64_t s = pxg_[bCur_];
            int64_t e = pxg_[bCur_ + 1u];
            if (s < 0) {
                s = 0;
            }
            if (s > (int64_t)n_) {
                s = (int64_t)n_;
            }
            if (e < s) {
                e = s;
            }
            if (e > (int64_t)n_) {
                e = (int64_t)n_;
            }
            xb = (uint32_t)s;
            xe = (uint32_t)e;
        }
        xbs_.SetValue(u, xb);
        xes_.SetValue(u, xe);
    }
}

template <int DD, bool HF>
__aicore__ inline void RadiusEngine<DD, HF>::FinishSlots(uint32_t nb)
{
    for (uint32_t u = 0u; u < nb; ++u) {
        uint32_t i = qbase_ + u;
        uint32_t cur = cnt_.GetValue(u);
        for (uint32_t s = cur; s < k_; ++s) {
            uint64_t base = (uint64_t)i * (uint64_t)k_ + (uint64_t)s;
            og_[base] = (int64_t)(-1);
            og_[e2_ + base] = (int64_t)(-1);
        }
    }
}

/* ------------------------------------------------------------------ */
/* single-batch / bx<=1: one pass, stop at k                           */
/* ------------------------------------------------------------------ */
template <int DD, bool HF>
__aicore__ inline void RadiusEngine<DD, HF>::RunSingle(uint32_t nb)
{
    for (uint32_t u = 0u; u < nb; ++u) {
        cnt_.SetValue(u, 0u);
    }
    for (uint32_t tl = 0u; tl < n_; tl += tile_) {
        tLo_ = tl;
        tHi_ = tl + tile_;
        if (tHi_ > n_) {
            tHi_ = n_;
        }
        LoadTile();
        for (uint32_t u = 0u; u < nb; ++u) {
            uint32_t cur = cnt_.GetValue(u);
            if (cur >= k_) {
                continue;
            }
            gqi_ = qbase_ + u;
            ReadY(u);
            cur = ScanRange(0u, n_, k_, false, cur);
            cnt_.SetValue(u, cur);
        }
    }
    FinishSlots(nb);
}

/* ------------------------------------------------------------------ */
/* one write pass over a per-query range selected by WHICH             */
/* ------------------------------------------------------------------ */
template <int DD, bool HF>
template <int WHICH>
__aicore__ inline void RadiusEngine<DD, HF>::PassWrite(uint32_t nb)
{
    for (uint32_t tl = 0u; tl < n_; tl += tile_) {
        tLo_ = tl;
        tHi_ = tl + tile_;
        if (tHi_ > n_) {
            tHi_ = n_;
        }
        LoadTile();
        for (uint32_t u = 0u; u < nb; ++u) {
            uint32_t lim = lim_.GetValue(u);
            uint32_t cur = cnt_.GetValue(u);
            if (cur >= lim) {
                continue;
            }
            uint32_t lo;
            uint32_t hi;
            if (WHICH == 3) {
                lo = 0u;
                hi = n_;
            } else if (WHICH == 0) {
                lo = xbs_.GetValue(u);
                hi = xes_.GetValue(u);
            } else if (WHICH == 1) {
                lo = 0u;
                hi = xbs_.GetValue(u);
            } else {
                lo = xes_.GetValue(u);
                hi = n_;
            }
            if (lo >= hi) {
                continue;
            }
            if ((hi <= tLo_) || (lo >= tHi_)) {
                continue;
            }
            gqi_ = qbase_ + u;
            ReadY(u);
            cur = ScanRange(lo, hi, lim, false, cur);
            cnt_.SetValue(u, cur);
        }
    }
}

/* ------------------------------------------------------------------ */
template <int DD, bool HF>
__aicore__ inline void RadiusEngine<DD, HF>::CountWin(uint32_t nb)
{
    for (uint32_t u = 0u; u < nb; ++u) {
        cst_.SetValue(u, 0u);
    }
    for (uint32_t tl = 0u; tl < n_; tl += tile_) {
        tLo_ = tl;
        tHi_ = tl + tile_;
        if (tHi_ > n_) {
            tHi_ = n_;
        }
        LoadTile();
        for (uint32_t u = 0u; u < nb; ++u) {
            uint32_t c = cst_.GetValue(u);
            if (c >= k_) {
                continue;
            }
            uint32_t lo = xbs_.GetValue(u);
            uint32_t hi = xes_.GetValue(u);
            if (lo >= hi) {
                continue;
            }
            if ((hi <= tLo_) || (lo >= tHi_)) {
                continue;
            }
            gqi_ = qbase_ + u;
            ReadY(u);
            c = ScanRange(lo, hi, k_, true, c);
            cst_.SetValue(u, c);
        }
    }
    for (uint32_t u = 0u; u < nb; ++u) {
        uint32_t c = cst_.GetValue(u);
        if (c > k_) {
            c = k_;
        }
        lim_.SetValue(u, c);
    }
}

/* ------------------------------------------------------------------ */
template <int DD, bool HF>
__aicore__ inline void RadiusEngine<DD, HF>::RunMulti(uint32_t nb)
{
    ResolveWindows(nb);
    for (uint32_t u = 0u; u < nb; ++u) {
        cnt_.SetValue(u, 0u);
    }
    if (td_.branchB != 0u) {
        for (uint32_t u = 0u; u < nb; ++u) {
            lim_.SetValue(u, k_);
        }
        PassWrite<0>(nb);   // B: the batch window, ascending
        PassWrite<1>(nb);   // A: [0, xb)
        PassWrite<2>(nb);   // C: [xbe, n)
    } else {
        CountWin(nb);       // c = |window hits|, lim = min(c, k)
        PassWrite<3>(nb);   // head = first min(c,k) hits of the whole array
        for (uint32_t u = 0u; u < nb; ++u) {
            lim_.SetValue(u, k_);
        }
        PassWrite<2>(nb);   // tail: [xbe, n) ...
        PassWrite<1>(nb);   // ... then [0, xb)
    }
    FinishSlots(nb);
}

/* ------------------------------------------------------------------ */
template <int DD, bool HF>
__aicore__ inline void RadiusEngine<DD, HF>::Run()
{
    bid_ = GetBlockIdx();
    bnum_ = GetBlockNum();
    if (bnum_ == 0u) {
        return;
    }
    q0r_ = (uint32_t)((uint64_t)m_ * (uint64_t)bid_ / (uint64_t)bnum_);
    q1r_ = (uint32_t)((uint64_t)m_ * (uint64_t)(bid_ + 1u) / (uint64_t)bnum_);
    if (q1r_ <= q0r_) {
        return;
    }
    BuildTables();

    uint32_t qn = q1r_ - q0r_;
    for (uint32_t qb = 0u; qb < qn; qb += QMAX) {
        uint32_t nb = qn - qb;
        if (nb > QMAX) {
            nb = QMAX;
        }
        qbase_ = q0r_ + qb;
        LoadQueries(qbase_, nb);
        if (multi_) {
            RunMulti(nb);
        } else {
            RunSingle(nb);
        }
    }
}

}  // namespace

/* ================================================================== */
/* Entry. Deliberately NOT a function template: CANN 9.2.1 renames the
 * symbol (radius -> radius_0_tilingkey) and its generated wrapper calls the
 * entry with no template arguments, so a templated entry cannot be deduced.
 * The two compile-time axes this project used to spend TilingKeys on (D and
 * dtype) are therefore dispatched here from the tiling payload instead: that
 * is what keeps this package at ONE compiled instance per dtype (AGENTS.md
 * v385: instance count is not the unit that entry overhead is billed in). */
extern "C" __global__ __aicore__ void radius(GM_ADDR x, GM_ADDR y, GM_ADDR ptr_x,
                                            GM_ADDR ptr_y, GM_ADDR out,
                                            GM_ADDR workspace, GM_ADDR tiling)
{
    REGISTER_TILING_DEFAULT(RadiusTilingData);
    GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, td, tiling);
    (void)workspace;
    if (td.d == 3u) {
        if (td.isFp16 != 0u) {
            RadiusEngine<3, true> op;
            op.Init(x, y, ptr_x, ptr_y, out, &td);
            op.Run();
        } else {
            RadiusEngine<3, false> op;
            op.Init(x, y, ptr_x, ptr_y, out, &td);
            op.Run();
        }
    } else {
        if (td.isFp16 != 0u) {
            RadiusEngine<2, true> op;
            op.Init(x, y, ptr_x, ptr_y, out, &td);
            op.Run();
        } else {
            RadiusEngine<2, false> op;
            op.Init(x, y, ptr_x, ptr_y, out, &td);
            op.Run();
        }
    }
}
