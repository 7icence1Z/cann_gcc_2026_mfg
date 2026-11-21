#include <cstdint>
#include <cstring>
#include <cmath>
#include <cstdio>
#include <cstdlib>
using namespace AscendC;
#include "shim2dt.h"
// 目的：证明本仓 shim 不能编译 half 域向量算术（fp16 预筛的唯一内核依赖）
void f_half_cmp() {
    LocalTensor<half> a;
    CompareScalar(LocalTensor<uint8_t>(), a, (half){0}, CMPMODE::LE, 2048u);
}

