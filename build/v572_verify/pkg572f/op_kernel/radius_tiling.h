// ---------------------------------------------------------------------------
// v572-scratch-floor : radius tiling 结构体 + UB 规划（host / kernel 共用一份算式）
//
// 设计要点：tiling 只放 9 个标量字段（36 B）。tiling 块越小，GET_TILING_DATA
// 那次 GM->UB 搬运越便宜（PORTAL_STATE §E：ENTRY 相对 HOLLOW 要 +0.58/+2.00 µs，
// 与 tiling 块大小正相关）。这里不塞任何每核/每块的数组。
// ---------------------------------------------------------------------------
#pragma once

#include <cstdint>

// [v572verify 对拍副本补丁 #2 —— 编译层，非语义]
// 原包把 `Align32` 写成裸 `inline`，而内核 `AllocBuffer` 直接调它 ⇒ 设备编译不认这个
// 非 `__aicore__` 函数、不内联，LINKRELOCATE 报 `undefined symbol: radius_plan::Align32(unsigned int)`。
// 下面这条守卫只保证「host 编译（op_host/radius.cpp 不引 kernel_operator.h）也能过」：
// 设备 TU 里 `kernel_operator.h` 先定义好 `__aicore__`（=[aicore]），守卫是 no-op。
#ifndef __aicore__
#define __aicore__
#endif

namespace radius_plan {

// 反交错粒度：一次 Gather 的点数，也是字节偏移表长度（表 64 项，与 n 无关）
constexpr uint32_t kCh   = 64u;
// 一次 GM->UB DMA 的点数（256 点 = 3 KB/维，减少 MTE2<->V 屏障次数）
constexpr uint32_t kTg   = 256u;
// 一次 Compare 的点数（位压缩掩码 1024 bit = 128 B）
constexpr uint32_t kSg   = 1024u;
// 查询分块：y 缓存与命中计数器数组的上限
constexpr uint32_t kQBlk = 512u;
// 给框架（tiling 暂存 / 对齐）留白
constexpr uint32_t kReserveBytes = 24u * 1024u;
// A2 单核 UB 硬上限（GetCoreMemSize 若给出更大值，按此封顶）
constexpr uint32_t kUbSoftCap    = 192u * 1024u;

__aicore__ inline uint32_t Align32(uint32_t v) { return (v + 31u) & ~31u; }

// 一次 UB 占用（字节）。cp = 缓存的 x 点数（每维），qcap = 本核查询数上限。
inline uint32_t TotalBytes(uint32_t cp, uint32_t dd, uint32_t qcap) {
    uint32_t b = 0;
    b += Align32(cp * dd * 4u);        // SoA 缓存：dd 个平面，每面 cp 个 fp32
    b += Align32(kSg * 4u);            // 末块对齐读余量（= 一个 sg 平面）
    b += Align32(kTg * dd * 4u);       // 原始（含 dtype）chunk
    b += Align32(kTg * dd * 4u);       // fp32 chunk（fp16 时 Cast 的落点）
    b += Align32(kSg * 4u);            // d2
    b += Align32(kSg * 4u);            // t2
    b += Align32(kSg / 8u + 64u);      // 位压缩掩码
    b += Align32(64u * 4u);            // 字节偏移表
    b += Align32(qcap * 4u);           // 命中计数器
    b += Align32(qcap * dd * 4u);      // y（原始 dtype）
    b += Align32(qcap * dd * 4u);      // y（fp32）
    return b;
}

// 由 UB 预算反推「一次能缓存多少点 x」。返回值至少 64，最多 n。
inline uint32_t PickCp(uint32_t n, uint32_t dd, uint64_t ubSize, uint32_t qcap) {
    uint32_t budget = (ubSize < static_cast<uint64_t>(kUbSoftCap))
                          ? static_cast<uint32_t>(ubSize)
                          : kUbSoftCap;
    if (budget > kReserveBytes + 64u * 1024u) {
        budget -= kReserveBytes;
    } else if (budget > 96u * 1024u) {
        budget = 64u * 1024u;
    }
    const uint32_t fixed = TotalBytes(0u, dd, qcap);
    uint32_t room = (budget > fixed) ? (budget - fixed) : 0u;
    uint32_t cp = room / (dd * 4u);
    cp = (cp / kCh) * kCh;          // 64 对齐，Gather 粒度整除
    if (cp < kCh) cp = kCh;
    if (n != 0u && cp > n) cp = n;
    if (cp == 0u) cp = kCh;
    return cp;
}

}  // namespace radius_plan

struct RadiusTilingData {
    uint32_t n;    // x 点数
    uint32_t m;    // y 点数（查询数）
    uint32_t k;    // max_num_neighbors
    uint32_t dd;   // 坐标维数 2/3
    uint32_t bx;   // x 批数（ptr_x 长度 - 1）
    uint32_t by;   // y 批数（ptr_y 长度 - 1）
    uint32_t ign;  // ignore_same_index（1 = 剔除 j == i）
    uint32_t cp;   // 一次缓存的 x 点数
    float    r2;   // r * r（float32 乘，与 golden 同域）
};
