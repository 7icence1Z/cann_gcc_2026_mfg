// 用 v340 的真实 UB 布局复现探针 1（NB=8192, DD=2），定位进臂被拒的位置。
#include <cstdio>
#include "nrc_shim.h"
using namespace AscendC;

int main() {
    const int64_t NB = 8192;
    const int64_t DD = 2;
    uint32_t cur = 0u;
    const uint32_t LV_MK = (uint32_t)((((NB / 8) + 32) + 31) / 32 * 32);
    const uint32_t oMK = cur; cur = ((cur + LV_MK + 63u) & ~63u);
    const uint32_t oC0 = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oC1 = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oC2 = cur; cur = ((cur + (uint32_t)((DD == 3 ? NB : 1) * 4) + 63u) & ~63u);
    const uint32_t oD2 = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oTT = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oIX = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    printf("LV_MK=%u oMK=%u oD2=%u oTT=%u oIX=%u\n", LV_MK, oMK, oD2, oTT, oIX);

    LocalTensor<uint8_t>  mk8 (TPosition::VECCALC, oMK, LV_MK);
    LocalTensor<uint32_t> mk32(TPosition::VECCALC, oMK, LV_MK / 4u);
    LocalTensor<float>    d2  (TPosition::VECCALC, oD2, (uint32_t)NB);
    LocalTensor<float>    tt  (TPosition::VECCALC, oTT, (uint32_t)NB);
    LocalTensor<uint32_t> sel (TPosition::VECCALC, oTT, (uint32_t)NB);
    LocalTensor<uint32_t> ix  (TPosition::VECCALC, oIX, (uint32_t)NB);

    CreateVecIndex(ix, (uint32_t)0u, 64u);
    Duplicate(d2, 0.0f, 64u);
    PipeBarrier<PIPE_V>();
    d2.SetValue(0u, 1.0f);
    d2.SetValue(1u, 1.0f);
    d2.SetValue(32u, 1.0f);
    d2.SetValue(33u, 1.0f);
    PipeBarrier<PIPE_ALL>();
    CompareScalar(mk8, d2, 0.5f, CMPMODE::GT, 64u);
    PipeBarrier<PIPE_ALL>();
    printf("A w0=%08x w1=%08x\n", mk32.GetValue(0u), mk32.GetValue(1u));
    uint64_t pc = 0u;
    GatherMask(sel, ix, mk32, true, 64u, {1, 1, 0, 0}, pc);
    PipeBarrier<PIPE_ALL>();
    printf("A pc=%llu sel=%u %u %u %u\n", (unsigned long long)pc,
           sel.GetValue(0u), sel.GetValue(1u), sel.GetValue(2u), sel.GetValue(3u));
    Duplicate(d2, 0.0f, 64u);
    PipeBarrier<PIPE_V>();
    d2.SetValue(40u, 1.0f);
    PipeBarrier<PIPE_ALL>();
    CompareScalar(mk8, d2, 0.5f, CMPMODE::GT, 64u);
    PipeBarrier<PIPE_ALL>();
    printf("B w0=%08x w1=%08x\n", mk32.GetValue(0u), mk32.GetValue(1u));
    pc = 0u;
    GatherMask(sel, ix, mk32, true, 32u, {1, 1, 0, 0}, pc);
    PipeBarrier<PIPE_ALL>();
    printf("B pc=%llu\n", (unsigned long long)pc);
    return 0;
}
