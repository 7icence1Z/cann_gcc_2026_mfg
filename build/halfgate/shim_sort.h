// -*- coding: utf-8 -*-
// =====================================================================
// [v2202_suite] 在冻结的 `build/research/2dtile/shim2dt.h` 之上补齐**排序族** +
//   `Cast(float <- int32)`，让 v2202-c5-cidfold / v2217-c4c5-ignlane 能在本地 g++ 编译。
//
// 为什么需要：这两个包（以及 v2032 起的 csr 族）在 `RadiusSort256` / `RadiusSortGP` /
//   `RadiusSortPoolG` 里调用 `Sort32` / `MrgSortSrcList` / `MrgSort`，而 shim2dt.h 一个都没有；
//   `RadiusSortCalib` 还要 `Cast(float <- int32)`（冻结 shim 只有 half<->float 两个方向）。
//   ⇒ 这两个包在本仓**从来没被编译过**（不是"跑了没覆盖"，是编译都过不去）。
//
// 本文件**不修改**任何冻结文件，只 `#include` 它。语义依据（逐条可回读 kernel 调用点）：
//   * 调用形态：`Sort32(dstValueIndex, srcValue, srcIndex, repeatTimes)`；
//     `MrgSort<T,false>(dstValueIndex, srcList, elemCounts, sortedNums, validBit, repeatTimes)`。
//   * **降序**：`RadiusSortCalib`（radius.cpp L3704-3716）给 score=+i、payload=i+7，
//     然后要求 `spA[0] == 255.0f`（而不是 0）⇒ 硬件 `Sort32` 是**从大到小**。
//   * **交错对**：dst[2k] = value、dst[2k+1] = srcIndex 原值；`RadiusSortCalib` 用
//     `spA[0]==255 && pi[1]==262` 判出 `pbase=4`（payload 在奇数 4 B 槽），
//     `RadiusSortPoolG` 的 Gather 正是按 8 B/对、基址 4 B 取 payload ⇒ 与该布局一致。
//   * **稳定**：等值时保持原始次序。pool 排序的键 `-ppj` 在真实点上互不相同（j 唯一），
//     只有 top-2 臂的幽灵键 `+1.0f` 会并列（全部落在被 Gather 基址跳过的前 g0q 对）⇒
//     稳定与否不改变语义，但取稳定最接近"原始 j 升序"的注释承诺。
//   * 计数器 `g_sort32_calls/g_mrgsort_calls/...`：证明**分支真的跑了**（AGENTS §9 ⑳）。
// =====================================================================
#ifndef V2202_SUITE_SHIM_SORT_H
#define V2202_SUITE_SHIM_SORT_H

// 本文件既可能被直接 `#include`（本目录为基准），也可能被 run_suite.py **拼进** `_out/` 里的 TU
// （那时相对路径以 `_out/` 为基准，深一层）⇒ 两套相对路径都试一次，都指同一个冻结文件。
// run_suite.py 拼 TU 时自己把冻结 shim 的正文（**只把伪 UB 数组改成 thread_local**）内联进 TU，
// 并定义 `V2202_SHIM_INLINED` ⇒ 这里不再重复 include（冻结头没有 include guard，重复会重定义）。
#ifndef V2202_SHIM_INLINED
#  if defined(__has_include)
#    if __has_include("../../research/2dtile/shim2dt.h")
#      include "../../research/2dtile/shim2dt.h"
#    else
#      include "../research/2dtile/shim2dt.h"
#    endif
#  else
#    include "../research/2dtile/shim2dt.h"
#  endif
#endif

// 冻结 shim 的 `HardEvent` 枚举缺 `MTE2_S`（v2202 的 S2 burst 段用它）。桩里
//   `SetFlag/WaitFlag` 只自增计数器、**不断言事件语义** ⇒ 用等值别名补上即可，
//   不必改动冻结头。放在 namespace 外面，`HardEvent::MTE2_S` 会被预处理器换成 `MTE2_MTE3`。
#ifndef MTE2_S
#define MTE2_S MTE2_MTE3
#endif

namespace AscendC {

// ---- 活性计数（只在本文件新增；driver 由 run_suite.py 就地注入打印，不改冻结 drv.cpp）----
//   40 核伪并发（run_suite 用 40 线程模拟 40 个 AIV）⇒ 用原子增量，否则计数会丢。
static long long g_sort32_calls   = 0;   // Sort32 调用次数
static long long g_sort32_pairs   = 0;   // Sort32 实际排序的 proposal 数
static long long g_mrgsort_calls  = 0;   // MrgSort 调用次数
static long long g_mrgsort_pairs  = 0;   // MrgSort 实际归并输出的 proposal 数

static inline void V2202CntAdd(long long &c, long long v) {
    __atomic_fetch_add(&c, v, __ATOMIC_RELAXED);
}

// ---- 4 路归并源列表（真机同名结构：4 个 LocalTensor 视图）----
template <typename T>
struct MrgSortSrcList {
    LocalTensor<T> t[4];
    MrgSortSrcList(const LocalTensor<T> &a, const LocalTensor<T> &b,
                   const LocalTensor<T> &c, const LocalTensor<T> &d) {
        t[0] = a; t[1] = b; t[2] = c; t[3] = d;
    }
};

// `MrgSortParams`：真机上是"一次批归并"的参数包（MrgSort4 一类形态）。本仓两个包只走
//   6 参 `MrgSort`，这里给出字段自洽的同名结构，保证任何引用都能编译。
struct MrgSortParams {
    uint32_t validBit;      // bit k = 第 k 路有效
    uint32_t repeatTimes;   // 重复次数
};

// ---------------------------------------------------------------------
// Sort32：每 32 个 proposal 一组，按 float score **降序**排，输出 8 B/对
//   dst[2k] = score（原样 float），dst[2k+1] = srcIndex 的原 32 位值。
//   `srcIndex` 在这里是 **payload 值**（不是自动生成的局部下标），与 kernel 里
//   `sramp.ReinterpretCast<uint32_t>()` / `u.qTot` 的用法一致。
// ---------------------------------------------------------------------
template <typename T>
inline void Sort32(const LocalTensor<T> &dstValueIndex, const LocalTensor<T> &srcValue,
                   const LocalTensor<uint32_t> &srcIndex, int32_t repeatTimes) {
    V2202CntAdd(g_sort32_calls, 1);
    ++g_n_vec;
    LocalTensor<uint32_t> d32 = dstValueIndex.template ReinterpretCast<uint32_t>();
    for (int32_t r = 0; r < repeatTimes; ++r) {
        const uint32_t so = (uint32_t)r * 32u;       // src 元素偏移
        const uint32_t dof = (uint32_t)r * 64u;      // dst float 偏移（32 对）
        uint32_t ord[32];
        for (uint32_t i = 0; i < 32u; ++i) { ord[i] = i; }
        for (uint32_t i = 1; i < 32u; ++i) {         // 插入排序：等值保序（稳定）
            const uint32_t key = ord[i];
            const float kv = (float)srcValue.p[so + key];
            uint32_t j = i;
            while (j > 0u && (float)srcValue.p[so + ord[j - 1u]] < kv) {   // 降序：前面的更小才后移
                ord[j] = ord[j - 1u];
                --j;
            }
            ord[j] = key;
        }
        for (uint32_t i = 0; i < 32u; ++i) {
            const uint32_t o = ord[i];
            dstValueIndex.p[dof + 2u * i]      = (T)srcValue.p[so + o];
            d32.p[dof + 2u * i + 1u]           = srcIndex.p[so + o];
        }
        V2202CntAdd(g_sort32_pairs, 32);
    }
}

// 3 参形态（自动下标 = 组内全局下标）：本仓两个包不用，留作符号兼容。
template <typename T>
inline void Sort32(const LocalTensor<T> &dstValueIndex, const LocalTensor<T> &srcValue,
                   int32_t repeatTimes) {
    V2202CntAdd(g_sort32_calls, 1);
    ++g_n_vec;
    LocalTensor<uint32_t> d32 = dstValueIndex.template ReinterpretCast<uint32_t>();
    for (int32_t r = 0; r < repeatTimes; ++r) {
        const uint32_t so = (uint32_t)r * 32u;
        const uint32_t dof = (uint32_t)r * 64u;
        uint32_t ord[32];
        for (uint32_t i = 0; i < 32u; ++i) { ord[i] = i; }
        for (uint32_t i = 1; i < 32u; ++i) {
            const uint32_t key = ord[i];
            const float kv = (float)srcValue.p[so + key];
            uint32_t j = i;
            while (j > 0u && (float)srcValue.p[so + ord[j - 1u]] < kv) {
                ord[j] = ord[j - 1u];
                --j;
            }
            ord[j] = key;
        }
        for (uint32_t i = 0; i < 32u; ++i) {
            const uint32_t o = ord[i];
            dstValueIndex.p[dof + 2u * i] = (T)srcValue.p[so + o];
            d32.p[dof + 2u * i + 1u]      = so + o;
        }
        V2202CntAdd(g_sort32_pairs, 32);
    }
}

// ---------------------------------------------------------------------
// MrgSort：把 `validBit` 选中的至多 4 条**已降序**run 做多路归并，输出仍为
//   (score, index) 8 B 对、降序。`cl[k]` = 第 k 路的**对数**；等值跨路时优先前面的路
//   （稳定），与 Sort32 的等值保序叠起来就是"原始次序优先"。
//   所有调用点 `repeatTimes == 1`；>1 时按"同一组源重复归并、dst 顺序续写"处理（未被使用）。
// ---------------------------------------------------------------------
template <typename T, bool isFullSort, typename TC, typename TS>
inline void MrgSort(const LocalTensor<T> &dstValueIndex, const MrgSortSrcList<T> &srcList,
                    const TC &elemCountList, TS &sortedNum, uint16_t validBit,
                    uint32_t repeatTimes) {
    (void)isFullSort;
    V2202CntAdd(g_mrgsort_calls, 1);
    ++g_n_vec;
    LocalTensor<uint32_t> d32 = dstValueIndex.template ReinterpretCast<uint32_t>();
    LocalTensor<uint32_t> s32[4];
    for (uint32_t k = 0; k < 4u; ++k) { s32[k] = srcList.t[k].template ReinterpretCast<uint32_t>(); }
    uint32_t cnt[4] = {0u, 0u, 0u, 0u};
    for (uint32_t k = 0; k < 4u; ++k) {
        if (((validBit >> k) & 1u) != 0u) { cnt[k] = (uint32_t)elemCountList[k]; }
    }
    uint32_t total = cnt[0] + cnt[1] + cnt[2] + cnt[3];
    uint32_t dstOff = 0u;
    for (uint32_t rep = 0; rep < repeatTimes; ++rep) {
        uint32_t cur[4] = {0u, 0u, 0u, 0u};
        for (uint32_t o = 0; o < total; ++o) {
            int32_t best = -1;
            for (uint32_t k = 0; k < 4u; ++k) {
                if (cur[k] >= cnt[k]) { continue; }
                const float kv = (float)srcList.t[k].p[cur[k] * 2u];
                if (best < 0 || kv > (float)srcList.t[(uint32_t)best].p[cur[(uint32_t)best] * 2u]) {
                    best = (int32_t)k;
                }
            }
            const uint32_t b = (uint32_t)best;
            dstValueIndex.p[dstOff + o * 2u]      = (T)srcList.t[b].p[cur[b] * 2u];
            d32.p[dstOff + o * 2u + 1u]           = s32[b].p[cur[b] * 2u + 1u];
            ++cur[b];
        }
        dstOff += total * 2u;
        V2202CntAdd(g_mrgsort_pairs, (long long)total);
        if (rep == 0u && sortedNum != nullptr) {
            for (uint32_t k = 0; k < 4u; ++k) { sortedNum[k] = cnt[k]; }
        }
    }
}

// ---------------------------------------------------------------------
// Cast(float <- int32)：`RadiusSortCalib` 用 `Cast(u.dd, sramp, CAST_NONE, n)` 把
//   score=+i 写进 float 平面。值域 [0, 1728) ⇒ 精确，无舍入。
//   （int32 <- float / int64 <- int32 由 kernel 自己在 `#if defined(FPGATE_LAND)` 下补，
//    见 radius.cpp L1237-1248，不在本文件重复定义。）
// ---------------------------------------------------------------------
inline void Cast(LocalTensor<float> dst, const LocalTensor<int32_t> &src, RoundMode rm,
                 int32_t count) {
    (void)rm;
    ++g_n_vec;
    for (int32_t i = 0; i < count; ++i) { dst.p[i] = (float)src.p[i]; }
}

}  // namespace AscendC

#endif  // V2202_SUITE_SHIM_SORT_H
