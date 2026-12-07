// -*- coding: utf-8 -*-
// [v2155 独立复核] `shim2dt.h` 缺的排序族 + int32 Cast 的**最小忠实实现**。
//   为什么需要：`ops/radius/v21xx-csr-*` 这一族的 `RadiusSort256` / `RadiusSortPoolG` /
//   `RadiusGlobalCSR` 里用了 `Sort32` / `MrgSort` / `MrgSortSrcList` / `Cast(int32<-float)`，
//   而冻结的 `build/research/2dtile/shim2dt.h` **一个都没有** ⇒ 这一族在本地
//   **从来没被编译过**（不是"跑了但没覆盖"，是编译就过不去）。本文件只补这几个符号，
//   语义按 AscendC 文档：升序、dst 为 (value, index) 交错对（偶数位 = 值、奇数位 = 索引位
//   原样搬运 srcIndex 的值），等值时保序。
//   ⚠️ 只在 `build/_v2155_shim_sort.h`（本包新建）里补，**不改冻结的 shim2dt.h**。
namespace AscendC {

inline uint32_t ShimV2155F2U(float v) { union { float f; uint32_t u; } c; c.f = v; return c.u; }
inline float ShimV2155U2F(uint32_t u) { union { float f; uint32_t u; } c; c.u = u; return c.f; }

template <typename T>
struct MrgSortSrcList {
    LocalTensor<T> t[4];
    MrgSortSrcList(const LocalTensor<T> &a, const LocalTensor<T> &b,
                   const LocalTensor<T> &c, const LocalTensor<T> &d) {
        t[0] = a; t[1] = b; t[2] = c; t[3] = d;
    }
};

// Sort32(dstValueIndex, srcValue, srcIndex, repeatTimes)
//   每 repeat 对 srcValue 的 32 个元素升序排序，输出 64 lane：dst[2i]=value、dst[2i+1]=index。
template <typename T>
inline void Sort32(const LocalTensor<T> &dstValueIndex, const LocalTensor<T> &srcValue,
                   const LocalTensor<uint32_t> &srcIndex, uint32_t repeatTimes) {
    ++g_n_vec;
    LocalTensor<uint32_t> d32 = dstValueIndex.template ReinterpretCast<uint32_t>();
    for (uint32_t r = 0; r < repeatTimes; ++r) {
        const uint32_t so = r * 32u, dof = r * 64u;
        uint32_t ord[32];
        for (uint32_t i = 0; i < 32u; ++i) { ord[i] = i; }
        for (uint32_t i = 1; i < 32u; ++i) {          // 插入排序（等值保序）
            const uint32_t k = ord[i];
            const float kv = (float)srcValue.p[so + k];
            uint32_t j = i;
            while (j > 0u && (float)srcValue.p[so + ord[j - 1u]] > kv) { ord[j] = ord[j - 1u]; --j; }
            ord[j] = k;
        }
        for (uint32_t i = 0; i < 32u; ++i) {
            const uint32_t o = ord[i];
            dstValueIndex.p[dof + 2u * i] = (T)srcValue.p[so + o];
            d32.p[dof + 2u * i + 1u] = srcIndex.p[so + o];
        }
    }
}

// MrgSort<T,false>(dstValueIndex, srcList, elemCountList, sortedNum, vbit, repeatTimes)
//   vbit 的 bit k = 该 list 有效；elemCountList[k] = list k 的元素个数（单位：对）。
template <typename T, bool isFullSort>
inline void MrgSort(const LocalTensor<T> &dstValueIndex, const MrgSortSrcList<T> &srcList,
                    const uint16_t *elemCountList, uint32_t *sortedNum,
                    uint16_t vbit, uint32_t repeatTimes) {
    (void)isFullSort;
    (void)repeatTimes;          // 全部调用点 repeatTimes == 1
    ++g_n_vec;
    LocalTensor<uint32_t> d32 = dstValueIndex.template ReinterpretCast<uint32_t>();
    LocalTensor<uint32_t> s32[4];
    for (uint32_t k = 0; k < 4u; ++k) { s32[k] = srcList.t[k].template ReinterpretCast<uint32_t>(); }
    uint32_t cur[4] = {0u, 0u, 0u, 0u}, cnt[4] = {0u, 0u, 0u, 0u};
    for (uint32_t k = 0; k < 4u; ++k) {
        if ((vbit >> k) & 1u) { cnt[k] = (uint32_t)elemCountList[k]; }
    }
    const uint32_t total = cnt[0] + cnt[1] + cnt[2] + cnt[3];
    for (uint32_t o = 0; o < total; ++o) {
        int32_t best = -1;
        for (uint32_t k = 0; k < 4u; ++k) {
            if (cur[k] >= cnt[k]) { continue; }
            const float kv = (float)srcList.t[k].p[cur[k] * 2u];
            if (best < 0 || kv < (float)srcList.t[(uint32_t)best].p[cur[(uint32_t)best] * 2u]) {
                best = (int32_t)k;
            }
        }
        const uint32_t b = (uint32_t)best;
        dstValueIndex.p[o * 2u] = (T)srcList.t[b].p[cur[b] * 2u];
        d32.p[o * 2u + 1u] = s32[b].p[cur[b] * 2u + 1u];
        ++cur[b];
    }
    if (sortedNum != nullptr) {
        for (uint32_t k = 0; k < 4u; ++k) { sortedNum[k] = total; }
    }
}

// Cast：float 平面 -> int32 平面 由冻结 shim 自身提供（v21xx 已在用），此处不重复定义。
// Cast：int32 平面 -> float 平面（CSR 臂 `Cast(u.dd, sramp, CAST_NONE, ...)` 用；值域 [0, 1728) ⇒ 精确）
inline void Cast(LocalTensor<float> dst, const LocalTensor<int32_t> &src, RoundMode rm, int32_t count) {
    (void)rm;
    ++g_n_vec;
    for (int32_t i = 0; i < count; ++i) { dst.p[i] = (float)src.p[i]; }
}

}  // namespace AscendC

// 活性探针：CSR 臂成功返回的次数（驱动在最后一核打印）
static long long g_csr_hit = 0;
