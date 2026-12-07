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

// radius 算子 tiling 参数（host 计算、kernel 使用，两侧共用同一头文件保持一致）。
// SIMT 采用"每查询点一线程"映射（同 CUDA 参考），无需 UB tile 类参数。
struct RadiusTilingData {
    uint32_t numX;             // N：x 点数
    uint32_t numY;             // M：查询点数
    uint32_t dim;              // F：特征维度
    uint32_t numExamples;      // B：batch 段数（ptr 段数 - 1）
    float    radiusSquared;    // r²（fp32）
    uint32_t maxNumNeighbors;  // 每查询点最大邻居数
    uint32_t ignoreSameIndex;  // 0/1：跳过 j == i 点对
    uint32_t useReservoir;     // 0：确定性截断（命中达上限即停止扫描）；1：蓄水池随机采样
    uint32_t useGrid;          // 0：Tier1 暴力；1：Tier2 均匀网格加速
    uint32_t seed;             // PRNG 种子（useReservoir=1 时有效，固定 seed 可复现）
    // ---- Tier2 均匀网格参数（useGrid=1 时有效）----
    uint32_t gridDim;          // 实际网格维度 min(F, 3)
    int64_t  totalCells;       // 每 batch 网格 cell 总数
    float    invCellSize;      // 1/r（cell 边长 = r）
    float    gridMin[3];       // 各维坐标最小值（网格原点）
    int64_t  gridExtents[3];   // 各维 cell 数
    int64_t  gridStride[3];    // 各维线性编码 stride（row-major）
};
