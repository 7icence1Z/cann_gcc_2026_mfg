/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

#include "radius.h"
#include "kernel/radius/radius_kernel.h"
#include "kernel/radius/radius_tiling.h"
#include <acl/acl_base.h>
#include <limits>

torch::Tensor radius(torch::Tensor x, torch::Tensor y, torch::Tensor ptr_x, torch::Tensor ptr_y,
                     double r, int64_t max_num_neighbors, bool ignore_same_index)
{
    TORCH_CHECK(x.dim() == 2, "x must be a 2D Tensor, but got: ", x.dim());
    TORCH_CHECK(y.dim() == 2, "y must be a 2D Tensor, but got: ", y.dim());
    TORCH_CHECK(x.size(1) == y.size(1),
                "x and y must have the same number of coordinates, but got: ",
                x.size(1), " and ", y.size(1));
    TORCH_CHECK(max_num_neighbors > 0, "max_num_neighbors must be positive");
    TORCH_CHECK(x.device() == y.device(), "x and y must be on the same device");
    TORCH_CHECK(x.scalar_type() == y.scalar_type(), "x and y must have the same dtype");
    TORCH_CHECK(x.is_contiguous() && y.is_contiguous(), "x and y must be contiguous");
    // MEMORY-SAFETY: the kernel caches y in a fixed-size register array.
    constexpr int64_t kMaxItemLength = 256;
    TORCH_CHECK(x.size(1) <= kMaxItemLength,
                "x feature dim must be <= ", kMaxItemLength, ", but got: ", x.size(1));

    const uint64_t xSize = static_cast<uint64_t>(x.size(0));
    const uint64_t ySize = static_cast<uint64_t>(y.size(0));
    TORCH_CHECK(xSize <= static_cast<uint64_t>(std::numeric_limits<int32_t>::max()) &&
                ySize <= static_cast<uint64_t>(std::numeric_limits<int32_t>::max()),
                "x and y row counts must fit in int32");
    uint32_t itemLength = x.size(1);
    const int64_t ptrXNumel = (ptr_x.defined() && ptr_x.numel() > 0) ? ptr_x.numel() : 0;
    const int64_t ptrYNumel = (ptr_y.defined() && ptr_y.numel() > 0) ? ptr_y.numel() : 0;
    TORCH_CHECK(ptrXNumel <= std::numeric_limits<uint32_t>::max() &&
                ptrYNumel <= std::numeric_limits<uint32_t>::max(), "batch pointer arrays are too large");
    uint32_t ptrXLen = static_cast<uint32_t>(ptrXNumel);
    uint32_t ptrYLen = static_cast<uint32_t>(ptrYNumel);
    if (ptrXLen > 0 || ptrYLen > 0) {
        TORCH_CHECK(ptrXLen > 0 && ptrYLen > 0, "ptr_x and ptr_y must be provided together");
        TORCH_CHECK(ptrXLen == ptrYLen, "ptr_x and ptr_y must have the same length");
        TORCH_CHECK(ptr_x.scalar_type() == at::ScalarType::Long && ptr_y.scalar_type() == at::ScalarType::Long,
                    "ptr_x and ptr_y must be int64");
        TORCH_CHECK(ptr_x.device() == x.device() && ptr_y.device() == x.device(),
                    "ptr_x and ptr_y must be on the same device as x");
        TORCH_CHECK(ptr_x.is_contiguous() && ptr_y.is_contiguous(), "ptr_x and ptr_y must be contiguous");
    }

    TORCH_CHECK(static_cast<uint64_t>(max_num_neighbors) <= std::numeric_limits<uint32_t>::max() - 3ULL,
                "max_num_neighbors is too large");
    uint32_t maxNum = (uint32_t)max_num_neighbors;
    // Slot width padded to a multiple of 4 int64 (32 bytes) so that every
    // per-y output write is 32-byte aligned and DMA-safe (cache line rule).
    uint32_t effMaxNum = (maxNum + 3) / 4 * 4;
    if (effMaxNum < 4) {
        effMaxNum = 4;
    }
    TORCH_CHECK(ySize == 0 || static_cast<uint64_t>(effMaxNum) <=
                static_cast<uint64_t>(std::numeric_limits<int64_t>::max()) / ySize,
                "radius output size overflows int64");
    uint64_t outDim64 = ySize * static_cast<uint64_t>(effMaxNum);
    int64_t outDim = (int64_t)outDim64;
    // Fixed-slot output. The kernel writes valid indices and -1 for every slot
    // (including empty batch segments), so no host-side fill is needed.
    torch::Tensor out = torch::empty({2, outDim}, x.options().dtype(at::kLong));

    RadiusTilingData tiling;
    tiling.xSize = static_cast<uint32_t>(xSize);
    tiling.ySize = static_cast<uint32_t>(ySize);
    tiling.itemLength = itemLength;
    tiling.max_num_neighbors = maxNum;
    tiling.effMaxNum = effMaxNum;
    tiling.ignore_same_index = ignore_same_index ? 1 : 0;
    tiling.ptrXLen = ptrXLen;
    tiling.ptrYLen = ptrYLen;
    tiling.r = (float)r;

    aclrtStream stream = nullptr;
    aclrtCreateStream(&stream);

    void* ptrXPtr = ptrXLen ? static_cast<void*>(ptr_x.data_ptr<int64_t>()) : nullptr;
    void* ptrYPtr = ptrYLen ? static_cast<void*>(ptr_y.data_ptr<int64_t>()) : nullptr;

    auto scalar_type = x.scalar_type();
    // SIMD+SIMT hybrid kernel is the only radius backend.
    if (scalar_type == at::ScalarType::Float) {
        LaunchRadiusKernelSimtFloat(x.data_ptr(), y.data_ptr(), ptrXPtr, ptrYPtr, out.data_ptr(), tiling, stream);
    } else if (scalar_type == at::ScalarType::Half) {
        LaunchRadiusKernelSimtHalf(static_cast<void*>(x.data_ptr<c10::Half>()),
                                   static_cast<void*>(y.data_ptr<c10::Half>()),
                                   ptrXPtr, ptrYPtr, out.data_ptr(), tiling, stream);
    } else if (scalar_type == at::ScalarType::BFloat16) {
        LaunchRadiusKernelSimtBFloat16(static_cast<void*>(x.data_ptr<c10::BFloat16>()),
                                       static_cast<void*>(y.data_ptr<c10::BFloat16>()),
                                       ptrXPtr, ptrYPtr, out.data_ptr(), tiling, stream);
    } else {
        TORCH_CHECK(false, "radius only supports float32, float16, and bfloat16 types");
    }

    // Force the kernel to complete before the compress reads `out`.
    const aclError syncStatus = aclrtSynchronizeStream(stream);
    TORCH_CHECK(syncStatus == ACL_SUCCESS,
                "radius kernel synchronization failed with acl error ", syncStatus);
    aclrtDestroyStream(stream);

    // Drop invalid (-1) slots and return a compact [2, E] LongTensor.
    auto edge = out.index({at::indexing::Slice(0, 2), at::indexing::Slice()});
    auto valid = edge[0].ne(-1);
    auto idx = torch::nonzero(valid).squeeze(1);
    return edge.index_select(1, idx);
}
