// 只测探针 1（位序 + maskCount 口径）在桩上的指纹，用于定位 v340 进臂被拒的原因。
#include <cstdio>
#include "nrc_shim.h"
using namespace AscendC;

int main() {
    LocalTensor<uint8_t>  mk8 (TPosition::VECCALC, 0, 256);
    LocalTensor<uint32_t> mk32(TPosition::VECCALC, 0, 64);
    LocalTensor<float>    d2  (TPosition::VECCALC, 1024, 64);
    LocalTensor<uint32_t> ix  (TPosition::VECCALC, 2048, 64);
    LocalTensor<uint32_t> sel (TPosition::VECCALC, 3072, 64);
    CreateVecIndex(ix, (uint32_t)0u, 64u);
    Duplicate(d2, 0.0f, 64u);
    d2.SetValue(0u, 1.0f);
    d2.SetValue(1u, 1.0f);
    d2.SetValue(32u, 1.0f);
    d2.SetValue(33u, 1.0f);
    CompareScalar(mk8, d2, 0.5f, CMPMODE::GT, 64u);
    printf("A w0=%08x w1=%08x (want 00000003/00000003 or c0000000)\n",
           mk32.GetValue(0u), mk32.GetValue(1u));
    uint64_t pc = 0u;
    GatherMask(sel, ix, mk32, true, 64u, {1, 1, 0, 0}, pc);
    printf("A pc=%llu sel=%u %u %u %u\n", (unsigned long long)pc,
           sel.GetValue(0u), sel.GetValue(1u), sel.GetValue(2u), sel.GetValue(3u));
    Duplicate(d2, 0.0f, 64u);
    d2.SetValue(40u, 1.0f);
    CompareScalar(mk8, d2, 0.5f, CMPMODE::GT, 64u);
    printf("B w0=%08x w1=%08x\n", mk32.GetValue(0u), mk32.GetValue(1u));
    pc = 0u;
    GatherMask(sel, ix, mk32, true, 32u, {1, 1, 0, 0}, pc);
    printf("B pc=%llu (want 0)\n", (unsigned long long)pc);
    return 0;
}
