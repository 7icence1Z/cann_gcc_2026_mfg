// =====================================================================
// repro_wholereducemax.cpp —— WholeReduceMax 落点复现（只用 g++ 与本目录的 vec_shim2.h）
//
// 目的：把"dstRepStride=1 ⇒ 值落在 gg[2*r]、索引落在 gg[2*r+1]"这件事**跑出来看**，
//       并且同时打印"旧桩 8*r 会读到什么"，用于解释 refs/radius-research/README.md:7-15
//       那张表（旧桩 0/645 一致、按文档落点 164/645 不一致）。
//
// 编译 / 运行（Windows, MinGW g++ 15.2.0）：
//   g++ -O2 -std=c++17 -o build/research/veckernel/repro_wholereducemax.exe \
//       build/research/veckernel/repro_wholereducemax.cpp
//   ./build/research/veckernel/repro_wholereducemax.exe
//
// 输出三块：
//   [A] 指定的那一组参数：rep=8, mask=64 全选, dstRepStride=1, srcBlkStride=1, srcRepStride=1
//       打印写入后 gg[0..19]（值 + 原始位型）
//   [B] 物理上正确的 src 排布（srcRepStride=8，每次 repeat 吃独立 64 个 float），
//       并且**只在第 3 组（r=3）的 lane 7 注入一个尖峰**
//       ⇒ 新落点应读到 gg[6]=尖峰、gg[7]=位型(7)；旧落点读 gg[24]、gg[25]（全未写）
//   [C] 用旧桩的 8*r 落点去"跑同一份数据"，直接展示命中被丢掉
// =====================================================================
#include <cstdint>
#include <cstdio>
#include <cstring>

#include "vec_shim2.h"

using namespace AscendC;

static void DumpGg(const char *tag, const LocalTensor<float> &g, int n) {
    printf("%s\n", tag);
    for (int i = 0; i < n; ++i) {
        uint32_t bits = 0;
        memcpy(&bits, &g.p[i], 4);
        // 索引槽是位型 ⇒ 同时按"当 float 值读"和"按 bits 读"打印，后者才是真机读法
        printf("    gg[%2d]  float=%-14.7g  bits=0x%08x(= %u)\n", i, (double)g.p[i], bits, bits);
    }
}

int main() {
    const uint64_t mask = ~0ull;   // 64 lane 全选（refs 里写 uint64_t(64) 在 64 lane 内等价）

    // gg 区：先投毒 -1，才能看清"哪些槽真的被写"
    LocalTensor<float> gg(TPosition::VECCALC, 0u, 64u);
    for (int i = 0; i < 64; ++i) gg.p[i] = -1.0f;

    // 源区放在 UB 的 4 KB 偏移（32 B 对齐）
    LocalTensor<float> src(TPosition::VECCALC, 4096u, 4096u);

    // ---------------- [A] 指定的那组参数 ----------------
    printf("==================================================================\n");
    printf("[A] rep=8, mask=0x%016llx (64 lane 全选), dstRepStride=1, srcBlkStride=1, srcRepStride=1\n",
           (unsigned long long)mask);
    printf("    src[i] = i  ⇒ 第 r 次 repeat 的窗口 = src[8r .. 8r+63]（srcRepStride 单位 = 32 B = 8 float）\n");
    printf("                 ⇒ 该组最大 = 8r+63，位于 lane 63\n");
    for (int i = 0; i < 4096; ++i) src.p[i] = (float)i;
    for (int i = 0; i < 64; ++i) gg.p[i] = -1.0f;
    WholeReduceMax(gg, src, &mask, 8, 1, 1, 1);
    DumpGg("    写入后 gg[0..19]（期望：偶数为 8r+63，奇数为位型 63）：", gg, 20);
    printf("    读数：r=0..7 的值槽 = gg[0,2,4,6,8,10,12,14] = ");
    for (int r = 0; r < 8; ++r) printf("%.0f ", (double)gg.p[2 * r]);
    printf("\n    读数：索引槽 = gg[1,3,5,...,15]（bits） = ");
    for (int r = 0; r < 8; ++r) {
        uint32_t b = 0;
        memcpy(&b, &gg.p[2 * r + 1], 4);
        printf("%u ", b);
    }
    printf("\n    gg[16..19] 仍是投毒值 -1（本调用只写 2*8=16 个槽）\n\n");

    // ---------------- [B] 物理正确的排布 + 只在 r=3/lane 7 注入尖峰 ----------------
    printf("==================================================================\n");
    printf("[B] rep=8, dstRepStride=1, srcBlkStride=1, **srcRepStride=8**（每次 repeat 吃独立 64 float）\n");
    printf("    数据：全 -1，仅 src[3*64+7] = 5.0f（模拟\"只有第 3 组第 7 个点命中\"）\n");
    for (int i = 0; i < 4096; ++i) src.p[i] = -1.0f;
    src.p[3 * 64 + 7] = 5.0f;
    for (int i = 0; i < 64; ++i) gg.p[i] = -1.0f;
    WholeReduceMax(gg, src, &mask, 8, 1, 1, 8);
    DumpGg("    写入后 gg[0..19]：", gg, 20);
    {
        uint32_t bidx = 0;
        memcpy(&bidx, &gg.p[2 * 3 + 1], 4);
        printf("    ⇒ 新落点读到：值 gg[2*3]=gg[6]=%.1f、索引 bits(gg[7])=%u  ⇒ 命中被正确发现\n",
               (double)gg.p[6], bidx);
        printf("    ⇒ 旧落点(8*r)会读：gg[8*3]=gg[24]=%.1f（本调用根本没写这个槽 ⇒ 恒 -1）\n",
               (double)gg.p[24]);
        printf("       ⇒ 门控判\"这 64 点无命中\" ⇒ 整组被跳过 ⇒ 真命中丢失（正是 v133 的 WA 形态）\n\n");
    }

    // ---------------- [C] 用旧桩落点跑同一份数据 ----------------
    printf("==================================================================\n");
    printf("[C] 同一份 [B] 数据，按**旧桩** `gg[r*8]` 读门控（每个 64 点块一次）：\n");
    for (int r = 0; r < 8; ++r) {
        const float oldv = gg.p[r * 8];
        const bool oldOpen = (oldv > 0.0f);
        const bool newOpen = (gg.p[2 * r] > 0.0f);
        printf("    块 %d: 旧读 gg[%2d]=%-6.1f -> %s   |   新读 gg[%2d]=%-6.1f -> %s\n",
               r, r * 8, (double)oldv, oldOpen ? "开" : "关（丢命中）",
               2 * r, (double)gg.p[2 * r], newOpen ? "开" : "关");
    }
    printf("\n结论：dstRepStride=1 的落点步长是 **2 个 float / repeat**（值 2r、索引 2r+1）；\n");
    printf("      旧桩与 v117b/v133 用的 8r 对本地是自洽的，对真机是错的。\n");
    return 0;
}
