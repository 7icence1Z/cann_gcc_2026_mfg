// =====================================================================
// [v1978 本地整文件编译桩]  只用于 `g++ -fsyntax-only`：
//   把 op_kernel/radius.cpp 当**整文件**（含 CORE-END 之后的 KernelRadius
//   类与 __global__ 入口）编一遍，抓「本地五道门全都看不到」的错误
//   —— 门禁只抽 [CORE-BEGIN]..[CORE-END]，入口/类不在抽取范围内，
//   历史上 v980（unsigned↔float）就是五门全绿却编不过。
//
// 只补平台头文件的**名字**，不补语义：本文件编过 ≠ 真机编过。
// =====================================================================
#pragma once

#include <cstdint>
#include <cstddef>

#define __global__
#define __aicore__ __attribute__((always_inline))
#define __gm__

#ifdef __cplusplus
extern "C" {
#endif
// 平台把 GM_ADDR 当 void* 传（真机是 __gm__ uint8_t*）
typedef void *GM_ADDR;
#ifdef __cplusplus
}
#endif

// tiling key 宏：CORE 之外只在入口用一次
#define KERNEL_TYPE_MIX_AIV_1_0 0
#define KERNEL_TASK_TYPE_DEFAULT(t)
#define REGISTER_TILING_DEFAULT(t)

// ⚠️ 这里**不能**再 `#include "shim2dt.h"`：那份桩**没有 include guard**，
//   TU（fullcheck.py）已经把它整段贴进来了，再包含一次就是 84 处 redefinition。
//   桩内容由 TU 提供，本头文件只补平台宏名。

namespace AscendC {
// shim 里没有这两个（hostsim 只抽 CORE，从不调）；整文件编译需要声明。
inline int64_t GetBlockNum();
inline int64_t GetBlockIdx();

// ⚠️ 关键：CORE 里那段 `#if defined(FPGATE_LAND)` 的 shim 补丁（`Cast(int64<-int32)` /
//   `Cast(int32<-float)`）在**整文件**编译时落在 `namespace { ... }` 内部 ⇒ 实际声明出的是
//   `(anon)::AscendC::Cast`，C++ 名字查找/ADL 都够不着它（门禁能过是因为 `extract_core`
//   把 `namespace {` 那行剥掉了）。这里在**全局** `::AscendC` 补同名桩。
inline void Cast(LocalTensor<int64_t> dst, const LocalTensor<int32_t> &src, RoundMode, int32_t count)
{
    for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int64_t)src.GetValue((uint32_t)k)); }
}
inline void Cast(LocalTensor<int32_t> dst, const LocalTensor<float> &src, RoundMode, int32_t count)
{
    for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int32_t)src.GetValue((uint32_t)k)); }
}
}  // namespace AscendC
