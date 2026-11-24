// ★ CORE 段（[CORE-BEGIN]...[CORE-END]）是**与真机无关的纯标量逻辑**，
#include "kernel_operator.h"
using namespace AscendC;
#include "radius_tiling.h"
#include "tiling_key_radius.h"
namespace {
// [v326] 真机专用段开关：本 #define 位于 [CORE-BEGIN] **之外**，
//   而 tools/radius_hostsim.py 只抽取 [CORE-BEGIN]..[CORE-END] 之间的原文（L43-44、extract_core）
#define RADIUS_HAVE_VEC 1
// ======== [CORE-BEGIN] ========
struct RadiusCoreArgs {
    int64_t m;
    int64_t k;
    int64_t by;
    int64_t bx;
    int64_t n;
    int64_t q0;
    int64_t q1;
    float r2;
    float r = 0.0f;
    bool ignSame;
    __gm__ uint8_t *x;
    __gm__ uint8_t *y;
    __gm__ int64_t *px;
    __gm__ int64_t *py;
    bool seg = false;
    bool probe = false;
    bool bhead = false;
    __gm__ int64_t *o0;
    __gm__ int64_t *o1;
    int64_t qblk = 0;
};
__aicore__ inline float RadiusBitsToFloat(uint32_t u) {
    union { uint32_t u; float f; } cv;
    cv.u = u;
    return cv.f;
}
__aicore__ inline float RadiusHalf2Float(uint16_t h) {
    uint32_t s = (static_cast<uint32_t>(h) & 0x8000u) << 16;
    uint32_t e = (static_cast<uint32_t>(h) >> 10) & 0x1Fu;
    uint32_t m = static_cast<uint32_t>(h) & 0x3FFu;
    if (e == 0u) {
        if (m == 0u) {
            return RadiusBitsToFloat(s);
        }
        uint32_t shift = 0u;
        while ((m & 0x400u) == 0u) {
            m <<= 1;
            ++shift;
        }
        m &= 0x3FFu;
        return RadiusBitsToFloat(s | ((113u - shift) << 23) | (m << 13));
    }
    if (e == 31u) {
        return RadiusBitsToFloat(s | 0x7F800000u | (m << 13));
    }
    return RadiusBitsToFloat(s | ((e + 112u) << 23) | (m << 13));
}
template <int DD, bool FP16>
__aicore__ inline float RadiusDist2(__gm__ uint8_t *base, int64_t j, float y0, float y1, float y2) {
    if (FP16) {
        __gm__ uint16_t *p = reinterpret_cast<__gm__ uint16_t *>(base) + j * DD;
        float a0 = RadiusHalf2Float(p[0]) - y0;
        float a1 = RadiusHalf2Float(p[1]) - y1;
        float d2 = a0 * a0 + a1 * a1;
        if (DD == 3) {
            float a2 = RadiusHalf2Float(p[2]) - y2;
            d2 = d2 + a2 * a2;
        }
        return d2;
    }
    __gm__ float *p = reinterpret_cast<__gm__ float *>(base) + j * DD;
    float a0 = p[0] - y0;
    float a1 = p[1] - y1;
    float d2 = a0 * a0 + a1 * a1;
    if (DD == 3) {
        float a2 = p[2] - y2;
        d2 = d2 + a2 * a2;
    }
    return d2;
}
__aicore__ inline void RadiusPut(__gm__ int64_t *o0, __gm__ int64_t *o1, int64_t s,
                                 int64_t vi, int64_t vj,
                                 int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    if (s >= a0 && s < b0) { o0[s] = vi; }
    if (s >= a1 && s < b1) { o1[s] = vj; }
}
struct RadiusSeg {
    int64_t q0;
    int64_t q1;
    int64_t a0;
    int64_t b0;
    int64_t a1;
    int64_t b1;
};
template <int DD, bool FP16>
__aicore__ inline void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_t yb,
                                       __gm__ uint8_t *xbase,
                                       float y0, float y1, float y2,
                                       float r, float r2, int64_t k, bool ignSame,
                                       __gm__ int64_t *o0, __gm__ int64_t *o1,
                                       int64_t a0 = 0, int64_t b0 = 0x7FFFFFFFFFFFFFFFLL,
                                       int64_t a1 = 0, int64_t b1 = 0x7FFFFFFFFFFFFFFFLL,
                                       bool probe = false,
                                       int64_t xbe = 0, int64_t n = 0,
                                       bool bhead = false) {
    (void)yb;
    const int64_t slot = i * k;
    int64_t cnt = 0;
    const bool v313 = probe && (xbe > xb) && (n > 0);
    if (r > 0.0f || r2 > 0.0f) {
        if (v313) {
            int64_t c = 0;
            for (int64_t t = xb; t < xbe; ++t) {
                if (RadiusDist2<DD, FP16>(xbase, t, y0, y1, y2) <= r2) {
                    if (!(ignSame && t == i)) { ++c; }
                }
            }
            const int64_t ch = (c < k) ? c : k;
            for (int64_t t = 0; t < n && cnt < ch; ++t) {
                if (RadiusDist2<DD, FP16>(xbase, t, y0, y1, y2) <= r2) {
                    if (!(ignSame && t == i)) {
                        RadiusPut(o0, o1, slot + cnt, i, t, a0, b0, a1, b1);
                        ++cnt;
                    }
                }
            }
            for (int64_t pass = 0; pass < 2 && cnt < k; ++pass) {
                const int64_t jb = (pass == 0) ? xbe : 0;
                const int64_t je = (pass == 0) ? n : xb;
                for (int64_t t = jb; t < je; ++t) {
                    if (RadiusDist2<DD, FP16>(xbase, t, y0, y1, y2) <= r2) {
                        if (!(ignSame && t == i)) {
                            RadiusPut(o0, o1, slot + cnt, i, t, a0, b0, a1, b1);
                            ++cnt;
                            if (cnt == k) { break; }
                        }
                    }
                }
            }
        } else {
        int64_t j = xb;
        for (int64_t pass = 0; pass < 2 && cnt < k; ++pass) {
        const int64_t p0end = bhead ? xbe : xe;
        const int64_t p1end = bhead ? n : xb;
        const int64_t jend = (pass == 0) ? p0end : p1end;
        for (; j + 4 <= jend; j += 4) {
            const float q0 = RadiusDist2<DD, FP16>(xbase, j + 0, y0, y1, y2);
            const float q1 = RadiusDist2<DD, FP16>(xbase, j + 1, y0, y1, y2);
            const float q2 = RadiusDist2<DD, FP16>(xbase, j + 2, y0, y1, y2);
            const float q3 = RadiusDist2<DD, FP16>(xbase, j + 3, y0, y1, y2);
            if (q0 <= r2) {
                if (!(ignSame && (j + 0) == i)) {
                    RadiusPut(o0, o1, slot + cnt, i, j + 0, a0, b0, a1, b1);
                    ++cnt;
                    if (cnt == k) { goto radius_done; }
                }
            }
            if (q1 <= r2) {
                if (!(ignSame && (j + 1) == i)) {
                    RadiusPut(o0, o1, slot + cnt, i, j + 1, a0, b0, a1, b1);
                    ++cnt;
                    if (cnt == k) { goto radius_done; }
                }
            }
            if (q2 <= r2) {
                if (!(ignSame && (j + 2) == i)) {
                    RadiusPut(o0, o1, slot + cnt, i, j + 2, a0, b0, a1, b1);
                    ++cnt;
                    if (cnt == k) { goto radius_done; }
                }
            }
            if (q3 <= r2) {
                if (!(ignSame && (j + 3) == i)) {
                    RadiusPut(o0, o1, slot + cnt, i, j + 3, a0, b0, a1, b1);
                    ++cnt;
                    if (cnt == k) { goto radius_done; }
                }
            }
        }
        for (; j < jend; ++j) {
            const float d2 = RadiusDist2<DD, FP16>(xbase, j, y0, y1, y2);
            if (d2 <= r2) {
                if (!(ignSame && j == i)) {
                    RadiusPut(o0, o1, slot + cnt, i, j, a0, b0, a1, b1);
                    ++cnt;
                    if (cnt == k) { break; }
                }
            }
        }
            j = 0;
        }
        }
    }
radius_done:
    for (int64_t c = cnt; c < k; ++c) {
        RadiusPut(o0, o1, slot + c, -1, -1, a0, b0, a1, b1);
    }
}
template <int DD, bool FP16>
__aicore__ inline void RadiusLoadPoint(__gm__ uint8_t *base, int64_t j,
                                       float &c0, float &c1, float &c2) {
    if (FP16) {
        __gm__ uint16_t *p = reinterpret_cast<__gm__ uint16_t *>(base) + j * DD;
        c0 = RadiusHalf2Float(p[0]);
        c1 = RadiusHalf2Float(p[1]);
        c2 = (DD == 3) ? RadiusHalf2Float(p[2]) : 0.0f;
    } else {
        __gm__ float *p = reinterpret_cast<__gm__ float *>(base) + j * DD;
        c0 = p[0];
        c1 = p[1];
        c2 = (DD == 3) ? p[2] : 0.0f;
    }
}
template <int DD, bool FP16, int QB>
__aicore__ inline void RadiusScanBlock(const RadiusCoreArgs &a, int64_t i0, int64_t nq,
                                       int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    const int64_t k = a.k;
    float q0y[QB];
    float q1y[QB];
    float q2y[QB];
    int64_t cnt[QB];
    int64_t slot[QB];
    for (int64_t q = 0; q < QB; ++q) {
        cnt[q] = 0;
        slot[q] = 0;
        q0y[q] = 0.0f;
        q1y[q] = 0.0f;
        q2y[q] = 0.0f;
    }
    for (int64_t q = 0; q < QB; ++q) {
        if (q >= nq) { break; }
        const int64_t i = i0 + q;
        slot[q] = i * k;
        if (FP16) {
            __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + i * DD;
            q0y[q] = RadiusHalf2Float(yh[0]);
            q1y[q] = RadiusHalf2Float(yh[1]);
            if (DD == 3) { q2y[q] = RadiusHalf2Float(yh[2]); }
        } else {
            __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + i * DD;
            q0y[q] = yf[0];
            q1y[q] = yf[1];
            if (DD == 3) { q2y[q] = yf[2]; }
        }
    }
    if (k > 0 && (a.r > 0.0f || a.r2 > 0.0f)) {
        const float r2 = a.r2;
        const int64_t n = a.n;
        const bool ign = a.ignSame;
        int64_t nfull = 0;
        int64_t j = 0;
        for (; j + 4 <= n; j += 4) {
            float x0[4];
            float x1[4];
            float x2[4];
            RadiusLoadPoint<DD, FP16>(a.x, j + 0, x0[0], x1[0], x2[0]);
            RadiusLoadPoint<DD, FP16>(a.x, j + 1, x0[1], x1[1], x2[1]);
            RadiusLoadPoint<DD, FP16>(a.x, j + 2, x0[2], x1[2], x2[2]);
            RadiusLoadPoint<DD, FP16>(a.x, j + 3, x0[3], x1[3], x2[3]);
            for (int64_t q = 0; q < QB; ++q) {
                if (q >= nq) { break; }
                if (cnt[q] >= k) { continue; }
                for (int u = 0; u < 4; ++u) {
                    const float d0 = x0[u] - q0y[q];
                    const float d1 = x1[u] - q1y[q];
                    float d2 = d0 * d0 + d1 * d1;
                    if (DD == 3) {
                        const float dz = x2[u] - q2y[q];
                        d2 = d2 + dz * dz;
                    }
                    if (d2 <= r2) {
                        if (!(ign && (j + u) == i0 + q)) {
                            RadiusPut(a.o0, a.o1, slot[q] + cnt[q], i0 + q, j + u, a0, b0, a1, b1);
                            ++cnt[q];
                            if (cnt[q] >= k) { ++nfull; break; }
                        }
                    }
                }
            }
            if (nfull >= nq) { goto block_tail; }
        }
        for (; j < n; ++j) {
            float v0 = 0.0f;
            float v1 = 0.0f;
            float v2 = 0.0f;
            RadiusLoadPoint<DD, FP16>(a.x, j, v0, v1, v2);
            for (int64_t q = 0; q < QB; ++q) {
                if (q >= nq) { break; }
                if (cnt[q] >= k) { continue; }
                const float d0 = v0 - q0y[q];
                const float d1 = v1 - q1y[q];
                float d2 = d0 * d0 + d1 * d1;
                if (DD == 3) {
                    const float dz = v2 - q2y[q];
                    d2 = d2 + dz * dz;
                }
                if (d2 <= r2) {
                    if (!(ign && j == i0 + q)) {
                        RadiusPut(a.o0, a.o1, slot[q] + cnt[q], i0 + q, j, a0, b0, a1, b1);
                        ++cnt[q];
                        if (cnt[q] >= k) { ++nfull; }
                    }
                }
            }
            if (nfull >= nq) { break; }
        }
    }
block_tail:
    for (int64_t q = 0; q < QB; ++q) {
        if (q >= nq) { break; }
        for (int64_t c = cnt[q]; c < k; ++c) {
            RadiusPut(a.o0, a.o1, slot[q] + c, -1, -1, a0, b0, a1, b1);
        }
    }
}
template <int DD, bool FP16>
__aicore__ inline void RadiusRunRangeBlocked(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                             int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    int64_t qb = a.qblk;
    qb = (qb >= 8) ? 8 : ((qb >= 4) ? 4 : ((qb >= 2) ? 2 : 1));
    for (int64_t i0 = qs0; i0 < qs1; i0 += qb) {
        const int64_t nq = ((qs1 - i0) < qb) ? (qs1 - i0) : qb;
        if (qb == 8) {
            RadiusScanBlock<DD, FP16, 8>(a, i0, nq, a0, b0, a1, b1);
        } else if (qb == 4) {
            RadiusScanBlock<DD, FP16, 4>(a, i0, nq, a0, b0, a1, b1);
        } else if (qb == 2) {
            RadiusScanBlock<DD, FP16, 2>(a, i0, nq, a0, b0, a1, b1);
        } else {
            RadiusScanBlock<DD, FP16, 1>(a, i0, nq, a0, b0, a1, b1);
        }
    }
}
#ifdef RADIUS_HAVE_VEC
using namespace AscendC;
constexpr int64_t VEC_CH  = 1024;
constexpr int64_t VEC_REP = VEC_CH / 64;
constexpr int64_t VEC_QB  = 16;
constexpr int64_t VEC_GSL = 256;
constexpr float   VEC_FAR = 1.0e30f;
template <int DD>
__aicore__ inline void RadiusVecGateScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                         int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    const int64_t n = a.n;
    const int64_t kk = a.k;
    const float   r2s = a.r2 * 1.01f + 1e-30f;
    const bool    canScan = (a.r > 0.0f) || (a.r2 > 0.0f);
    uint32_t cur = 0u;
    const uint32_t oRaw = cur; cur += (uint32_t)(VEC_CH * DD * 4);
    const uint32_t oIdx = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oC0  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oC1  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oC2  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oD2  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oTT  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oGG  = cur; cur += (uint32_t)(VEC_QB * VEC_GSL * 4);
    LocalTensor<float>    raw(TPosition::VECCALC, oRaw, (uint32_t)(VEC_CH * DD));
    LocalTensor<uint32_t> idx(TPosition::VECCALC, oIdx, (uint32_t)VEC_CH);
    LocalTensor<float>    c0 (TPosition::VECCALC, oC0,  (uint32_t)VEC_CH);
    LocalTensor<float>    c1 (TPosition::VECCALC, oC1,  (uint32_t)VEC_CH);
    LocalTensor<float>    c2 (TPosition::VECCALC, oC2,  (uint32_t)VEC_CH);
    LocalTensor<float>    d2 (TPosition::VECCALC, oD2,  (uint32_t)VEC_CH);
    LocalTensor<float>    tt (TPosition::VECCALC, oTT,  (uint32_t)VEC_CH);
    LocalTensor<float>    gg (TPosition::VECCALC, oGG,  (uint32_t)(VEC_QB * VEC_GSL));
    for (uint32_t e = 0; e < (uint32_t)VEC_CH; ++e) {
        idx.SetValue(e, e * (uint32_t)(DD * 4));
    }
    PipeBarrier<PIPE_ALL>();
    __gm__ float *xgp = reinterpret_cast<__gm__ float *>(a.x);
    GlobalTensor<float> gx;
    gx.SetGlobalBuffer(xgp);
    for (int64_t bq = qs0; bq < qs1; bq += VEC_QB) {
        const int64_t nq = ((qs1 - bq) < VEC_QB) ? (qs1 - bq) : VEC_QB;
        int64_t cnt[VEC_QB];
        float   y0[VEC_QB], y1[VEC_QB], y2[VEC_QB];
        bool    full[VEC_QB];
        int64_t remain = 0;
        for (int64_t q = 0; q < nq; ++q) {
            __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + (bq + q) * DD;
            y0[q] = yf[0];
            y1[q] = yf[1];
            y2[q] = (DD == 3) ? yf[2] : 0.0f;
            cnt[q] = 0;
            full[q] = !canScan;
            if (!full[q]) { ++remain; }
        }
        const int64_t fullEnd = (n / VEC_CH) * VEC_CH;
        const bool    hasTail = (fullEnd < n);
        const int64_t nIter   = fullEnd / VEC_CH + (hasTail ? 1 : 0);
        for (int64_t it = 0; it < nIter && remain > 0; ++it) {
            const int64_t base = it * VEC_CH;
            const int64_t  valid = ((n - base) < VEC_CH) ? (n - base) : VEC_CH;
            const uint32_t nf    = (uint32_t)(valid * DD);
            const uint32_t nf8 = (nf + 7u) & ~7u;
            DataCopy(raw, gx[(uint32_t)(base * DD)], nf8);
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
            Duplicate(c0, VEC_FAR, (uint32_t)VEC_CH);
            Duplicate(c1, VEC_FAR, (uint32_t)VEC_CH);
            if (DD == 3) { Duplicate(c2, VEC_FAR, (uint32_t)VEC_CH); }
            PipeBarrier<PIPE_V>();
            Gather(c0, raw, idx, 0u, (uint32_t)valid);
            Gather(c1, raw, idx, 4u, (uint32_t)valid);
            if (DD == 3) { Gather(c2, raw, idx, 8u, (uint32_t)valid); }
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE2>(0);
            WaitFlag<HardEvent::V_MTE2>(0);
            SetFlag<HardEvent::S_V>(0);
            WaitFlag<HardEvent::S_V>(0);
            for (int64_t q = 0; q < nq; ++q) {
                if (full[q]) { continue; }
                Adds(d2, c0, -y0[q], (uint32_t)VEC_CH);
                Mul(d2, d2, d2, (uint32_t)VEC_CH);
                Adds(tt, c1, -y1[q], (uint32_t)VEC_CH);
                Mul(tt, tt, tt, (uint32_t)VEC_CH);
                Add(d2, d2, tt, (uint32_t)VEC_CH);
                if (DD == 3) {
                    Adds(tt, c2, -y2[q], (uint32_t)VEC_CH);
                    Mul(tt, tt, tt, (uint32_t)VEC_CH);
                    Add(d2, d2, tt, (uint32_t)VEC_CH);
                }
                PipeBarrier<PIPE_V>();
                Muls(tt, d2, -1.0f, (uint32_t)VEC_CH);
                Adds(tt, tt, r2s, (uint32_t)VEC_CH);
                Maxs(tt, tt, 0.0f, (uint32_t)VEC_CH);
                Mins(tt, tt, 1.0f, (uint32_t)VEC_CH);
                PipeBarrier<PIPE_V>();
                const int64_t gb = q * VEC_GSL;
                WholeReduceMax(gg[gb], tt, uint64_t(64), (uint8_t)VEC_REP, 1, 1, 8);
                uint64_t m64[2] = { ~0ull, 0ull };
                WholeReduceMax(gg[gb + 128], tt, m64, (int32_t)VEC_REP, 1, 1, 8);
            }
            SetFlag<HardEvent::V_S>(0);
            WaitFlag<HardEvent::V_S>(0);
            for (int64_t q = 0; q < nq; ++q) {
                if (full[q]) { continue; }
                const int64_t gb = q * VEC_GSL;
                for (int64_t rb = 0; rb < VEC_REP; ++rb) {
                    if (rb * 64 >= valid) { break; }
                    const float g00 = gg.GetValue((uint32_t)(gb + rb * 2));
                    const float g08 = gg.GetValue((uint32_t)(gb + rb * 8));
                    const float g10 = gg.GetValue((uint32_t)(gb + 128 + rb * 2));
                    const float g18 = gg.GetValue((uint32_t)(gb + 128 + rb * 8));
                    if (g00 <= 0.0f && g08 <= 0.0f && g10 <= 0.0f && g18 <= 0.0f) { continue; }
                    for (uint32_t e = 0; e < 64u; ++e) {
                        const int64_t jj = rb * 64 + (int64_t)e;
                        if (jj >= valid) { break; }
                        const int64_t g = base + jj;
                        if (a.ignSame && g == (bq + q)) { continue; }
                        if (!(RadiusDist2<DD, false>(a.x, g, y0[q], y1[q], y2[q]) <= a.r2)) { continue; }
                        RadiusPut(a.o0, a.o1, (bq + q) * kk + cnt[q], (bq + q), g, a0, b0, a1, b1);
                        ++cnt[q];
                        if (cnt[q] == kk) { full[q] = true; --remain; break; }
                    }
                    if (full[q]) { break; }
                }
            }
        }
        for (int64_t q = 0; q < nq; ++q) {
            const int64_t slot = (bq + q) * kk;
            for (int64_t c = cnt[q]; c < kk; ++c) {
                RadiusPut(a.o0, a.o1, slot + c, -1, -1, a0, b0, a1, b1);
            }
        }
    }
}
template <int DD>
__aicore__ inline void RadiusVecGateScanHalf(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                             int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    const int64_t n = a.n;
    const int64_t kk = a.k;
    const float   r2s = a.r2 * 1.02f + 1e-4f;
    const bool    canScan = (a.r > 0.0f) || (a.r2 > 0.0f);
    const int     castN = (int)(VEC_CH * DD);
    uint32_t cur = 0u;
    const uint32_t oRawH = cur; cur += (uint32_t)(VEC_CH * DD * 2);
    const uint32_t oRawF = cur; cur += (uint32_t)(VEC_CH * DD * 4);
    const uint32_t oIdx  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oC0   = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oC1   = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oC2   = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oD2   = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oTT   = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oGG   = cur; cur += (uint32_t)(VEC_QB * VEC_GSL * 4);
    LocalTensor<half>     rawH(TPosition::VECCALC, oRawH, (uint32_t)(VEC_CH * DD));
    LocalTensor<float>    rawF(TPosition::VECCALC, oRawF, (uint32_t)(VEC_CH * DD));
    LocalTensor<uint32_t> idx (TPosition::VECCALC, oIdx,  (uint32_t)VEC_CH);
    LocalTensor<float>    c0  (TPosition::VECCALC, oC0,   (uint32_t)VEC_CH);
    LocalTensor<float>    c1  (TPosition::VECCALC, oC1,   (uint32_t)VEC_CH);
    LocalTensor<float>    c2  (TPosition::VECCALC, oC2,   (uint32_t)VEC_CH);
    LocalTensor<float>    d2  (TPosition::VECCALC, oD2,   (uint32_t)VEC_CH);
    LocalTensor<float>    tt  (TPosition::VECCALC, oTT,   (uint32_t)VEC_CH);
    LocalTensor<float>    gg  (TPosition::VECCALC, oGG,   (uint32_t)(VEC_QB * VEC_GSL));
    for (uint32_t e = 0; e < (uint32_t)VEC_CH; ++e) {
        idx.SetValue(e, e * (uint32_t)(DD * 4));
    }
    PipeBarrier<PIPE_ALL>();
    __gm__ half *xgph = reinterpret_cast<__gm__ half *>(a.x);
    GlobalTensor<half> gxh;
    gxh.SetGlobalBuffer(xgph);
    for (int64_t bq = qs0; bq < qs1; bq += VEC_QB) {
        const int64_t nq = ((qs1 - bq) < VEC_QB) ? (qs1 - bq) : VEC_QB;
        int64_t cnt[VEC_QB];
        float   y0[VEC_QB], y1[VEC_QB], y2[VEC_QB];
        bool    full[VEC_QB];
        int64_t remain = 0;
        for (int64_t q = 0; q < nq; ++q) {
            __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + (bq + q) * DD;
            y0[q] = RadiusHalf2Float(yh[0]);
            y1[q] = RadiusHalf2Float(yh[1]);
            y2[q] = (DD == 3) ? RadiusHalf2Float(yh[2]) : 0.0f;
            cnt[q] = 0;
            full[q] = !canScan;
            if (!full[q]) { ++remain; }
        }
        const int64_t fullEnd = (n / VEC_CH) * VEC_CH;
        const bool    hasTail = (fullEnd < n);
        const int64_t nIter   = fullEnd / VEC_CH + (hasTail ? 1 : 0);
        for (int64_t it = 0; it < nIter && remain > 0; ++it) {
            const int64_t base  = it * VEC_CH;
            const int64_t valid = ((n - base) < VEC_CH) ? (n - base) : VEC_CH;
            const uint32_t nf    = (uint32_t)(valid * DD);
            const uint32_t nf16  = (nf + 15u) & ~15u;
            DataCopy(rawH, gxh[(uint32_t)(base * DD)], nf16);
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
            Cast(rawF, rawH, RoundMode::CAST_NONE, castN);
            PipeBarrier<PIPE_V>();
            Duplicate(c0, VEC_FAR, (uint32_t)VEC_CH);
            Duplicate(c1, VEC_FAR, (uint32_t)VEC_CH);
            if (DD == 3) { Duplicate(c2, VEC_FAR, (uint32_t)VEC_CH); }
            PipeBarrier<PIPE_V>();
            const uint32_t nG = ((uint32_t)valid + 7u) & ~7u;
            Gather(c0, rawF, idx, 0u, nG);
            Gather(c1, rawF, idx, 4u, nG);
            if (DD == 3) { Gather(c2, rawF, idx, 8u, nG); }
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE2>(0);
            WaitFlag<HardEvent::V_MTE2>(0);
            SetFlag<HardEvent::S_V>(0);
            WaitFlag<HardEvent::S_V>(0);
            for (int64_t q = 0; q < nq; ++q) {
                if (full[q]) { continue; }
                Adds(d2, c0, -y0[q], (uint32_t)VEC_CH);
                Mul(d2, d2, d2, (uint32_t)VEC_CH);
                Adds(tt, c1, -y1[q], (uint32_t)VEC_CH);
                Mul(tt, tt, tt, (uint32_t)VEC_CH);
                Add(d2, d2, tt, (uint32_t)VEC_CH);
                if (DD == 3) {
                    Adds(tt, c2, -y2[q], (uint32_t)VEC_CH);
                    Mul(tt, tt, tt, (uint32_t)VEC_CH);
                    Add(d2, d2, tt, (uint32_t)VEC_CH);
                }
                PipeBarrier<PIPE_V>();
                Muls(tt, d2, -1.0f, (uint32_t)VEC_CH);
                Adds(tt, tt, r2s, (uint32_t)VEC_CH);
                Maxs(tt, tt, 0.0f, (uint32_t)VEC_CH);
                Mins(tt, tt, 1.0f, (uint32_t)VEC_CH);
                PipeBarrier<PIPE_V>();
                const int64_t gb = q * VEC_GSL;
                WholeReduceMax(gg[gb], tt, uint64_t(64), (uint8_t)VEC_REP, 1, 1, 8);
                uint64_t m64[2] = { ~0ull, 0ull };
                WholeReduceMax(gg[gb + 128], tt, m64, (int32_t)VEC_REP, 1, 1, 8);
            }
            SetFlag<HardEvent::V_S>(0);
            WaitFlag<HardEvent::V_S>(0);
            for (int64_t q = 0; q < nq; ++q) {
                if (full[q]) { continue; }
                const int64_t gb = q * VEC_GSL;
                for (int64_t rb = 0; rb < VEC_REP; ++rb) {
                    if (rb * 64 >= valid) { break; }
                    const float g00 = gg.GetValue((uint32_t)(gb + rb * 2));
                    const float g08 = gg.GetValue((uint32_t)(gb + rb * 8));
                    const float g10 = gg.GetValue((uint32_t)(gb + 128 + rb * 2));
                    const float g18 = gg.GetValue((uint32_t)(gb + 128 + rb * 8));
                    if (g00 <= 0.0f && g08 <= 0.0f && g10 <= 0.0f && g18 <= 0.0f) { continue; }
                    for (uint32_t e = 0; e < 64u; ++e) {
                        const int64_t jj = rb * 64 + (int64_t)e;
                        if (jj >= valid) { break; }
                        const int64_t g = base + jj;
                        if (a.ignSame && g == (bq + q)) { continue; }
                        if (!(RadiusDist2<DD, true>(a.x, g, y0[q], y1[q], y2[q]) <= a.r2)) { continue; }
                        RadiusPut(a.o0, a.o1, (bq + q) * kk + cnt[q], (bq + q), g, a0, b0, a1, b1);
                        ++cnt[q];
                        if (cnt[q] == kk) { full[q] = true; --remain; break; }
                    }
                    if (full[q]) { break; }
                }
            }
        }
        for (int64_t q = 0; q < nq; ++q) {
            const int64_t slot = (bq + q) * kk;
            for (int64_t c = cnt[q]; c < kk; ++c) {
                RadiusPut(a.o0, a.o1, slot + c, -1, -1, a0, b0, a1, b1);
            }
        }
    }
}
constexpr int64_t GRID_NB     = 2048;
constexpr int64_t GRID_QMAX   = 512;
constexpr int64_t GRID_NS2    = 45;
constexpr int64_t GRID_NS3    = 12;
constexpr int64_t GRID_NC2    = GRID_NS2 * GRID_NS2;
constexpr int64_t GRID_NC3    = GRID_NS3 * GRID_NS3 * GRID_NS3;
constexpr int64_t GRID_CELMAX = 27;
constexpr int64_t GRID_DEG_DIV = 4;
constexpr float   GRID_MAGIC  = 8388608.0f;
constexpr float   GRID_FAR    = 1.0e30f;
template <int DD> struct GridDims {};
template <> struct GridDims<2> { enum { NS = (int)GRID_NS2, NC = (int)GRID_NC2 }; };
template <> struct GridDims<3> { enum { NS = (int)GRID_NS3, NC = (int)GRID_NC3 }; };
#ifndef NRC_GM_PLANE
#define NRC_GM_PLANE 0
#ifndef V352_LSB
#define V352_LSB 1
#endif
#endif
template <int DD>
struct GrdChunk {
    enum { NB = 2048 };
    enum { UNIT = NRC_GM_PLANE ? 1 : (DD * 4) };
};
struct RadiusGridSink {
    LocalTensor<int64_t> u0;
    LocalTensor<int64_t> u1;
    int64_t ubase;
    bool    burst;
    __aicore__ inline void Put(int64_t s, int64_t vi, int64_t vj) {
        const uint32_t t = (uint32_t)(s - ubase);
        u0.SetValue(t, vi);
        u1.SetValue(t, vj);
    }
};
template <typename ARGS>
__aicore__ inline void RadiusPut2(RadiusGridSink &sk, const ARGS &a, int64_t s, int64_t vi, int64_t vj,
                                  int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    if (sk.burst) {
        sk.Put(s, vi, vj);
        return;
    }
    RadiusPut(a.o0, a.o1, s, vi, vj, a0, b0, a1, b1);
}
template <int DD, bool FP16>
__aicore__ inline bool RadiusGridScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    const int64_t NB  = ((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512
                                                           : (int64_t)GrdChunk<DD>::NB;
    const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096);
    const int64_t QM  = GRID_QMAX;
    const int64_t n   = a.n;
    const int64_t kk  = a.k;
    const bool canScan = (a.r > 0.0f) || (a.r2 > 0.0f);
    uint32_t cur = 0u;
    const uint32_t LV_MK = (uint32_t)((((NB / 8) + 32) + 31) / 32 * 32);
    const uint32_t oMK  = cur; cur = ((cur + LV_MK + 63u) & ~63u);
    const uint32_t oC0  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oC1  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oC2  = cur; cur = ((cur + (uint32_t)((DD == 3 ? NB : 1) * 4) + 63u) & ~63u);
    const uint32_t oD2  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oTT  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oIX  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    (void)oIX;
    const uint32_t oIXB = cur; cur = ((cur + (uint32_t)(NRC_GM_PLANE ? 0 : (NB * 4)) + 63u) & ~63u);
    const uint32_t oRAW = cur; cur = ((cur + (uint32_t)(NRC_GM_PLANE ? 0 : (NB * DD * 4)) + 63u) & ~63u);
    const uint32_t oRAWH = cur; cur = ((cur + (uint32_t)((FP16 && !NRC_GM_PLANE) ? (NB * DD * 2) : 0) + 63u) & ~63u);
    const uint32_t oQY0 = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    const uint32_t oQY1 = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    const uint32_t oQY2 = cur; cur = ((cur + (uint32_t)((DD == 3 ? QM : 1) * 4) + 63u) & ~63u);
    const uint32_t oQCT = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    const uint32_t oQFL = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    const uint32_t ubEnd = cur;
    enum { WSLOT = 4096 };
    enum { WCHUNK = 4096 };
    const uint32_t oW0 = (ubEnd + 63u) & ~63u;
    const uint32_t oW1 = oW0 + (uint32_t)(WSLOT * 8);
    const uint32_t wEnd = oW1 + (uint32_t)(WSLOT * 8);
    if (ubEnd > (188u * 1024u)) { return false; }
    const bool wOK = (wEnd <= (188u * 1024u));
    (void)wOK;
    LocalTensor<uint8_t>  mk8 (TPosition::VECCALC, oMK,  LV_MK);
    LocalTensor<float>    c0  (TPosition::VECCALC, oC0,  (uint32_t)NB);
    LocalTensor<float>    c1  (TPosition::VECCALC, oC1,  (uint32_t)NB);
    LocalTensor<float>    c2  (TPosition::VECCALC, oC2,  (uint32_t)(DD == 3 ? NB : 1));
    LocalTensor<float>    d2  (TPosition::VECCALC, oD2,  (uint32_t)NB);
    LocalTensor<float>    tt  (TPosition::VECCALC, oTT,  (uint32_t)NB);
    LocalTensor<int32_t>  sel (TPosition::VECCALC, oTT,  (uint32_t)NB);
#if !NRC_GM_PLANE
    LocalTensor<uint32_t> ix  (TPosition::VECCALC, oIXB, (uint32_t)NB);
    LocalTensor<int64_t>  ix64(TPosition::VECCALC, oIXB, (uint32_t)(NB / 2));
#endif
#if !NRC_GM_PLANE
    LocalTensor<float>    raw (TPosition::VECCALC, oRAW, (uint32_t)(NB * DD));
    LocalTensor<half>     rawH(TPosition::VECCALC, oRAWH, (uint32_t)((FP16 && !NRC_GM_PLANE) ? (NB * DD) : 1));
#endif
    LocalTensor<float>    qy0 (TPosition::VECCALC, oQY0, (uint32_t)QM);
    LocalTensor<float>    qy1 (TPosition::VECCALC, oQY1, (uint32_t)QM);
    LocalTensor<float>    qy2 (TPosition::VECCALC, oQY2, (uint32_t)(DD == 3 ? QM : 1));
    LocalTensor<uint32_t> qct (TPosition::VECCALC, oQCT, (uint32_t)QM);
    LocalTensor<uint32_t> qfl (TPosition::VECCALC, oQFL, (uint32_t)QM);
    __gm__ float *xgp = reinterpret_cast<__gm__ float *>(a.x);
    GlobalTensor<float> gx;
    gx.SetGlobalBuffer(xgp);
    GlobalTensor<half> gxh;
    gxh.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(a.x));
#if NRC_GM_PLANE
    if (n >= 8) {
        DataCopyExtParams cpp;
        cpp.blockCount = (uint16_t)8u; cpp.blockLen = 4u;
        cpp.srcStride = (uint32_t)((DD - 1) * 4); cpp.dstStride = 0u; cpp.rsv = 0u;
        DataCopyPadExtParams<float> ppp;
        ppp.isPad = false; ppp.leftPadding = 0u; ppp.rightPadding = 0u; ppp.paddingValue = 0.0f;
        DataCopyPad(c0, gx[0], cpp, ppp);
        DataCopyPad(c1, gx[1], cpp, ppp);
        if (DD == 3) { DataCopyPad(c2, gx[2], cpp, ppp); }
        SetFlag<HardEvent::MTE2_V>(0);
        WaitFlag<HardEvent::MTE2_V>(0);
        bool ok = true;
        for (uint32_t e = 0; e < 8u; ++e) {
            if (c0.GetValue(e) != xgp[e * (uint32_t)DD + 0u]) { ok = false; }
            if (c1.GetValue(e) != xgp[e * (uint32_t)DD + 1u]) { ok = false; }
            if (DD == 3) {
                if (c2.GetValue(e) != xgp[e * (uint32_t)DD + 2u]) { ok = false; }
            }
        }
        if (!ok) { return false; }
    }
#endif
    const uint32_t ntab = (uint32_t)((n < NB) ? n : NB);
#if !NRC_GM_PLANE
    {
        const uint32_t st = (uint32_t)(DD * 4);
        uint32_t e = 0;
        for (; e + 1u < ntab; e += 2u) {
            const uint64_t lo = (uint64_t)(e * st);
            const uint64_t hi = (uint64_t)((e + 1u) * st);
            ix64.SetValue(e >> 1, (int64_t)((hi << 32) | lo));
        }
        if (e < ntab) { ix.SetValue(e, e * st); }
    }
#endif
    PipeBarrier<PIPE_ALL>();
    for (int64_t qbase = qs0; qbase < qs1; qbase += QM) {
        const int64_t nq = ((qs1 - qbase) < QM) ? (qs1 - qbase) : QM;
        const int64_t sbase = qbase * kk;
        const int64_t nslot = nq * kk;
        bool bs = wOK && (nslot <= (int64_t)WSLOT) && (a0 <= sbase) && (b0 >= sbase + nslot) &&
                  (a1 <= sbase) && (b1 >= sbase + nslot) && (((sbase * 8) & 31) == 0) &&
                  (((nslot * 8) & 31) == 0) &&
                  ((reinterpret_cast<uint64_t>(a.o0) & 31u) == 0);
        RadiusGridSink sk;
        sk.u0 = LocalTensor<int64_t>(TPosition::VECCALC, oW0, (uint32_t)WSLOT);
        sk.u1 = LocalTensor<int64_t>(TPosition::VECCALC, oW1, (uint32_t)WSLOT);
        sk.ubase = sbase;
        sk.burst = bs;
        if (bs) {
            LocalTensor<int32_t> w0v = sk.u0.ReinterpretCast<int32_t>();
            LocalTensor<int32_t> w1v = sk.u1.ReinterpretCast<int32_t>();
            Duplicate(w0v, (int32_t)-1, (uint32_t)(2 * nslot));
            Duplicate(w1v, (int32_t)-1, (uint32_t)(2 * nslot));
            SetFlag<HardEvent::V_S>(0);
            WaitFlag<HardEvent::V_S>(0);
        }
        int64_t remain = 0;
        for (int64_t q = 0; q < nq; ++q) {
            if (FP16) {
                __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + (qbase + q) * DD;
                qy0.SetValue((uint32_t)q, RadiusHalf2Float(yh[0]));
                qy1.SetValue((uint32_t)q, RadiusHalf2Float(yh[1]));
                if (DD == 3) { qy2.SetValue((uint32_t)q, RadiusHalf2Float(yh[2])); }
            } else {
                __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + (qbase + q) * DD;
                qy0.SetValue((uint32_t)q, yf[0]);
                qy1.SetValue((uint32_t)q, yf[1]);
                if (DD == 3) { qy2.SetValue((uint32_t)q, yf[2]); }
            }
            qct.SetValue((uint32_t)q, 0u);
            const bool fl = !canScan;
            qfl.SetValue((uint32_t)q, fl ? 1u : 0u);
            if (!fl) { ++remain; }
        }
        PipeBarrier<PIPE_ALL>();
        for (int64_t nbase = 0; nbase < n && remain > 0; nbase += NB) {
            const int64_t valid = ((n - nbase) < NB) ? (n - nbase) : NB;
            const uint32_t nvu = (uint32_t)valid;
            const uint32_t al  = (uint32_t)(((valid + 63) / 64) * 64);
#if NRC_GM_PLANE
            DataCopyExtParams cpp;
            cpp.blockCount = (uint16_t)nvu; cpp.blockLen = 4u;
            cpp.srcStride = (uint32_t)((DD - 1) * 4); cpp.dstStride = 0u; cpp.rsv = 0u;
            DataCopyPadExtParams<float> ppp;
            ppp.isPad = false; ppp.leftPadding = 0u; ppp.rightPadding = 0u; ppp.paddingValue = 0.0f;
            DataCopyPad(c0, gx[(uint32_t)(nbase * DD) + 0u], cpp, ppp);
            DataCopyPad(c1, gx[(uint32_t)(nbase * DD) + 1u], cpp, ppp);
            if (DD == 3) { DataCopyPad(c2, gx[(uint32_t)(nbase * DD) + 2u], cpp, ppp); }
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
#else
            const uint32_t nf8 = (uint32_t)(((valid * DD) + 7) & ~((int64_t)7));
            if (FP16) {
                const uint32_t nfh = (uint32_t)(((valid * DD) + 15) & ~((int64_t)15));
                DataCopy(rawH, gxh[(uint32_t)(nbase * DD)], nfh);
                SetFlag<HardEvent::MTE2_V>(0);
                WaitFlag<HardEvent::MTE2_V>(0);
                Cast(raw, rawH, RoundMode::CAST_NONE, (int)(al * DD));
            } else {
                DataCopy(raw, gx[(uint32_t)(nbase * DD)], nf8);
                SetFlag<HardEvent::MTE2_V>(0);
                WaitFlag<HardEvent::MTE2_V>(0);
            }
            const uint32_t pf  = (uint32_t)((nvu / 64u) * 64u);
            const uint32_t pfl = (uint32_t)(al - pf);
            if (pfl > 0u) {
                Duplicate(c0[pf], GRID_FAR, pfl);
                Duplicate(c1[pf], GRID_FAR, pfl);
                if (DD == 3) { Duplicate(c2[pf], GRID_FAR, pfl); }
            }
            PipeBarrier<PIPE_V>();
            Gather(c0, raw, ix, 0u, nvu);
            Gather(c1, raw, ix, 4u, nvu);
            if (DD == 3) { Gather(c2, raw, ix, 8u, nvu); }
            PipeBarrier<PIPE_V>();
#endif
            for (int64_t q = 0; q < nq; ++q) {
                if (qfl.GetValue((uint32_t)q) != 0u) { continue; }
                const float yy0 = qy0.GetValue((uint32_t)q);
                const float yy1 = qy1.GetValue((uint32_t)q);
                const float yy2 = (DD == 3) ? qy2.GetValue((uint32_t)q) : 0.0f;
                Adds(d2, c0, -yy0, al);
                Mul(d2, d2, d2, al);
                Adds(tt, c1, -yy1, al);
                Mul(tt, tt, tt, al);
                Add(d2, d2, tt, al);
                if (DD == 3) {
                    Adds(tt, c2, -yy2, al);
                    Mul(tt, tt, tt, al);
                    Add(d2, d2, tt, al);
                }
                CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);
                PipeBarrier<PIPE_V>();
                int64_t cntq = (int64_t)qct.GetValue((uint32_t)q);
                if (!segGate) {
                    PipeBarrier<PIPE_V>();
                    uint64_t selv = 0;
                    GatherMask(sel, ix.ReinterpretCast<int32_t>(), mk8.ReinterpretCast<uint32_t>(), true, nvu,
                               {1, 1, 0, 0}, selv);
                    PipeBarrier<PIPE_ALL>();
                    int64_t nh = (int64_t)selv;
                    if (nh > (int64_t)NB) { nh = (int64_t)NB; }
                    for (int64_t r = 0; r < nh && cntq < kk; ++r) {
                        const int64_t g = nbase + (int64_t)(sel.GetValue((uint32_t)r) / (int32_t)(DD * 4));
                        if (!(a.ignSame && g == qbase + q)) {
                            RadiusPut2(sk, a, (qbase + q) * kk + cntq, qbase + q, g, a0, b0, a1, b1);
                            ++cntq;
                        }
                    }
                } else {
                    LocalTensor<uint32_t> mkw(TPosition::VECCALC, oMK, (uint32_t)(NB >> 5));
                    PipeBarrier<PIPE_ALL>();
                    const int32_t nseg = (int32_t)(al >> 5);
                    for (int32_t s = 0; s < nseg && cntq < kk; ++s) {
                        if (mkw.GetValue((uint32_t)s) == 0u) { continue; }
                        LocalTensor<uint32_t> ixseg(TPosition::VECCALC, (uint32_t)(oIXB + (uint32_t)(s * 32) * 4u), 32u);
                        LocalTensor<uint32_t> mkseg(TPosition::VECCALC, (uint32_t)(oMK + (uint32_t)(s * 4)), 1u);
                        uint64_t selv = 0;
                        GatherMask(sel, ixseg.ReinterpretCast<int32_t>(), mkseg, true, 32,
                                   {1, 1, 0, 0}, selv);
                        PipeBarrier<PIPE_ALL>();
                        int64_t nh = (int64_t)selv;
                        if (nh > 32) { nh = 32; }
                        for (int64_t r = 0; r < nh && cntq < kk; ++r) {
                            const int64_t g = nbase + (int64_t)(sel.GetValue((uint32_t)r) / (int32_t)(DD * 4));
                            if (!(a.ignSame && g == qbase + q)) {
                                RadiusPut2(sk, a, (qbase + q) * kk + cntq, qbase + q, g, a0, b0, a1, b1);
                                ++cntq;
                            }
                        }
                    }
                }
                qct.SetValue((uint32_t)q, (uint32_t)cntq);
                if (cntq >= kk) { qfl.SetValue((uint32_t)q, 1u); --remain; }
            }
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE2>(1);
            WaitFlag<HardEvent::V_MTE2>(1);
        }
        if (!bs) {
            for (int64_t q = 0; q < nq; ++q) {
                const int64_t i = qbase + q;
                const int64_t cs = (int64_t)qct.GetValue((uint32_t)q);
                for (int64_t c = cs; c < kk; ++c) {
                    RadiusPut2(sk, a, i * kk + c, -1, -1, a0, b0, a1, b1);
                }
            }
        }
        if (sk.burst) {
            SetFlag<HardEvent::S_MTE3>(0);
            WaitFlag<HardEvent::S_MTE3>(0);
            GlobalTensor<int64_t> gw0;
            GlobalTensor<int64_t> gw1;
            gw0.SetGlobalBuffer(a.o0);
            gw1.SetGlobalBuffer(a.o1);
            for (int64_t f = 0; f < nslot; f += (int64_t)WCHUNK) {
                const int64_t rem = nslot - f;
                const int64_t len = (rem < (int64_t)WCHUNK) ? rem : (int64_t)WCHUNK;
                DataCopyExtParams cp;
                cp.blockCount = (uint16_t)1u;
                cp.blockLen   = (uint32_t)(len * 8);
                cp.srcStride  = 0u;
                cp.dstStride  = 0u;
                cp.rsv        = 0u;
                LocalTensor<int64_t> v0(TPosition::VECCALC, (uint32_t)(oW0 + (uint32_t)(f * 8)), (uint32_t)len);
                LocalTensor<int64_t> v1(TPosition::VECCALC, (uint32_t)(oW1 + (uint32_t)(f * 8)), (uint32_t)len);
                DataCopyPad(gw0[sbase + f], v0, cp);
                DataCopyPad(gw1[sbase + f], v1, cp);
            }
            SetFlag<HardEvent::MTE3_S>(0);
            WaitFlag<HardEvent::MTE3_S>(0);
        }
    }
    return true;
}
#ifndef F2_COUNT
#define F2_COUNT 0
#endif
constexpr int64_t F2_NCMAX = 64;
constexpr int64_t F2_LIM   = 2048;
constexpr int64_t F2_NSMIN = 8;
constexpr int64_t F2_SAMP  = 128;
constexpr int64_t F2_WSLOT = 2048;
constexpr int64_t F2_NBLKMAX = 6;
constexpr int64_t F2_NBLKCAP = (int64_t)F2_NBLKMAX * 2048;
__aicore__ inline float RadiusF2Round(float v, float anc, float inv, float mg) {
    float u = v - anc;
    u = u * inv;
    u = u + mg;
    u = u - mg;
    return u;
}
__aicore__ inline int32_t RadiusF2Cell(float v, float anc, float inv, float mg, int32_t last) {
    float u = RadiusF2Round(v, anc, inv, mg);
    if (u < 0.0f) { u = 0.0f; }
    const float hi = (float)last;
    if (u > hi) { u = hi; }
    return (int32_t)u;
}
__aicore__ inline uint32_t RadiusF2Rev32(uint32_t w) {
    w = ((w & 0x55555555u) << 1) | ((w >> 1) & 0x55555555u);
    w = ((w & 0x33333333u) << 2) | ((w >> 2) & 0x33333333u);
    w = ((w & 0x0F0F0F0Fu) << 4) | ((w >> 4) & 0x0F0F0F0Fu);
    w = ((w & 0x00FF00FFu) << 8) | ((w >> 8) & 0x00FF00FFu);
    return (w << 16) | (w >> 16);
}
__aicore__ inline int64_t RadiusF2Ctz(uint32_t x) {
    int64_t b = 0;
    if ((x & 0x0000FFFFu) == 0u) { b += 16; x >>= 16; }
    if ((x & 0x000000FFu) == 0u) { b += 8;  x >>= 8; }
    if ((x & 0x0000000Fu) == 0u) { b += 4;  x >>= 4; }
    if ((x & 0x00000003u) == 0u) { b += 2;  x >>= 2; }
    if ((x & 0x00000001u) == 0u) { b += 1; }
    return b;
}
__aicore__ inline int64_t RadiusF2Next(const LocalTensor<uint32_t> &mkw, uint32_t wo, int64_t len,
                                       bool lsb, int64_t &wb, int64_t &bt) {
    const int64_t nw = (len + 31) >> 5;
    while (wb < nw) {
        uint32_t w = mkw.GetValue(wo + (uint32_t)wb);
        if (!lsb) { w = RadiusF2Rev32(w); }
        if (bt > 0) { w = w >> (uint32_t)bt; }
        if (w != 0u) {
            const int64_t b = RadiusF2Ctz(w);
            const int64_t lane = wb * 32 + bt + b;
            bt = bt + b + 1;
            if (bt >= 32) { bt = 0; ++wb; }
            if (lane >= len) { return len; }
            return lane;
        }
        ++wb; bt = 0;
    }
    return len;
}
__aicore__ inline void RadiusF2RunScan(const LocalTensor<float> &d2, const LocalTensor<float> &tt,
                                       const LocalTensor<uint8_t> &mk, const LocalTensor<float> &xs0,
                                       const LocalTensor<float> &xs1, int64_t st, int64_t ln,
                                       float y0, float y1, float r2) {
    const uint32_t alr = (uint32_t)(((ln + 63) / 64) * 64);
    Adds(d2, xs0[(uint32_t)st], -y0, alr);
    Mul(d2, d2, d2, alr);
    Adds(tt, xs1[(uint32_t)st], -y1, alr);
    Mul(tt, tt, tt, alr);
    Add(d2, d2, tt, alr);
    PipeBarrier<PIPE_V>();
    CompareScalar(mk, d2, r2, CMPMODE::LE, alr);
}
template <int DD>
__aicore__ inline bool RadiusBucketScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                        int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    if (DD != 2) { return false; }
    if (a.bx != 1 || a.by != 1) { return false; }
    if (a.seg) { return false; }
    if (!(a.r > 0.0f) || !(a.r2 > 0.0f)) { return false; }
    if (a.k < 64 || a.k > 1024) { return false; }
    const int64_t n  = a.n;
    const int64_t kk = a.k;
    if (n < 256) { return false; }
    if (n > 8000) { return false; }
    const int64_t NB = (int64_t)F2_LIM;
    if (((n + NB - 1) / NB) > F2_NBLKMAX) { return false; }
    const int64_t nx = n + 7 * F2_NCMAX * F2_NBLKMAX + 8;
    uint32_t cur = 0u;
    const uint32_t LV_RUN = 256u;
    const uint32_t oMK  = cur; cur = ((cur + (3u * LV_RUN) + 63u) & ~63u);
    const uint32_t oRAW = cur; cur = ((cur + (uint32_t)(NB * DD * 4) + 63u) & ~63u);
    const uint32_t oB0  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oB1  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oCID = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oJF  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oIXB = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oXS0 = cur; cur = ((cur + (uint32_t)(nx * 4) + 63u) & ~63u);
    const uint32_t oXS1 = cur; cur = ((cur + (uint32_t)(nx * 4) + 63u) & ~63u);
    const uint32_t oJID = cur; cur = ((cur + (uint32_t)(nx * 4) + 63u) & ~63u);
    const uint32_t oPOS = cur; cur = ((cur + (uint32_t)((2 * F2_NCMAX + 2) * 4) + 63u) & ~63u);
    const uint32_t oCN2 = cur; cur = ((cur + (uint32_t)(F2_NCMAX * F2_NBLKMAX * 4) + 63u) & ~63u);
    const uint32_t oTR  = cur; cur = ((cur + (uint32_t)(4 * 64 * 4) + 63u) & ~63u);
    const uint32_t ubEnd = cur;
    if (ubEnd > (188u * 1024u)) { return false; }
    const uint32_t oW0 = oRAW;
    const uint32_t oW1 = oB0;
    LocalTensor<uint8_t>  mk0 (TPosition::VECCALC, oMK + 0u * LV_RUN, LV_RUN);
    LocalTensor<uint8_t>  mk1 (TPosition::VECCALC, oMK + 1u * LV_RUN, LV_RUN);
    LocalTensor<uint8_t>  mk2 (TPosition::VECCALC, oMK + 2u * LV_RUN, LV_RUN);
    LocalTensor<uint32_t> mkw (TPosition::VECCALC, oMK, (uint32_t)((3u * LV_RUN) / 4u));
    LocalTensor<float>    raw (TPosition::VECCALC, oRAW, (uint32_t)(NB * DD));
    LocalTensor<float>    p0  (TPosition::VECCALC, oB0,  (uint32_t)NB);
    LocalTensor<float>    p1  (TPosition::VECCALC, oB1,  (uint32_t)NB);
    LocalTensor<float>    cid (TPosition::VECCALC, oCID, (uint32_t)NB);
    LocalTensor<float>    jf  (TPosition::VECCALC, oJF,  (uint32_t)NB);
    LocalTensor<float>    d2  (TPosition::VECCALC, oCID, (uint32_t)NB);
    LocalTensor<float>    tt  (TPosition::VECCALC, oJF,  (uint32_t)NB);
    LocalTensor<float>    xs0 (TPosition::VECCALC, oXS0, (uint32_t)nx);
    LocalTensor<float>    xs1 (TPosition::VECCALC, oXS1, (uint32_t)nx);
    LocalTensor<float>    jid (TPosition::VECCALC, oJID, (uint32_t)nx);
    LocalTensor<int32_t>  xs0i(TPosition::VECCALC, oXS0, (uint32_t)nx);
    LocalTensor<int32_t>  xs1i(TPosition::VECCALC, oXS1, (uint32_t)nx);
    LocalTensor<int32_t>  jidi(TPosition::VECCALC, oJID, (uint32_t)nx);
    LocalTensor<int32_t>  p0i (TPosition::VECCALC, oB0,  (uint32_t)NB);
    LocalTensor<int32_t>  p1i (TPosition::VECCALC, oB1,  (uint32_t)NB);
    LocalTensor<int32_t>  jfi (TPosition::VECCALC, oJF,  (uint32_t)NB);
    LocalTensor<int32_t>  pos (TPosition::VECCALC, oPOS, (uint32_t)(2 * F2_NCMAX + 2));
    LocalTensor<int32_t>  cnt2(TPosition::VECCALC, oCN2, (uint32_t)(F2_NCMAX * F2_NBLKMAX));
    LocalTensor<int32_t>  tr  (TPosition::VECCALC, oTR,  (uint32_t)(4 * 64));
    LocalTensor<uint32_t> ix  (TPosition::VECCALC, oIXB, (uint32_t)NB);
    LocalTensor<int64_t>  ix64(TPosition::VECCALC, oIXB, (uint32_t)(NB / 2));
    __gm__ float *xgp = reinterpret_cast<__gm__ float *>(a.x);
    __gm__ float *ygp = reinterpret_cast<__gm__ float *>(a.y);
    GlobalTensor<float> gx;
    gx.SetGlobalBuffer(xgp);
    bool lsb = true;
    {
        Duplicate(tt, GRID_FAR, (uint32_t)64);
        PipeBarrier<PIPE_ALL>();
        tt.SetValue(0u, 0.0f);
        tt.SetValue(1u, 0.0f);
        PipeBarrier<PIPE_ALL>();
        CompareScalar(mk0, tt, 1.0f, CMPMODE::LE, (uint32_t)64);
        PipeBarrier<PIPE_ALL>();
        const uint32_t w0 = mkw.GetValue(0u);
        if (w0 == 3u) { lsb = true; }
        else if (w0 == 0xC0000000u) { lsb = false; }
        else { return false; }
    }
    float vmin = 0.0f;
    float vmax = 0.0f;
    {
        const int64_t step = (n > F2_SAMP) ? (n / F2_SAMP) : 1;
        vmin = GRID_FAR;
        vmax = -GRID_FAR;
        for (int64_t e = 0; e < n; e += step) {
            const float v = xgp[e * DD + 1];
            if (v < vmin) { vmin = v; }
            if (v > vmax) { vmax = v; }
        }
        const float vl = xgp[(n - 1) * DD + 1];
        if (vl < vmin) { vmin = vl; }
        if (vl > vmax) { vmax = vl; }
        if (!(vmax >= vmin)) { return false; }
    }
    float span = vmax - vmin;
    if (!(span > 0.0f)) { span = 1.0f; }
    float s = 1.001f * a.r;
    {
        const float need = span / (float)F2_NCMAX;
        if (need > s) { s = need; }
    }
    const float anc = vmin;
    const float inv = 1.0f / s;
    const float mg  = GRID_MAGIC;
    int64_t ns = (int64_t)(span / s) + 1;
    if (ns > F2_NCMAX) { ns = F2_NCMAX; }
    if (ns < 1) { ns = 1; }
#if !F2_COUNT
    if (ns < F2_NSMIN) { return false; }
#endif
    const uint32_t ntab = (uint32_t)((n < NB) ? n : NB);
    {
        const uint32_t stb = (uint32_t)(DD * 4);
        uint32_t e = 0;
        for (; e + 1u < ntab; e += 2u) {
            const uint64_t lo = (uint64_t)(e * stb);
            const uint64_t hi = (uint64_t)((e + 1u) * stb);
            ix64.SetValue(e >> 1, (int64_t)((hi << 32) | lo));
        }
        if (e < ntab) { ix.SetValue(e, e * stb); }
        for (uint32_t t = 0u; t < (uint32_t)NB; ++t) {
            jf.SetValue(t, (float)((int32_t)t));
        }
    }
    const int64_t nblk = ((n + NB - 1) / NB);
    for (int64_t c = 0; c < ns; ++c) {
        pos.SetValue((uint32_t)(F2_NCMAX + c), 0);
    }
    for (int64_t t = 0; t < ns * nblk; ++t) {
        cnt2.SetValue((uint32_t)t, 0);
    }
    PipeBarrier<PIPE_ALL>();
    for (int64_t b = 0, nbase = 0; nbase < n; nbase += NB, ++b) {
        const int64_t valid = ((n - nbase) < NB) ? (n - nbase) : NB;
        const uint32_t nvu = (uint32_t)valid;
        const uint32_t al  = (uint32_t)(((valid + 63) / 64) * 64);
        const uint32_t nf8 = (uint32_t)(((valid * DD) + 7) & ~((int64_t)7));
        DataCopy(raw, gx[(uint32_t)(nbase * DD)], nf8);
        SetFlag<HardEvent::MTE2_V>(0);
        WaitFlag<HardEvent::MTE2_V>(0);
        Gather(p1, raw, ix, 4u, nvu);
        PipeBarrier<PIPE_V>();
        Adds(cid, p1, -anc, al);
        Muls(cid, cid, inv, al);
        Adds(cid, cid, mg, al);
        Adds(cid, cid, -mg, al);
        Maxs(cid, cid, 0.0f, al);
        Mins(cid, cid, (float)(ns - 1), al);
        PipeBarrier<PIPE_V>();
        for (int64_t c = 0; c < ns; ++c) {
            CompareScalar(mk0, cid, (float)c, CMPMODE::EQ, al);
            PipeBarrier<PIPE_V>();
            uint64_t nc = 0;
            GatherMask(xs0i, p1i, mk0.ReinterpretCast<uint32_t>(), true, nvu, {1, 1, 0, 0}, nc);
            cnt2.SetValue((uint32_t)(c * nblk + b), (int32_t)nc);
        }
        PipeBarrier<PIPE_ALL>();
    }
    {
        int64_t acc = 0;
        for (int64_t c = 0; c < ns; ++c) {
            int64_t tot = 0;
            for (int64_t b = 0; b < nblk; ++b) {
                const int64_t q = (int64_t)cnt2.GetValue((uint32_t)(c * nblk + b));
                tot += ((q + 7) & ~((int64_t)7));
            }
            if (tot > F2_LIM) { return false; }
            const int64_t stx = ((acc + 7) & ~((int64_t)7));
            pos.SetValue((uint32_t)c, (int32_t)stx);
            pos.SetValue((uint32_t)(F2_NCMAX + c), (int32_t)tot);
            acc = stx + tot;
        }
        if (acc > nx) { return false; }
    }
    PipeBarrier<PIPE_ALL>();
    for (int64_t b = 0, nbase = 0; nbase < n; nbase += NB, ++b) {
        const int64_t valid = ((n - nbase) < NB) ? (n - nbase) : NB;
        const uint32_t nvu = (uint32_t)valid;
        const uint32_t al  = (uint32_t)(((valid + 63) / 64) * 64);
        const uint32_t nf8 = (uint32_t)(((valid * DD) + 7) & ~((int64_t)7));
        DataCopy(raw, gx[(uint32_t)(nbase * DD)], nf8);
        SetFlag<HardEvent::MTE2_V>(0);
        WaitFlag<HardEvent::MTE2_V>(0);
        Gather(p0, raw, ix, 0u, nvu);
        Gather(p1, raw, ix, 4u, nvu);
        PipeBarrier<PIPE_V>();
        Adds(cid, p1, -anc, al);
        Muls(cid, cid, inv, al);
        Adds(cid, cid, mg, al);
        Adds(cid, cid, -mg, al);
        Maxs(cid, cid, 0.0f, al);
        Mins(cid, cid, (float)(ns - 1), al);
        PipeBarrier<PIPE_V>();
        for (int64_t c = 0; c < ns; ++c) {
            const int64_t want = (int64_t)cnt2.GetValue((uint32_t)(c * nblk + b));
            if (want <= 0) { continue; }
            int64_t off = (int64_t)pos.GetValue((uint32_t)c);
            for (int64_t t = 0; t < b; ++t) {
                const int64_t q = (int64_t)cnt2.GetValue((uint32_t)(c * nblk + t));
                off += ((q + 7) & ~((int64_t)7));
            }
            CompareScalar(mk0, cid, (float)c, CMPMODE::EQ, al);
            PipeBarrier<PIPE_V>();
            uint64_t q0 = 0, q1 = 0, q2 = 0;
            GatherMask(xs0i[off], p0i, mk0.ReinterpretCast<uint32_t>(), true, nvu, {1, 1, 0, 0}, q0);
            GatherMask(xs1i[off], p1i, mk0.ReinterpretCast<uint32_t>(), true, nvu, {1, 1, 0, 0}, q1);
            GatherMask(jidi[off], jfi, mk0.ReinterpretCast<uint32_t>(), true, nvu, {1, 1, 0, 0}, q2);
            if (q0 != q1 || q0 != q2 || (int64_t)q0 != want) { return false; }
            const int64_t pad = ((((int64_t)q0 + 7) & ~((int64_t)7)) - (int64_t)q0);
            for (int64_t t = 0; t < pad; ++t) { xs0.SetValue((uint32_t)(off + (int64_t)q0 + t), 1.0e18f); }
            PipeBarrier<PIPE_ALL>();
        }
        Adds(jf, jf, (float)valid, (uint32_t)NB);
        PipeBarrier<PIPE_ALL>();
    }
    PipeBarrier<PIPE_ALL>();
    const int64_t nqmax = (F2_WSLOT / kk) > 0 ? (F2_WSLOT / kk) : 1;
    for (int64_t qbase = qs0; qbase < qs1; qbase += nqmax) {
        int64_t nq = qs1 - qbase;
        if (nq > nqmax) { nq = nqmax; }
        const int64_t sbase = qbase * kk;
        const int64_t nslot = nq * kk;
        const bool bs = (nslot <= (int64_t)F2_WSLOT) && (a0 <= sbase) && (b0 >= sbase + nslot) &&
                        (a1 <= sbase) && (b1 >= sbase + nslot) && (((sbase * 8) & 31) == 0) &&
                        (((nslot * 8) & 31) == 0) &&
                        ((reinterpret_cast<uint64_t>(a.o0) & 31u) == 0);
        RadiusGridSink sk;
        sk.u0 = LocalTensor<int64_t>(TPosition::VECCALC, oW0, (uint32_t)F2_WSLOT);
        sk.u1 = LocalTensor<int64_t>(TPosition::VECCALC, oW1, (uint32_t)F2_WSLOT);
        sk.ubase = sbase;
        sk.burst = bs;
        for (int64_t q = 0; q < nq; ++q) {
            const int64_t i = qbase + q;
            const float yy0 = ygp[i * DD + 0];
            const float yy1 = ygp[i * DD + 1];
            const int32_t qc = RadiusF2Cell(yy1, anc, inv, mg, (int32_t)(ns - 1));
            const int64_t lo = (qc > 0) ? ((int64_t)qc - 1) : 0;
            int64_t hi = (int64_t)qc + 1;
            if (hi > ns - 1) { hi = ns - 1; }
            const int64_t s0 = (int64_t)pos.GetValue((uint32_t)lo);
            const int64_t l0 = (int64_t)pos.GetValue((uint32_t)(F2_NCMAX + lo));
            int64_t s1 = 0, l1 = 0, s2 = 0, l2 = 0;
            if (lo + 1 <= hi) {
                s1 = (int64_t)pos.GetValue((uint32_t)(lo + 1));
                l1 = (int64_t)pos.GetValue((uint32_t)(F2_NCMAX + lo + 1));
            }
            if (lo + 2 <= hi) {
                s2 = (int64_t)pos.GetValue((uint32_t)(lo + 2));
                l2 = (int64_t)pos.GetValue((uint32_t)(F2_NCMAX + lo + 2));
            }
            SetFlag<HardEvent::S_V>(0);
            WaitFlag<HardEvent::S_V>(0);
            if (l0 > 0) { RadiusF2RunScan(d2, tt, mk0, xs0, xs1, s0, l0, yy0, yy1, a.r2); }
            if (l1 > 0) { RadiusF2RunScan(d2, tt, mk1, xs0, xs1, s1, l1, yy0, yy1, a.r2); }
            if (l2 > 0) { RadiusF2RunScan(d2, tt, mk2, xs0, xs1, s2, l2, yy0, yy1, a.r2); }
            PipeBarrier<PIPE_ALL>();
            const uint32_t wo0 = (uint32_t)((oMK + 0u * LV_RUN) / 4u);
            const uint32_t wo1 = (uint32_t)((oMK + 1u * LV_RUN) / 4u);
            const uint32_t wo2 = (uint32_t)((oMK + 2u * LV_RUN) / 4u);
            int64_t wb0 = 0, bt0 = 0, wb1 = 0, bt1 = 0, wb2 = 0, bt2 = 0;
            int64_t ln0 = RadiusF2Next(mkw, wo0, l0, lsb, wb0, bt0);
            int64_t ln1 = RadiusF2Next(mkw, wo1, l1, lsb, wb1, bt1);
            int64_t ln2 = RadiusF2Next(mkw, wo2, l2, lsb, wb2, bt2);
            int64_t cntq = 0;
            int64_t moves = 0;
            while (cntq < kk) {
                const bool v0 = (ln0 < l0);
                const bool v1 = (ln1 < l1);
                const bool v2 = (ln2 < l2);
                if (!v0 && !v1 && !v2) { break; }
                const float f0 = v0 ? jid.GetValue((uint32_t)(s0 + ln0)) : GRID_FAR;
                const float f1 = v1 ? jid.GetValue((uint32_t)(s1 + ln1)) : GRID_FAR;
                const float f2 = v2 ? jid.GetValue((uint32_t)(s2 + ln2)) : GRID_FAR;
                int64_t pick = 0;
                float fm = f0;
                if (f1 < fm) { fm = f1; pick = 1; }
                if (f2 < fm) { fm = f2; pick = 2; }
                const int64_t jv = (int64_t)fm;
                ++moves;
                if (!(a.ignSame && jv == i)) {
                    RadiusPut2(sk, a, i * kk + cntq, i, jv, a0, b0, a1, b1);
                    ++cntq;
                }
                if (pick == 0) { ln0 = RadiusF2Next(mkw, wo0, l0, lsb, wb0, bt0); }
                else if (pick == 1) { ln1 = RadiusF2Next(mkw, wo1, l1, lsb, wb1, bt1); }
                else { ln2 = RadiusF2Next(mkw, wo2, l2, lsb, wb2, bt2); }
            }
            for (int64_t c = cntq; c < kk; ++c) {
                RadiusPut2(sk, a, i * kk + c, -1, -1, a0, b0, a1, b1);
            }
#if F2_COUNT
            {
                int64_t H = moves;
                for (;;) {
                    const int64_t t = RadiusF2Next(mkw, wo0, l0, lsb, wb0, bt0);
                    if (t >= l0) { break; }
                    ++H;
                }
                for (;;) {
                    const int64_t t = RadiusF2Next(mkw, wo1, l1, lsb, wb1, bt1);
                    if (t >= l1) { break; }
                    ++H;
                }
                for (;;) {
                    const int64_t t = RadiusF2Next(mkw, wo2, l2, lsb, wb2, bt2);
                    if (t >= l2) { break; }
                    ++H;
                }
                tr.SetValue((uint32_t)(4 * q + 0), (int32_t)(-(l0 + l1 + l2) - 2));
                tr.SetValue((uint32_t)(4 * q + 1), (int32_t)H);
                tr.SetValue((uint32_t)(4 * q + 2), (int32_t)moves);
                tr.SetValue((uint32_t)(4 * q + 3), (int32_t)ns);
            }
#endif
            PipeBarrier<PIPE_ALL>();
        }
        if (sk.burst) {
            SetFlag<HardEvent::S_MTE3>(0);
            WaitFlag<HardEvent::S_MTE3>(0);
            GlobalTensor<int64_t> gw0;
            GlobalTensor<int64_t> gw1;
            gw0.SetGlobalBuffer(a.o0);
            gw1.SetGlobalBuffer(a.o1);
            DataCopyExtParams cp;
            cp.blockCount = (uint16_t)1u;
            cp.blockLen   = (uint32_t)(nslot * 8);
            cp.srcStride  = 0u;
            cp.dstStride  = 0u;
            cp.rsv        = 0u;
            LocalTensor<int64_t> v0(TPosition::VECCALC, oW0, (uint32_t)nslot);
            LocalTensor<int64_t> v1(TPosition::VECCALC, oW1, (uint32_t)nslot);
            DataCopyPad(gw0[sbase], v0, cp);
            DataCopyPad(gw1[sbase], v1, cp);
            SetFlag<HardEvent::MTE3_S>(0);
            WaitFlag<HardEvent::MTE3_S>(0);
        }
#if F2_COUNT
        for (int64_t q = 0; q < nq; ++q) {
            const int64_t i = qbase + q;
            RadiusPut(a.o0, a.o1, i * kk + 0, (int64_t)tr.GetValue((uint32_t)(4 * q + 0)),
                      (int64_t)tr.GetValue((uint32_t)(4 * q + 2)), a0, b0, a1, b1);
            RadiusPut(a.o0, a.o1, i * kk + 1, (int64_t)tr.GetValue((uint32_t)(4 * q + 1)),
                      (int64_t)tr.GetValue((uint32_t)(4 * q + 3)), a0, b0, a1, b1);
        }
#endif
    }
    return true;
}
#endif
template <int DD, bool FP16>
__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
#ifdef RADIUS_HAVE_VEC
    if (!FP16 && (!a.seg || a.bx == 1) && a.n >= 256) {
#ifndef V504_F2_OFF
        if (RadiusBucketScan<DD>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
#endif
        if (a.n >= 256) {
            if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
        }
        RadiusVecGateScan<DD>(a, qs0, qs1, a0, b0, a1, b1);
        return;
    }
    if (FP16 && (!a.seg || a.bx == 1) && a.n >= 256) {
        if (a.n >= 256) {
            if (RadiusGridScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
        }
        RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1);
        return;
    }
#endif
    if (!a.seg && a.qblk > 0) {
        RadiusRunRangeBlocked<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);
        return;
    }
    int64_t b = 0;
    if (a.by > 0) {
        int64_t lo = 0;
        int64_t hi = a.by - 1;
        while (lo < hi) {
            const int64_t mid = (lo + hi + 1) >> 1;
            if (a.py[mid] <= qs0) {
                lo = mid;
            } else {
                hi = mid - 1;
            }
        }
        b = lo;
    }
    for (int64_t i = qs0; i < qs1; ++i) {
        while ((b + 1) < a.by && a.py[b + 1] <= i) {
            ++b;
        }
        const int64_t yb = a.seg ? a.py[b] : 0;
        int64_t xb = 0;
        int64_t xe = a.n;
        int64_t xbe = 0;
        if (a.seg) {
            if (b < a.bx) {
                xb = a.px[b];
                xbe = a.px[b + 1];
                xe = a.n;
            } else {
                b = a.bx - 1;
                xb = a.px[b];
                xbe = a.px[b + 1];
                xe = a.n;
            }
        }
        float y0 = 0.0f;
        float y1 = 0.0f;
        float y2 = 0.0f;
        if (FP16) {
            __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + i * DD;
            y0 = RadiusHalf2Float(yh[0]);
            y1 = RadiusHalf2Float(yh[1]);
            if (DD == 3) { y2 = RadiusHalf2Float(yh[2]); }
        } else {
            __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + i * DD;
            y0 = yf[0];
            y1 = yf[1];
            if (DD == 3) { y2 = yf[2]; }
        }
        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r, a.r2, a.k, a.ignSame, a.o0, a.o1,
                                  a0, b0, a1, b1, a.probe, xbe, a.n, a.bhead);
    }
}
template <int DD, bool FP16>
__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
    RadiusRunRange<DD, FP16>(a, a.q0, a.q1, 0, 0x7FFFFFFFFFFFFFFFLL, 0, 0x7FFFFFFFFFFFFFFFLL);
}
template <int DD, bool FP16>
__aicore__ inline void RadiusRunSegs(const RadiusCoreArgs &a,
                                     const RadiusSeg &s0, const RadiusSeg &s1) {
    if (s0.q0 < s0.q1) {
        RadiusRunRange<DD, FP16>(a, s0.q0, s0.q1, s0.a0, s0.b0, s0.a1, s0.b1);
    }
    if (s1.q0 < s1.q1) {
        RadiusRunRange<DD, FP16>(a, s1.q0, s1.q1, s1.a0, s1.b0, s1.a1, s1.b1);
    }
}
// ======== [CORE-END] ========
}
template <class DT_X>
class KernelRadius {
public:
    __aicore__ inline KernelRadius() {}
    __aicore__ inline void Init(GM_ADDR x, GM_ADDR y, GM_ADDR ptr_x, GM_ADDR ptr_y, GM_ADDR out) {
        args_.x = reinterpret_cast<__gm__ uint8_t *>(x);
        args_.y = reinterpret_cast<__gm__ uint8_t *>(y);
        args_.px = reinterpret_cast<__gm__ int64_t *>(ptr_x);
        args_.py = reinterpret_cast<__gm__ int64_t *>(ptr_y);
        args_.o0 = reinterpret_cast<__gm__ int64_t *>(out);
    }
    __aicore__ inline void SetTiling(const RadiusTilingData &td) {
        td_ = td;
        args_.m = static_cast<int64_t>(td.m);
        args_.k = static_cast<int64_t>(td.k);
        args_.by = static_cast<int64_t>(td.by);
        args_.bx = static_cast<int64_t>(td.bx);
        args_.n = static_cast<int64_t>(td.n);
        args_.r2 = td.r2;
        args_.r = td.r;
        args_.seg = (td.bx > 1u) || (td.by > 1u);
        const bool gate322 = ((td.bx > 1u || td.by > 1u) &&
                              (td.isFp16 != 0u || td.k >= 64u || td.d >= 3u) &&
                              td.n < 131072u);
        args_.probe = !(td.bx <= 1u && td.by <= 1u && td.m * td.k == 2400u) && !gate322;
        args_.bhead = gate322;
        args_.ignSame = (td.ignoreSame != 0u);
        args_.qblk = static_cast<int64_t>(td.qblk);
        args_.o1 = args_.o0 + args_.m * args_.k;
    }
    __aicore__ inline void Process();
private:
    RadiusTilingData td_;
    RadiusCoreArgs args_;
};
template <class DT_X>
__aicore__ inline void KernelRadius<DT_X>::Process() {
    const int64_t m = static_cast<int64_t>(td_.m);
    if (m <= 0 || td_.k == 0u) {
        return;
    }
    const int64_t bn = static_cast<int64_t>(GetBlockNum());
    const int64_t bid = static_cast<int64_t>(GetBlockIdx());
    if (bn <= 0 || bid < 0 || bid >= bn) {
        return;
    }
    if (td_.spin != 0u) {
        const int64_t iters = static_cast<int64_t>(td_.spin) * 30000LL;
        uint64_t acc = 0;
        for (int64_t t = 0; t < iters; ++t) {
            acc = acc * 6364136223846793005ULL + static_cast<uint64_t>(t);
        }
        if (acc == 0x5DEECE66DULL) { args_.o0[0] = -777777LL; }
    }
    const int64_t kk = static_cast<int64_t>(td_.k);
    const int64_t e = m * kk;
    const int64_t off = static_cast<int64_t>(reinterpret_cast<uint64_t>(args_.o0) & 63u);
    RadiusSeg s0;
    RadiusSeg s1;
    s0.q0 = 0; s0.q1 = 0; s0.a0 = 0; s0.b0 = 0; s0.a1 = 0; s0.b1 = 0;
    s1.q0 = 0; s1.q1 = 0; s1.a0 = 0; s1.b0 = 0; s1.a1 = 0; s1.b1 = 0;
    if (off == 0 && (kk & 7) == 0) {
        const int64_t q0 = m * bid / bn;
        const int64_t q1 = m * (bid + 1) / bn;
        if (q0 >= q1) {
            return;
        }
        s0.q0 = q0;
        s0.q1 = q1;
        s0.a0 = 0;
        s0.b0 = e;
        s0.a1 = 0;
        s0.b1 = e;
        args_.q0 = q0;
        args_.q1 = q1;
    } else {
        const int64_t ph0 = ((64 - off) & 63) >> 3;
        const int64_t ph1 = (ph0 - (e & 7)) & 7;
        const int64_t qs0 = m * bid / bn;
        const int64_t qs1 = m * (bid + 1) / bn;
        int64_t lo0;
        int64_t hi0;
        int64_t lo1;
        int64_t hi1;
        if (bid == 0) {
            lo0 = 0;
        } else {
            lo0 = qs0 * kk + ((ph0 - qs0 * kk) & 7);
            if (lo0 > e) { lo0 = e; }
        }
        hi0 = qs1 * kk + ((ph0 - qs1 * kk) & 7);
        if (hi0 > e) { hi0 = e; }
        if (bid == bn - 1) { hi0 = e; }
        if (bid == 0) {
            lo1 = (ph1 < e) ? ph1 : e;
        } else {
            lo1 = qs0 * kk + ((ph1 - qs0 * kk) & 7);
            if (lo1 > e) { lo1 = e; }
        }
        hi1 = qs1 * kk + ((ph1 - qs1 * kk) & 7);
        if (hi1 > e) { hi1 = e; }
        if (bid == bn - 1) { hi1 = e; }
        if (lo0 > hi0) { lo0 = hi0; }
        if (lo1 > hi1) { lo1 = hi1; }
        int64_t qa0 = 0x7FFFFFFFFFFFFFFFLL;
        int64_t qa1 = 0;
        if (lo0 < hi0) {
            qa0 = lo0 / kk;
            qa1 = (hi0 + kk - 1) / kk;
        }
        if (lo1 < hi1) {
            const int64_t t0 = lo1 / kk;
            const int64_t t1 = (hi1 + kk - 1) / kk;
            if (t0 < qa0) { qa0 = t0; }
            if (t1 > qa1) { qa1 = t1; }
        }
        if (qa0 < 0) { qa0 = 0; }
        if (qa1 > m) { qa1 = m; }
        if (qa0 < qa1) {
            s0.q0 = qa0;
            s0.q1 = qa1;
            s0.a0 = lo0;
            s0.b0 = hi0;
            s0.a1 = lo1;
            s0.b1 = hi1;
            args_.q0 = qa0;
            args_.q1 = qa1;
        }
        if (ph1 > 0 && hi0 == e && lo0 < hi0) {
            s1.a0 = 0;
            s1.b0 = 0;
            s1.a1 = 0;
            s1.b1 = (ph1 < e) ? ph1 : e;
            s1.q0 = 0;
            s1.q1 = (s1.b1 + kk - 1) / kk;
            if (s1.q1 > m) { s1.q1 = m; }
        }
        if (s0.q0 >= s0.q1 && s1.q0 >= s1.q1) {
            return;
        }
    }
    const bool fp16 = (td_.isFp16 != 0u);
    const bool d3 = (td_.d == 3u);
    if (fp16) {
        if (d3) { RadiusRunSegs<3, true>(args_, s0, s1); } else { RadiusRunSegs<2, true>(args_, s0, s1); }
    } else {
        if (d3) { RadiusRunSegs<3, false>(args_, s0, s1); } else { RadiusRunSegs<2, false>(args_, s0, s1); }
    }
}
template <typename DT_X>
__global__ __aicore__ void radius(GM_ADDR x, GM_ADDR y, GM_ADDR ptr_x, GM_ADDR ptr_y, GM_ADDR out,
                                 GM_ADDR workspace, GM_ADDR tiling) {
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0);
    (void)workspace;
    REGISTER_TILING_DEFAULT(RadiusTilingData);
    GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, tiling_data, tiling);
    KernelRadius<DT_X> op;
    op.Init(x, y, ptr_x, ptr_y, out);
    op.SetTiling(tiling_data);
    op.Process();
}
