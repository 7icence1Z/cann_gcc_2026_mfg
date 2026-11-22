/*!
 * \file radius.cpp
 * \brief v571-scratch-sort —— 从零自写的「掩码压实取首 K」实现（压/排序/前缀族）
 *
 * 设计三句话：
 *   ① 一次比较得到 1 bit/lane 的命中掩码（CompareScalar），再用 GatherMask 把**升序**的
 *      命中 lane 号压实成紧凑数组 —— 压实天然保序，所以「排序破坏扫描序」这个敌人不存在；
 *   ② 同一份 x 点块被 G 条查询共用（查询分块），解交错的 D 次 Gather 摊到 G 条查询上；
 *   ③ 造表只造**一块**（长度 = 点块宽 L，不是 n、不是 2 张表），且跨块跨查询复用。
 *
 * 槽语义（由主机侧 semantics 定案）：每查询命中数封顶 K，不足 K 的槽两行写 (-1,-1)。
 * 落位顺序 = 窗口升序 → 尾段 [xbe,n) 升序 → 头段 [0,xb) 升序（见 NOTES.md §2）。
 */
#include "kernel_operator.h"
#include "radius_tiling.h"

using namespace AscendC;

// ============================== [CORE-BEGIN] ==============================
// 与 host / 离线驱动器共享的核心参数（字段名沿用本仓 drv.cpp 的写法，便于本地复算）
struct RadiusCoreArgs {
    uint32_t m, k, bx, by, n;
    uint32_t q0, q1;          // 本核负责的查询区间 [q0,q1)
    float r, r2;
    uint32_t ignSame, seg, probe, bhead, qblk;
    uint32_t gcap;            // [v571] 查询块宽 G
    uint32_t chunk;           // [v571] 点块宽 L
    __gm__ uint8_t *x;
    __gm__ uint8_t *y;
    __gm__ int64_t *px;
    __gm__ int64_t *py;
    __gm__ int64_t *o0;
    __gm__ int64_t *o1;
};

namespace ss571 {

constexpr float SS_FAR = 3.0e38f;      // 远点哨兵：平方后溢出成 inf ⇒ 必不命中
constexpr uint32_t SS_GMAX = 16;       // pos[] 寄存器数组上限
constexpr uint32_t SS_UB_CAP = 168u * 1024u;

__aicore__ inline uint32_t Up64(uint32_t v) { return (v + 63u) & ~63u; }

template <int DD, bool FP16>
class Scan {
public:
    __aicore__ inline Scan(const RadiusCoreArgs &args) : a(args) {}

    __aicore__ inline void Run() {
        Layout();
        if (ubBytes_ > SS_UB_CAP) { return; }   // 布不下（host 已保证不会）
        ReadTables();
        Duplicate(raw_, SS_FAR, L_ * (uint32_t)DD);   // 尾 lane 安全垫
        if (a.seg) { RunSeg(); } else { RunBlock(); }
    }

private:
    // ---------------- UB 规划 ----------------
    __aicore__ inline void Layout() {
        uint32_t L = a.chunk ? a.chunk : 64u;
        if (L < 64u) { L = 64u; }
        if (L > 2048u) { L = 2048u; }
        L_ = Up64(L);
        uint32_t o = 0;
        rawOff_ = o; o += L_ * (uint32_t)DD * 4u;              // fp32 交错点块
        if (FP16) { hfOff_ = o; o += L_ * (uint32_t)DD * 2u; } // 原始 fp16 交错块
        p0Off_ = o; o += L_ * 4u;                              // 各维平面
        p1Off_ = o; o += L_ * 4u;
        p2Off_ = o; o += L_ * 4u;
        t1Off_ = o; o += L_ * 4u;
        d2Off_ = o; o += L_ * 4u;
        o = (o + 255u) & ~255u; mkOff_ = o; o += (L_ + 7u) / 8u + 32u;  // 位掩码
        o = (o + 31u) & ~31u; ixsOff_ = o; o += L_ * 4u;       // 恒等 int32（压实用）
        selOff_ = o; o += L_ * 4u;                             // 压实输出
        ixOff_ = o; o += L_ * 4u;                              // 字节偏移表（解交错用）
        yfOff_ = o; o += 64u * 4u;                             // 查询坐标
        if (FP16) { yhOff_ = o; o += 64u * 2u; }
        ubBytes_ = (o + 31u) & ~31u;

        raw_ = LocalTensor<float>(TPosition::VECCALC, rawOff_, L_ * (uint32_t)DD);
        if (FP16) { hf_ = LocalTensor<half>(TPosition::VECCALC, hfOff_, L_ * (uint32_t)DD); }
        p0_ = LocalTensor<float>(TPosition::VECCALC, p0Off_, L_);
        p1_ = LocalTensor<float>(TPosition::VECCALC, p1Off_, L_);
        p2_ = LocalTensor<float>(TPosition::VECCALC, p2Off_, L_);
        t1_ = LocalTensor<float>(TPosition::VECCALC, t1Off_, L_);
        d2_ = LocalTensor<float>(TPosition::VECCALC, d2Off_, L_);
        mk_ = LocalTensor<uint8_t>(TPosition::VECCALC, mkOff_, L_);
        mk32_ = mk_.ReinterpretCast<uint32_t>();
        ixs_ = LocalTensor<int32_t>(TPosition::VECCALC, ixsOff_, L_);
        sel_ = LocalTensor<int32_t>(TPosition::VECCALC, selOff_, L_);
        ix_ = LocalTensor<uint32_t>(TPosition::VECCALC, ixOff_, L_);
        yf_ = LocalTensor<float>(TPosition::VECCALC, yfOff_, 64u);
        if (FP16) { yh_ = LocalTensor<half>(TPosition::VECCALC, yhOff_, 64u); }

        xf_.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.x));
        xh_.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(a.x));
        ygF_.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.y));
        ygH_.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(a.y));
    }

    // ---------------- 造表（每核每次启动一次） ----------------
    __aicore__ inline void ReadTables() {
        // 解交错表：dst[i] = raw[i*DD] ⇒ 字节偏移 i*DD*4
        for (uint32_t i = 0; i < L_; ++i) { ix_.SetValue(i, i * (uint32_t)DD * 4u); }
#ifdef SS571_SCALAR_IXS
        for (uint32_t i = 0; i < L_; ++i) { ixs_.SetValue(i, static_cast<int32_t>(i)); }
#else
        CreateVecIndex(ixs_, static_cast<int32_t>(0), L_);   // 与 v344 同形（int32 恒等表）
#endif
        SetFlag<HardEvent::S_V>(0);
        WaitFlag<HardEvent::S_V>(0);
    }

    // ---------------- 取点块：DMA + 解交错 ----------------
    __aicore__ inline void PrepareChunk(uint32_t c0, uint32_t Lc) {
        const uint32_t Lcp = Up64(Lc);
        if (Lc < L_) {
            // 尾 lane 必须是远点：先把整块铺 FAR，再让 DMA 覆盖有效前缀（只发生在段尾块）
            Duplicate(raw_, SS_FAR, L_ * (uint32_t)DD);
            SetFlag<HardEvent::V_MTE2>(0);
            WaitFlag<HardEvent::V_MTE2>(0);
        }
        const uint32_t bytes = Lc * (uint32_t)DD * (FP16 ? 2u : 4u);
        const DataCopyExtParams cp{1, bytes, 0, 0, 0};   // 起点 c0*DD，c0 恒 64 倍 ⇒ 32 B 对齐
        if (FP16) {
            half hz{};
            DataCopyPad(hf_, xh_[c0 * (uint32_t)DD], cp, DataCopyPadExtParams<half>{false, 0, 0, hz});
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
            // 只 cast 有效前缀：尾 lane 必须保留 raw_ 里的 FAR 垫（cast 到 Lcp*DD 会用 hf_ 的垃圾盖掉它）
            Cast(raw_, hf_, RoundMode::CAST_NONE, static_cast<int32_t>(Lc * (uint32_t)DD));
        } else {
            DataCopyPad(raw_, xf_[c0 * (uint32_t)DD], cp, DataCopyPadExtParams<float>{false, 0, 0, 0.0f});
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
        }
        // 解交错：第 k 维 = raw[i*DD + k]，srcBaseAddr 是**字节**基址（+4/+8）
        Gather(p0_, raw_, ix_, 0u, Lcp);
        Gather(p1_, raw_, ix_, 4u, Lcp);
        if (DD == 3) { Gather(p2_, raw_, ix_, 8u, Lcp); }
        PipeBarrier<PIPE_V>();
    }

    // ---------------- 一条查询吃一块点块 ----------------
    __aicore__ inline uint32_t EvalQuery(uint32_t qi, uint64_t slot, uint32_t pos,
                                         uint32_t c0, uint32_t Lcp,
                                         float qx, float qy, float qz) {
        // ① d2：与参考同算式、同求和顺序（(a²+b²)+c²）
        Adds(t1_, p0_, -qx, Lcp);
        Mul(d2_, t1_, t1_, Lcp);
        Adds(t1_, p1_, -qy, Lcp);
        Mul(t1_, t1_, t1_, Lcp);
        Add(d2_, d2_, t1_, Lcp);
        if (DD == 3) {
            Adds(t1_, p2_, -qz, Lcp);
            Mul(t1_, t1_, t1_, Lcp);
            Add(d2_, d2_, t1_, Lcp);
        }
        // ② 掩码 + 压实（LSB = 最小 lane ⇒ 输出天然升序）
        CompareScalar(mk_, d2_, a.r2, CMPMODE::LE, Lcp);
        PipeBarrier<PIPE_V>();
        uint64_t cnt = 0;
        GatherMask(sel_, ixs_, mk32_, true, Lcp, {1, 1, 0, 0}, cnt);
        SetFlag<HardEvent::V_S>(0);
        WaitFlag<HardEvent::V_S>(0);
        // ③ 逐槽落位（跳过 j == i；不改变相对顺序）
        uint32_t take = 0;
        const uint32_t lim = static_cast<uint32_t>(cnt);
        for (uint32_t t = 0; t < lim; ++t) {
            if (pos + take >= a.k) { break; }
            const int64_t j = static_cast<int64_t>(sel_.GetValue(t)) + static_cast<int64_t>(c0);
            if (a.ignSame && j == static_cast<int64_t>(qi)) { continue; }
            a.o0[slot + pos + take] = static_cast<int64_t>(qi);
            a.o1[slot + pos + take] = j;
            ++take;
        }
        return take;
    }

    __aicore__ inline uint32_t ScanSpan(uint32_t qi, uint64_t slot, uint32_t pos,
                                        uint32_t beg, uint32_t end, const float *q) {
        uint32_t done = 0;
        for (uint32_t c0 = beg; c0 < end; c0 += L_) {
            uint32_t Lc = end - c0;
            if (Lc > L_) { Lc = L_; }
            PrepareChunk(c0, Lc);
            done += EvalQuery(qi, slot, pos + done, c0, Up64(Lc), q[0], q[1], q[2]);
            if (pos + done >= a.k) { break; }
        }
        return done;
    }

    __aicore__ inline void PutEmpty(uint64_t slot, uint32_t pos) {
        for (uint32_t t = pos; t < a.k; ++t) {
            a.o0[slot + t] = static_cast<int64_t>(-1);
            a.o1[slot + t] = static_cast<int64_t>(-1);
        }
    }

    // ---------------- 取查询坐标 ----------------
    __aicore__ inline void LoadYBlock(uint32_t qb, uint32_t Gq) {
        const uint32_t ae = (FP16 ? 16u : 8u);            // 32 B 对齐的元素数
        const uint32_t off = qb * (uint32_t)DD;
        const uint32_t base = (off / ae) * ae;
        yRel_ = off - base;
        const uint32_t bytes = (yRel_ + Gq * (uint32_t)DD) * (FP16 ? 2u : 4u);
        const DataCopyExtParams cp{1, bytes, 0, 0, 0};
        if (FP16) {
            half hz{};
            DataCopyPad(yh_, ygH_[base], cp, DataCopyPadExtParams<half>{false, 0, 0, hz});
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
            Cast(yf_, yh_, RoundMode::CAST_NONE, 64);
        } else {
            DataCopyPad(yf_, ygF_[base], cp, DataCopyPadExtParams<float>{false, 0, 0, 0.0f});
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
        }
        SetFlag<HardEvent::V_S>(0);
        WaitFlag<HardEvent::V_S>(0);
    }

    __aicore__ inline void GetQ(uint32_t g, float *q) const {
        for (int d = 0; d < DD; ++d) { q[d] = yf_.GetValue(yRel_ + g * (uint32_t)DD + (uint32_t)d); }
        for (int d = DD; d < 3; ++d) { q[d] = 0.0f; }
    }

    // ---------------- 形状 A：多批（bx>1 || by>1），G 恒 1 ----------------
    __aicore__ inline void RunSeg() {
        uint32_t b = 0;
        for (uint32_t qi = a.q0; qi < a.q1; ++qi) {
            while (b + 1u < a.by && a.py[b + 1u] <= static_cast<int64_t>(qi)) { ++b; }
            const uint32_t bc = (b < a.bx) ? b : (a.bx - 1u);
            uint32_t xb = static_cast<uint32_t>(a.px[bc]);
            uint32_t xbe = static_cast<uint32_t>(a.px[bc + 1u]);
            if (xbe > a.n) { xbe = a.n; }
            if (xb > xbe) { xb = xbe; }
            const uint64_t slot = static_cast<uint64_t>(qi) * a.k;
            LoadYBlock(qi, 1u);
            float q[3];
            GetQ(0u, q);
            uint32_t pos = 0;
            pos += ScanSpan(qi, slot, pos, xb, xbe, q);
            if (pos < a.k && xbe < a.n) { pos += ScanSpan(qi, slot, pos, xbe, a.n, q); }
            if (pos < a.k && xb > 0u) { pos += ScanSpan(qi, slot, pos, 0u, xb, q); }
            PutEmpty(slot, pos);
        }
    }

    // ---------------- 形状 B：单批，窗口恒 [0,n)，G 条查询共用点块 ----------------
    __aicore__ inline void RunBlock() {
        uint32_t G = a.gcap ? a.gcap : (a.qblk ? a.qblk : 1u);
        if (G > SS_GMAX) { G = SS_GMAX; }
        for (uint32_t qb = a.q0; qb < a.q1; qb += G) {
            const uint32_t Gq = (qb + G <= a.q1) ? G : (a.q1 - qb);
            LoadYBlock(qb, Gq);
            float qc[SS_GMAX * 3];
            for (uint32_t g = 0; g < Gq; ++g) { GetQ(g, &qc[g * 3u]); }
            uint32_t pos[SS_GMAX];
            for (uint32_t g = 0; g < Gq; ++g) { pos[g] = 0u; }
            for (uint32_t c0 = 0; c0 < a.n; c0 += L_) {
                uint32_t Lc = a.n - c0;
                if (Lc > L_) { Lc = L_; }
                PrepareChunk(c0, Lc);
                const uint32_t Lcp = Up64(Lc);
                uint32_t live = 0;
                for (uint32_t g = 0; g < Gq; ++g) {
                    if (pos[g] >= a.k) { continue; }
                    ++live;
                    const uint64_t slot = static_cast<uint64_t>(qb + g) * a.k;
                    pos[g] += EvalQuery(qb + g, slot, pos[g], c0, Lcp,
                                        qc[g * 3u + 0u], qc[g * 3u + 1u], qc[g * 3u + 2u]);
                }
                if (live == 0u) { break; }
            }
            for (uint32_t g = 0; g < Gq; ++g) { PutEmpty(static_cast<uint64_t>(qb + g) * a.k, pos[g]); }
        }
    }

    const RadiusCoreArgs &a;
    uint32_t L_ = 0, ubBytes_ = 0, yRel_ = 0;
    uint32_t rawOff_ = 0, hfOff_ = 0, p0Off_ = 0, p1Off_ = 0, p2Off_ = 0;
    uint32_t t1Off_ = 0, d2Off_ = 0, mkOff_ = 0, ixsOff_ = 0, selOff_ = 0, ixOff_ = 0;
    uint32_t yfOff_ = 0, yhOff_ = 0;
    LocalTensor<float> raw_, p0_, p1_, p2_, t1_, d2_, yf_;
    LocalTensor<half> hf_, yh_;
    LocalTensor<uint8_t> mk_;
    LocalTensor<uint32_t> mk32_, ix_;
    LocalTensor<int32_t> ixs_, sel_;
    GlobalTensor<float> xf_, ygF_;
    GlobalTensor<half> xh_, ygH_;
};

template <int DD, bool FP16>
__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
    Scan<DD, FP16> op(a);
    op.Run();
}

}  // namespace ss571
// =============================== [CORE-END] ===============================

using namespace ss571;

extern "C" __global__ __aicore__ void radius(GM_ADDR x, GM_ADDR y, GM_ADDR ptr_x, GM_ADDR ptr_y,
                                             GM_ADDR out, GM_ADDR workspace, GM_ADDR tiling)
{
    (void)workspace;   // 本实现不需要 workspace
    GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, td, tiling);
    RadiusCoreArgs a;
    a.m = td.m;
    a.k = td.k;
    a.bx = td.bx;
    a.by = td.by;
    a.n = td.n;
    a.r = td.r;
    a.r2 = td.r2;
    a.ignSame = td.ignoreSame;
    a.seg = (td.bx > 1u || td.by > 1u) ? 1u : 0u;
    a.probe = 0u;
    a.bhead = 0u;
    a.qblk = 0u;
    a.gcap = td.gcap;
    a.chunk = td.chunk;
    a.x = x;
    a.y = y;
    a.px = reinterpret_cast<__gm__ int64_t *>(ptr_x);
    a.py = reinterpret_cast<__gm__ int64_t *>(ptr_y);
    a.o0 = reinterpret_cast<__gm__ int64_t *>(out);
    a.o1 = a.o0 + static_cast<int64_t>(td.m) * static_cast<int64_t>(td.k);   // out 是 (2,E) 单张量

    const uint32_t bn = GetBlockNum();
    const uint32_t bid = GetBlockIdx();
    if (bn == 0u || bid >= bn) { return; }
    const uint64_t m64 = td.m;
    const uint32_t q0 = static_cast<uint32_t>(m64 * bid / bn);
    const uint32_t q1 = static_cast<uint32_t>(m64 * (bid + 1u) / bn);
    if (q0 >= q1) { return; }
    a.q0 = q0;
    a.q1 = q1;

    if (td.isFp16) {
        if (td.d == 3u) { RadiusRunRange<3, true>(a); } else { RadiusRunRange<2, true>(a); }
    } else {
        if (td.d == 3u) { RadiusRunRange<3, false>(a); } else { RadiusRunRange<2, false>(a); }
    }
}
