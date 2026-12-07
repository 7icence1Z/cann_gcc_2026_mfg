/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

#include "kernel_operator.h"
#include "acl/acl.h"
#include "acl/acl_base.h"
#include "tiling/platform/platform_ascendc.h"
#include "radius_kernel.h"
#include "radius_tiling.h"

using namespace AscendC;

// radius_kernel_simt.cpp
//
// SIMD+SIMT hybrid radius kernel (Ascend 950PR, arch 3510).
//
// The SIMD entry runs one instance per AIV core and launches a SIMT vector
// function (VF) of `kSimtThreadsPerCore` threads. Each SIMT thread owns one
// query point y[q]; it reads x / y directly from GM through the SIMT DCache,
// computes the Euclidean distance in registers, collects up to
// max_num_neighbors neighbors in ascending x-index order (early exit), and
// writes fixed output slots (identical layout to the scalar kernel so the
// host-side compress path is unchanged).
//
// F == 3 (the benchmarked shape) uses a register-cached y fast path. Other F
// use a generic GM-read path (correctness only, not performance-critical).

namespace {
constexpr uint32_t kSimtThreadsPerCore = 512;
}

template <typename T>
__simt_vf__ __aicore__ inline void RadiusQuery3(
    const __gm__ T* x, const __gm__ T* y, const __gm__ int64_t* ptrX, const __gm__ int64_t* ptrY,
    __gm__ int64_t* out, uint32_t xSize, uint32_t ySize, uint32_t maxNumNeighbors, uint32_t effMaxNum,
    uint32_t ignoreSameIndex, uint32_t ptrYLen, uint32_t coreId, uint32_t coreNum, float r2)
{
    for (uint32_t q = coreId * Simt::GetThreadNum() + Simt::GetThreadIdx(); q < ySize;
         q += coreNum * Simt::GetThreadNum()) {
        uint32_t xStart = 0;
        uint32_t xEnd = xSize;
        if (ptrYLen > 0) {
            const uint32_t segNum = ptrYLen - 1;
            uint32_t lo = 0;
            uint32_t hi = segNum;
            while (lo < hi) {
                uint32_t mid = (lo + hi) / 2;
                if (ptrY[mid + 1] <= (int64_t)q) {
                    lo = mid + 1;
                } else {
                    hi = mid;
                }
            }
            xStart = (uint32_t)ptrX[lo];
            xEnd = (uint32_t)ptrX[lo + 1];
            // 空 batch 段：先写满该 q 行 -1 再跳过，避免输出槽残留垃圾被 compress 误读。
            if (xStart >= xEnd) {
                const uint64_t base = (uint64_t)q * effMaxNum;
                const uint64_t row1 = (uint64_t)ySize * effMaxNum;
                for (uint32_t c = 0; c < effMaxNum; c++) {
                    out[base + c] = (int64_t)-1;
                    out[row1 + base + c] = (int64_t)-1;
                }
                continue;
            }
        }
        const float y0 = (float)y[(int64_t)q * 3 + 0];
        const float y1 = (float)y[(int64_t)q * 3 + 1];
        const float y2 = (float)y[(int64_t)q * 3 + 2];
        uint32_t count = 0;
        const uint64_t base = (uint64_t)q * effMaxNum;
        const uint64_t row1 = (uint64_t)ySize * effMaxNum;
        for (uint32_t j = xStart; j < xEnd; j++) {
            if (ignoreSameIndex && j == q) {
                continue;
            }
            const float dx = (float)x[(int64_t)j * 3 + 0] - y0;
            const float dy = (float)x[(int64_t)j * 3 + 1] - y1;
            const float dz = (float)x[(int64_t)j * 3 + 2] - y2;
            const float d2 = dx * dx + dy * dy + dz * dz;
            if (d2 <= r2) {
                out[base + count] = (int64_t)q;
                out[row1 + base + count] = (int64_t)j;
                count++;
                if (count == maxNumNeighbors) {
                    break;
                }
            }
        }
        for (uint32_t c = count; c < effMaxNum; c++) {
            out[base + c] = (int64_t)-1;
            out[row1 + base + c] = (int64_t)-1;
        }
    }
}

template <typename T>
__simt_vf__ __aicore__ inline void RadiusQueryGeneric(
    const __gm__ T* x, const __gm__ T* y, const __gm__ int64_t* ptrX, const __gm__ int64_t* ptrY,
    __gm__ int64_t* out, uint32_t xSize, uint32_t ySize, uint32_t itemLength, uint32_t maxNumNeighbors,
    uint32_t effMaxNum, uint32_t ignoreSameIndex, uint32_t ptrYLen, uint32_t coreId, uint32_t coreNum, float r2)
{
    for (uint32_t q = coreId * Simt::GetThreadNum() + Simt::GetThreadIdx(); q < ySize;
         q += coreNum * Simt::GetThreadNum()) {
        uint32_t xStart = 0;
        uint32_t xEnd = xSize;
        if (ptrYLen > 0) {
            const uint32_t segNum = ptrYLen - 1;
            uint32_t lo = 0;
            uint32_t hi = segNum;
            while (lo < hi) {
                uint32_t mid = (lo + hi) / 2;
                if (ptrY[mid + 1] <= (int64_t)q) {
                    lo = mid + 1;
                } else {
                    hi = mid;
                }
            }
            xStart = (uint32_t)ptrX[lo];
            xEnd = (uint32_t)ptrX[lo + 1];
            // 空 batch 段：先写满该 q 行 -1 再跳过，避免输出槽残留垃圾被 compress 误读。
            if (xStart >= xEnd) {
                const uint64_t base = (uint64_t)q * effMaxNum;
                const uint64_t row1 = (uint64_t)ySize * effMaxNum;
                for (uint32_t c = 0; c < effMaxNum; c++) {
                    out[base + c] = (int64_t)-1;
                    out[row1 + base + c] = (int64_t)-1;
                }
                continue;
            }
        }
        uint32_t count = 0;
        const uint64_t base = (uint64_t)q * effMaxNum;
        const uint64_t row1 = (uint64_t)ySize * effMaxNum;
        for (uint32_t j = xStart; j < xEnd; j++) {
            if (ignoreSameIndex && j == q) {
                continue;
            }
            float dist = 0.0f;
            for (uint32_t k = 0; k < itemLength; k++) {
                const float dx = (float)x[(int64_t)j * itemLength + k] - (float)y[(int64_t)q * itemLength + k];
                dist += dx * dx;
            }
            if (dist <= r2) {
                out[base + count] = (int64_t)q;
                out[row1 + base + count] = (int64_t)j;
                count++;
                if (count == maxNumNeighbors) {
                    break;
                }
            }
        }
        for (uint32_t c = count; c < effMaxNum; c++) {
            out[base + c] = (int64_t)-1;
            out[row1 + base + c] = (int64_t)-1;
        }
    }
}

template <typename T>
__attribute__((aiv)) __global__ __aicore__ void radius_kernel_simt(GM_ADDR x, GM_ADDR y, GM_ADDR ptrX, GM_ADDR ptrY,
                                                                   GM_ADDR out, const RadiusTilingData tiling)
{
    const uint32_t coreId = GetBlockIdx();
    const uint32_t coreNum = GetBlockNum();
    if (coreNum == 0) {
        return;
    }
    const float r2 = tiling.r * tiling.r;
    if (tiling.itemLength == 3) {
        Simt::VF_CALL<RadiusQuery3<T>>(Simt::Dim3(kSimtThreadsPerCore), (const __gm__ T*)x, (const __gm__ T*)y,
                                       (const __gm__ int64_t*)ptrX, (const __gm__ int64_t*)ptrY, (__gm__ int64_t*)out,
                                       tiling.xSize, tiling.ySize, tiling.max_num_neighbors, tiling.effMaxNum,
                                       tiling.ignore_same_index, tiling.ptrYLen, coreId, coreNum, r2);
    } else {
        Simt::VF_CALL<RadiusQueryGeneric<T>>(Simt::Dim3(kSimtThreadsPerCore), (const __gm__ T*)x, (const __gm__ T*)y,
                                             (const __gm__ int64_t*)ptrX, (const __gm__ int64_t*)ptrY,
                                             (__gm__ int64_t*)out, tiling.xSize, tiling.ySize, tiling.itemLength,
                                             tiling.max_num_neighbors, tiling.effMaxNum, tiling.ignore_same_index,
                                             tiling.ptrYLen, coreId, coreNum, r2);
    }
}

template <typename T>
static void LaunchRadiusKernelSimtImpl(void* x, void* y, void* ptrX, void* ptrY, void* out,
                                       const RadiusTilingData& tiling, aclrtStream stream)
{
    auto ascendcPlatform = platform_ascendc::PlatformAscendCManager::GetInstance();
    uint32_t coreNum = ascendcPlatform->GetCoreNumAiv();
    if (coreNum == 0) {
        coreNum = 1;
    }
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wignored-attributes"
    radius_kernel_simt<T><<<coreNum, nullptr, stream>>>((GM_ADDR)x, (GM_ADDR)y, (GM_ADDR)ptrX, (GM_ADDR)ptrY,
                                                        (GM_ADDR)out, tiling);
#pragma GCC diagnostic pop
}

void LaunchRadiusKernelSimtFloat(void* x, void* y, void* ptrX, void* ptrY, void* out, const RadiusTilingData& tiling,
                                 aclrtStream stream)
{
    LaunchRadiusKernelSimtImpl<float>(x, y, ptrX, ptrY, out, tiling, stream);
}

void LaunchRadiusKernelSimtHalf(void* x, void* y, void* ptrX, void* ptrY, void* out, const RadiusTilingData& tiling,
                                aclrtStream stream)
{
    LaunchRadiusKernelSimtImpl<half>(x, y, ptrX, ptrY, out, tiling, stream);
}

void LaunchRadiusKernelSimtBFloat16(void* x, void* y, void* ptrX, void* ptrY, void* out,
                                    const RadiusTilingData& tiling, aclrtStream stream)
{
    LaunchRadiusKernelSimtImpl<bfloat16_t>(x, y, ptrX, ptrY, out, tiling, stream);
}
