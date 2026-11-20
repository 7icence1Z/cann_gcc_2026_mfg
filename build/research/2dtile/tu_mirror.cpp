// [v338] 共享桩的镜像冒烟测试：三个 API 的**行为**是否符合官方分工
//   算 al(=64 对齐)、吃 len(精确) —— 尾部必须落在"不可命中"
#include "ascendc_sim.h"
#include <cstdio>

using namespace AscendC;

int main() {
    const uint32_t AL = 128;
    const uint32_t LEN = 100;                    // 非 64 倍数，尾巴 28 个必须判"不命中"
    LocalTensor<float>    d(TPosition::VECCALC, 0, AL);
    LocalTensor<uint8_t>  mk(TPosition::VECCALC, 1024, AL);
    LocalTensor<int32_t>  ix(TPosition::VECCALC, 2048, AL);
    for (uint32_t i = 0; i < AL; ++i) { d.SetValue(i, (float)i); }
    for (uint32_t i = LEN; i < AL; ++i) { d.SetValue(i, 1.0e30f); }   // 尾部填充

    CompareScalar(mk, d, 63.5f, CMPMODE::LE, AL);                     // 命中 0..63
    CreateVecIndex(ix, 1000, AL);
    uint64_t sel = 0;
    GatherMask(ix, ix, mk.ReinterpretCast<uint32_t>(), true, LEN, GatherMaskParams{1, 1, 0, 0}, sel);

    std::printf("sel=%llu first=%d last=%d\n",
                (unsigned long long)sel, ix.GetValue(0), ix.GetValue((uint32_t)sel - 1u));
    const bool ok = (sel == 64u) && (ix.GetValue(0) == 1000) && (ix.GetValue(63) == 1063);
    std::printf("MIRROR %s\n", ok ? "OK" : "FAIL");
    return ok ? 0 : 1;
}
