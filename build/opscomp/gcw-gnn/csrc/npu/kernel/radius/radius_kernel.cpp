/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

#include "radius_kernel.h"
#include "kernel_operator.h"
#include "acl/acl.h"
#include "tiling/platform/platform_ascendc.h"

using namespace AscendC;

constexpr uint32_t RADIUS_THREADS_PER_BLOCK = 1024;

// 搜索核（SIMT）：
// 线程映射：每查询点一线程，i = blockIdx * threadNum + threadIdx；
// - Tier1 暴力（useGrid=0）：遍历 i 所在 batch（ptrX[b]..ptrX[b+1]）内全部 x 点；
// - Tier2 网格（useGrid=1）：仅遍历查询点所在 cell 及相邻 3^gridDim 个 cell 内的候选 x 点。
// 命中数 ≤ maxK 时按扫描序写入候选槽位；useReservoir=1 时超限走蓄水池随机采样。
template <typename T>
__simt_vf__ __aicore__ LAUNCH_BOUND(1024) void RadiusSearchKernelSimt(
    __gm__ T* x, __gm__ T* y, __gm__ int64_t* ptrX, __gm__ int64_t* ptrY,
    __gm__ int64_t* candCol, __gm__ int64_t* counts,
    __gm__ int64_t* keySorted, __gm__ int64_t* perm, __gm__ int64_t* cellOffsets,
    const RadiusTilingData tiling)
{
    const uint32_t blockIdx = AscendC::Simt::GetBlockIdx();
    const uint32_t threadIdx = AscendC::Simt::GetThreadIdx();
    const uint32_t threadNum = AscendC::Simt::GetThreadNum();
    const uint32_t i = blockIdx * threadNum + threadIdx;
    const uint32_t m = tiling.numY;
    if (i >= m) {
        return;
    }

    const uint32_t dim = tiling.dim;
    const uint32_t numExamples = tiling.numExamples;
    const float r2 = tiling.radiusSquared;
    const uint32_t maxK = tiling.maxNumNeighbors;
    const bool ignoreSame = tiling.ignoreSameIndex != 0;
    const bool useReservoir = tiling.useReservoir != 0;
    const bool useGrid = tiling.useGrid != 0;

    // 二分定位查询点 i 所属 example：ptrY[b] <= i < ptrY[b+1]（batch 已 sorted）
    int64_t lo = 0;
    int64_t hi = static_cast<int64_t>(numExamples) - 1;
    while (lo < hi) {
        const int64_t mid = (lo + hi + 1) >> 1;
        if (static_cast<int64_t>(i) >= ptrY[mid]) {
            lo = mid;
        } else {
            hi = mid - 1;
        }
    }
    const int64_t b = lo;
    const int64_t xStart = ptrX[b];
    const int64_t xEnd = ptrX[b + 1];
    const __gm__ T* yPtr = y + static_cast<int64_t>(i) * dim;
    const int64_t slotBase = static_cast<int64_t>(i) * maxK;

    uint32_t count = 0;  // 已写入的有效槽位数（<= maxK）
    uint32_t hits = 0;   // 命中总数（仅 useReservoir=1 时使用）
    uint32_t seed = tiling.seed ^ (i * 2654435761u) ^ (static_cast<uint32_t>(b) * 2246822519u);

    if (useGrid) {
        // ---- Tier2：均匀网格候选扫描 ----
        int64_t cellIdx[3] = {0, 0, 0};
        int64_t cellId = 0;
        for (uint32_t d = 0; d < tiling.gridDim; d++) {
            const float rel = (static_cast<float>(yPtr[d]) - tiling.gridMin[d]) * tiling.invCellSize;
            int64_t idx = (rel >= 0.0f) ? static_cast<int64_t>(rel) : static_cast<int64_t>(rel - 1.0f);
            if (idx < 0) {
                idx = 0;
            }
            if (idx >= tiling.gridExtents[d]) {
                idx = tiling.gridExtents[d] - 1;
            }
            cellIdx[d] = idx;
            cellId += idx * tiling.gridStride[d];
        }
        const int64_t base = b * tiling.totalCells;
        int64_t combos = 1;
        for (uint32_t d = 0; d < tiling.gridDim; d++) {
            combos *= 3;
        }
        bool done = false;
        // 枚举 [-1, 0, 1]^gridDim 邻居 cell（含自身）
        for (int64_t c = 0; c < combos && !done; c++) {
            int64_t remain = c;
            int64_t keyDelta = 0;
            bool valid = true;
            for (uint32_t d = 0; d < tiling.gridDim; d++) {
                const int64_t delta = (remain % 3) - 1;
                remain /= 3;
                const int64_t idx = cellIdx[d] + delta;
                if (idx < 0 || idx >= tiling.gridExtents[d]) {
                    valid = false;
                    break;
                }
                keyDelta += delta * tiling.gridStride[d];
            }
            if (!valid) {
                continue;
            }
            const int64_t globalCell = base + cellId + keyDelta;
            const int64_t start = cellOffsets[globalCell];
            if (start < 0) {
                continue;  // 空 cell
            }
            int64_t j = start;
            while (j < static_cast<int64_t>(tiling.numX) && keySorted[j] == globalCell && !done) {
                const int64_t xj = perm[j];
                const __gm__ T* xPtr = x + xj * dim;
                float dist2 = 0.0f;
                for (uint32_t d = 0; d < dim; d++) {
                    const float diff = static_cast<float>(xPtr[d]) - static_cast<float>(yPtr[d]);
                    dist2 += diff * diff;
                }
                if (dist2 < r2 && !(ignoreSame && xj == static_cast<int64_t>(i))) {
                    if (useReservoir) {
                        hits++;
                        if (count < maxK) {
                            candCol[slotBase + count] = xj;
                            count++;
                        } else {
                            // 蓄水池采样：以概率 maxK/hits 替换一个均匀随机槽位（SplitMix32，确定性可复现）
                            seed += 0x9E3779B9u;
                            uint32_t z = seed;
                            z = (z ^ (z >> 16)) * 0x21F0AAADu;
                            z = (z ^ (z >> 15)) * 0x735A2D97u;
                            z = (z ^ (z >> 15));
                            const uint32_t rnd = z;
                            // rnd/2^32 < maxK/hits  ⇔  rnd * hits < maxK * 2^32
                            if (static_cast<uint64_t>(rnd) * hits <
                                (static_cast<uint64_t>(maxK) << 32)) {
                                seed += 0x9E3779B9u;
                                z = seed;
                                z = (z ^ (z >> 16)) * 0x21F0AAADu;
                                z = (z ^ (z >> 15)) * 0x735A2D97u;
                                z = (z ^ (z >> 15));
                                candCol[slotBase + (z % maxK)] = xj;
                            }
                        }
                    } else {
                        // 确定性截断：命中数达上限即停止扫描（与参考实现一致）
                        candCol[slotBase + count] = xj;
                        count++;
                        if (count >= maxK) {
                            done = true;
                        }
                    }
                }
                j++;
            }
        }
    } else {
        // ---- Tier1：暴力扫描同 batch 全部 x ----
        for (int64_t j = xStart; j < xEnd; j++) {
            const __gm__ T* xPtr = x + j * dim;
            float dist2 = 0.0f;
            for (uint32_t d = 0; d < dim; d++) {
                const float diff = static_cast<float>(xPtr[d]) - static_cast<float>(yPtr[d]);
                dist2 += diff * diff;
            }
            if (dist2 < r2 && !(ignoreSame && j == static_cast<int64_t>(i))) {
                if (useReservoir) {
                    hits++;
                    if (count < maxK) {
                        candCol[slotBase + count] = j;
                        count++;
                    } else {
                        // 蓄水池采样：以概率 maxK/hits 替换一个均匀随机槽位（SplitMix32，确定性可复现）
                        seed += 0x9E3779B9u;
                        uint32_t z = seed;
                        z = (z ^ (z >> 16)) * 0x21F0AAADu;
                        z = (z ^ (z >> 15)) * 0x735A2D97u;
                        z = (z ^ (z >> 15));
                        const uint32_t rnd = z;
                        // rnd/2^32 < maxK/hits  ⇔  rnd * hits < maxK * 2^32
                        if (static_cast<uint64_t>(rnd) * hits <
                            (static_cast<uint64_t>(maxK) << 32)) {
                            seed += 0x9E3779B9u;
                            z = seed;
                            z = (z ^ (z >> 16)) * 0x21F0AAADu;
                            z = (z ^ (z >> 15)) * 0x735A2D97u;
                            z = (z ^ (z >> 15));
                            candCol[slotBase + (z % maxK)] = j;
                        }
                    }
                } else {
                    // 确定性截断：命中数达上限即停止扫描（与参考实现一致）
                    candCol[slotBase + count] = j;
                    count++;
                    if (count >= maxK) {
                        break;
                    }
                }
            }
        }
    }
    counts[i] = static_cast<int64_t>(count);
}

template <typename T>
__attribute__((aiv)) __global__ __aicore__ void RadiusSearchKernel(
    GM_ADDR x, GM_ADDR y, GM_ADDR ptrX, GM_ADDR ptrY,
    GM_ADDR candCol, GM_ADDR counts,
    GM_ADDR keySorted, GM_ADDR perm, GM_ADDR cellOffsets,
    const RadiusTilingData tiling)
{
    AscendC::Simt::VF_CALL<RadiusSearchKernelSimt<T>>(
        AscendC::Simt::Dim3{RADIUS_THREADS_PER_BLOCK},
        (__gm__ T*)x, (__gm__ T*)y, (__gm__ int64_t*)ptrX, (__gm__ int64_t*)ptrY,
        (__gm__ int64_t*)candCol, (__gm__ int64_t*)counts,
        (__gm__ int64_t*)keySorted, (__gm__ int64_t*)perm, (__gm__ int64_t*)cellOffsets,
        tiling);
}

// Tier2 网格偏移构建核（SIMT）：按已排序的 key 数组，把每个 (batch, cell) 组的
// 首元素在排序数组中的位置写入 cellOffsets（空 cell 保持 -1，由 host 预置）。
__simt_vf__ __aicore__ LAUNCH_BOUND(1024) void RadiusCellOffsetKernelSimt(
    __gm__ int64_t* keySorted, __gm__ int64_t* cellOffsets, const RadiusTilingData tiling)
{
    const uint32_t blockIdx = AscendC::Simt::GetBlockIdx();
    const uint32_t threadIdx = AscendC::Simt::GetThreadIdx();
    const uint32_t threadNum = AscendC::Simt::GetThreadNum();
    const uint32_t j = blockIdx * threadNum + threadIdx;
    if (j >= tiling.numX) {
        return;
    }
    const int64_t k = keySorted[j];
    const bool isFirst = (j == 0) || (keySorted[j - 1] != k);
    if (isFirst) {
        cellOffsets[k] = static_cast<int64_t>(j);
    }
}

__attribute__((aiv)) __global__ __aicore__ void RadiusCellOffsetKernel(
    GM_ADDR keySorted, GM_ADDR cellOffsets, const RadiusTilingData tiling)
{
    AscendC::Simt::VF_CALL<RadiusCellOffsetKernelSimt>(
        AscendC::Simt::Dim3{RADIUS_THREADS_PER_BLOCK},
        (__gm__ int64_t*)keySorted, (__gm__ int64_t*)cellOffsets, tiling);
}

// 压缩核（SIMT）：按 counts[i]（有效邻居数）与 offsets[i]（排他前缀和）将候选邻居
// scatter 到 edge_index；edge_index[0]=查询点 y 索引、edge_index[1]=邻居 x 索引。
__simt_vf__ __aicore__ LAUNCH_BOUND(1024) void RadiusCompactKernelSimt(
    __gm__ int64_t* counts, __gm__ int64_t* offsets,
    __gm__ int64_t* candCol, __gm__ int64_t* edgeRow, __gm__ int64_t* edgeCol,
    const RadiusTilingData tiling)
{
    const uint32_t blockIdx = AscendC::Simt::GetBlockIdx();
    const uint32_t threadIdx = AscendC::Simt::GetThreadIdx();
    const uint32_t threadNum = AscendC::Simt::GetThreadNum();
    const uint32_t i = blockIdx * threadNum + threadIdx;
    const uint32_t m = tiling.numY;
    if (i >= m) {
        return;
    }

    const int64_t cnt = counts[i];
    const int64_t off = offsets[i];
    const int64_t base = static_cast<int64_t>(i) * tiling.maxNumNeighbors;
    for (int64_t s = 0; s < cnt; s++) {
        edgeRow[off + s] = static_cast<int64_t>(i);
        edgeCol[off + s] = candCol[base + s];
    }
}

__attribute__((aiv)) __global__ __aicore__ void RadiusCompactKernel(
    GM_ADDR counts, GM_ADDR offsets, GM_ADDR candCol, GM_ADDR edgeRow, GM_ADDR edgeCol,
    const RadiusTilingData tiling)
{
    AscendC::Simt::VF_CALL<RadiusCompactKernelSimt>(
        AscendC::Simt::Dim3{RADIUS_THREADS_PER_BLOCK},
        (__gm__ int64_t*)counts, (__gm__ int64_t*)offsets, (__gm__ int64_t*)candCol,
        (__gm__ int64_t*)edgeRow, (__gm__ int64_t*)edgeCol, tiling);
}

namespace {

// 分核：满 AIV 核优先，核数不超过处理元素数。
uint32_t GetLaunchCoreNum(uint32_t count)
{
    auto ascendcPlatform = platform_ascendc::PlatformAscendCManager::GetInstance();
    uint32_t coreNum = ascendcPlatform->GetCoreNumAiv();
    if (coreNum > count) {
        coreNum = count;
    }
    if (coreNum == 0) {
        coreNum = 1;
    }
    return coreNum;
}

}  // namespace

void LaunchRadiusKernel(float* x, float* y, int64_t* ptr_x, int64_t* ptr_y,
                        int64_t* cand_col, int64_t* counts,
                        int64_t* key_sorted, int64_t* perm, int64_t* cell_offsets,
                        const RadiusTilingData& tiling, aclrtStream stream)
{
    const uint32_t coreNum = GetLaunchCoreNum(tiling.numY);
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wignored-attributes"
    RadiusSearchKernel<float><<<coreNum, nullptr, stream>>>(
        (GM_ADDR)x, (GM_ADDR)y, (GM_ADDR)ptr_x, (GM_ADDR)ptr_y,
        (GM_ADDR)cand_col, (GM_ADDR)counts,
        (GM_ADDR)key_sorted, (GM_ADDR)perm, (GM_ADDR)cell_offsets, tiling);
#pragma GCC diagnostic pop
}

void LaunchRadiusKernelHalf(uint16_t* x, uint16_t* y, int64_t* ptr_x, int64_t* ptr_y,
                            int64_t* cand_col, int64_t* counts,
                            int64_t* key_sorted, int64_t* perm, int64_t* cell_offsets,
                            const RadiusTilingData& tiling, aclrtStream stream)
{
    const uint32_t coreNum = GetLaunchCoreNum(tiling.numY);
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wignored-attributes"
    RadiusSearchKernel<half><<<coreNum, nullptr, stream>>>(
        (GM_ADDR)x, (GM_ADDR)y, (GM_ADDR)ptr_x, (GM_ADDR)ptr_y,
        (GM_ADDR)cand_col, (GM_ADDR)counts,
        (GM_ADDR)key_sorted, (GM_ADDR)perm, (GM_ADDR)cell_offsets, tiling);
#pragma GCC diagnostic pop
}

void LaunchRadiusKernelBf16(uint16_t* x, uint16_t* y, int64_t* ptr_x, int64_t* ptr_y,
                            int64_t* cand_col, int64_t* counts,
                            int64_t* key_sorted, int64_t* perm, int64_t* cell_offsets,
                            const RadiusTilingData& tiling, aclrtStream stream)
{
    const uint32_t coreNum = GetLaunchCoreNum(tiling.numY);
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wignored-attributes"
    RadiusSearchKernel<bfloat16_t><<<coreNum, nullptr, stream>>>(
        (GM_ADDR)x, (GM_ADDR)y, (GM_ADDR)ptr_x, (GM_ADDR)ptr_y,
        (GM_ADDR)cand_col, (GM_ADDR)counts,
        (GM_ADDR)key_sorted, (GM_ADDR)perm, (GM_ADDR)cell_offsets, tiling);
#pragma GCC diagnostic pop
}

void LaunchRadiusCellOffsetKernel(int64_t* key_sorted, int64_t* cell_offsets,
                                  const RadiusTilingData& tiling, aclrtStream stream)
{
    const uint32_t coreNum = GetLaunchCoreNum(tiling.numX);
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wignored-attributes"
    RadiusCellOffsetKernel<<<coreNum, nullptr, stream>>>(
        (GM_ADDR)key_sorted, (GM_ADDR)cell_offsets, tiling);
#pragma GCC diagnostic pop
}

void LaunchRadiusCompactKernel(int64_t* counts, int64_t* offsets,
                               int64_t* cand_col, int64_t* edge_row, int64_t* edge_col,
                               const RadiusTilingData& tiling, aclrtStream stream)
{
    const uint32_t coreNum = GetLaunchCoreNum(tiling.numY);
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wignored-attributes"
    RadiusCompactKernel<<<coreNum, nullptr, stream>>>(
        (GM_ADDR)counts, (GM_ADDR)offsets, (GM_ADDR)cand_col,
        (GM_ADDR)edge_row, (GM_ADDR)edge_col, tiling);
#pragma GCC diagnostic pop
}
