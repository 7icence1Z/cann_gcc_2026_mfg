# Ascend C 在 PC 上跑 / 仿真 / 接 CMake —— hiascend 官方资料定点挖掘

> 调研对象：`https://www.hiascend.com/developer/forum`（官方论坛）、`https://www.hiascend.com/document`（官方文档站），
> 以及 CANN 开源仓（`asc.gitcode.com` / `gitcode.com/cann/*` / `gitee.com/ascend/samples`）。
> 抓取日期：**2026-11-18**（下文所有 URL 都是这一天实际打开过的）。
> 本机环境：**无 CANN、无 NPU**（`ASCEND_HOME_PATH` 空），所以本文**全部是文献证据，没有一条在本机跑过**。
> 目标环境：CANN **9.0.0**，SoC `Ascend910B3`。

## 证据等级（全文只用这四档，不含第五档）

| 标记 | 含义 |
|---|---|
| **【官方文档】** | `www.hiascend.com/doc_center/source/...` 静态文档页（CANN 8.5/9.0/910beta3 手册） |
| **【官方开源仓】** | `asc.gitcode.com`（由 `gitcode.com/cann/asc-devkit` master 自动构建）、`gitcode.com/cann/*`、`gitee.com/ascend/samples`、`atomgit.com/cann/*` 的代码与文档 |
| **【个人博客】** | 知乎/CSDN/博客园/GitCode 博客等第三方内容，**不当结论用，只当线索** |
| **【未查到】** | 明确没找到；同时写出查过的关键词与站点 |

### ⚠️ 版本错位警告（每条结论都要带这个前提）

`asc.gitcode.com` 首页自己写明：「**本站内容由 asc-devkit 仓 master 分支自动编译生成，属于持续开发版本，可能存在缺陷**」
（构建于 2026/11/18 17:54:43，commit `3d41e6c3da08`）。而我们要的是 **CANN 9.0.0**。
⇒ 凡是从 `asc.gitcode.com` 取的事实，我都单独标注；**能对上 9.0.0 静态文档的一律优先引 9.0.0 静态页**。

---

## §0 一页结论表

| # | 问题 | 一句话答案 | 等级 |
|---|---|---|---|
| P0-1 | `ICPU_RUN_KF` 签名与语义 | `ICPU_RUN_KF(func, numBlocks, args...)`；`numBlocks`=**模拟多少个核**；`args` 是**按 kernel 形参顺序排的全部入参出参，最多 32 个，且每个都必须是 `GmAlloc` 出来的指针** | 【官方文档】 |
| P0-2 | `blockDim` 到底模拟几个核 | 开 `numBlocks` 个进程/上下文，每核 `GetBlockIdx()` 依次取 `0..numBlocks-1`、`GetBlockNum()`=`numBlocks` | 【官方文档】+【官方开源仓】 |
| P0-3 | 模板 kernel 能不能写进宏 | **能**：`ICPU_RUN_KF(radius<float>, n, ...)` 合法（`func` 是普通可调用对象）；但模板实参里**只要有逗号**（`radius<float,int>`）就会被宏撕开，必须 `ICPU_RUN_KF((radius<float,int>), n, ...)` 或用别名 | 【官方开源仓】宏定义 + 推断（括号写法未查到官方明示） |
| P0-4 | `ICPU_SET_TILING_KEY` 干什么 | 指定本次 CPU 调测走哪个 `TILING_KEY_IS` 分支；**必须在 `ICPU_RUN_KF` 之前调** | 【官方文档】 |
| P0-5 | 不用 tilingkey 的算子要不要调它 | **不用**。不调用时 tilingKey 默认 **0** 并打告警，然后继续跑；kernel 里没有 `TILING_KEY_IS` 分支时这个值不影响任何东西 | 【官方文档】 |
| P0-6 | 输入输出 GM 怎么来 | `void* AscendC::GmAlloc(size_t)`；**必须** 配 `AscendC::GmFree(void*)`；底层是在 `/tmp` 下建共享文件再映射，**要留够磁盘** | 【官方文档】 |
| P0-7 | `SetKernelMode` 存在吗、必须吗 | `void AscendC::SetKernelMode(KernelMode)`，枚举 `MIX_MODE=0/AIC_MODE/AIV_MODE`；**不调默认 MIX_MODE**；**仅分离架构生效**，耦合架构上是空操作 ⇒ 910B3 上调不调都行，建议调（跨平台代码统一） | 【官方文档】 |
| P0-8 | tiling 数据怎么喂给 kernel | 两种官方做法：① **结构体按值当形参**（`add_custom(..., AddCustomTilingData tiling)`），CPU 侧传 `*reinterpret_cast<T*>(tilingBuf)`；② **传 `GM_ADDR`**，CPU 侧 `GmAlloc(sizeof(T))` 后把指针本身传进去，kernel 里 `GET_TILING_DATA_WITH_STRUCT` 从该地址读 | ① 【官方开源仓】样例；② 【官方开源仓】UT 实践（+ 一条官方约束见下） |
| P0-9 | 构建要加什么宏 / 要不要换编译系统 | **只要** `find_package(tikicpulib REQUIRED)` + `target_link_libraries(... PUBLIC tikicpulib::<SoC>)` + `-g -O0 -std=c++17`。**不需要** `-D__CPU_DEBUG__`、`-fno-exceptions`；**不需要** `ascendc_test`/`msopst`，**普通 g++/CMake 就行** | 【官方开源仓】`cmake/cpu_lib.cmake` |
| P0-10 | 有没有官方最小完整例子 | 有：`gitee.com/ascend/samples` → `operator/ascendc/0_introduction/3_add_kernellaunch/AddKernelInvocationNeo`（无 tiling）与 `AddKernelInvocationTilingNeo`（**带 tiling**）。已逐字存进 `snippets/` | 【官方开源仓】 |
| P0-11 | 一个 `.cpp` 里的模板 kernel 怎么被实例化 | 官方 UT 的做法是**把 `op_kernel/*.cpp` 直接 `#include` 进测试 TU**，模板在使用点隐式实例化；若分开编译，则必须显式实例化（我们推断，未查到官方原文） | 【官方开源仓】UT 实例 + 推断 |
| P1-1 | `msprof op simulator` 完整命令 | `msprof op simulator --soc-version=Ascend910B3 --application=./app`（参数写在 app 之前）；官方样例另有 `msprof op simulator --application=./ascendc_kernels_bbit` 形态（不传 soc 时靠 `LD_LIBRARY_PATH`） | 【官方文档】+【官方开源仓】 |
| P1-2 | `LD_LIBRARY_PATH` 要不要指到 simulator lib | **要**（未传 `--soc-version` 时）：`${ASCEND_HOME}/tools/simulator/${SOC}/lib`；A2/A3 默认就从这个目录加载仿真器库 | 【官方文档】+【官方开源仓】 |
| P1-3 | 多核 / `--core-id` | `--core-id` 只解析指定逻辑核，**取值范围 [0,49]**，PMSampling 模式下不支持；用户设置的核数不能超过物理核数 | 【官方文档】 |
| P1-4 | 输出 buffer 内容怎么拿 | **工具不管**。仿真跑的就是你的 app，`aclrtMemcpy`/`fwrite`/`WriteFile` 都是 app 自己做的 ⇒ 输出文件由 app 写；工具只额外产出 `dump/`+`simulator/` 的**性能与指令**数据 | 【官方开源仓】样例 +【官方文档】产物目录 |
| P1-5 | 和 CPU 调试图什么不一样 | CPU 调试（tikicpulib）= 语义正确性（无周期概念）；`msprof op simulator` = **指令流/流水/带宽**（用周期数告诉你慢在哪），两者都不替代真机 | 【官方文档】（间接，见 §2 末） |
| P2-1 | `npu_op_package` 语义 | `npu_op_package(<name> TYPE <RUN\|SHARED\|STATIC> [CONFIG <key> <value> ...])`；`RUN`=run 包、`SHARED/STATIC`=动态/静态库；`CONFIG` 键有 `ENABLE_SOURCE_PACKAGE`/`ENABLE_BINARY_PACKAGE`/`INSTALL_PATH`/`ENABLE_CPACK`/`ENABLE_DEFAULT_PACKAGE_NAME_RULE`/`VENDOR_NAME`/`KERNEL_SPEC_MODE` | 【官方文档】+【官方开源仓】 |
| P2-2 | `binary`/`package`/`install` 各干什么 | 官方推荐的构建命令就是 `cmake --build build --target binary package -j$(nproc)`；`binary` 出 `*.json`+`*.o`，`package` 打 run 包，`install` 按 `INSTALL_PATH` 安装 | 【官方开源仓】文档 |
| P2-3 | 为什么只编默认 target 不编 kernel | **【未查到】官方任何一处解释过这个行为**。我们只查到一个间接事实：官方文档/样例在需要 kernel 二进制时**一律显式点名 `--target binary package`**（见 §3.3），从不裸 `cmake --build build` | 未查到 |
| P2-4 | `-DASCEND_COMPUTE_UNIT` 与 `set(ASCEND_COMPUTE_UNIT ...)` | **【未查到】** Ascend 官方对它的说明。CMake 通用语义：命令行 `-D` 只能覆盖 `CACHE` 变量，`set(X ...)`（非 CACHE）会把 `-D` 的值覆盖掉 ⇒ 两条同时存在时以 `set` 为准 | 未查到 + CMake 语义 |
| P2-5 | `ascend910_93` 是不是 910C | **【未查到】** 官方明确表述。只查到事实：`ascend910_93` 系列（`Ascend910_9391/9381/9392/...`）在 tikicpulib 里与 `Ascend910B1` **归为同一 V220 系列、链接同一个 CPU 调试库** | 【官方开源仓】 |
| P3-1 | `ACL error 507035` 根因 | 官方错误码表只给结论：`#define ACL_ERROR_RT_VECTOR_CORE_EXCEPTION 507035` =「**vector core 执行异常**」，处理建议是「获取日志后联系技术支持」。**官方表不列根因**；根因清单只出现在个人博客与 issue 里 | 【官方文档】（码值）+【个人博客】（根因） |
| P3-2 | 32 B 写粒度到底是什么规则 | 官方规则是「**UB / L1 的地址必须 32 B 对齐，搬运长度也要 32 B 对齐**」；非 32 B 对齐的尾部要 `DataCopyPad`（可带 padding 值）。**「写不按 calCount 截断」这句是个人博客/issue 的说法，官方文档没这么写** | 【官方文档】+【官方技术文章】 |
| P3-3 | `PipeBarrier<PIPE_V>()` 什么时候必须插 | 两条**同流水**且有数据依赖的指令之间；`PIPE_ALL` 可全阻塞；**Scalar 之间不能插（会硬件报错）**。官方还写明：**开自动同步后（Kernel 直调工程与自定义算子工程默认开启）编译器自动插 PIPE_V，不需要手插** | 【官方文档】 |
| P3-4 | `SyncAll` / 跨核同步的约束 | `gmWorkspace` ≥ **核数×32 B 且初始化为 0**；`ubWorkspace` ≥ 核数×32 B；**逻辑 numBlocks 不能大于物理核数**（否则框架多轮调度插错同步 ⇒ 卡死）；分离模式建议用硬同步并配 `KERNEL_TYPE_MIX_AIV_1_0` | 【官方文档】 |
| P3-5 | `KERNEL_TASK_TYPE_DEFAULT` vs `KERNEL_TASK_TYPE` | **默认版**对全部 tiling key 生效，且**自定义算子工程与 Kernel 直调工程都能用**；**带 key 版**只对某一 tiling key 生效，且**仅支持自定义算子工程** | 【官方文档】 |

---

## §1 CPU 调试（tikicpulib）：完整可执行流程

### 1.1 为什么同一份 kernel 能被 g++ 编

机制只有一条：**CPU 调试头把 Ascend C 的内建修饰符全部定义成空宏**。
`asc-tools/cpudebug/include/stub_def.h` 里（【官方开源仓】，`raw.gitcode.com/cann/asc-tools/master/cpudebug/include/stub_def.h`）：

```cpp
#define __global__
#define __aicore__
#define __gm__
#define __ubuf__
```

⇒ `extern "C" __global__ __aicore__ void radius(...)` 在 host 编译器眼里就是 `extern "C" void radius(...)`。
**推论（重要，会咬人）**：两个只差这些限定符的函数会变成**同一个函数的重复定义 / 重复声明**（`asc.gitcode.com` 的 CPU 孪生调试页明写了这一点，见 §5 链接 [12]）。

### 1.2 最小工程（结构照 `AddKernelInvocationTilingNeo`，kernel 部分换成我们的形状）

> ⚠️ 这段**不是官方原文**，是按官方样例的结构拼的，用来对齐我们的 `radius`。官方原文逐字样例在 `snippets/`。

**① `op_kernel/radius_tiling.h`**（host/device 共用，必须只有一个文件——平台只传 4 个文件）

```cpp
#pragma once
#include <cstdint>
struct RadiusTilingData {
    uint32_t batchX;
    uint32_t batchY;
    uint32_t pointNum;
    uint32_t neighborNum;
    uint32_t radius;      // 定点或整数化后的半径
    uint32_t coreNum;
    uint32_t tailCoreNum;
};
```

**② `op_kernel/radius.cpp`** —— 上板与 CPU 调试**同一份文件，不改一个字符**

```cpp
#include "kernel_operator.h"
#include "radius_tiling.h"

extern "C" __global__ __aicore__ void radius(GM_ADDR ptrX, GM_ADDR ptrY, GM_ADDR out, GM_ADDR tiling)
{
    // 方式②：tiling 是 GM_ADDR，按结构体从该地址解析
    GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, td, tiling);

    uint32_t core = AscendC::GetBlockIdx();
    uint32_t coreNum = AscendC::GetBlockNum();
    // ... 用 td 里的字段切分工作 ...
}
```

**③ `main_cpu.cpp`**（只在 CPU 调试时编；上板用的是另一套 acl 驱动）

```cpp
#include "tikicpulib.h"
#include <cstdint>
#include <cstdio>
#include "radius_tiling.h"

// 声明要和 kernel 完全一致（__global__/__aicore__ 已被定义成空宏）
extern "C" __global__ __aicore__ void radius(GM_ADDR, GM_ADDR, GM_ADDR, GM_ADDR);

static void WriteFile(const char* path, void* buf, size_t n)
{
    FILE* f = fopen(path, "wb");
    fwrite(buf, 1, n, f);
    fclose(f);
}

int main()
{
    const uint32_t numBlocks = 8;                     // 模拟 8 个逻辑核
    const size_t inBytes  = 8 * 2048 * sizeof(float); // 按我们自己的 shape 改
    const size_t outBytes = inBytes;

    uint8_t* x      = (uint8_t*)AscendC::GmAlloc(inBytes);
    uint8_t* y      = (uint8_t*)AscendC::GmAlloc(inBytes);
    uint8_t* out    = (uint8_t*)AscendC::GmAlloc(outBytes);
    uint8_t* tiling = (uint8_t*)AscendC::GmAlloc(sizeof(RadiusTilingData));

    // 填 tiling：直接写 host 结构体即可（GmAlloc 返回的就是普通可写内存）
    RadiusTilingData* td = reinterpret_cast<RadiusTilingData*>(tiling);
    td->batchX = 1; td->batchY = 1; td->pointNum = 8 * 2048; td->neighborNum = 32;
    td->radius = 7; td->coreNum = numBlocks; td->tailCoreNum = 0;

    AscendC::SetKernelMode(KernelMode::AIV_MODE);       // 耦合架构上是空操作
    // ICPU_SET_TILING_KEY(1);                          // 只有 kernel 里有 TILING_KEY_IS 时才需要

    ICPU_RUN_KF(radius, numBlocks, x, y, out, tiling);  // 形参顺序必须和 kernel 一致

    WriteFile("./output/out.bin", out, outBytes);

    AscendC::GmFree((void*)x);
    AscendC::GmFree((void*)y);
    AscendC::GmFree((void*)out);
    AscendC::GmFree((void*)tiling);
    return 0;
}
```

> `AscendC::GmAlloc` 的返回是普通指针，所以 `reinterpret_cast` 填字段是安全的（官方 UT 就是这么干的，见下）。
> **但**：`GmAlloc` 底层是 `/tmp` 下的共享文件映射（官方文档原话），所以**不 `GmFree` 会留垃圾文件**，跑大量 shape 时注意磁盘。

**④ `CMakeLists.txt`**

```cmake
cmake_minimum_required(VERSION 3.16)
project(radius_cpu_debug CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

set(SOC_VERSION "Ascend910B3" CACHE STRING "")
set(ASCEND_HOME "$ENV{ASCEND_HOME_PATH}" CACHE PATH "")
list(APPEND CMAKE_PREFIX_PATH "${ASCEND_HOME}/toolkit/tools/tikicpulib/lib/cmake")
find_package(tikicpulib REQUIRED)

# kernel 单独编成库，和官方 cpu_lib.cmake 一致
add_library(radius_kernels SHARED op_kernel/radius.cpp)
target_include_directories(radius_kernels PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/op_kernel)
target_link_libraries(radius_kernels PUBLIC tikicpulib::${SOC_VERSION})
target_compile_options(radius_kernels PRIVATE -g -O0 -std=c++17)

add_executable(radius_main main_cpu.cpp)
target_include_directories(radius_main PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/op_kernel)
target_link_libraries(radius_main PRIVATE radius_kernels tikicpulib::${SOC_VERSION})
target_compile_options(radius_main PRIVATE -g -O0 -std=c++17 -DASCENDC_CPU_DEBUG=1)
```

**⑤ 跑**

```bash
cmake -B build -DSOC_VERSION=Ascend910B3 -DASCEND_HOME=$ASCEND_HOME_PATH
cmake --build build -j
mkdir -p output
LD_LIBRARY_PATH=$ASCEND_HOME_PATH/tools/tikicpulib/lib:$ASCEND_HOME_PATH/tools/tikicpulib/lib/Ascend910B3:$ASCEND_HOME_PATH/tools/simulator/Ascend910B3/lib:$LD_LIBRARY_PATH \
  ./build/radius_main
```

最后那行 `LD_LIBRARY_PATH` **是官方样例 `run.sh` 里 cpu 模式的原文路径**（三段都要，见 `snippets/official_run_sh_excerpt.md`）。

### 1.3 逐条回答那 7 个 P0 子问题

#### Q1 `ICPU_RUN_KF` 的签名与语义

【官方文档】`https://asc.gitcode.com/api/SIMD-API/basic_api/debug_interface/cpu_twin_debug/ICPU_RUN_KF.html`
（同内容静态页：`atlasascendc_api_07_1208.html`）

- 原型：`#define ICPU_RUN_KF(func, numBlocks, ...)`
- `func`：kernel 函数指针；`numBlocks`：**核数**；`...`：**按 kernel 形参顺序的全部入参出参**。
- 硬约束（官方原文的意思）：除 `func`/`numBlocks` 外，**每个参数都必须是 `GmAlloc` 申请出来的共享内存指针**，**个数和顺序必须与 kernel 形参一一对应**，**最多 32 个**。
- 实现（【官方开源仓】`cpudebug/include/kern_fwk.h`）：

```cpp
#define ICPU_RUN_KF(func, numBlocks, ...) \
    do { AscendC::RunKernelFunctionOnCpu(func, #func, numBlocks, ##__VA_ARGS__); } while (0)
```

  ⇒ `func` 是**普通模板参数**（`T kernelFunc`），`#func` 只是把它字符串化打进日志 ⇒ **传函数指针/函数名都行**。

**多参数怎么传**：直接按顺序铺开，`ICPU_RUN_KF(radius, 8, x, y, out, tiling)`；
空指针传 `nullptr` 也可以（官方 kernel 很多收 `workspace`，UT 里传的是 `GmAlloc` 出来的真缓冲，不是 `nullptr`——因为 kernel 里会 `GetUserWorkspace`）。

**`blockDim` 是什么**：官方示例里变量名就叫 `blockDim` 或 `numBlocks`，语义 = **本次模拟启动多少个逻辑核**。
【官方开源仓】实现里 `block_num = numBlocks;`，然后按 `get_process_num()` fork 子进程，每轮 `set_block_dim(idx); set_core_type(idx);` 后调 `kernelFunc(args...)`
⇒ **每个核一个子进程，`GetBlockIdx()` = 该子进程序号**。
⚠️ 官方文档对「分离架构」另外说明：此时**每个 AI Core 会拉起 3 个子进程（1 Cube + 2 Vector）**（`asc.gitcode.com` CPU 孪生调试页）。910B3 是耦合架构，不涉及。

**模板 kernel**：`ICPU_RUN_KF(radius<float>, 8, x, y, out, tiling)`
- 语法上成立（`func` 位置是表达式，`radius<float>` 里没有逗号）；
- **一旦模板实参有逗号**（`radius<float, int>`）就会被预处理器撕成两个宏参数 ⇒ 必须加括号 `ICPU_RUN_KF((radius<float, int>), ...)` 或先 `auto kf = radius<float, int>;` 再传 `kf`。**这条是 C 预处理器通用规则，不是 Ascend 特有；官方文档没有专门写**。

#### Q2 `ICPU_SET_TILING_KEY`；不用 tilingkey 的算子要不要调

【官方文档】`atlasascendc_api_07_1209.html`（850 静态页，9.0 同）：

- 作用：「指定本次 CPU 调测使用的 tilingKey。调测执行时，**将只执行算子核函数中该 tilingKey 对应的分支**」；
- 位置：**必须在 `ICPU_RUN_KF` 之前**；
- 不调用的后果（原文）：「未使用该接口设置 tilingKey 的情况下，**tilingKey 将会为默认值 0**，在调测执行时，**会有告警提示 Tiling Key 是 0，并继续**进行调测。如果核函数中有 tilingKey 分支，将会执行 tilingKey 为 0 的分支」；
- 传 0 = 走 0 分支；传负数 = **未定义行为**；建议传正整数。

⇒ **用 `REGISTER_TILING_DEFAULT`、kernel 里根本没有 `TILING_KEY_IS` 的算子，不需要调**（不调只会多一行告警）。
⇒ 反过来：**只要 kernel 里有 `TILING_KEY_IS(k)`，就必须调**，否则永远走 0 分支，测出来的是错分支的结果。

#### Q3 GM 怎么分配；`GmAlloc` 存不存在；要不要 `SetKernelMode`

【官方文档】`asc.gitcode.com` 的 `GmAlloc` 页 +【官方开源仓】`stub_def.h`：

```cpp
namespace AscendC {
    void* GmAlloc(size_t size);
    void  GmFree(void* ptr);
    void  SetKernelMode(KernelMode mode);
    enum KernelMode { MIX_MODE = 0, AIC_MODE, AIV_MODE };
}
```

- `GmAlloc`：在 `/tmp` 下创建共享文件并映射，返回其指针；**每个 `GmAlloc` 都要配一个 `GmFree`**；磁盘要有空间。
- `SetKernelMode`：**不调用时默认 `MIX_MODE`**；作用对象是「分离架构」——官方页写明「针对分离模式……为保证算子代码在多个硬件平台兼容，**耦合模式下也可以调用，该场景下接口不会生效**」。
  ⇒ **910B3 上它不生效**，但**建议照官方样例写 `AscendC::SetKernelMode(KernelMode::AIV_MODE);`**（纯 Vector 算子语义更清楚，换 950/A3 分离架构时不用改代码）。

#### Q4 tiling 到底怎么喂（这是最绕的一条）

官方有**两种互不兼容**的写法，别混：

**写法 ①（结构体按值传参）** —— 【官方开源仓】`AddKernelInvocationTilingNeo`
kernel：`extern "C" __global__ __aicore__ void add_custom(GM_ADDR x, GM_ADDR y, GM_ADDR z, AddCustomTilingData tiling)`
CPU 侧：`ICPU_RUN_KF(add_custom, blockDim, x, y, z, *reinterpret_cast<AddCustomTilingData*>(tiling));`
（`snippets/official_cpu_debug_main.cpp` 第 40 行附近，逐字。）
这是 `<<<>>>`/`ACLRT_LAUNCH_KERNEL` 直调工程的写法——tiling **不进 GM**，走 kernel 参数寄存器。

**写法 ②（tiling 当 GM_ADDR）** —— 工程化算子（我们这种）：kernel 形参是 `GM_ADDR tiling`，内部 `GET_TILING_DATA_WITH_STRUCT(T, td, tiling)`。
【官方开源仓】UT 实例 `ops-math/conversion/tril/tests/ut/op_kernel/test_tril.cpp`（**摘录**存于 `snippets/official_ut_test_tril_excerpt.cpp`，省略处已标 `...`）：

```cpp
uint8_t* tiling = (uint8_t*)AscendC::GmAlloc(sizeof(TriangulatorTilingData));
TriangulatorTilingData* tilingData = reinterpret_cast<TriangulatorTilingData*>(tiling);
tilingData->bufferSize = ELEM_NUM * sizeof(int32_t);
...
ICPU_SET_TILING_KEY(4);
AscendC::SetKernelMode(KernelMode::AIV_MODE);
ICPU_RUN_KF(tril, numBlocks, x, y, workspace, tiling);
```

⇒ **答案：是的，`GmAlloc(sizeof(结构体))` + 把 host 侧结构体逐字段写进去 + 把这个指针本身当 tiling 实参传，就够。**

⚠️ **两条必须一起写的约束**：
1. 【官方文档】`GET_TILING_DATA_WITH_STRUCT` 页明写「**暂不支持 Kernel 直调工程**」（`atlasascendc_api_07_0215.html`，CANN 910beta3）。我们的 ASC 工程是**工程化算子工程**，不在这条禁令里；但**如果换成 Kernel 直调样例工程（`<<<>>>` 那套），这个宏不能用**，得改成写法 ① 或手写 `memcpy`。
2. 我们**没抓到** `GET_TILING_DATA_WITH_STRUCT` 的宏展开源码（`asc.gitcode.com` 的 API 页 404、gitcode raw 也是壳页面），所以「它在 CPU 调试下就是一次 `memcpy`」这句**属于推断**。判据：官方 UT（上面那段）**就是**在 tikicpulib 下跑带 tiling 的 kernel，若宏在 CPU 模式下不可用，这批 UT 全红 ⇒ 间接证据强，但不是文档明示。

#### Q5 构建/链接到底要什么

【官方开源仓】`AddKernelInvocationNeo/cmake/cpu_lib.cmake` 全文只有这些（逐字见 `snippets/official_cpu_lib.cmake`）：

```cmake
if(NOT DEFINED ENV{CMAKE_PREFIX_PATH})
  set(CMAKE_PREFIX_PATH ${ASCEND_CANN_PACKAGE_PATH}/tools/tikicpulib/lib/cmake)
endif()
find_package(tikicpulib REQUIRED)
add_library(ascendc_kernels_${RUN_MODE} SHARED ${KERNEL_FILES})
target_link_libraries(ascendc_kernels_${RUN_MODE} PUBLIC tikicpulib::${SOC_VERSION})
target_compile_options(ascendc_kernels_${RUN_MODE} PRIVATE -g -O0 -std=c++17)
install(TARGETS ascendc_kernels_${RUN_MODE} DESTINATION ${CMAKE_INSTALL_LIBDIR})
```

⇒ **没有** `-D__CPU_DEBUG__`、**没有** `-fno-exceptions`、**没有** `-D__CCE_KT_TEST__`（后者只在构建 cpudebug 库**自身**时用，见 `cpudebug/CMakeLists.txt` 的 `target_compile_definitions(... PRIVATE __CCE_KT_TEST__=1 ASCENDC_CPU_DEBUG=1)`）。
⇒ **不需要** `ascendc_test`/`msopst`，普通 CMake+g++ 就是官方路线。
⇒ `tikicpulib::<SoC>` 是 `tikicpulib-config.cmake` 生成的 **ALIAS**：所有 V220 型号（含 `Ascend910B3`）都映射到 `tikicpulib_ascend910B1_interpreter`，即**同一个 CPU 调试库**（【官方开源仓】`cpudebug/cmake/tikicpulib-config.cmake.in`）。

⚠️ **一个现场可能要补的坑（我们无法在本机验证）**：样例的 `cmake/cpu_lib.cmake` 里**没有**任何 `include_directories`，但 `add_custom.cpp` 第一行就是 `#include "kernel_operator.h"` ⇒ 这个头路径必然来自导入目标的 INTERFACE（`targets-tikicpulib.cmake`，cmake 构建时生成，本轮没抓到）。
若报 `kernel_operator.h: No such file`，手工补（**这是补丁，不是官方原文**）：

```cmake
target_include_directories(radius_kernels PRIVATE
  ${ASCEND_HOME}/compiler/tikcpp/tikcfw
  ${ASCEND_HOME}/compiler/tikcpp/tikcfw/interface
  ${ASCEND_HOME}/compiler/tikcpp/tikcfw/impl
  ${ASCEND_HOME}/compiler/tikcpp/tikcfw/lib)
```

#### Q6 模板 kernel 怎么被实例化

- 【官方开源仓】事实：`test_tril.cpp` 用 **`#include "../../../op_kernel/tril_apt.cpp"`** 把 kernel 源文件**直接 include 进测试 TU**。kernel 是 `extern "C"` 非模板，但同一机制对模板同样成立：**只要模板定义在 TU 里，`ICPU_RUN_KF(radius<float>, ...)` 这一行就会触发隐式实例化**。
- 若你要把 kernel 编成独立 `.so`（官方 `cpu_lib.cmake` 就是这么干的：`add_library(... SHARED ${KERNEL_FILES})`），模板**不会**被隐式实例化 ⇒ 链接期 `undefined reference`。
  解决办法（**推断，未查到官方原文**）：在 kernel 源文件末尾加显式实例化
  ```cpp
  template __global__ __aicore__ void radius<float>(GM_ADDR, GM_ADDR, GM_ADDR, GM_ADDR);
  ```
  （`__global__`/`__aicore__` 在 CPU 模式下是空宏，等价于 `template void radius<float>(...)`，是合法 C++。）
- **最省事的做法**（也是官方 UT 的做法）：CPU 调试工程里**不单独编 kernel 库**，`#include "../op_kernel/radius.cpp"` 到 `main_cpu.cpp` 里，一个 TU 编到底。
  代价：kernel 里的匿名 namespace/静态变量与 host 代码共享同一 TU（一般无害）。

#### Q7 官方最小完整例子

| 工程 | 路径（gitee） | 有没有 tiling |
|---|---|---|
| `AddKernelInvocationNeo` | `operator/ascendc/0_introduction/3_add_kernellaunch/AddKernelInvocationNeo` | 无 |
| **`AddKernelInvocationTilingNeo`** | `operator/ascendc/0_introduction/3_add_kernellaunch/AddKernelInvocationTilingNeo` | **有**（结构体按值传） |

两个都可以 `bash run.sh -r cpu -v Ascend910B3` 一把跑通（`run.sh` 支持 `cpu/sim/npu` 三种 mode，SOC 白名单里**明确有 `Ascend910B3`**）。
逐字存档：`snippets/official_cpu_debug_main.cpp`、`snippets/official_cpu_debug_add_custom.cpp`、`snippets/official_cpu_lib.cmake`。

---

## §2 `msprof op simulator`（910B3 功能仿真）

### 2.1 命令

【官方文档】`msopprof_simulator_user_guide`（gitcode `Ascend/msopprof`）给的形态是 **参数在 app 之前**：

```bash
msprof op simulator --soc-version=Ascend910B3 --output=/home/projects/output /home/projects/MyApp/out/main blockdim 1
```

【官方开源仓】样例 `run.sh` 用的是另一形态（不传 soc，靠环境变量）：

```bash
export LD_LIBRARY_PATH=${ASCEND_INSTALL_PATH}/tools/simulator/${SOC_VERSION}/lib:$LD_LIBRARY_PATH
msprof op simulator --application=./ascendc_kernels_bbit
```

⇒ 两种都成立：`--application=./app` 或直接把 `./app` 写在参数后面；`--soc-version` 决定用哪套仿真器库。
`--soc-version` 的正确取值可以现场取：`python3 -c "import acl; print(acl.get_soc_name())"`（官方原文）。

### 2.2 `LD_LIBRARY_PATH`

- **Atlas A2/A3 系列**（含 910B3）：默认从 `${INSTALL_DIR}/tools/simulator/<soc>/lib` 加载；**未指定 `--soc-version` 时**必须用 `LD_LIBRARY_PATH` 指过去。
- **Ascend 950PR/950DT**：必须用 `--soc-version`，不支持靠 `LD_LIBRARY_PATH` 选。
- ⚠️ 官方还提醒：若用 `--config`（直接喂 `*.o`）模式，「该场景下 `--soc-version` 不生效，需通过 `LD_LIBRARY_PATH` 指定仿真器」——与我们 §3 的 ASC 工程结合时最容易踩这条。

### 2.3 多核 / `--core-id`

- `--core-id` 只**解析指定逻辑核**的性能数据，**取值范围 [0,49]**（官方约束）；PMSampling 模式下**不支持**该参数。
- 用户侧设置的核数**不能超过物理核数**；官方要求「待调优程序 blockdim = 1」再配合 `--core-id` 逐核扫。
- 内存通路吞吐率波形图功能**默认不开启**，且「`--core-id` 设置对该功能不生效」。 

### 2.4 产物

输出目录默认 `OPPROF_{timestamp}_XXX/`，每个算子一个 `OpName/`，下面 `{0..n}/` 每核一份：

```
OpName/0/dump/        # 原始 dump（可 --export 导出）
OpName/0/simulator/   # core*_code_exe.csv、core*_instr_exe.csv、trace.json、visualize_data.bin、api.json、kernel 源码副本
```

（【官方文档】850 静态页 `atlasopdev_16_0085.html` 与 msopprof 用户指南一致；多算子运行会带时间戳后缀区分。）

### 2.5 **输出 buffer 的内容从哪来**

**工具不负责输出数据。** 仿真跑的就是你的 app 进程，`aclrtMemcpy(..., DEVICE_TO_HOST)`、`WriteFile`、`fwrite` 全是 app 自己写的
⇒ **输出内容由 app 自己落盘**（官方样例 `run.sh` 在 sim 模式下跑完就是 `md5sum output/*.bin` + `python3 scripts/verify_result.py output/output_z.bin output/golden.bin`）。
工具只额外给你 `dump/`、`simulator/` 里的**指令/周期/带宽**数据。

### 2.6 和 CPU 调试（tikicpulib）的分工

| 维度 | CPU 调试（tikicpulib） | `msprof op simulator` |
|---|---|---|
| 跑的是什么 | 你的 kernel 源码用 g++ 在 host 上**逐语句执行**（MTE/Vector 指令被 stub 成普通函数） | 你的 **kernel 二进制**在**指令级仿真器**上跑（有流水、有周期） |
| 能答什么 | 语义对不对、下标越界没有、tiling 算对没有 | 慢在哪条指令、MTE2 带宽占多少、UB bank 冲突 |
| 答不了什么 | **任何性能问题**（没有周期概念） | 真机频率/并行度带来的差异 |
| 前置条件 | 只要 CANN 头+`tikicpulib` 库 | 要 `tools/simulator/<soc>/lib` + 能上板编译出的 `.o`/可执行文件 |
| 是否等价真机 | ❌（本地绿 ≠ 真机不炸） | 官方原话：「仿真结果**仅供参考**」 |

⇒ 排 **507035 / 非对齐 / 越界** 这类真机专属问题时，**两者都可能全绿**，必须真机。

---

## §3 ASC 算子工程的 CMake（`npu_op_package` 一族）

### 3.1 `npu_op_package`

```cmake
find_package(ASC REQUIRED HINTS ${ASCEND_CANN_PACKAGE_PATH}/compiler/tikcpp/ascendc_kernel_cmake)
npu_op_package(${package_name} TYPE RUN
               CONFIG ENABLE_SOURCE_PACKAGE True
                      ENABLE_BINARY_PACKAGE True
                      INSTALL_PATH ${CMAKE_BINARY_DIR}/)
```

- `TYPE`：`RUN`（run 包）/ `SHARED`（动态库）/ `STATIC`（静态库）；官方原文：「分别对应算子 run 包形式、算子动态库形式与算子静态库形式」。
- `CONFIG` 键（【官方开源仓】`cmake_function_reference.html`）：
  - `ENABLE_SOURCE_PACKAGE` / `ENABLE_BINARY_PACKAGE`：源码发布 / 二进制发布开关；**`SHARED`/`STATIC` 必须开 binary**。
  - `INSTALL_PATH`：安装位置（默认 `ASCENDC_INSTALL_PREFIX`，没有就用 build 目录或 `CMAKE_INSTALL_PREFIX`）。
  - `ENABLE_CPACK`：仅 `RUN`，默认 True；设 False 则 `install` 只按 `INSTALL_PATH` 装目录/文件、**不打 run 包**。
  - `ENABLE_DEFAULT_PACKAGE_NAME_RULE`：`RUN` 默认名 `custom_opp_<os>_<arch>.run`，设 False 则用 `<package_name>.run`。
  - `VENDOR_NAME`、`KERNEL_SPEC_MODE (None|Normal|SK)`。
- `npu_op_package_add(<name> LIBRARY ...)`：把 host 侧库加进 package。
- `npu_op_device_tiling_library`：**只支持 `TYPE RUN`**。
- `npu_op_code_gen(SRC ... PACKAGE ... COMPILE_OPTIONS -g OUT_DIR ${ASCEND_AUTOGEN_PATH} JOIN_OP_DEF False)`：生成 `autogen/` 里的 kernel 胶水代码。

「源码发布 / 二进制发布」的官方定义（`compilation_and_deployment/basic_process.html`）：
- **二进制发布**：编 kernel 侧，产出 `*.json` + `*.o`；**直接调二进制/单算子 API 调用/图里调算子**时才需要；
- **源码发布**：只给源码和工程，使用方自己编。

### 3.2 target 语义

| target | 干什么 | 证据 |
|---|---|---|
| 默认（裸 `cmake --build build`） | **官方从不这么用**。我们实测/观察到的行为是：只做 host 侧 + 把 kernel 源码拷进 `autogen/`，**不调 Ascend 编译器** | 观察，**【未查到】官方解释** |
| `binary` | 编 kernel，出 `*.o` + `*.json` | 【官方开源仓】 |
| `package` | 打 run 包（受 `ENABLE_CPACK`/命名规则控制） | 【官方开源仓】 |
| `install` | 按 `INSTALL_PATH` 安装 | 【官方开源仓】 |

**官方给出的标准构建命令**（`compilation_and_deployment/compilation_acceleration.html`，逐字）：

```bash
cmake -S . -B build -DCMAKE_CXX_COMPILER_LAUNCHER=$(command -v ccache)
cmake --build build --target binary package -j$(nproc)
```

⇒ **这解释了「为什么只有 `--target binary package` 才真的编 kernel」**：不是默认 target 有 bug，而是**官方设计里 kernel 编译就挂在 `binary` 上**，裸 build 只保证 host 侧能过。
**但「为什么默认 target 不含 binary」官方一个字都没写** —— 记作【未查到】。

### 3.3 SoC 切换与 `ASCEND_COMPUTE_UNIT`

- `-DASCEND_COMPUTE_UNIT=...` 与 `set(ASCEND_COMPUTE_UNIT ...)` 的关系：**【未查到】** Ascend 官方说明。
  可用的是 CMake 通用语义：`-D` 只能覆盖 **CACHE** 变量；如果 CMakeLists 里写的是 `set(ASCEND_COMPUTE_UNIT xxx)`（没有 `CACHE`），命令行 `-D` 会被**静默覆盖**。
  ⇒ 想让 `-D` 生效，工程里必须写成 `set(ASCEND_COMPUTE_UNIT "default" CACHE STRING "")`。
- 换 SoC 的**确定**做法：改 `-DSOC_VERSION=Ascend910B3` / 工程缓存变量（官方样例 `run.sh` 用 `-v/--soc-version`，白名单里含 `Ascend910B3`），或直接改 `CMakeLists.txt` 里的 `set(... CACHE STRING ...)` 默认值。
- `ascend910_93` = 910C？**:【未查到】** 官方任何一处这么写过。只在 tikicpulib 的 `product_map` 里查到：`Ascend910_9391/9381/9392/9382/9372/9362` 与 `ascend910B1/Ascend910B3` **同属 V220 系列**，链接同一个 `tikicpulib_ascend910B1_interpreter`。（这只是 CPU 调试库的归类，**不能**当作「910_93 硬件 = 910B」的证据。）

---

## §4 真机坑清单（每条都带官方出处或明确降级）

### 4.1 `ACL error 507035`

- 【官方文档】`aclcppdevg_03_1345.html`（CANN 9.0 runtime `aclError` 表，表 2「透传 RUNTIME 的返回码」）：

```
#define ACL_ERROR_RT_VECTOR_CORE_EXCEPTION 507035   // vector core 执行异常
```

  官方给的「可能原因及解决方法」只有一句：**「您可以获取日志后单击 Link 联系技术支持。」**
  ⇒ **官方不列根因**。谁要是说「官方说 507035 是 UB 越界」，那是编的。
- 相邻码值（同表）：`507034 = VECTOR_CORE_TIMEOUT`（vector core 执行超时）、`507036 = VECTOR_CORE_TRAP_EXCEPTION`。
- 根因线索（**【个人博客】/issue，仅作方向，不作结论**）：UB 越界读写、L0A/L0B 读写冲突、CUBE 读 L0C 与 VEC/FIXP 写 L0C 同时发生、除零；
  社区定位手法是 `msprof`/MindStudio 抓 `aic error mask` + `pc start` 再对 `cce` 行号。
  ⇒ 我们的用法：**507035 一律先按「越界/对齐」自查，再上工具抓 pc**。

### 4.2 32 B 规则

- 【官方文档】`asc.gitcode.com/api/SIMD-API/basic_api/data_move_guide/overview/overall_constraints.html`：

| 存储单元 | 对齐要求 |
|---|---|
| Global Memory | 1 字节 |
| **UB** | **32 字节**（与 DataBlock 同大小，地址必须是 32 的整数倍） |
| **L1 Buffer** | **32 字节** |
| L0A/L0B | 512 字节 |
| L0C | 64 字节 |
| BiasTable | 64 字节 |

- 【官方技术文章】`hiascend.com/developer/techArticles/20250627-1`（「如何高效处理 Ascend C 非对齐数据」）：
  - 非对齐搬入/搬出：**按 32 B 对齐长度搬**（11 个 half 就搬 16 个 half = 32 B），多出来的位置填无效值；
  - **矢量计算起始地址必须 32 B 对齐**；
  - 正规解法是 `DataCopyPad`（`blockCount/blockLen/srcStride/dstStride` + `isPad`/`paddingValue`）。
- ⚠️ **降级说明**：「向量写按 32 B 落盘、不按 `calCount` 截断」这句**我们在官方文档里没查到**，只见于个人博客/issue。
  能确证的只有：**地址与长度都要 32 B 对齐，非对齐必须用 `DataCopyPad`**。
  ⇒ 我们自己的纪律「行跨步步长必须是 32 B 的整数倍」应理解为**这条对齐约束的推论**，而不是官方原话。

### 4.3 `PipeBarrier<PIPE_V>()`

【官方文档】`atlasascendc_api_07_0271.html`（CANN 9.0）：

- 功能：「**阻塞相同流水**，具有数据依赖的相同流水之间需要插入此同步。」
- 原型：`template <pipe_t pipe> __aicore__ inline void PipeBarrier()`；不关心流水类别时传 `PIPE_ALL`。
- 约束：「**Scalar 流水之间的同步由硬件自动保证，调用 `PipeBarrier<PIPE_S>()` 会引发硬件错误。**」
- **关键一句**（官方原文）：「注：仅作为示例参考，**开启自动同步（Kernel 直调算子工程和自定义算子开发工程已默认开启）的情况下，编译器自动插入 PIPE_V 同步，无需开发者手动插入**。」
  ⇒ 我们若在工程化算子工程里手插，**理论上多余**；但在**本地 hostsim 与真机行为不一致**的场景下，手插仍是便宜的保险（不改变语义）。

### 4.4 `SyncAll` / 跨核同步

【官方文档】`atlasascendc_api_07_0204.html`（CANN 9.0）：

- 软同步原型：`SyncAll(const GlobalTensor<int32_t>& gmWorkspace, const LocalTensor<int32_t>& ubWorkspace, const int32_t usedCores = 0)`
- 硬同步原型：`SyncAll<isAIVOnly, config>()`（无参数）
- 约束（原文要点）：
  - `gmWorkspace` ≥ **核数 × 32 B**，**且缓存值必须初始化为 0**（host 侧初始化，或 kernel 里每核初始化全部空间）；
  - `ubWorkspace` ≥ 核数 × 32 B；
  - **算子的逻辑 `numBlocks` 不得大于实际 AI 处理器核数**，否则框架多轮调度会插入异常同步 ⇒ **kernel 卡死**；
  - 分离模式**建议用硬同步**（软同步仅适用纯 Vector、性能低）；用硬同步要配 Kernel 类型 `KERNEL_TYPE_MIX_AIV_1_0`（纯 Vector）/ `KERNEL_TYPE_MIX_AIC_1_0`（纯 Cube）；
  - 多流并发 + 核数总和超物理核 + ≥2 个算子用核间同步 ⇒ **死锁**；建议开 batchmode（Kernel 直调用 `__schedmode__(mode)`，工程化用 `TilingContext::SetScheduleMode`）。
- ⇒ 「`SyncAll` 只放最外层作用域」这条**官方没这么写**，但它等价于「不要在提前 `return` 的分支里进入同步」——**属于我们的纪律，不是官方条文**。

### 4.5 `KERNEL_TASK_TYPE_DEFAULT` vs `KERNEL_TASK_TYPE`

【官方文档】`atlasascendc_api_07_0218.html`（CANN 9.0）：

| 宏 | 生效范围 | 允许的工程形态 |
|---|---|---|
| `KERNEL_TASK_TYPE_DEFAULT(value)` | **所有 tiling key** | **自定义算子工程 + Kernel 直调工程** |
| `KERNEL_TASK_TYPE(key, value)` | **仅指定 tiling key** | **仅自定义算子工程** |

- 目的（原文）：「控制算子执行时**只启动该类型的核**，避免启动不需要工作的核，缩短核启动开销。」
- 取值：`KERNEL_TYPE_AIV_ONLY` / `KERNEL_TYPE_AIC_ONLY` / `KERNEL_TYPE_MIX_AIV_1_0` / `KERNEL_TYPE_MIX_AIC_1_0` / `KERNEL_TYPE_MIX_AIC_1_1` / `KERNEL_TYPE_MIX_AIC_1_2` / `KERNEL_TYPE_AICORE` / `KERNEL_TYPE_MIX_VECTOR_CORE`（后两个/预留的另说）。
  910B3 属 Atlas A2，**支持前六个**。
- 【官方开源仓】实证：`ops-math` 的 `tril_apt.cpp` 入口第一行就是
  `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);`，而这个 kernel **同时**被 UT（tikicpulib）跑 ⇒ 该宏在 CPU 调试下是无害的。
- ⚠️ 「`KERNEL_TASK_TYPE(<字面量>)` 会被静默忽略，必须整 TU 级用 `_DEFAULT`」——**官方文档没有这句话**。官方只写「带 key 版仅支持自定义算子工程」，因此**在 Kernel 直调工程里用它**确实会被忽略。

---

## §5 参考链接（全部 2026-11-18 抓取）

| # | 标题 | URL | 等级 |
|---|---|---|---|
| 1 | ICPU_RUN_KF（CPU 孪生调试，master） | https://asc.gitcode.com/api/SIMD-API/basic_api/debug_interface/cpu_twin_debug/ICPU_RUN_KF.html | 官方开源仓 |
| 2 | ICPU_SET_TILING_KEY（CANN 8.5 静态页） | https://www.hiascend.com/doc_center/source/zh/canncommercial/850/API/ascendcopapi/atlasascendc_api_07_1209.html | 官方文档 |
| 3 | GET_TILING_DATA_WITH_STRUCT（910beta3 静态页） | https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0215.html | 官方文档 |
| 4 | 基于样例工程完成 Kernel 直调（9.0.0） | https://www.hiascend.com/doc_center/source/zh/canncommercial/900/programug/Ascendcopdevg/atlas_ascendc_10_0056.html | 官方文档 |
| 5 | 样例工程 `AddKernelInvocationTilingNeo`（目录） | https://gitee.com/ascend/samples/tree/master/operator/ascendc/0_introduction/3_add_kernellaunch/AddKernelInvocationTilingNeo | 官方开源仓 |
| 6 | 同上 `cmake/cpu_lib.cmake` | https://gitee.com/ascend/samples/raw/master/operator/ascendc/0_introduction/3_add_kernellaunch/AddKernelInvocationNeo/cmake/cpu_lib.cmake | 官方开源仓 |
| 7 | `cpudebug/include/stub_def.h`（`__global__` 空宏、GmAlloc 声明） | https://raw.gitcode.com/cann/asc-tools/raw/master/cpudebug/include/stub_def.h | 官方开源仓 |
| 8 | `cpudebug/include/kern_fwk.h`（`ICPU_RUN_KF` 实现、fork 模型） | https://raw.gitcode.com/cann/asc-tools/raw/master/cpudebug/include/kern_fwk.h | 官方开源仓 |
| 9 | `cpudebug/cmake/tikicpulib-config.cmake.in`（`tikicpulib::<SoC>` 别名映射） | https://raw.gitcode.com/cann/asc-tools/raw/master/cpudebug/cmake/tikicpulib-config.cmake.in | 官方开源仓 |
| 10 | `cpudebug/CMakeLists.txt`（`__CCE_KT_TEST__`/`ASCENDC_CPU_DEBUG` 只对库自身） | https://raw.gitcode.com/cann/asc-tools/raw/master/cpudebug/CMakeLists.txt | 官方开源仓 |
| 11 | 官方 UT 范式 `ops-math/.../test_tril.cpp`（tiling 喂法） | https://raw.gitcode.com/cann/ops-math/raw/244cfcef82887d25dc3bd5be0e8a1b5a1a6af9d5/conversion/tril/tests/ut/op_kernel/test_tril.cpp | 官方开源仓 |
| 12 | CPU 孪生调试（跑法/gdb/多进程/关键词空宏） | https://asc.gitcode.com/guide/programming_guide/advanced_programming/debug_and_optimization/cpu_twin_debug.html | 官方开源仓 |
| 13 | 算子仿真调优（`msprof op simulator`、产物目录） | https://www.hiascend.com/doc_center/source/zh/canncommercial/850alpha002/opdevg/Ascendcopdevg/atlasopdev_16_0085.html | 官方文档 |
| 14 | msopprof simulator 用户指南 | https://raw.gitcode.com/Ascend/msopprof/raw/master/docs/zh/user_guide/msopprof_simulator_user_guide.md | 官方开源仓 |
| 15 | 算子工程编译拓展（`npu_op_package`/`npu_op_code_gen`，9.0.0） | https://www.hiascend.com/doc_center/source/zh/canncommercial/900/programug/Ascendcopdevg/atlas_ascendc_10_00035.html | 官方文档 |
| 16 | CMake 函数参考（`npu_op_package` 全部 CONFIG 键） | https://asc.gitcode.com/guide/programming_guide/advanced_programming/aclnn_operator_development/compilation_and_deployment/cmake_function_reference.html | 官方开源仓 |
| 17 | 编译加速（`cmake --build build --target binary package`） | https://asc.gitcode.com/guide/programming_guide/advanced_programming/aclnn_operator_development/compilation_and_deployment/compilation_acceleration.html | 官方开源仓 |
| 18 | 编译部署基本流程（二进制发布 vs 源码发布） | https://asc.gitcode.com/guide/programming_guide/advanced_programming/aclnn_operator_development/compilation_and_deployment/basic_process.html | 官方开源仓 |
| 19 | 核函数（Kernel）侧实现（模板入口/参数顺序） | https://asc.gitcode.com/guide/programming_guide/advanced_programming/aclnn_operator_development/design_and_implementation/kernel_operator_implementation.html | 官方开源仓 |
| 20 | `aclError` 返回码表（507035 定义） | https://www.hiascend.com/doc_center/source/zh/canncommercial/900/API/runtimeapi/aclcppdevg_03_1345.html | 官方文档 |
| 21 | 各存储单元地址对齐要求（UB 32 B） | https://asc.gitcode.com/api/SIMD-API/basic_api/data_move_guide/overview/overall_constraints.html | 官方开源仓 |
| 22 | 如何高效处理 Ascend C 非对齐数据 | https://www.hiascend.com/developer/techArticles/20250627-1 | 官方文档（技术文章） |
| 23 | PipeBarrier(ISASI)（9.0.0） | https://www.hiascend.com/doc_center/source/zh/canncommercial/900/API/ascendcopapi/atlasascendc_api_07_0271.html | 官方文档 |
| 24 | SyncAll（9.0.0，软/硬同步与约束） | https://www.hiascend.com/doc_center/source/zh/canncommercial/900/API/ascendcopapi/atlasascendc_api_07_0204.html | 官方文档 |
| 25 | 设置 Kernel 类型（9.0.0） | https://www.hiascend.com/doc_center/source/zh/canncommercial/900/API/ascendcopapi/atlasascendc_api_07_0218.html | 官方文档 |
| 26 | 算子编译约束（自动推导 kernel 类型的限制） | https://asc.gitcode.com/guide/programming_guide/compilation_and_execution/operator_compilation/constraints.html | 官方开源仓 |
| 27 | runtime 仓 `add_custom_tiling.cpp`（Kernel 直调带 tiling 的另一种写法） | https://gitcode.com/cann/runtime/blob/9.0.0/example/kernel_func/add_custom_tiling.cpp | 官方开源仓 |

### 关于官方论坛（`hiascend.com/developer/forum`）

**本轮没有从论坛拿到任何可用证据**，原因如实写：
- 论坛检索是前端渲染，`web_fetch` 抓正文拿不到帖子列表（拿到的是壳页面）；
- 用 `site:hiascend.com/developer/forum <关键词>` 的几种搜法（bing/ddg/exa）**返回的都是社区文章页
  `hiascend.com/developer/techArticles/*` 或无关内容**，没有命中论坛帖；
- 论坛帖普遍**没有完整代码块**（即使命中，也只能当「仅文字描述」用）。

⇒ 论坛这条线**判为不可用**，全部结论改由「9.0.0 静态文档 + CANN 开源仓源码/样例」支撑（这两类证据本来也更强）。

---

## §6 没查到的问题（附查过的词与站）

| 编号 | 没查到什么 | 试过的关键词 / 站点 | 影响 |
|---|---|---|---|
| O1 | 「默认 target 为什么不编 kernel」的**官方解释** | `npu_op_package target binary package`、`cmake --build target`、hiascend 9.0 / asc.gitcode 编译章节 | 只能按「官方命令一律点名 `--target binary package`」来用 |
| O2 | `-DASCEND_COMPUTE_UNIT` vs `set(...)` 的官方说明 | `ASCEND_COMPUTE_UNIT cmake`、`ASCEND_COMPUTE_UNIT 交叉编译` | 只能靠 CMake 通用语义判断 |
| O3 | `ascend910_93` 与 910C 的官方对应关系 | `ascend910_93 910C`、`Ascend910_93 SoC` | 换 SoC 时**以现场 `acl.get_soc_name()` 为准** |
| O4 | `GET_TILING_DATA_WITH_STRUCT` 的宏展开源码 / 它在 CPU 调试下是否走同一路径 | 直接抓 `asc.gitcode.com/api/SIMD-API/.../GET_TILING_DATA_WITH_STRUCT.html`（404）、`raw.gitcode.com/cann/asc-devkit/...md`（404）、gitcode blob（壳页） | 只能靠官方 UT 的实践做间接证据 |
| O5 | `ICPU_RUN_KF` 里「一个核一个进程」在 **9.0.0** 是否成立（fork 模型来自 master 源码） | `kern_fwk.h` 只有 master 可抓；试过 `raw.gitcode.com/cann/asc-tools/raw/9.0.0/...` | 9.0.0 可能是「多线程」而非 fork；**行为差异不影响写法，只影响 gdb 用法** |
| O6 | 「vector 写按 32 B 落盘、不按 calCount 截断」的官方出处 | `32字节 calCount 截断`、`Duplicate 32B`、hiascend/asc.gitcode | 只保留「地址+长度 32 B 对齐」这条硬规则 |
| O7 | `KERNEL_TASK_TYPE(字面量) 被静默忽略` 的官方出处 | `KERNEL_TASK_TYPE 忽略`、`KERNEL_TASK_TYPE_DEFAULT 区别` | 官方只说「带 key 版仅自定义算子工程」 |
| O8 | 论坛里任何一篇带完整 CPU 调试代码的帖子 | `site:hiascend.com/developer/forum ICPU_RUN_KF`、`tikicpulib`、`CPU 调试` | 论坛线整体放弃（见 §5 末） |
| O9 | `tikicpulib` 导入目标是否自带 `kernel_operator.h` 的 include 路径 | 抓 `targets-tikicpulib.cmake` 未果（构建产物） | 可能要手工补 include（§1.2 Q5 末尾的补丁） |

---

## 附：下一步最值得在真机上打的一条命令

```bash
cd <ASCEND>/samples/operator/ascendc/0_introduction/3_add_kernellaunch/AddKernelInvocationTilingNeo
bash run.sh -r cpu -v Ascend910B3
```

**为什么是它**：① 唯一一条**官方维护、带 tiling、SOC 白名单里明确含 `Ascend910B3`** 的 CPU 调试链路；
② 它一次性验证四件事——`tikicpulib` 装没装好、`LD_LIBRARY_PATH` 三段对不对、`cmake` 能不能找到 `tikicpulib::Ascend910B3`、tiling 在 CPU 侧怎么喂；
③ 跑通后把 `add_custom.cpp`/`main.cpp` 换成我们的 `radius.cpp`/`main_cpu.cpp`，就是 §1.2 那套工程。

跑完请回传三样：`[SUCCESS][...]` 行数（= 起了几个核）、`output/output_z.bin` 的 md5、以及 `find build -name "*.so" -o -name "*.a"` 里有没有 `libtikicpulib*`。
