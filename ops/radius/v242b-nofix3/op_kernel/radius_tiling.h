// Tiling结构体定义的头文件
#pragma once

#include <cstdint>

// [v01] 只放 host → kernel 的标量参数。
//   ★ 不要在这里放任何"按 shape 推导出的指针/偏移"，kernel 直接读输入的 ptr_x/ptr_y。
//   ★ 结构体布局就是对 kernel 的 ABI：加字段一律追加在末尾，且 host 与 kernel 必须同一份。
struct RadiusTilingData {
    uint32_t n;         // x 的点数
    uint32_t m;         // y 的查询数
    uint32_t d;         // 坐标维度，2 或 3
    uint32_t k;         // max_num_neighbors（每查询槽位数）
    uint32_t bx;        // x 的 batch 数（Rx - 1）
    uint32_t by;        // y 的 batch 数（Ry - 1）
    uint32_t isFp16;    // 1 = x/y 为 float16，0 = float32
    uint32_t ignoreSame;// 1 = 剔除 x 全局序号 == 查询全局序号 的配对
    float r2;           // r * r（float32）
    float r;            // 原始 r（r <= 0 时整段 -1，见题面维度约束）
    // [v241] 输入 dtype 三态：0 = float32, 1 = float16, 2 = bfloat16。
    //   ★ 追加在末尾（isFp16 保留不动 ⇒ 旧 host / 旧本地驱动的布局与语义逐位不变）。
    //   ★ dt == 1 ⇔ isFp16 == 1（host 侧两行同源）；kernel 只按 dt 分派解码路径。
    uint32_t dt;
};
