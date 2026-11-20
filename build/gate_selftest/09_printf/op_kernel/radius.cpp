// Kernel侧核函数实现（自测夹具）
#include "kernel_operator.h"

#include "radius_tiling.h"
#include "tiling_key_radius.h"

using namespace AscendC;

extern "C" __global__ __aicore__ void radius(GM_ADDR x, GM_ADDR y, GM_ADDR out, GM_ADDR workspace) {
    GET_TILING_DATA(tilingData, workspace);
    PRINTF("n=%u\n", tilingData.n);
    (void)tilingData.n;
}
