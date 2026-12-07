// Tiling结构体定义的头文件
#pragma once

#include <cstdint>

// ===== [v435 · 本包唯一变量] host 编译期常量表经 tiling 尾部发布给 device =====
//   RADIUS_TABLE_GM_OFFSET : 表在 tiling blob 里的字节偏移（48 B 标量前缀之后、64 B 处起步，
//                            保证 64 B 对齐 ⇒ 核内 DataCopy 的 GM 基址天然 32 B 对齐）
//   RADIUS_TABLE_PRESENT   : qblk 的 bit31，"表已发布"标记（qblk 实际取 0/2/4/8 ⇒ bit31 恒 0，无碰撞）
constexpr uint32_t RADIUS_TABLE_GM_OFFSET = 64u;
constexpr uint32_t RADIUS_TABLE_PRESENT = 0x80000000u;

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
};
// [v435] 标量 ABI 仍是 48 B：表走 tiling blob 的尾部，不改结构体布局。
static_assert(sizeof(RadiusTilingData) == 48, "header ABI");
