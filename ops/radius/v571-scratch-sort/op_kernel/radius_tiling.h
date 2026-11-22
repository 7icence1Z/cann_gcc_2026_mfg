/*!
 * \file radius_tiling.h
 * \brief v571-scratch-sort 自写实现：host 与 kernel 共享的 tiling 结构体
 *
 * 前缀 10 个字段沿用本仓 ABI（n,m,d,k,bx,by,isFp16,ignoreSame,r2,r），
 * 之后**只追加**本包自己的两个旋钮（gcap / chunk）。字段顺序即 ABI，改顺序必须双端同步。
 */
#ifndef RADIUS_TILING_H_V571
#define RADIUS_TILING_H_V571

#include <cstdint>

struct RadiusTilingData {
    // ---- 沿用前缀（勿动顺序） ----
    uint32_t n;           // 点总数
    uint32_t m;           // 查询数
    uint32_t d;           // 维度 2/3
    uint32_t k;           // max_num_neighbors
    uint32_t bx;          // ptr_x 批数 = Rx-1
    uint32_t by;          // ptr_y 批数 = Ry-1
    uint32_t isFp16;      // 1 = x/y 为 fp16
    uint32_t ignoreSame;  // 1 = 剔除 j == i
    float r2;             // r*r
    float r;              // r
    // ---- v571 追加 ----
    uint32_t gcap;        // 查询块宽 G（同一份 x 块被 G 条查询共用；seg 形状恒 1）
    uint32_t chunk;       // 点块宽 L（64 的倍数）
    uint32_t rsv0;        // 预留，置 0
    uint32_t rsv1;        // 预留，置 0
};

#endif
