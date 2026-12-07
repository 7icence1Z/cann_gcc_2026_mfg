// 自动生成，勿手改（build/v2083_gate/_mk_sortstub.py）
// 逐字取自 build/v2081_gate/_run_matrix.py 的 SORT_STUB（= v1932 排序族桩，真机 8/8 Pass）
// 只补 `shim2dt.h` 缺的 Sort32 / MrgSort 族，本包不改它一个字。

// ---- [v2032] 排序族桩（逐字摘自 build/v1932_sort32/shim_sort32.h） + 它依赖的 UB 偏移 helper ----
namespace AscendC {
template <typename T>
inline long long ShimUbOff(const LocalTensor<T> &t) {
    return (long long)(reinterpret_cast<const char *>(t.p) - reinterpret_cast<const char *>(g_vec_ub));
}
// [v2032] 补一条 `Cast(float←int32)`（shim2dt 只有 half↔float；逐字抄 v1932 尾段）
inline void Cast(LocalTensor<float> dst, const LocalTensor<int32_t> &src, RoundMode rm, int32_t count) {
    ++g_n_vec; (void)rm;
    for (int32_t i = 0; i < count; ++i) { dst.p[i] = (float)src.p[i]; }
}
// [v1932] 排序族桩 —— 本仓**零先例**（MrgSort4 在 A2 不受支持），故按官方语义独立实现。
//   语义口径（逐条来自 DESIGN.md §1.1/§1.2 的官方摘录）：
//     Sort32 ：每个 repeat 处理 32 元素，按 score **降序**；同分按原下标**升序**。
//              输出每元素 8 B：低 4 B = score(float)，高 4 B = 原下标(uint32)。
//     MrgSort：把 ≤4 条**已降序**序列合并成一条降序序列；同分**保持源队列先后**（稳定）。
//              elementLengths[i] ∈ [0,4095]，validBit ∈ {3,7,15}，repeatTimes ∈ [1,255]。
//   真机红线（桩按真机拒，不按桩收）：src 8 B / dst 32 B 对齐、两缓冲不重叠。
//   任何违反 ⇒ 计数器 g_viol++ + stderr 一行 VIOL ⇒ Python 侧把该用例判错。
// ==========================================================================
static thread_local long long g_n_sort32 = 0;   // Sort32 调用数（证明机制真的执行了）
static thread_local long long g_n_sort32_cal = 0;  // 其中「布局标定」那一次（kernel 的 §9b 用 repeatTimes=1，
                                      //   每进入手臂的块各一次；查询调用一律 repeatTimes=4）
                                      //   ⇒ 插桩口径必须扣掉它，否则 nq 恒 = 查询数 + 块数。
static thread_local long long g_n_mrgsort = 0;  // MrgSort 调用数
static thread_local long long g_viol = 0;       // 对齐/参数违规数（>0 ⇒ 用例失败）

inline void ShimViol(const char *m, long long a, long long b) {
    ++g_viol;
    if (g_viol <= 8) { fprintf(stderr, "VIOL %s (%lld,%lld)\n", m, a, b); }
}

// ------------------------------------------------------------------ Sort32
inline void Sort32(LocalTensor<float> dst, const LocalTensor<float> &src0,
                   const LocalTensor<uint32_t> &src1, int32_t repeatTime) {
    ++g_n_vec; ++g_n_sort32;
    if (repeatTime == 1) { ++g_n_sort32_cal; }   // kernel §9b 的布局自检（每块一次）
    if (repeatTime < 0 || repeatTime > 255) { ShimViol("Sort32.repeatTimes", repeatTime, 255); return; }
    if ((ShimUbOff(dst) % 32) != 0) { ShimViol("Sort32.dstAlign32", ShimUbOff(dst), 32); return; }
    if ((ShimUbOff(src0) % 32) != 0) { ShimViol("Sort32.srcAlign32", ShimUbOff(src0), 32); return; }
    for (int32_t rp = 0; rp < repeatTime; ++rp) {
        const int32_t b = rp * 32;
        float    sc[32];
        uint32_t ix[32];
        bool     used[32];
        for (int32_t i = 0; i < 32; ++i) {
            sc[i]   = src0.p[b + i];
            ix[i]   = src1.p[b + i];
            used[i] = false;
        }
        // 选择排序 32 个：score 降序，同分下标升序（与官方 tie-break 一致）
        float *d = dst.p + rp * 64;                       // 8 B/元素 = 2 个 float 槽
        for (int32_t s = 0; s < 32; ++s) {
            int32_t bi = -1;
            for (int32_t i = 0; i < 32; ++i) {
                if (used[i]) { continue; }
                if (bi < 0) { bi = i; continue; }
                if (sc[i] > sc[bi] || (sc[i] == sc[bi] && ix[i] < ix[bi])) { bi = i; }
            }
            used[bi] = true;
            d[2 * s] = sc[bi];
            std::memcpy(&d[2 * s + 1], &ix[bi], 4u);      // 高 4 B = 下标（位型）
        }
    }
}

// ---------------------------------------------------------------- MrgSort
template <typename T>
struct MrgSortSrcList {
    LocalTensor<T> src0;
    LocalTensor<T> src1;
    LocalTensor<T> src2;
    LocalTensor<T> src3;
    inline MrgSortSrcList() {}
    inline MrgSortSrcList(LocalTensor<T> a, LocalTensor<T> b, LocalTensor<T> c, LocalTensor<T> d) : src0(a), src1(b), src2(c), src3(d) {}
};

struct MrgSort4Info {
    uint16_t elementLengths[4];
    uint16_t validBit;
    uint16_t repeatTimes;
    bool     ifExhaustedSuspension;
};

template <typename T>
inline void MrgSort(const LocalTensor<T> &dst, const MrgSortSrcList<T> &srcList,
                    const MrgSort4Info &p) {
    ++g_n_vec; ++g_n_mrgsort;
    if ((ShimUbOff(dst) % 32) != 0) { ShimViol("MrgSort.dstAlign32", ShimUbOff(dst), 32); return; }
    const LocalTensor<T> *sl[4] = {&srcList.src0, &srcList.src1, &srcList.src2, &srcList.src3};
    long long tot = 0;
    for (int32_t k = 0; k < 4; ++k) {
        if ((ShimUbOff(*sl[k]) % 8) != 0) { ShimViol("MrgSort.srcAlign8", ShimUbOff(*sl[k]), 8); return; }
        if (p.elementLengths[k] > 4095) { ShimViol("MrgSort.len4095", p.elementLengths[k], 4095); return; }
    }
    if (p.validBit != 3 && p.validBit != 7 && p.validBit != 15) {
        ShimViol("MrgSort.validBit", p.validBit, 15); return;
    }
    for (int32_t k = 0; k < 4; ++k) {
        if ((p.validBit >> k) & 1) { tot += p.elementLengths[k]; }
    }
    {   // 两缓冲不重叠（dst 与每条 src 都不许重叠；按 8 B/元素算字节范围）
        const long long a0 = ShimUbOff(dst), a1 = a0 + 8 * tot;
        for (int32_t k = 0; k < 4; ++k) {
            if (!((p.validBit >> k) & 1)) { continue; }
            const long long b0 = ShimUbOff(*sl[k]);
            const long long b1 = b0 + 8 * (long long)p.elementLengths[k];
            if (!(a1 <= b0 || b1 <= a0)) { ShimViol("MrgSort.overlap", a0, b0); return; }
        }
    }
    if (p.repeatTimes < 1 || p.repeatTimes > 255) { ShimViol("MrgSort.repeatTimes", p.repeatTimes, 255); return; }
    if (p.repeatTimes != 1) { ShimViol("MrgSort.repeatTimes!=1(桩只实现 1)", p.repeatTimes, 1); return; }
    (void)p.ifExhaustedSuspension;
    int32_t cur[4] = {0, 0, 0, 0};
    for (long long s = 0; s < tot; ++s) {
        int32_t bk = -1;
        for (int32_t k = 0; k < 4; ++k) {
            if (!((p.validBit >> k) & 1)) { continue; }
            if (cur[k] >= (int32_t)p.elementLengths[k]) { continue; }
            if (bk < 0) { bk = k; continue; }
            // 稳定：同分保留先前的源（bk 更小）
            const float a = sl[k]->p[2 * (cur[k]) + 0];
            const float b = sl[bk]->p[2 * (cur[bk]) + 0];
            if (a > b) { bk = k; }
        }
        if (bk < 0) { break; }
        const int32_t e = cur[bk]++;
        dst.p[2 * s]     = sl[bk]->p[2 * e];
        std::memcpy(&dst.p[2 * s + 1], &sl[bk]->p[2 * e + 1], 4u);
    }
}

// ------------------------------------------------------- 

template <typename T, bool isExhaustedSuspension = false>
inline void MrgSort(const LocalTensor<T> &dst, const MrgSortSrcList<T> &srcList,
                    const uint16_t elementCountList[4], uint32_t sortedNum[4],
                    uint16_t validBit, uint16_t repeatTimes) {
    MrgSort4Info p;
    for (int32_t k = 0; k < 4; ++k) { p.elementLengths[k] = elementCountList[k]; }
    p.validBit = validBit;
    p.repeatTimes = repeatTimes;
    p.ifExhaustedSuspension = true;
    MrgSort<T>(dst, srcList, p);
    for (int32_t k = 0; k < 4; ++k) { sortedNum[k] = 0u; }
}
}

// ---- [v2034] 探针钩子：内核在 `#ifdef RADIUS_PROBE` 下调 `::RadiusProbeHook(id, v)` ----
//   id=1 未进排池格（v=used）/ id=2 进排池格（v=used）/ id=3 一批查询（v=qbn）
static thread_local long long g_pb[12] = {0};
static thread_local long long g_pbu[24] = {0};
static thread_local long long g_pbs[24] = {0};
static thread_local long long g_pba[24] = {0};
inline void RadiusProbeHook(int id, int v) {
    if (id < 0 || id >= 12) { return; }
    if (id == 11) { g_pb[11] += v; return; }   // [v2072] 值累加 = 本核 Stage-5 实处理查询数
    ++g_pb[id];
    if (id == 3) {                      // id=3 是 qbn（≤ 8），直接按**原值**计数
        int q = (v < 0) ? 0 : (v > 23 ? 23 : v);
        ++g_pba[q];
        return;
    }
    int bk = (v < 0) ? 0 : (v / 64);
    if (bk > 23) { bk = 23; }
    if (id == 1) { ++g_pbu[bk]; } else if (id == 2 || id == 5) { ++g_pbs[bk]; }
}
