/*!
 * \file batch_norm3_d_tiling_data.h
 * \brief tiling data struct
 */

#ifndef _BATCHNORM3D_TILING_DATA_H_
#define _BATCHNORM3D_TILING_DATA_H_

/*
 * 公共契约：本结构被 op_host tiling、kernel、op_host UT、kernel UT 四方共享，
 * 任何字段改动必须同步更新四个使用方（含 UT 的 expectTilingData 期望串）。
 * 要求：POD、8B 对齐、host 侧所有字段显式赋值（保证 UT dump 确定）、总大小 << 4096B。
 */
struct BatchNorm3DTilingData {
    int64_t n = 0;              // N
    int64_t c = 0;              // C（通道数）
    int64_t d = 0;              // D
    int64_t h = 0;              // H
    int64_t w = 0;              // W
    int64_t dhw = 0;            // D*H*W，通道内连续块长度
    int64_t nStride = 0;        // C*DHW，同通道跨 n 的元素步长（备用）
    int64_t s = 0;              // N*DHW，归约长度（有偏方差分母）
    int64_t ubFactor = 1;       // 单次 GM<->UB 搬运元素数（已 clamp 到 [1, DHW]，64 元素对齐）
    int64_t channelsPerCore = 1; // ceil(C / blockDim)
    int64_t blockDim = 1;       // 实际参与核数 = min(AIV 核数, C)
    float   eps = 1e-5f;        // epsilon（host 缺省兜底 1e-5）
    float   pad = 0.0f;         // 4B padding，保持 8B 对齐
};
#endif
