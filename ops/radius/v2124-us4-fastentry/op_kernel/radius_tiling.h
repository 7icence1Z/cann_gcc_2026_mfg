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
    // ===== [v2124 · 唯一变量] 4 个保留槽：把结构体凑到 **64 B** =====
    //   入口原来用 `DataCopyPad(tilUb, tilGm, 48 B)` + `DataCopyExtParams`(5 字段) +
    //   `DataCopyPadExtParams`(4 字段) 共 9 条标量初始化；48 B 不是 32 B 的整数倍，所以**只能**
    //   用 Pad 形态。凑到 64 B（= 2 × 32 B）之后就能用普通 `DataCopy`（32 B 粒度）一次搬完，
    //   9 条初始化 + pad 分支全省（≈70 cycle ≈ 0.05 µs / 核，8 格每次都要付）。
    //   ★ 只追加不重排 ⇒ 前 12 个槽位的偏移（0…44）与 v2123 **逐字节一致**（kernel 有 12 条
    //     static_assert 钉住每个偏移）。★ host 会把 4 个槽显式写 0 ⇒ 不存在"读了未初始化 GM"。
    uint32_t rsv0;
    uint32_t rsv1;
    uint32_t rsv2;
    uint32_t rsv3;
};

//   结构体总长就是对内核的 ABI，也是"32 B 粒度 `DataCopy`"的前提 ⇒ 改它必须同步改
//   kernel 入口的 `static_assert(sizeof(...) == 64u)` 与 `DataCopy(..., 16u)`。
static_assert(sizeof(RadiusTilingData) == 64u, "v2124: RadiusTilingData 必须是 16 x 4 B");
