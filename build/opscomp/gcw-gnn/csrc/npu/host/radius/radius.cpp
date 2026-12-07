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
#include <cmath>
#include <torch/library.h>
#include <acl/acl_base.h>
#include "kernel/radius/radius_tiling.h"
#include "kernel/radius/radius_kernel.h"

namespace {

// 校验 batch 划分指针：1D int64、首元素 0、尾元素 num、单调不减（batch 须 sorted）。
void CheckPtr(const c10::optional<torch::Tensor>& ptr, int64_t num, const char* name)
{
    if (!ptr.has_value()) {
        return;
    }
    const torch::Tensor& p = ptr.value();
    TORCH_CHECK(p.dim() == 1, "radius: ", name, " must be 1D");
    TORCH_CHECK(p.scalar_type() == at::ScalarType::Long, "radius: ", name, " must be int64");
    TORCH_CHECK(p.numel() >= 2, "radius: ", name,
                " must have at least 2 elements (a partition needs a start and an end)");
    TORCH_CHECK(p[0].item<int64_t>() == 0, "radius: ", name, " must start with 0");
    TORCH_CHECK(p[p.numel() - 1].item<int64_t>() == num, "radius: ", name,
                " must end with the number of points");
    TORCH_CHECK((p.narrow(0, 1, p.numel() - 1) >= p.narrow(0, 0, p.numel() - 1)).all().item<bool>(),
                "radius: ", name, " must be sorted");
}

// Tier2 均匀网格决策与索引构建（全部使用 torch 算子，跨 stream 需在 CellOffset 核前同步）。
// 返回是否启用网格；启用时填充 tiling 网格字段并生成 keySorted/perm/cellOffsets 三个索引张量。
bool SetupGrid(torch::Tensor x, const torch::Tensor& ptrX, double r, int64_t numExamples,
               RadiusTilingData& tiling, torch::Tensor& keySorted, torch::Tensor& perm,
               torch::Tensor& cellOffsets)
{
    constexpr int64_t kGridMinPoints = 4096;    // 点数下限（小输入走 Tier1，保证官方用例确定性）
    constexpr int64_t kMaxTotalCells = 1 << 20; // 每 batch 网格 cell 数上限
    constexpr int64_t kMaxKeySpace = 1LL << 31; // key/offsets 索引空间上限
    const int64_t dim = x.size(1);
    const int64_t n = x.size(0);
    if (dim > 3 || n < kGridMinPoints) {
        return false;
    }

    // 统一在 fp32 上计算网格参数与索引（fp16/bf16 输入先转 fp32，保证与核内 cell 计算一致）
    torch::Tensor xf = (x.scalar_type() == at::ScalarType::Float) ? x : x.to(torch::kFloat);

    // 网格原点与各维 cell 数（cell 边长 = r；+2 安全余量容忍浮点舍入）
    torch::Tensor xMinT = torch::amin(xf, 0);
    torch::Tensor xMaxT = torch::amax(xf, 0);
    auto xMinCpu = xMinT.cpu();
    auto xMaxCpu = xMaxT.cpu();
    float gridMin[3] = {0.0f, 0.0f, 0.0f};
    int64_t gridExtents[3] = {1, 1, 1};
    int64_t gridStride[3] = {1, 1, 1};
    int64_t totalCells = 1;
    for (int64_t d = 0; d < dim; d++) {
        const float mn = xMinCpu[d].item<float>();
        const float mx = xMaxCpu[d].item<float>();
        int64_t nc = static_cast<int64_t>(std::floor((mx - mn) / r)) + 2;
        if (nc < 1) {
            nc = 1;
        }
        if (nc > 2048) {
            return false;  // 坐标跨度异常，回退 Tier1
        }
        gridMin[d] = mn;
        gridExtents[d] = nc;
        gridStride[d] = (d == 0) ? 1 : gridStride[d - 1] * gridExtents[d - 1];
        totalCells *= nc;
    }
    if (totalCells > kMaxTotalCells || numExamples * totalCells > kMaxKeySpace) {
        return false;
    }
    for (int64_t d = dim; d < 3; d++) {
        gridStride[d] = (d == 0) ? 1 : gridStride[d - 1] * gridExtents[d - 1];
    }

    tiling.useGrid = 1;
    tiling.gridDim = static_cast<uint32_t>(dim);
    tiling.totalCells = totalCells;
    tiling.invCellSize = 1.0f / static_cast<float>(r);
    for (int64_t d = 0; d < 3; d++) {
        tiling.gridMin[d] = gridMin[d];
        tiling.gridExtents[d] = gridExtents[d];
        tiling.gridStride[d] = gridStride[d];
    }

    // key = batch * totalCells + cellId（按 batch 分组，cell 内稳定序由 argsort 确定）
    torch::Tensor gridMinDev = torch::tensor(std::vector<float>(gridMin, gridMin + dim),
                                             x.options().dtype(torch::kFloat));
    torch::Tensor strideDev = torch::tensor(std::vector<int64_t>(gridStride, gridStride + dim),
                                            x.options().dtype(torch::kLong));
    torch::Tensor extentsDev = torch::tensor(std::vector<int64_t>(gridExtents, gridExtents + dim),
                                             x.options().dtype(torch::kLong));
    torch::Tensor rel = (xf - gridMinDev.unsqueeze(0)) * tiling.invCellSize;
    torch::Tensor cellIdxAll = rel.clamp_min(0).to(torch::kLong);
    cellIdxAll = cellIdxAll.clamp_max(extentsDev.unsqueeze(0) - 1);
    torch::Tensor cellId = (cellIdxAll * strideDev.unsqueeze(0)).sum(-1);
    torch::Tensor arangeN = torch::arange(n, x.options().dtype(torch::kLong));
    // right=true 再减 1：batchPerX[j] = b  ⟺  ptrX[b] <= j < ptrX[b+1]
    torch::Tensor batchPerX = torch::bucketize(arangeN, ptrX, true) - 1;
    torch::Tensor key = batchPerX * totalCells + cellId;
    perm = torch::argsort(key);
    keySorted = key.index_select(0, perm);
    cellOffsets = torch::full({numExamples * totalCells}, -1, x.options().dtype(torch::kLong));
    // 强制等待 torch 侧索引计算完成，供自定义 stream 上的 CellOffset/搜索核读取
    (void)keySorted[0].item<int64_t>();
    return true;
}

}  // namespace

torch::Tensor radius_npu(torch::Tensor x, torch::Tensor y,
                         c10::optional<torch::Tensor> ptr_x,
                         c10::optional<torch::Tensor> ptr_y,
                         double r, int64_t max_num_neighbors,
                         int64_t num_workers, bool ignore_same_index)
{
    (void)num_workers;  // NPU 上忽略 num_workers（与参考 GPU 行为一致）

    // ---- 参数校验 ----
    TORCH_CHECK(x.device().type() == c10::DeviceType::PrivateUse1,
                "radius: x must be on NPU device");
    TORCH_CHECK(y.device().type() == c10::DeviceType::PrivateUse1,
                "radius: y must be on NPU device");
    TORCH_CHECK(x.is_contiguous() && y.is_contiguous(),
                "radius: x and y must be contiguous");
    TORCH_CHECK(x.dim() == 2 && y.dim() == 2, "radius: x and y must be 2D");
    TORCH_CHECK(x.size(1) == y.size(1),
                "radius: x and y must have the same feature dimension");
    TORCH_CHECK(r > 0, "radius: r must be positive");
    TORCH_CHECK(max_num_neighbors >= 1, "radius: max_num_neighbors must be >= 1");

    auto scalar_type = x.scalar_type();
    TORCH_CHECK(scalar_type == at::ScalarType::Float ||
                    scalar_type == at::ScalarType::Half ||
                    scalar_type == at::ScalarType::BFloat16,
                "radius: only float16/bfloat16/float32 are supported on NPU; "
                "float64 should be handled by the Python layer CPU fallback");

    if (ptr_x.has_value() != ptr_y.has_value()) {
        TORCH_CHECK(false, "radius: ptr_x and ptr_y must be provided together");
    }
    if (ptr_x.has_value()) {
        TORCH_CHECK(ptr_x->numel() == ptr_y->numel(),
                    "radius: ptr_x and ptr_y must have the same length");
        CheckPtr(ptr_x, x.size(0), "ptr_x");
        CheckPtr(ptr_y, y.size(0), "ptr_y");
    }

    // ---- 空输入早退（Python 层已处理，此处兜底）----
    if (x.numel() == 0 || y.numel() == 0) {
        return torch::empty({2, 0}, x.options().dtype(torch::kLong));
    }

    // ---- ptr 归一化（None 表示单 example：ptr = [0, N]）----
    torch::Tensor ptrX;
    torch::Tensor ptrY;
    int64_t numExamples = 1;
    if (ptr_x.has_value()) {
        ptrX = ptr_x.value();
        ptrY = ptr_y.value();
        numExamples = ptrX.numel() - 1;
    } else {
        ptrX = torch::tensor({static_cast<int64_t>(0), x.size(0)}).to(x.device(), torch::kLong);
        ptrY = torch::tensor({static_cast<int64_t>(0), y.size(0)}).to(x.device(), torch::kLong);
    }

    // ---- tiling ----
    RadiusTilingData tiling;
    tiling.numX = static_cast<uint32_t>(x.size(0));
    tiling.numY = static_cast<uint32_t>(y.size(0));
    tiling.dim = static_cast<uint32_t>(x.size(1));
    tiling.numExamples = static_cast<uint32_t>(numExamples);
    tiling.radiusSquared = static_cast<float>(r * r);
    tiling.maxNumNeighbors = static_cast<uint32_t>(max_num_neighbors);
    tiling.ignoreSameIndex = ignore_same_index ? 1 : 0;
    // 默认确定性截断（命中达上限即停止扫描，与官方用例及当前参考实现一致）；
    // 任务书要求的"超限随机采样"语义由 useReservoir=1 启用（非确定性，集合等价验收）。
    tiling.useReservoir = 0;
    tiling.useGrid = 0;
    tiling.seed = 0;
    tiling.gridDim = 0;
    tiling.totalCells = 0;
    tiling.invCellSize = 0.0f;
    for (int d = 0; d < 3; d++) {
        tiling.gridMin[d] = 0.0f;
        tiling.gridExtents[d] = 1;
        tiling.gridStride[d] = 1;
    }

    // ---- 中间缓冲 ----
    torch::Tensor counts = torch::empty({tiling.numY}, x.options().dtype(torch::kLong));
    torch::Tensor candCol =
        torch::empty({static_cast<int64_t>(tiling.numY) * max_num_neighbors},
                     x.options().dtype(torch::kLong));

    aclrtStream stream = nullptr;
    const aclError streamErr = aclrtCreateStream(&stream);
    TORCH_CHECK(streamErr == ACL_SUCCESS,
                "radius: failed to create NPU stream, error code ", streamErr);

    // ---- Tier2 网格索引构建（仅大输入且 F<=3 时启用，其余走 Tier1）----
    torch::Tensor keySorted;
    torch::Tensor perm;
    torch::Tensor cellOffsets;
    const bool useGrid = SetupGrid(x, ptrX, r, numExamples, tiling, keySorted, perm, cellOffsets);
    if (useGrid) {
        LaunchRadiusCellOffsetKernel(keySorted.data_ptr<int64_t>(),
                                     cellOffsets.data_ptr<int64_t>(), tiling, stream);
    }
    int64_t* keySortedPtr = useGrid ? keySorted.data_ptr<int64_t>() : nullptr;
    int64_t* permPtr = useGrid ? perm.data_ptr<int64_t>() : nullptr;
    int64_t* cellOffsetsPtr = useGrid ? cellOffsets.data_ptr<int64_t>() : nullptr;

    // ---- 搜索核（SIMT，Tier1 暴力 / Tier2 网格由 tiling.useGrid 决定）----
    if (scalar_type == at::ScalarType::Float) {
        LaunchRadiusKernel(x.data_ptr<float>(), y.data_ptr<float>(),
                           ptrX.data_ptr<int64_t>(), ptrY.data_ptr<int64_t>(),
                           candCol.data_ptr<int64_t>(), counts.data_ptr<int64_t>(),
                           keySortedPtr, permPtr, cellOffsetsPtr, tiling, stream);
    } else if (scalar_type == at::ScalarType::Half) {
        LaunchRadiusKernelHalf(reinterpret_cast<uint16_t*>(x.data_ptr<c10::Half>()),
                               reinterpret_cast<uint16_t*>(y.data_ptr<c10::Half>()),
                               ptrX.data_ptr<int64_t>(), ptrY.data_ptr<int64_t>(),
                               candCol.data_ptr<int64_t>(), counts.data_ptr<int64_t>(),
                               keySortedPtr, permPtr, cellOffsetsPtr, tiling, stream);
    } else {
        LaunchRadiusKernelBf16(reinterpret_cast<uint16_t*>(x.data_ptr<c10::BFloat16>()),
                               reinterpret_cast<uint16_t*>(y.data_ptr<c10::BFloat16>()),
                               ptrX.data_ptr<int64_t>(), ptrY.data_ptr<int64_t>(),
                               candCol.data_ptr<int64_t>(), counts.data_ptr<int64_t>(),
                               keySortedPtr, permPtr, cellOffsetsPtr, tiling, stream);
    }
    // 搜索核完成后才允许 torch 侧前缀和读取 counts（跨 stream 同步）
    aclrtSynchronizeStream(stream);

    // ---- 前缀和（torch_npu cumsum）+ 压缩 scatter ----
    torch::Tensor cumsum = torch::cumsum(counts, 0);
    const int64_t totalEdges = cumsum[-1].item<int64_t>();

    torch::Tensor edgeIndex;
    if (totalEdges == 0) {
        edgeIndex = torch::empty({2, 0}, x.options().dtype(torch::kLong));
    } else {
        torch::Tensor offsets = torch::sub(cumsum, counts);  // 排他前缀和
        edgeIndex = torch::empty({2, totalEdges}, x.options().dtype(torch::kLong));
        LaunchRadiusCompactKernel(counts.data_ptr<int64_t>(), offsets.data_ptr<int64_t>(),
                                  candCol.data_ptr<int64_t>(),
                                  edgeIndex.data_ptr<int64_t>(),
                                  edgeIndex.data_ptr<int64_t>() + totalEdges,
                                  tiling, stream);
        aclrtSynchronizeStream(stream);
    }

    aclrtDestroyStream(stream);
    return edgeIndex;
}

// 注册与 torch_cluster 参考实现完全一致的算子 schema，实现 NPU（PrivateUse1）零侵入替换：
// Python 层调用 torch.ops.torch_cluster.radius 时，NPU tensor 自动分发到 radius_npu。
TORCH_LIBRARY(torch_cluster, m) {
    m.def("radius(Tensor x, Tensor y, Tensor? ptr_x, Tensor? ptr_y, float r,"
          " int max_num_neighbors, int num_workers, bool ignore_same_index) -> Tensor");
}

TORCH_LIBRARY_IMPL(torch_cluster, PrivateUse1, m) {
    m.impl("radius", radius_npu);
}
