#pragma once
#include <cstdint>
#define __aicore__
#define __global__
#define __gm__
#define GM_ADDR void*
namespace AscendC {
extern int64_t g_fuzz_bn;
extern int64_t g_fuzz_bid;
inline int64_t GetBlockNum() { return g_fuzz_bn; }
inline int64_t GetBlockIdx() { return g_fuzz_bid; }
}
#define KERNEL_TASK_TYPE_DEFAULT(x) ((void)0)
#define KERNEL_TYPE_AIV_ONLY 0
#define REGISTER_TILING_DEFAULT(T) ((void)0)
#define GET_TILING_DATA_WITH_STRUCT(T, var, tiling) T var = *reinterpret_cast<const T*>(tiling)
