/**
 * ============================================================================
 * 官方 UT 摘录（**不是全文**，只摘与「CPU 调试怎么喂 tiling」直接相关的段落）
 * 来源 URL:
 *   https://raw.gitcode.com/cann/ops-math/raw/244cfcef82887d25dc3bd5be0e8a1b5a1a6af9d5/
 *   conversion/tril/tests/ut/op_kernel/test_tril.cpp
 * 仓库/commit:
 *   gitcode.com/cann/ops-math  244cfcef82887d25dc3bd5be0e8a1b5a1a6af9d5
 * 抓取日期: 2026-11-18    证据等级: 官方开源仓（CANN 开源算子仓的 CI UT）
 *
 * 为什么这份文件重要（它是本次调研里唯一"官方自己怎么在 CPU 上调 kernel"的实证）:
 *   1) kernel 是 #include 进测试 TU 的（不是 link 进来的 .so）——
 *      这是模板 kernel 在 CPU 调试下拿到实例化的最省事路径；
 *   2) tiling 结构体是 GmAlloc 出来、host 侧逐字段赋值、然后把**指针本身**当 GM_ADDR 传；
 *   3) 多 tilingKey 的 kernel 才需要 ICPU_SET_TILING_KEY；
 *   4) SetKernelMode(AIV_MODE) 在使用前调用；
 *   5) 用了 workspace（GmAlloc 出来的真缓冲，不是 nullptr）。
 *
 * ⚠️ 省略号 `...` 表示我抓到的正文在此处不完整或被截断，未做任何补写。
 * ============================================================================
 */
#include "gtest/gtest.h"
#include "tikicpulib.h"
#include <cstdint>
#include "../../../op_kernel/tril_apt.cpp"   // ← kernel 源码直接 include

class TrilKernelTest : public testing::Test {
protected:
    ...
};

TEST_F(TrilKernelTest, TrilTest)
{
    size_t byteSize = ELEM_NUM * sizeof(int32_t);

    uint8_t *x = (uint8_t *)AscendC::GmAlloc(byteSize);
    uint8_t *y = (uint8_t *)AscendC::GmAlloc(byteSize);
    uint8_t *workspace = (uint8_t *)AscendC::GmAlloc(16 * 1024 * 1024);
    uint8_t *tiling = (uint8_t *)AscendC::GmAlloc(sizeof(TriangulatorTilingData));

    TriangulatorTilingData *tilingData = reinterpret_cast<TriangulatorTilingData *>(tiling);
    tilingData->bufferSize = ELEM_NUM * sizeof(int32_t);
    tilingData->usedCoreNum = 1;
    ...                                   // 其余字段：按 kernel 需要逐个赋值

    ...                                   // 这里会用 ReadFile / 直接 memcpy 把输入灌进 x、y

    uint32_t numBlocks = 1;
    ICPU_SET_TILING_KEY(4);
    AscendC::SetKernelMode(KernelMode::AIV_MODE);

    ICPU_RUN_KF(tril, numBlocks, x, y, workspace, tiling);   // ← tiling 传的是指针

    ...                                   // 校验输出（Compare 相关断言）

    AscendC::GmFree((void *)x);
    AscendC::GmFree((void *)y);
    AscendC::GmFree((void *)workspace);
    AscendC::GmFree((void *)tiling);
}

/* 对照：该 UT 所测的 kernel 入口（同仓 op_kernel/tril_apt.cpp，逐字）
 *
 *   extern "C" __global__ __aicore__ void tril(GM_ADDR x, GM_ADDR y, GM_ADDR workspace, GM_ADDR tiling)
 *   {
 *       KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
 *       triangulatorEntry(x, y, workspace, tiling);
 *   }
 *
 * ⇒ 形参顺序必须与 ICPU_RUN_KF 里的一致（x, y, workspace, tiling），
 *   且 KERNEL_TASK_TYPE_DEFAULT 在 CPU 调试下是无害的（否则这批 UT 全红）。
 */
