// =====================================================================
// [v578-nullprobe2]  空核探针 v2 —— 修 v573 的 Runtime Error
//
// v573（sid 6b02c22c85ad43bbe09bf341）判 Runtime Error：c1 一格即 RE、其余 Skipped、
// 一个用时都没拿到。它与本包的差别只有两处，本包正是把这两处都补上：
//   ① v573 连 tiling 都不读（入口只有 (void) 与两个宏）⇒ 整个核体被编译器 DCE 掉，
//      台上拿不到可启动的核任务（RE 最可能的机制：空核在台上不是"合法空转"，而是"没有核"）；
//   ② v573 一个字节都不写（输出保持平台预填 0）。
//   ⇒ 本包保留「读 tiling（2 个字段）」+「写 1 个 int64」，其余一切照旧不做。
//      写的那一下同时保证：核体非空（不被 DCE）、输出与 golden 必然不同（Wrong Answer）、
//      而平台对 Wrong Answer 仍然回传用时（历史反例：v538 的 c2 WA 回传 447.200 us、
//      v313-headfirst 的 c4 WA 回传 135753.644 us）。
//
// 目的（用户 2026-11-22 18:1x 定）：量「判题机 + 本 ABI + blockDim=min(AIV,m)」下
//   最小合法核的用时，八格一次拿全。它与此前 v471-earprobe（我们那个 100 KB 核「读完 tiling
//   就 return」）在 c1 上读到 9.163 us 同口径，但核体小 30 倍 ⇒ 一发判两件事：
//   ① 9.163 是不是地板；② 核体大小/结构重量是否真的零成本（本机 -0.03 us，台上未验）。
//
// 两个编译硬坑（route 2026-11-22 真机实测）：
//   · 入口不能是模板（框架按名字直调，否则 couldn't infer template argument 'DT_X'）；
//   · 必须留 REGISTER_TILING_DEFAULT（缺了框架胶水报
//     no matching function for call to 'radius_0_tilingkey' + Radius do not registe tiling struct）。
//   它是编译期声明，运行时零成本。
//
// 本包不是候选实现，只作仪器；读数出来即封存。
// =====================================================================
#include "kernel_operator.h"
#include "radius_tiling.h"

extern "C" __global__ __aicore__ void radius(GM_ADDR x, GM_ADDR y, GM_ADDR ptr_x, GM_ADDR ptr_y, GM_ADDR out,
                                             GM_ADDR workspace, GM_ADDR tiling)
{
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
    REGISTER_TILING_DEFAULT(RadiusTilingData);
    (void)x;
    (void)y;
    (void)ptr_x;
    (void)ptr_y;
    (void)workspace;
    // 只读两个字段（m、k），只为让核体非空且与真实 ABI 对齐；不做任何循环、不碰 UB
    __gm__ const uint32_t *t = reinterpret_cast<__gm__ const uint32_t *>(tiling);
    const int64_t m = static_cast<int64_t>(t[1]);
    const int64_t k = static_cast<int64_t>(t[3]);
    __gm__ int64_t *o0 = reinterpret_cast<__gm__ int64_t *>(out);
    if (m > 0 && k > 0) {
        o0[0] = static_cast<int64_t>(-1);
    }
}
