/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

#pragma once
#include <acl/acl.h>
#include "radius_tiling.h"

// SIMT 搜索核 launch 入口（按 dtype 分派，host 侧无需感知 AscendC 类型）。
// key_sorted/perm/cell_offsets 为 Tier2 网格索引（useGrid=1 时使用，否则传 nullptr）。
void LaunchRadiusKernel(float* x, float* y, int64_t* ptr_x, int64_t* ptr_y,
                        int64_t* cand_col, int64_t* counts,
                        int64_t* key_sorted, int64_t* perm, int64_t* cell_offsets,
                        const RadiusTilingData& tiling, aclrtStream stream);

// fp16/bf16 以 uint16_t 存储类型传入（host 侧由 c10::Half/BFloat16 data_ptr 转换）。
void LaunchRadiusKernelHalf(uint16_t* x, uint16_t* y, int64_t* ptr_x, int64_t* ptr_y,
                            int64_t* cand_col, int64_t* counts,
                            int64_t* key_sorted, int64_t* perm, int64_t* cell_offsets,
                            const RadiusTilingData& tiling, aclrtStream stream);
void LaunchRadiusKernelBf16(uint16_t* x, uint16_t* y, int64_t* ptr_x, int64_t* ptr_y,
                            int64_t* cand_col, int64_t* counts,
                            int64_t* key_sorted, int64_t* perm, int64_t* cell_offsets,
                            const RadiusTilingData& tiling, aclrtStream stream);

// Tier2 网格构建：cell_offsets 预置 -1，本核将每个 (batch, cell) 组内首元素位置写入。
void LaunchRadiusCellOffsetKernel(int64_t* key_sorted, int64_t* cell_offsets,
                                  const RadiusTilingData& tiling, aclrtStream stream);

// 压缩核：按 counts/offsets 将候选邻居（cand_col）scatter 到 edge_index[2, E]。
void LaunchRadiusCompactKernel(int64_t* counts, int64_t* offsets,
                               int64_t* cand_col, int64_t* edge_row, int64_t* edge_col,
                               const RadiusTilingData& tiling, aclrtStream stream);
