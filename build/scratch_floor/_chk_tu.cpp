
// ==== 编译检查 TU（build/scratch_floor/chk_compile.py 生成，勿手改）====
#include <cstdint>
#include "shim_compile.h"
using namespace AscendC;

#define REGISTER_TILING_DEFAULT(T) static_assert(sizeof(T) > 0u, "tiling")
#define GET_TILING_DATA_WITH_STRUCT(T, var, tiling) \
    T var {};                                       \
    (void)(tiling)

// ---------------------------------------------------------------------------
// v572-scratch-floor : radius tiling 结构体 + UB 规划（host / kernel 共用一份算式）
//
// 设计要点：tiling 只放 9 个标量字段（36 B）。tiling 块越小，GET_TILING_DATA
// 那次 GM->UB 搬运越便宜（PORTAL_STATE §E：ENTRY 相对 HOLLOW 要 +0.58/+2.00 µs，
// 与 tiling 块大小正相关）。这里不塞任何每核/每块的数组。
// ---------------------------------------------------------------------------
#pragma once

#include <cstdint>

namespace radius_plan {

// 反交错粒度：一次 Gather 的点数，也是字节偏移表长度（表 64 项，与 n 无关）
constexpr uint32_t kCh   = 64u;
// 一次 GM->UB DMA 的点数（256 点 = 3 KB/维，减少 MTE2<->V 屏障次数）
constexpr uint32_t kTg   = 256u;
// 一次 Compare 的点数（位压缩掩码 1024 bit = 128 B）
constexpr uint32_t kSg   = 1024u;
// 查询分块：y 缓存与命中计数器数组的上限
constexpr uint32_t kQBlk = 512u;
// 给框架（tiling 暂存 / 对齐）留白
constexpr uint32_t kReserveBytes = 24u * 1024u;
// A2 单核 UB 硬上限（GetCoreMemSize 若给出更大值，按此封顶）
constexpr uint32_t kUbSoftCap    = 192u * 1024u;

inline uint32_t Align32(uint32_t v) { return (v + 31u) & ~31u; }

// 一次 UB 占用（字节）。cp = 缓存的 x 点数（每维），qcap = 本核查询数上限。
inline uint32_t TotalBytes(uint32_t cp, uint32_t dd, uint32_t qcap) {
    uint32_t b = 0;
    b += Align32(cp * dd * 4u);        // SoA 缓存：dd 个平面，每面 cp 个 fp32
    b += Align32(kSg * 4u);            // 末块对齐读余量（= 一个 sg 平面）
    b += Align32(kTg * dd * 4u);       // 原始（含 dtype）chunk
    b += Align32(kTg * dd * 4u);       // fp32 chunk（fp16 时 Cast 的落点）
    b += Align32(kSg * 4u);            // d2
    b += Align32(kSg * 4u);            // t2
    b += Align32(kSg / 8u + 64u);      // 位压缩掩码
    b += Align32(64u * 4u);            // 字节偏移表
    b += Align32(qcap * 4u);           // 命中计数器
    b += Align32(qcap * dd * 4u);      // y（原始 dtype）
    b += Align32(qcap * dd * 4u);      // y（fp32）
    return b;
}

// 由 UB 预算反推「一次能缓存多少点 x」。返回值至少 64，最多 n。
inline uint32_t PickCp(uint32_t n, uint32_t dd, uint64_t ubSize, uint32_t qcap) {
    uint32_t budget = (ubSize < static_cast<uint64_t>(kUbSoftCap))
                          ? static_cast<uint32_t>(ubSize)
                          : kUbSoftCap;
    if (budget > kReserveBytes + 64u * 1024u) {
        budget -= kReserveBytes;
    } else if (budget > 96u * 1024u) {
        budget = 64u * 1024u;
    }
    const uint32_t fixed = TotalBytes(0u, dd, qcap);
    uint32_t room = (budget > fixed) ? (budget - fixed) : 0u;
    uint32_t cp = room / (dd * 4u);
    cp = (cp / kCh) * kCh;          // 64 对齐，Gather 粒度整除
    if (cp < kCh) cp = kCh;
    if (n != 0u && cp > n) cp = n;
    if (cp == 0u) cp = kCh;
    return cp;
}

}  // namespace radius_plan

struct RadiusTilingData {
    uint32_t n;    // x 点数
    uint32_t m;    // y 点数（查询数）
    uint32_t k;    // max_num_neighbors
    uint32_t dd;   // 坐标维数 2/3
    uint32_t bx;   // x 批数（ptr_x 长度 - 1）
    uint32_t by;   // y 批数（ptr_y 长度 - 1）
    uint32_t ign;  // ignore_same_index（1 = 剔除 j == i）
    uint32_t cp;   // 一次缓存的 x 点数
    float    r2;   // r * r（float32 乘，与 golden 同域）
};

// ---------------------------------------------------------------------------
// v572-scratch-floor : radius 点云邻居搜索内核（"结构税归零"重写版）
//
// 入口 / 模板类 / tiling key 与官方模板逐字一致（接口层只照抄，未改一字）。
// 算法、UB 规划、扫描路径全部重写。设计依据见 NOTES.md / build/scratch_floor/REPORT.md。
//
// 相对 v373-ntab 砍掉的每次启动固定开销：
//   ① 没有 2048 项造表：反交错用「64 项字节偏移表」，与 n 无关，一次建好反复用；
//   ② 没有 SyncAll、没有 workspace、没有 UB->GM 收尾 DMA；
//   ③ tiling 结构体 36 B（9 个标量字段），GET_TILING_DATA 的 GM->UB 搬运最小化；
//   ④ 每核只 dump 一次 x（n <= cp 时全 x 进 UB SoA），同核多条查询复用同一份缓存。
//
// 语义（题面 data/statements.md L242-L312 + AGENTS §0① 定案；已与冻结 oracle 逐槽对拍）：
//   b = max{i | py[i] <= q}（上限 by-1）；b >= bx 时**钳到 bx-1**（beyond='clamp_last'）；
//   xb = px[b]。bx==1 时 xb 恒为 0（题面 L267/L268 把端点钉死为 [0,N]，基线 seg 门也只认 bx>1）
//   ⇒ 单批 7 格一次 ptr 的 GM 读都不做。
//   扫描序 = 回绕序 L = [xb,n) 升序 ++ [0,xb) 升序，取前 K 个命中（前缀截断，允许早退）；
//   命中 = d2 <= r*r（闭区间，fp32 算），ignore_same_index 剔除全局 j == q；空槽两行写 (-1,-1)。
//   xb==0 ⇒ 退化成「全局升序前 K」，纯单批语义。
// ---------------------------------------------------------------------------


using namespace AscendC;

namespace rad {

__aicore__ inline uint32_t Minu(uint32_t a, uint32_t b) { return (a < b) ? a : b; }
__aicore__ inline uint32_t AlignU8(uint32_t v) { return (v + 7u) & ~7u; }

template <class DT_X>
class KernelRadius {
public:
    __aicore__ inline KernelRadius() {}

    __aicore__ inline void Init(GM_ADDR x, GM_ADDR y, GM_ADDR ptr_x, GM_ADDR ptr_y, GM_ADDR out) {
        xp_ = reinterpret_cast<__gm__ DT_X *>(x);
        yp_ = reinterpret_cast<__gm__ DT_X *>(y);
        pxp_ = reinterpret_cast<__gm__ int64_t *>(ptr_x);
        pyp_ = reinterpret_cast<__gm__ int64_t *>(ptr_y);
        op_ = reinterpret_cast<__gm__ int64_t *>(out);
    }

    __aicore__ inline void Process(const RadiusTilingData &t) {
        const uint32_t n = t.n;
        const uint32_t m = t.m;
        const uint32_t k = t.k;
        const uint32_t dd = t.dd;
        if (m == 0u || k == 0u || n == 0u || dd < 2u || dd > 3u) {
            return;
        }
        const uint32_t bn = (uint32_t)GetBlockNum();
        const uint32_t bid = (uint32_t)GetBlockIdx();
        const uint32_t q0 = (uint32_t)((uint64_t)m * (uint64_t)bid / (uint64_t)bn);
        const uint32_t q1 = (uint32_t)((uint64_t)m * (uint64_t)(bid + 1u) / (uint64_t)bn);
        if (q0 >= q1) {
            return;
        }
        mK_ = (int64_t)m * (int64_t)k;
        tK_ = k;
        xGm_.SetGlobalBuffer(xp_, (uint64_t)n * (uint64_t)dd);
        yGm_.SetGlobalBuffer(yp_, (uint64_t)m * (uint64_t)dd);
        outGm_.SetGlobalBuffer(op_, (uint64_t)2 * (uint64_t)mK_);
        pxGm_.SetGlobalBuffer(pxp_, (uint64_t)t.bx + 1u);
        pyGm_.SetGlobalBuffer(pyp_, (uint64_t)t.by + 1u);

        // 题面 L271：r = 0（host 置 r2 = -1 哨兵）⇒ 所有查询槽位全 (-1,-1)，一次向量活都不做
        if (t.r2 < 0.0f) {
            for (uint32_t q = q0; q < q1; ++q) {
                FillEmpty(q, 0u, k);
            }
            return;
        }

        const uint32_t cp = (t.cp == 0u) ? n : t.cp;
        const uint32_t qcap = Minu(q1 - q0, radius_plan::kQBlk);
        AllocBuffer(cp, dd, qcap);
        soa_ = soaBuf_.Get<float>();
        yf_ = yF32Buf_.Get<float>();
        msk_ = mskBuf_.Get<uint8_t>();
        mw_ = msk_.template ReinterpretCast<int32_t>();
        BuildTab(dd);
        cachedBase_ = 0xFFFFFFFFu;
        cachedLen_ = 0u;

        for (uint32_t qs = q0; qs < q1; qs += radius_plan::kQBlk) {
            const uint32_t qe = Minu(q1, qs + radius_plan::kQBlk);
            PrepareY(qs, qe - qs, dd);
            if (t.bx <= 1u) {
                // 单批：窗口恒 [0,n)（题面 L267/L268 把 px 钉死为 [0,N]），一次 ptr 的 GM 读都不做
                RunFlat(t, qs, qe, cp);
                continue;
            }
            for (uint32_t q = qs; q < qe; ++q) {
                uint32_t b = 0;
                for (uint32_t i = 0; i < t.by; ++i) {
                    if (pyGm_.GetValue(i) <= (int64_t)q) {
                        b = i;
                    }
                }
                if (b >= t.bx) {
                    b = t.bx - 1u;   // beyond='clamp_last'
                }
                uint32_t xb = (uint32_t)pxGm_.GetValue(b);
                if (xb > n) {
                    xb = n;
                }
                RunOne(t, q, (q - qs) * dd, xb, cp);
            }
        }
    }

private:
    // ------------------------------------------------------------------
    // 输出落槽
    // ------------------------------------------------------------------
    __aicore__ inline void Put(uint32_t q, uint32_t slot, int64_t val) {
        const int64_t base = (int64_t)q * (int64_t)tK_ + (int64_t)slot;
        outGm_.SetValue(base, (int64_t)q);
        outGm_.SetValue(mK_ + base, val);
    }

    __aicore__ inline void FillEmpty(uint32_t q, uint32_t from, uint32_t to) {
        const int64_t qb = (int64_t)q * (int64_t)tK_;
        for (uint32_t s = from; s < to; ++s) {
            outGm_.SetValue(qb + (int64_t)s, (int64_t)-1);
            outGm_.SetValue(mK_ + qb + (int64_t)s, (int64_t)-1);
        }
    }

    // ------------------------------------------------------------------
    // 常量小件
    // ------------------------------------------------------------------
    __aicore__ inline void BuildTab(uint32_t dd) {   // TAB[t] = t * dd * 4（字节偏移）
        LocalTensor<uint32_t> tab = tabBuf_.Get<uint32_t>();
        const uint32_t step = dd * 4u;
        for (uint32_t i = 0; i < radius_plan::kCh; ++i) {
            tab.SetValue(i, i * step);
        }
    }

    __aicore__ inline void AllocBuffer(uint32_t cp, uint32_t dd, uint32_t qcap) {
        const uint32_t yBytes = radius_plan::Align32(AlignU8(qcap * dd) * 4u);
        pipe_.InitBuffer(soaBuf_, radius_plan::Align32(cp * dd * 4u + radius_plan::kSg * 4u));
        pipe_.InitBuffer(rawBuf_, radius_plan::Align32(radius_plan::kTg * dd * 4u));
        pipe_.InitBuffer(f32Buf_, radius_plan::Align32(radius_plan::kTg * dd * 4u));
        pipe_.InitBuffer(d2Buf_, radius_plan::Align32(radius_plan::kSg * 4u));
        pipe_.InitBuffer(t2Buf_, radius_plan::Align32(radius_plan::kSg * 4u));
        pipe_.InitBuffer(mskBuf_, radius_plan::Align32(radius_plan::kSg / 8u + 64u));
        pipe_.InitBuffer(tabBuf_, 256u);
        pipe_.InitBuffer(cntBuf_, radius_plan::Align32(radius_plan::kQBlk * 4u));
        pipe_.InitBuffer(yRawBuf_, yBytes);
        pipe_.InitBuffer(yF32Buf_, yBytes);
    }

    // y 的 dd*qc 个分量一次性搬进 UB（fp16 顺带 Cast 到 fp32）
    __aicore__ inline void PrepareY(uint32_t qs, uint32_t qc, uint32_t dd) {
        LocalTensor<DT_X> yraw = yRawBuf_.Get<DT_X>();
        DataCopyExtParams ecp{1u, qc * dd * (uint32_t)sizeof(DT_X), 0u, 0u, 0u};
        DataCopyPadParams pad{true, 0, 0, 0};
        DataCopyPad(yraw, yGm_[(uint64_t)qs * (uint64_t)dd], ecp, pad);
        PipeBarrier<PIPE_ALL>();
        if (sizeof(DT_X) == 2u) {
            Cast(yf_, yraw.template ReinterpretCast<half>(), RoundMode::CAST_NONE, AlignU8(qc * dd));
            PipeBarrier<PIPE_ALL>();
        } else {
            yf_ = yRawBuf_.Get<float>();
        }
    }

    // ------------------------------------------------------------------
    // x 反交错：把 [base, base+len) 的 AoS 点搬成 dd 个 SoA 平面（每面 stride = cp）
    // ------------------------------------------------------------------
    __aicore__ inline void EnsureSoa(uint32_t base, uint32_t len, uint32_t dd, uint32_t cp) {
        if (base == cachedBase_ && len == cachedLen_) {
            return;
        }
        const uint32_t dtsz = (uint32_t)sizeof(DT_X);
        LocalTensor<DT_X> raw = rawBuf_.Get<DT_X>();
        LocalTensor<float> f32c = f32Buf_.Get<float>();
        LocalTensor<uint32_t> tab = tabBuf_.Get<uint32_t>();

        for (uint32_t tg = 0; tg < len; tg += radius_plan::kTg) {
            const uint32_t tv = Minu(radius_plan::kTg, len - tg);
            DataCopyExtParams ecp{1u, tv * dd * dtsz, 0u, 0u, 0u};
            DataCopyPadParams pad{true, 0, 0, 0};
            DataCopyPad(raw, xGm_[(uint64_t)(base + tg) * (uint64_t)dd], ecp, pad);
            PipeBarrier<PIPE_ALL>();

            LocalTensor<float> xs = f32c;
            if (sizeof(DT_X) == 2u) {
                Cast(f32c, raw.template ReinterpretCast<half>(), RoundMode::CAST_NONE,
                     AlignU8(tv * dd));
                PipeBarrier<PIPE_V>();
            } else {
                xs = raw.template ReinterpretCast<float>();
            }
            for (uint32_t c = 0; c < tv; c += radius_plan::kCh) {
                const LocalTensor<float> src = xs[c * dd];
                for (uint32_t d = 0; d < dd; ++d) {
                    Gather(soa_[d * cp + tg + c], src, tab, d * 4u, radius_plan::kCh);
                }
            }
            PipeBarrier<PIPE_V>();
        }
        cachedBase_ = base;
        cachedLen_ = len;
    }

    // 缓存里 [off, off+nv) 的 d2 与位压缩掩码；返回后掩码可被标量读
    __aicore__ inline void MaskChunk(float y0, float y1, float y2, uint32_t dd, uint32_t off,
                                     uint32_t cp, float r2) {
        const uint32_t av = radius_plan::kSg;
        LocalTensor<float> d2 = d2Buf_.Get<float>();
        LocalTensor<float> t2 = t2Buf_.Get<float>();
        Adds(d2, soa_[off], -y0, av);
        Mul(d2, d2, d2, av);
        Adds(t2, soa_[cp + off], -y1, av);
        Mul(t2, t2, t2, av);
        Add(d2, d2, t2, av);
        if (dd == 3u) {
            Adds(t2, soa_[2u * cp + off], -y2, av);
            Mul(t2, t2, t2, av);
            Add(d2, d2, t2, av);
        }
        PipeBarrier<PIPE_V>();
        CompareScalar(msk_, d2, r2, CMPMODE::LE, av);
        PipeBarrier<PIPE_ALL>();
    }

    // 扫一个 chunk：把 [absBase, absBase+nv) 内 j >= lo 的命中从槽 cnt 起顺序写入，
    // 返回新的 cnt（命中满 k 即返回）。掩码已由 MaskChunk 算好并等过 PIPE_ALL。
    __aicore__ inline uint32_t ScanChunk(uint32_t q, uint32_t lo, uint32_t absBase, uint32_t nv,
                                         uint32_t cnt, uint32_t k, bool ign) {
        const uint32_t words = (nv + 31u) >> 5u;
        const uint32_t tb = nv & 31u;
        for (uint32_t w = 0; w < words; ++w) {
            uint32_t bits = (uint32_t)mw_.GetValue(w);
            if (w + 1u == words && tb != 0u) {
                bits &= ((1u << tb) - 1u);
            }
            uint32_t bit = 0;
            while (bits != 0u) {
                if ((bits & 1u) != 0u) {
                    const uint32_t j = absBase + w * 32u + bit;
                    if (j >= lo && !(ign && j == q)) {
                        Put(q, cnt, (int64_t)j);
                        ++cnt;
                        if (cnt >= k) {
                            return cnt;
                        }
                    }
                }
                bits >>= 1u;
                ++bit;
            }
        }
        return cnt;
    }

    // ------------------------------------------------------------------
    // 单批路径（bx == 1，8 格里的 7 格）：窗口恒 [0,n)，pass 外层 + 查询内层
    //   ⇒ 反交错/搬运按趟只付一次，摊给本核整块查询；查询各自计数、各自早退。
    // ------------------------------------------------------------------
    __aicore__ inline void RunFlat(const RadiusTilingData &t, uint32_t qs, uint32_t qe, uint32_t cp) {
        const uint32_t n = t.n;
        const uint32_t k = t.k;
        const uint32_t dd = t.dd;
        const bool ign = (t.ign != 0u);
        const int32_t kk = (int32_t)k;
        LocalTensor<int32_t> cnts = cntBuf_.Get<int32_t>();
        const uint32_t qn = qe - qs;
        for (uint32_t i = 0; i < qn; ++i) {
            cnts.SetValue(i, 0);
        }
        for (uint32_t base = 0; base < n; base += cp) {
            const uint32_t len = Minu(cp, n - base);
            EnsureSoa(base, len, dd, cp);
            bool allFull = true;
            for (uint32_t q = qs; q < qe; ++q) {
                int32_t c = cnts.GetValue(q - qs);
                if (c >= kk) {
                    continue;
                }
                allFull = false;
                const uint32_t yi = (q - qs) * dd;
                const float y0 = yf_.GetValue(yi);
                const float y1 = yf_.GetValue(yi + 1u);
                const float y2 = (dd == 3u) ? yf_.GetValue(yi + 2u) : 0.0f;
                for (uint32_t off = 0; off < len; off += radius_plan::kSg) {
                    const uint32_t nv = Minu(radius_plan::kSg, len - off);
                    MaskChunk(y0, y1, y2, dd, off, cp, t.r2);
                    c = (int32_t)ScanChunk(q, 0u, base + off, nv, (uint32_t)c, k, ign);
                    if (c >= kk) {
                        break;
                    }
                }
                cnts.SetValue(q - qs, c);
            }
            if (allFull) {
                break;
            }
        }
        for (uint32_t q = qs; q < qe; ++q) {
            const int32_t c = cnts.GetValue(q - qs);
            if (c < kk) {
                FillEmpty(q, (uint32_t)c, k);
            }
        }
    }

    // ------------------------------------------------------------------
    // 多批路径（bx > 1，只有 c2，每核 1 条查询）：回绕序 [xb,n) ++ [0,xb) 取前 K
    // ------------------------------------------------------------------
    __aicore__ inline void RunOne(const RadiusTilingData &t, uint32_t q, uint32_t yi, uint32_t xb,
                                  uint32_t cp) {
        const uint32_t n = t.n;
        const uint32_t k = t.k;
        const uint32_t dd = t.dd;
        const bool ign = (t.ign != 0u);
        const float y0 = yf_.GetValue(yi);
        const float y1 = yf_.GetValue(yi + 1u);
        const float y2 = (dd == 3u) ? yf_.GetValue(yi + 2u) : 0.0f;

        uint32_t cnt = 0;
        bool stop = false;
        for (uint32_t ri = 0; ri < 2u && !stop; ++ri) {
            const uint32_t lo = (ri == 0u) ? xb : 0u;
            const uint32_t hi = (ri == 0u) ? n : xb;
            if (lo >= hi) {
                continue;
            }
            for (uint32_t base = (lo / cp) * cp; base < hi && !stop; base += cp) {
                const uint32_t len = Minu(cp, n - base);
                EnsureSoa(base, len, dd, cp);
                const uint32_t s0 = (lo > base) ? (lo - base) : 0u;
                const uint32_t s1 = Minu(hi, base + len) - base;
                if (s0 >= s1) {
                    continue;
                }
                for (uint32_t off = (s0 / radius_plan::kSg) * radius_plan::kSg;
                     off < s1 && !stop; off += radius_plan::kSg) {
                    const uint32_t nv = Minu(radius_plan::kSg, s1 - off);
                    MaskChunk(y0, y1, y2, dd, off, cp, t.r2);
                    cnt = ScanChunk(q, lo, base + off, nv, cnt, k, ign);
                    if (cnt >= k) {
                        stop = true;
                    }
                }
            }
        }
        if (cnt < k) {
            FillEmpty(q, cnt, k);
        }
    }

private:
    TPipe pipe_;
    TBuf<TPosition::VECCALC> soaBuf_;
    TBuf<TPosition::VECCALC> rawBuf_;
    TBuf<TPosition::VECCALC> f32Buf_;
    TBuf<TPosition::VECCALC> d2Buf_;
    TBuf<TPosition::VECCALC> t2Buf_;
    TBuf<TPosition::VECCALC> mskBuf_;
    TBuf<TPosition::VECCALC> tabBuf_;
    TBuf<TPosition::VECCALC> cntBuf_;
    TBuf<TPosition::VECCALC> yRawBuf_;
    TBuf<TPosition::VECCALC> yF32Buf_;

    LocalTensor<float> soa_;
    LocalTensor<float> yf_;
    LocalTensor<uint8_t> msk_;
    LocalTensor<int32_t> mw_;
    GlobalTensor<DT_X> xGm_;
    GlobalTensor<DT_X> yGm_;
    GlobalTensor<int64_t> outGm_;
    GlobalTensor<int64_t> pxGm_;
    GlobalTensor<int64_t> pyGm_;
    __gm__ DT_X *xp_;
    __gm__ DT_X *yp_;
    __gm__ int64_t *pxp_;
    __gm__ int64_t *pyp_;
    __gm__ int64_t *op_;
    int64_t mK_ = 0;
    uint32_t tK_ = 0;
    uint32_t cachedBase_ = 0xFFFFFFFFu;
    uint32_t cachedLen_ = 0u;
};

}  // namespace rad

template <typename DT_X>
__global__ __aicore__ void radius(GM_ADDR x, GM_ADDR y, GM_ADDR ptr_x, GM_ADDR ptr_y, GM_ADDR out,
                                 GM_ADDR workspace, GM_ADDR tiling) {
    REGISTER_TILING_DEFAULT(RadiusTilingData);
    GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, tiling_data, tiling);
    rad::KernelRadius<DT_X> op;
    op.Init(x, y, ptr_x, ptr_y, out);
    op.Process(tiling_data);
}

// 两个 dtype 各实例化一次
template void radius<float>(GM_ADDR, GM_ADDR, GM_ADDR, GM_ADDR, GM_ADDR, GM_ADDR, GM_ADDR);
template void radius<half>(GM_ADDR, GM_ADDR, GM_ADDR, GM_ADDR, GM_ADDR, GM_ADDR, GM_ADDR);
