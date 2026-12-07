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
    // [v319] 计时尺子权重：host 按 shape 门控算出 2^bit 之和（0 = 不烧时间）。
    //   放在末尾 = 只追加不重排，ABI 与 v318 的前缀逐字节一致。
    uint32_t spin;
    // [v325] 查询分块（一次读点、QB 条查询复用的倒置扫描）：
    //   0 = 保持 v324 的逐查询扫描；1/2/4/8 = 每条点服务多少条查询。
    //   只对 !seg（单批）路径生效，且**只改读侧复用与循环次序**，不改每查询的 j 升序
    //   ⇒ 输出与 v324 逐字节相同（本地 A/B 已证）。
    uint32_t qblk;

    // ===== [v2596-us4fast · P1] 薄路径逐核预判表（offset 48 / 52 / 56）=====
    //   kernel 侧只用 **2 次 8 B GM 标量读**（`thinMetaLo/Hi` + 本核 `thinRec[bid]`）取齐
    //   `RadiusSmallDirect` 需要的全部标量，取代父包的 6 次 8 B（= 12 槽位）读 + 2 次 32 位除法
    //   + 入口 ~10 条标量分支。定价见 NOTES.md §2（73 cycle/次 GM 标量读，OPLAW §2）。
    //
    //   ★ 与 slot 6/7 **同位兼容**（这是"零退化"的唯一机关）：
    //     `thinMetaLo/Hi` 在**没有预判表**时被 host 写成 `isFp16` / `ignoreSame` 的逐字副本，
    //     而 `isFp16 ∈ {0,1}` ⇒ 其 bit31 恒 0 ⇒ kernel 用 bit31 当"有表"标志必不误判。
    //     于是"无表"的发射可以让这 8 B **顶替** 父包 offset 24 的那一次读 ⇒ 读的**条数**一字不增。
    //
    //   ★ 有表时的 `thinMetaLo` 位域（低 32 位）：
    //       bit  0..11  : n（<= 2048）
    //       bit 12..18  : k（1..64）
    //       bit 19..25  : blockDim（1..64，= 判题时 GetBlockNum()）
    //       bit 26      : ignoreSame
    //       bit 27..28  : d - 2（0 = D2，1 = D3）
    //       bit 31      : 1 = 本发射有预判表
    //     `thinMetaHi` = `r2` 的 float 位型（小端：offset 52..55 是它的高 32 位，见 kernel 注释）。
    //
    //   ★ `thinRec[i]`（每核一条 8 B）：
    //       bit  0..15  : q0     bit 16..31 : q1
    //       bit 32..47  : ze = m*k           bit 48..49 : code
    //     code: 0 = 本核零槽（直接 return，与 `Process()` 的 `q0 >= q1` 同义）
    //           1 = 本核跑 `RadiusSmallDirect`（host 已按它自己的入口闸逐条判过）
    //           3 = 无效（本核走厚路径 = 父包行为，逐字节不变）
    uint32_t thinMetaLo;
    uint32_t thinMetaHi;
    uint64_t thinRec[64];
};
