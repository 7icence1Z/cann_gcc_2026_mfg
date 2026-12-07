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
#include <torch/extension.h>

// radius 算子 NPU（PrivateUse1）入口，与 torch.ops.torch_cluster.radius 的
// schema 保持一致：x/y 为 [N,F]/[M,F]，ptr_x/ptr_y 为 batch 划分指针（可为空）。
torch::Tensor radius_npu(torch::Tensor x, torch::Tensor y,
                         c10::optional<torch::Tensor> ptr_x,
                         c10::optional<torch::Tensor> ptr_y,
                         double r, int64_t max_num_neighbors,
                         int64_t num_workers, bool ignore_same_index);
