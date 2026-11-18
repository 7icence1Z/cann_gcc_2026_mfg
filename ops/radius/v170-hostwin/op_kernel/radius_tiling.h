// [v170-hostwin] tiling 结构体 —— host 与 kernel 之间**唯一**的标量通道。
//
// 这个结构体的字节布局就是 host→kernel 的 ABI：两端编译的是同一份文件，
// 所以只允许"在末尾追加字段"，不允许插入/重排/改类型（否则 host 写进去的
// 和 kernel 读出来的会错位，而且错得很安静）。
#pragma once

#include <cstdint>

struct RadiusTilingData {
    uint32_t n;          // x 的点数
    uint32_t m;          // y 的查询数
    uint32_t d;          // 坐标维度（2 或 3）
    uint32_t k;          // max_num_neighbors：每条查询的定长槽位数
    uint32_t bx;         // x 的批数（len(ptr_x) - 1）
    uint32_t by;         // y 的批数（len(ptr_y) - 1）
    uint32_t isFp16;     // 1 = 输入为 float16，0 = float32
    uint32_t ignoreSame; // 1 = 剔除同批内下标相同的配对
    float r2;            // r*r（host 侧已按 r > 0 归零，见 op_host/radius.cpp）
    float r;             // 原始 r（仅留档，kernel 不读）
    // ------------------------------------------------------------------
    // [v170-hostwin] 窗策略 id：**host 算好、kernel 只执行**。
    //   host 侧一定把它写满（不读 device 数据，只吃 shape 与 attrs）；
    //   kernel 侧对 [0,2] 之外的值一律按 0 处理。
    //   字段追加在末尾：前 40 B 的布局与基线包逐字节相同，老字段的偏移全部不变。
    //   uint32_t 紧跟两个 float 之后落在 40 B 处，天然 4 B 对齐、没有 padding。
    uint32_t winMode;    // 0 = 按批选窗 + 无主批空窗（等价语义）
                         // 1 = 无主批沿用最后一个 x 批的后缀窗（实验档，默认关）
                         // 2 = 整段窗且核内不带批机器（bx <= 1 时的默认，输出与 0 逐位相同）
};
