# -*- coding: utf-8 -*-
"""Generate ops/radius/v1002-zero (from-scratch kernel + reused skeleton)."""
import io, os, shutil

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v940-c2vec')
DST = os.path.join(ROOT, 'ops', 'radius', 'v1002-zero')

Y = chr(96)  # backtick, avoid accidental markdown escaping


def w(path, text):
    d = os.path.dirname(path)
    if not os.path.isdir(d):
        os.makedirs(d)
    with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)


KERNEL = r'''// =====================================================================
// [v1002-zero]  CANN / Ascend C  --  op "radius" (04 点云计算)
//
//   从零，非派生。只保留四样东西的"形状"（编译骨架 / ABI）：
//     ① op_host 三段式；② RadiusTilingData；③ tiling_key_radius.h；④ 本文件的内核入口签名。
//   内核体全部重写。
//
//   与在榜包 v940-c2vec 的结构差别（一句话）：
//     v940 = "造候选(桶/格/门) -> 逐候选中标量复核 -> 压实 -> 逐命中标量落盘"，
//     本包 = "**一遍精确**：x 平铺进 UB、逐查询整块算 d^2、CompareScalar 出位图、
//             位图按 LSB-first 直接标量位扫描取前 k 个命中、输出行在 UB 里整行模板化后整行 DMA 出去"。
//     没有候选、没有复核、没有 GatherMask、没有每查询 V->S。
//
//   语义契约（逐条照题面，不可改）：
//     · 每个查询 y_q 在它所在 batch 的点集里找 dist^2 <= r^2（距离按题面式子、**同加序**）
//     · first-K 按**扫描序**截断（升序 j，收满 k 即停），不是最近 K
//     · 未命中槽位写 (-1,-1)；out 是 int64
//     · r == 0（严格 r <= 0）⇒ 该查询整段 (-1,-1)
//     · ignore_same_index 按**全局号** j == i 剔除
//     · 单 batch 时题面钉死 ptr_x = [0, N]
//     · 扫描窗：本包与在榜内核同族 —— 以 px[b] 为起点环绕 [px[b], n) ++ [0, px[b])
//       （单 batch 时 px[0] = 0 ⇒ 退化成 [0, n) 一次升序，与判题参考实现逐字节一致）
//
//   [UNVERIFIED] 本文件没有任何真机读数。所有性能陈述见 NOTES.md / REPORT.md。
// =====================================================================
#include "kernel_operator.h"
#include "radius_tiling.h"
#include "tiling_key_radius.h"

#define RADIUS_HAVE_VEC 1

using namespace AscendC;

namespace {
// ======== [CORE-BEGIN] ========
struct RadiusCoreArgs {
    int64_t m, k, by, bx, n, q0, q1;
    float   r2;
    float   r = 0.0f;
    bool    ignSame;
    __gm__ uint8_t *x, *y;
    __gm__ int64_t *px, *py;
    bool    seg = false;
    bool    probe = false;
    bool    bhead = false;
    __gm__ int64_t *o0, *o1;
    int64_t qblk = 0, n0 = 0, head = 0;
};

__aicore__ inline float RzBitsToFloat(uint32_t u) {
    union { uint32_t u; float f; } cv;
    cv.u = u;
    return cv.f;
}

// fp16 -> fp32 手写位变换（不依赖编译器半精度内建；与 numpy float16->float32 逐位一致）
__aicore__ inline float RzHalf2Float(uint16_t h) {
    uint32_t s = (static_cast<uint32_t>(h) & 0x8000u) << 16;
    uint32_t e = (static_cast<uint32_t>(h) >> 10) & 0x1Fu;
    uint32_t m = static_cast<uint32_t>(h) & 0x3FFu;
    if (e == 0u) {
        if (m == 0u) { return RzBitsToFloat(s); }
        uint32_t shift = 0u;
        while ((m & 0x400u) == 0u) { m <<= 1; ++shift; }
        m &= 0x3FFu;
        return RzBitsToFloat(s | ((113u - shift) << 23) | (m << 13));
    }
    if (e == 31u) { return RzBitsToFloat(s | 0x7F800000u | (m << 13)); }
    return RzBitsToFloat(s | ((e + 112u) << 23) | (m << 13));
}

// 一对点的平方距离；加序必须与题面/参考实现一致：(a0^2 + a1^2) + a2^2
template <int DD, bool FP16>
__aicore__ inline float RzD2(__gm__ uint8_t *base, int64_t j, float y0, float y1, float y2) {
    if (FP16) {
        __gm__ uint16_t *p = reinterpret_cast<__gm__ uint16_t *>(base) + j * DD;
        float a0 = RzHalf2Float(p[0]) - y0;
        float a1 = RzHalf2Float(p[1]) - y1;
        float d2 = a0 * a0 + a1 * a1;
        if (DD == 3) { float a2 = RzHalf2Float(p[2]) - y2; d2 = d2 + a2 * a2; }
        return d2;
    }
    __gm__ float *p = reinterpret_cast<__gm__ float *>(base) + j * DD;
    float a0 = p[0] - y0;
    float a1 = p[1] - y1;
    float d2 = a0 * a0 + a1 * a1;
    if (DD == 3) { float a2 = p[2] - y2; d2 = d2 + a2 * a2; }
    return d2;
}

__aicore__ inline void RzPut(__gm__ int64_t *o0, __gm__ int64_t *o1, int64_t s,
                             int64_t vi, int64_t vj,
                             int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    if (s >= a0 && s < b0) { o0[s] = vi; }
    if (s >= a1 && s < b1) { o1[s] = vj; }
}

// 查询 i 所在 batch 的 x 窗口起点（px[b]）；找不到就夹到最后一个 batch。
__aicore__ inline int64_t RzBatchStart(const RadiusCoreArgs &a, int64_t i, int64_t &xe) {
    int64_t b = 0;
    if (a.by > 0) {
        int64_t lo = 0, hi = a.by - 1;
        while (lo < hi) {
            int64_t mid = (lo + hi + 1) >> 1;
            if (a.py[mid] <= i) { lo = mid; } else { hi = mid - 1; }
        }
        b = lo;
    }
    xe = (a.bx > b + 1) ? a.px[b + 1] : a.n;
    if (xe > a.n) { xe = a.n; }
    int64_t xb = (a.bx > b) ? a.px[b] : 0;
    if (xb < 0) { xb = 0; }
    if (xb > a.n) { xb = a.n; }
    return xb;
}

// ---------------------------------------------------------------------
// 基准臂（A 列 / 回退臂）：逐查询标量链。它就是本地 oracle。
// ---------------------------------------------------------------------
template <int DD, bool FP16>
__aicore__ void RzChain(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                        int64_t g0, int64_t gb0, int64_t g1, int64_t gb1) {
    const int64_t k = a.k;
    const int64_t n = a.n;
    if (k <= 0) { return; }
    const bool canScan = (a.r > 0.0f) || (a.r2 > 0.0f);
    for (int64_t i = qs0; i < qs1; ++i) {
        const int64_t slot = i * k;
        float y0 = 0.0f, y1 = 0.0f, y2 = 0.0f;
        if (FP16) {
            __gm__ uint16_t *yp = reinterpret_cast<__gm__ uint16_t *>(a.y) + i * DD;
            y0 = RzHalf2Float(yp[0]);
            y1 = RzHalf2Float(yp[1]);
            if (DD == 3) { y2 = RzHalf2Float(yp[2]); }
        } else {
            __gm__ float *yp = reinterpret_cast<__gm__ float *>(a.y) + i * DD;
            y0 = yp[0];
            y1 = yp[1];
            if (DD == 3) { y2 = yp[2]; }
        }
        int64_t xe = n;
        int64_t xb = RzBatchStart(a, i, xe);
        int64_t cnt = 0;
        if (canScan) {
            for (int64_t pass = 0; pass < 2 && cnt < k; ++pass) {
                const int64_t jb = (pass == 0) ? xb : 0;
                const int64_t je = (pass == 0) ? n : xb;
                for (int64_t j = jb; j < je; ++j) {
                    if (RzD2<DD, FP16>(a.x, j, y0, y1, y2) <= a.r2) {
                        if (!(a.ignSame && j == i)) {
                            RzPut(a.o0, a.o1, slot + cnt, i, j, g0, gb0, g1, gb1);
                            ++cnt;
                            if (cnt == k) { break; }
                        }
                    }
                }
            }
        }
        for (; cnt < k; ++cnt) {
            RzPut(a.o0, a.o1, slot + cnt, -1, -1, g0, gb0, g1, gb1);
        }
    }
}

#ifdef RADIUS_HAVE_VEC
// =====================================================================
// 新臂（B 列）：一遍精确 + 位图位扫描 + 整行模板化落盘
//   准入（全部满足才走，否则回退标量链 —— 本臂不改任何语义）：
//     单 batch、r2 > 0、0 < k <= RZ_KMAX、k % 4 == 0、n > 0
// =====================================================================
constexpr int64_t RZ_CH   = 2048;    // 每 tile 点数
constexpr int64_t RZ_QB   = 16;      // 每轮查询数（行缓冲深度）
constexpr int64_t RZ_KMAX = 128;     // 行缓冲槽数上限

// UB 静态布局（字节，全部 32 B 对齐；合计 128 KB < 192 KB）
constexpr uint32_t RZ_RAW  = 0;        // 交错点块（fp32: 4 B/元素；fp16: 2 B/元素）
constexpr uint32_t RZ_C0   = 24576;    // 平铺后第 0 分量
constexpr uint32_t RZ_C1   = 32768;
constexpr uint32_t RZ_C2   = 40960;
constexpr uint32_t RZ_D2   = 49152;
constexpr uint32_t RZ_TT   = 57344;
constexpr uint32_t RZ_CF   = 65536;    // fp16 解码目标（float，2048*3 元素 = 24576 B）
constexpr uint32_t RZ_IDX  = 90112;    // 交错->平面 字节偏移表（2048 * 4 = 8192 B）
constexpr uint32_t RZ_MK   = 98304;    // 位压缩掩码（2048 lane / 8 = 256 B）
constexpr uint32_t RZ_ROWI = 98816;    // int64 行缓冲（RZ_QB * RZ_KMAX * 8 = 16384 B）
constexpr uint32_t RZ_ROWJ = 115200;   // 合计 131584 B = 128.5 KB < 192 KB

__aicore__ inline uint32_t RzLsbPos(uint32_t w) {
    uint32_t b = 0u;
    if ((w & 0x0000FFFFu) == 0u) { b += 16u; w >>= 16; }
    if ((w & 0x000000FFu) == 0u) { b += 8u;  w >>= 8;  }
    if ((w & 0x0000000Fu) == 0u) { b += 4u;  w >>= 4;  }
    if ((w & 0x00000003u) == 0u) { b += 2u;  w >>= 2;  }
    if ((w & 0x00000001u) == 0u) { b += 1u; }
    return b;
}

template <int DD, bool FP16>
__aicore__ bool RzOnePass(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1) {
    const int64_t n = a.n;
    const int64_t k = a.k;
    const int64_t m = a.m;
    if (!(a.bx == 1 && a.by == 1)) { return false; }          // 多 batch 不接管
    if (a.bhead) { return false; }
    if (a.ignSame) { return false; }                          // j == i 自剔除交给标量链（保正确，不赌）
    if (!(a.r2 > 0.0f)) { return false; }                     // r <= 0 整段留空 -> 交给标量链
    if (!(k > 0 && k <= RZ_KMAX)) { return false; }
    if ((k & 3) != 0) { return false; }                       // 整行 DMA 需 k*8 % 32 == 0
    if (!(n > 0)) { return false; }
    if (!(qs0 >= 0 && qs1 <= m && qs0 < qs1)) { return false; }

    LocalTensor<float> raw (TPosition::VECCALC, RZ_RAW,  (uint32_t)(RZ_CH * DD));
    LocalTensor<float> cf  (TPosition::VECCALC, RZ_CF,   (uint32_t)(RZ_CH * DD));
    LocalTensor<float> c0  (TPosition::VECCALC, RZ_C0,   (uint32_t)RZ_CH);
    LocalTensor<float> c1  (TPosition::VECCALC, RZ_C1,   (uint32_t)RZ_CH);
    LocalTensor<float> c2  (TPosition::VECCALC, RZ_C2,   (uint32_t)RZ_CH);
    LocalTensor<float> d2  (TPosition::VECCALC, RZ_D2,   (uint32_t)RZ_CH);
    LocalTensor<float> tt  (TPosition::VECCALC, RZ_TT,   (uint32_t)RZ_CH);
    LocalTensor<uint8_t> mk(TPosition::VECCALC, RZ_MK,   (uint32_t)(RZ_CH / 8));
    LocalTensor<int64_t> ri(TPosition::VECCALC, RZ_ROWI, (uint32_t)(RZ_QB * RZ_KMAX));
    LocalTensor<int64_t> rj(TPosition::VECCALC, RZ_ROWJ, (uint32_t)(RZ_QB * RZ_KMAX));
    LocalTensor<int32_t> ri32 = ri.ReinterpretCast<int32_t>();
    LocalTensor<int32_t> rj32 = rj.ReinterpretCast<int32_t>();
    LocalTensor<uint32_t> mkw = mk.ReinterpretCast<uint32_t>();

    // 交错 -> 平面的字节偏移表（Gather 的 srcOffset/srcBaseAddr 都是**字节**域；
    //   这一形态是在榜内核真机 8/8 编过的那一条，逐字沿用同一约定）。
    LocalTensor<uint32_t> idx(TPosition::VECCALC, RZ_IDX, (uint32_t)RZ_CH);
    const uint32_t chN = (uint32_t)((n < RZ_CH) ? n : RZ_CH);
    for (uint32_t e = 0; e < chN; ++e) {
        idx.SetValue(e, e * (uint32_t)(DD * 4));
    }
    PipeBarrier<PIPE_ALL>();

    GlobalTensor<float> gxf;
    GlobalTensor<half>  gxh;
    GlobalTensor<int64_t> go0, go1;
    gxf.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.x));
    gxh.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(a.x));
    go0.SetGlobalBuffer(a.o0);
    go1.SetGlobalBuffer(a.o1);

    const int64_t nTile = (n + RZ_CH - 1) / RZ_CH;

    for (int64_t qb = qs0; qb < qs1; qb += RZ_QB) {
        const int64_t nq = ((qs1 - qb) < RZ_QB) ? (qs1 - qb) : RZ_QB;
        int64_t cnt[RZ_QB];
        int64_t done   = 0;
        int64_t remain = 0;
        // 行缓冲整行预填 (-1,-1)：int64 的 -1 是全 1，按 int32 双写即是 -1
        Duplicate(ri32, (int32_t)-1, (uint32_t)(RZ_QB * 2 * k));
        PipeBarrier<PIPE_V>();
        Duplicate(rj32, (int32_t)-1, (uint32_t)(RZ_QB * 2 * k));
        PipeBarrier<PIPE_V>();
        for (int64_t q = 0; q < nq; ++q) { cnt[q] = 0; }
        remain = nq;
        if (remain <= 0) { continue; }

        for (int64_t it = 0; it < nTile && done < nq; ++it) {
            const int64_t base  = it * RZ_CH;
            const int64_t valid = ((n - base) < RZ_CH) ? (n - base) : RZ_CH;
            const uint32_t nf   = (uint32_t)(valid * DD);
            const uint32_t nf8  = (nf + 7u) & ~7u;
            const uint32_t al   = (uint32_t)(((valid + 63) / 64) * 64);
            // ---- 取点子块（交错）----
            if (FP16) {
                LocalTensor<half> rawh(TPosition::VECCALC, RZ_RAW, (uint32_t)(RZ_CH * DD));
                DataCopy(rawh, gxh[(uint32_t)(base * DD)], nf8);
                SetFlag<HardEvent::MTE2_V>(0);
                WaitFlag<HardEvent::MTE2_V>(0);
                Duplicate(cf, 3.0e38f, (uint32_t)(RZ_CH * DD));
                PipeBarrier<PIPE_V>();
                Cast(cf, rawh, RoundMode::CAST_NONE, (int32_t)nf8);
                PipeBarrier<PIPE_V>();
            } else {
                DataCopy(raw, gxf[(uint32_t)(base * DD)], nf8);
                SetFlag<HardEvent::MTE2_V>(0);
                WaitFlag<HardEvent::MTE2_V>(0);
            }
            // 尾块兜底不靠清 raw：Gather 只覆盖 [0, valid) 个通道，其余通道由下面
            //   三行 Duplicate(cN, FAR) 预填成远点 ⇒ d2 = +inf ⇒ 指示位恒 0。
            Duplicate(c0, 3.0e38f, (uint32_t)RZ_CH);
            Duplicate(c1, 3.0e38f, (uint32_t)RZ_CH);
            if (DD == 3) { Duplicate(c2, 3.0e38f, (uint32_t)RZ_CH); }
            PipeBarrier<PIPE_V>();
            if (FP16) {
                Gather(c0, cf, idx, 0u, (uint32_t)valid);
                Gather(c1, cf, idx, 4u, (uint32_t)valid);
                if (DD == 3) { Gather(c2, cf, idx, 8u, (uint32_t)valid); }
            } else {
                Gather(c0, raw, idx, 0u, (uint32_t)valid);
                Gather(c1, raw, idx, 4u, (uint32_t)valid);
                if (DD == 3) { Gather(c2, raw, idx, 8u, (uint32_t)valid); }
            }
            PipeBarrier<PIPE_V>();

            for (int64_t q = 0; q < nq; ++q) {
                if (cnt[q] >= k) { continue; }
                const int64_t qi = qb + q;
                float y0 = 0.0f, y1 = 0.0f, y2 = 0.0f;
                if (FP16) {
                    __gm__ uint16_t *yp = reinterpret_cast<__gm__ uint16_t *>(a.y) + qi * DD;
                    y0 = RzHalf2Float(yp[0]);
                    y1 = RzHalf2Float(yp[1]);
                    if (DD == 3) { y2 = RzHalf2Float(yp[2]); }
                } else {
                    __gm__ float *yp = reinterpret_cast<__gm__ float *>(a.y) + qi * DD;
                    y0 = yp[0];
                    y1 = yp[1];
                    if (DD == 3) { y2 = yp[2]; }
                }
                // d2 = (a0^2 + a1^2) [+ a2^2]，加序与标量链逐位相同
                Adds(d2, c0, -y0, (uint32_t)al);
                Mul(d2, d2, d2, (uint32_t)al);
                Adds(tt, c1, -y1, (uint32_t)al);
                Mul(tt, tt, tt, (uint32_t)al);
                Add(d2, d2, tt, (uint32_t)al);
                if (DD == 3) {
                    Adds(tt, c2, -y2, (uint32_t)al);
                    Mul(tt, tt, tt, (uint32_t)al);
                    Add(d2, d2, tt, (uint32_t)al);
                }
                PipeBarrier<PIPE_V>();
                CompareScalar(mk, d2, a.r2, CMPMODE::LE, al);
                PipeBarrier<PIPE_V>();
                const uint32_t nw = al >> 5;
                int64_t *pi = &cnt[q];
                for (uint32_t w = 0; w < nw; ++w) {
                    uint32_t word = mkw.GetValue(w);
                    while (word != 0u) {
                        const uint32_t b = RzLsbPos(word);
                        word &= ~(1u << b);
                        const uint32_t lane = w * 32u + b;
                        if (lane >= (uint32_t)valid) { continue; }
                        const int64_t j = base + (int64_t)lane;
                        ri.SetValue((uint32_t)(q * k + *pi), qi);
                        rj.SetValue((uint32_t)(q * k + *pi), j);
                        ++(*pi);
                        if (*pi >= k) { break; }
                    }
                    if (*pi >= k) { break; }
                }
                if (cnt[q] >= k) { ++done; }
            }
        }
        // ---- 整行落盘：一行一条 DataCopy（槽起点 32 B 对齐需 k % 4 == 0，准入已保证）----
        for (int64_t q = 0; q < nq; ++q) {
            const int64_t slot = (qb + q) * k;
            GlobalTensor<int64_t> h0, h1;
            h0.SetGlobalBuffer(a.o0 + slot);
            h1.SetGlobalBuffer(a.o1 + slot);
            LocalTensor<int64_t> v0 = ri[(uint32_t)(q * k)];
            LocalTensor<int64_t> v1 = rj[(uint32_t)(q * k)];
            DataCopy(h0, v0, (uint32_t)k);
            DataCopy(h1, v1, (uint32_t)k);
        }
        PipeBarrier<PIPE_ALL>();
    }
    return true;
}
#endif  // RADIUS_HAVE_VEC

// ---------------------------------------------------------------------
// 分派
// ---------------------------------------------------------------------
template <int DD, bool FP16>
__aicore__ void RadiusRunRange(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                               int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    if (qs1 <= qs0) { return; }
#ifdef RADIUS_HAVE_VEC
    const int64_t E = a.m * a.k;
    const bool fullGuard = (a0 <= 0) && (a1 <= 0) && (b0 >= E) && (b1 >= E);
    if (fullGuard) {
        if (RzOnePass<DD, FP16>(a, qs0, qs1)) { return; }
    }
#endif
    RzChain<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);
}

template <int DD, bool FP16>
__aicore__ void RadiusRunRange(const RadiusCoreArgs &a) {
    RadiusRunRange<DD, FP16>(a, a.q0, a.q1, 0, 0x7FFFFFFFFFFFFFFFLL, 0, 0x7FFFFFFFFFFFFFFFLL);
}

// 设备侧入口用：把整区间按两段跑（保留原内核的分段形态）
struct RzSeg { int64_t q0, q1, a0, b0, a1, b1; };

template <int DD, bool FP16>
__aicore__ void RadiusRunSegs(const RadiusCoreArgs &a, const RzSeg *s, int64_t ns) {
    for (int64_t t = 0; t < ns; ++t) {
        RadiusRunRange<DD, FP16>(a, s[t].q0, s[t].q1, s[t].a0, s[t].b0, s[t].a1, s[t].b1);
    }
}
// ======== [CORE-END] ========

template <typename DT_X>
__global__ __aicore__ void radius(GM_ADDR x, GM_ADDR y, GM_ADDR ptr_x, GM_ADDR ptr_y, GM_ADDR out,
                                  GM_ADDR workspace, GM_ADDR tiling) {
    (void)workspace;
    (void)sizeof(DT_X);
    REGISTER_TILING_DEFAULT(RadiusTilingData);
    GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, tiling_data, tiling);
    RadiusCoreArgs a;
    a.m = (int64_t)tiling_data.m;
    a.n = (int64_t)tiling_data.n;
    a.k = (int64_t)tiling_data.k;
    a.bx = (int64_t)tiling_data.bx;
    a.by = (int64_t)tiling_data.by;
    a.r2 = tiling_data.r2;
    a.r = tiling_data.r;
    a.ignSame = (tiling_data.ignoreSame != 0u);
    a.seg = (a.bx > 1) || (a.by > 1);
    a.x = x;
    a.y = y;
    a.px = reinterpret_cast<__gm__ int64_t *>(ptr_x);
    a.py = reinterpret_cast<__gm__ int64_t *>(ptr_y);
    a.o0 = reinterpret_cast<__gm__ int64_t *>(out);
    a.o1 = a.o0 + a.m * a.k;
    a.qblk = (int64_t)tiling_data.qblk;
    const int64_t blk = (int64_t)GetBlockIdx();
    const int64_t nb = (int64_t)GetBlockNum();
    a.q0 = a.m * blk / nb;
    a.q1 = a.m * (blk + 1) / nb;
    if (a.q0 >= a.q1) { return; }
    RzSeg s[1];
    s[0].q0 = a.q0;
    s[0].q1 = a.q1;
    s[0].a0 = 0;
    s[0].b0 = a.m * a.k;
    s[0].a1 = 0;
    s[0].b1 = a.m * a.k;
    const bool fp16 = (tiling_data.isFp16 != 0u);
    const bool d3 = (tiling_data.d == 3u);
    if (fp16) {
        if (d3) { RadiusRunSegs<3, true>(a, s, 1); } else { RadiusRunSegs<2, true>(a, s, 1); }
    } else {
        if (d3) { RadiusRunSegs<3, false>(a, s, 1); } else { RadiusRunSegs<2, false>(a, s, 1); }
    }
}
}  // namespace
'''

w(os.path.join(DST, 'op_kernel', 'radius.cpp'), KERNEL)
for rel in ['op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']:
    s = os.path.join(SRC, rel.replace('/', os.sep))
    d = os.path.join(DST, rel.replace('/', os.sep))
    if not os.path.isdir(os.path.dirname(d)):
        os.makedirs(os.path.dirname(d))
    shutil.copyfile(s, d)

print('generated', DST)
for rel in ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']:
    p = os.path.join(DST, rel.replace('/', os.sep))
    b = io.open(p, 'rb').read()
    print('%-32s %6d B  CRLF=%d' % (rel, len(b), b.count(b'\r\n')))
