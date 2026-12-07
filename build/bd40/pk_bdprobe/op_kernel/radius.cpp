// ===== bdprobe（**只用于测量，不是候选包**）：blockIdx 覆盖实验的 kernel 侧 =====
//
// 目的（A 半第 2 步）：直接裁决「host 申请 B 个块，实际有几个块真的跑起来」。
//
// 协议（与 op_host/radius.cpp 的 bdprobe 版一一对应；driver：build/bd40/driver_bd.cpp）：
//   out[bid]  = GetBlockNum() * 1000 + bid + 1      （只有**真跑到**的核才会写自己那一格）
//   out[62]   = tiling 里带下来的 **host 申请值**（SetBlockDim 的那个数），由 bid==0 写
//   out[63]   = tiling 里带下来的 **host 侧 GetCoreNumAiv()**，由 bid==0 写
//
// 读法：
//   * 写过的格子数 = 实跑核数（驱动器把整块 GM 预填 -1 ⇒ 没跑到的格子仍是 -1）；
//   * 任意一个写过格子的值 // 1000 = kernel 里 GetBlockNum() 的**运行时值**；
//   * out[62] 与 out[63] 给出 host 侧的申请值与平台值。
//
// 注意：本内核**不碰输入/不写真实输出**，所以 verify 必然是 FAIL，这是设计如此。
#include "kernel_operator.h"

// 与生产内核一致的符号作用域（判题机 clang 把 GetBlockNum/GetBlockIdx 放在 AscendC 里）
using namespace AscendC;

#include "radius_tiling.h"
#include "tiling_key_radius.h"

template <typename DT_X>
__global__ __aicore__ void radius(GM_ADDR x, GM_ADDR y, GM_ADDR ptr_x, GM_ADDR ptr_y, GM_ADDR out,
                                  GM_ADDR workspace, GM_ADDR tiling) {
    // 与生产内核**逐字相同**的核形态声明（MIX_AIV_1_0 = 1 AIV : 0 AIC）
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0);
    (void)x;
    (void)y;
    (void)ptr_x;
    (void)ptr_y;
    (void)workspace;
    REGISTER_TILING_DEFAULT(RadiusTilingData);
    GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, tiling_data, tiling);

    GlobalTensor<int64_t> o;
    o.SetGlobalBuffer((__gm__ int64_t *)out, 64);

    const int64_t bn = static_cast<int64_t>(GetBlockNum());
    const int64_t bid = static_cast<int64_t>(GetBlockIdx());

    if (bid >= 0 && bid < 62) {
        o.SetValue(bid, bn * 1000 + bid + 1);
    }
    if (bid == 0) {
        o.SetValue(62, static_cast<int64_t>(tiling_data.spin));   // host 申请值
        o.SetValue(63, static_cast<int64_t>(tiling_data.qblk));   // host 看到的 GetCoreNumAiv()
    }
}
