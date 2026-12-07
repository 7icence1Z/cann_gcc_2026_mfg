# CANN 9.0.0 (Ascend 910B / `dav-c220`) 保真 API 速查表

> 所有接口签名、模板参数与架构宏均核验自镜像 `quay.io/ascend/cann:9.0.0-910b-ubuntu22.04-py3.11-devel` 内 `/usr/local/Ascend/cann-9.0.0/x86_64-linux/include`。

---

## 1. 容器头文件地图与免 CRLF 检索

- 基础接口：`ascendc/basic_api/interface/`（`kernel_operator_*.h`、`kernel_struct_*.h`、`kernel_tpipe.h`）
- 高阶算子与数学库：`ascendc/highlevel_api/lib/`（`matmul/`、`math/`、`reduce/`、`topk/`、`softmax/`）
- Host Tiling & Platform：`tiling/platform/platform_ascendc.h`、`tiling/matmul/bmm_tiling.h`、`ascendc/host_api/tiling/template_argument.h`

```powershell
@'
INC=/usr/local/Ascend/cann-9.0.0/x86_64-linux/include
grep -n -C 4 "SetAtomicAdd" "$INC/ascendc/basic_api/interface/kernel_operator_set_atomic_intf.h"
'@ | docker run --rm -i quay.io/ascend/cann:9.0.0-910b-ubuntu22.04-py3.11-devel bash -c "tr -d '\r' | bash"
```

---

## 2. Docker 编译、CPU 仿真、Host Tiling 与 910B1 模拟器

### Docker 一键编译 `.run` 算子包（Windows 宿主机）
```powershell
@'
set -e
source /usr/local/Ascend/cann-9.0.0/set_env.sh
cd /code
cmake -S . -B build -DCANNJUDGE_COMPILE_JOBS=4
cmake --build build --parallel 4 --target binary package
'@ | docker run --rm -i -v "<workspace>/<problem_dir>/code:/code" `
  quay.io/ascend/cann:9.0.0-910b-ubuntu22.04-py3.11-devel bash -c "tr -d '\r' | bash"
```

### `tikicpulib` CPU 仿真编译与运行（必须链接 `Ascend910B1`，勿用 `Ascend910B`）
```bash
CANN=/usr/local/Ascend/cann-9.0.0
g++ -O2 -std=c++17 \
    -D__CCE_AICORE__=220 -D__DAV_C220__ -D__NPU_ARCH__=2201 \
    -D_GLIBCXX_USE_CXX11_ABI=0 -D__CCE_KT_TEST__=1 -DASCENDC_CPU_DEBUG=1 -DASCENDC_DEBUG=1 \
    cpu_sim_test.cpp \
    -I/code/op_kernel -I$CANN/tools/tikicpulib/lib/include -I$CANN/x86_64-linux/include \
    -I$CANN/compiler/tikcpp/tikcfw -I$CANN/compiler/tikcpp/tikcfw/impl -I$CANN/compiler/tikcpp/tikcfw/interface \
    -I$CANN/compiler/ascendc/include/highlevel_api/lib -I$CANN/compiler/ascendc/include/highlevel_api/impl \
    -L$CANN/tools/tikicpulib/lib -L$CANN/tools/tikicpulib/lib/Ascend910B1 \
    -L$CANN/tools/simulator/Ascend910B1/lib -L$CANN/x86_64-linux/lib64 \
    -Wl,--no-as-needed -lpem_davinci -lcpudebug -lcpudebug_stubreg -lcpudebug_cceprint -lcpudebug_npuchk -lc_sec -Wl,--as-needed \
    -o /tmp/cpu_sim
export LD_LIBRARY_PATH="$CANN/tools/tikicpulib/lib:$CANN/tools/tikicpulib/lib/Ascend910B1:$CANN/tools/simulator/Ascend910B1/lib:$CANN/x86_64-linux/lib64:$LD_LIBRARY_PATH"
/tmp/cpu_sim
# 若走 CMake：find_package(tikicpulib REQUIRED) 后链接目标 tikicpulib_ascend910B1
```

### `platform_ascendc::PlatformAscendC`（`tiling/platform/platform_ascendc.h`）
```cpp
auto platform = platform_ascendc::PlatformAscendC(context->GetPlatformInfo());
uint32_t coreAiv = platform.GetCoreNumAiv();
uint32_t coreAic = platform.GetCoreNumAic();
uint64_t ubSize = 0, l1Size = 0;
platform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, ubSize);
platform.GetCoreMemSize(platform_ascendc::CoreMemType::L1, l1Size);
uint32_t sysWs = platform.GetLibApiWorkSpaceSize(); // 使用 Matmul 等高阶库时预留系统 Workspace
// MIX 算子计算调度 BlockDim:
// uint32_t blockDim = platform.CalcTschBlockDim(sliceNum, usedAic, usedAiv);
```

### `ASCENDC_TPL` 编译期模板特化（`ascendc/host_api/tiling/template_argument.h`）
```cpp
// tiling_key_*.h:
ASCENDC_TPL_ARGS_DECL(MyOp,
    ASCENDC_TPL_DATATYPE_DECL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
    ASCENDC_TPL_BOOL_DECL(IS_FAST, 0, 1),
);
ASCENDC_TPL_SEL(
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
        ASCENDC_TPL_BOOL_SEL(IS_FAST, 0, 1),
    ),
);
// Host TilingFunc 内: uint32_t DT_X = ...; uint32_t IS_FAST = 1; ASCENDC_TPL_SEL_PARAM(context, DT_X, IS_FAST);
// Kernel 模板声明注意: DATATYPE_DECL 展开为 typename DT_X，BOOL_DECL 展开为 bool（或 int/uint32_t 值模板）:
// template <typename DT_X, bool IS_FAST> __global__ __aicore__ void my_op(...) {
//     REGISTER_TILING_DEFAULT(MyOpTilingData); GET_TILING_DATA_WITH_STRUCT(MyOpTilingData, tiling_data, tiling);
// }
```

### 无物理 NPU 端到端跑穿 `op_host` + 真机 910B ELF（`aclnn` + `msprof op simulator`）
`tikicpulib` 仅测试 CPU 分支且不经过 `op_host`；安装 `.run` 包后通过 `msprof op simulator --soc-version=Ascend910B1` 可在 7 秒内同时验证 `op_host` + 真机 ELF 并导出 `core*_instr_exe.csv` 达芬奇指令周期：
```bash
source /usr/local/Ascend/cann-9.0.0/set_env.sh
/code/build/custom_opp_ubuntu_x86_64.run --quiet
# 头文件自动生成于 /usr/local/Ascend/cann-9.0.0/opp/vendors/custom/op_api/include/aclnn_<op>.h
g++ -O2 -std=c++17 smoke_aclnn.cpp \
    -I/usr/local/Ascend/cann-9.0.0/x86_64-linux/include \
    -I/usr/local/Ascend/cann-9.0.0/opp/vendors/custom/op_api/include \
    -L/usr/local/Ascend/cann-9.0.0/opp/vendors/custom/op_api/lib \
    -L/usr/local/Ascend/cann-9.0.0/x86_64-linux/lib64 \
    -lcust_opapi -lnnopbase -lascendcl -o /tmp/smoke_aclnn
export LD_LIBRARY_PATH="/usr/local/Ascend/cann-9.0.0/opp/vendors/custom/op_api/lib:$LD_LIBRARY_PATH"
# 注意：必须写 Ascend910B1（写 Ascend910B 会误链到旧代 dav_1001！）
msprof op simulator --soc-version=Ascend910B1 --aic-metrics=PipeUtilization,ResourceConflictRatio --output=/tmp/prof /tmp/smoke_aclnn
```

---

## 3. 数据搬运、原子归约与 Cache 一致性

### 对齐快路径 `DataCopy` 与非对齐 `DataCopyPad`
```cpp
// 32B 对齐快路径
AscendC::DataCopy(localDst, gmSrc[off], elemCount);
AscendC::DataCopy(localDst, gmSrc[off], AscendC::DataCopyParams{blockCount, blockLenBlocks, srcGap, dstGap});

// 非 32B 对齐精确搬运（910B 硬件原生支持）
AscendC::DataCopyExtParams copyParams(1, copyBytes, 0, 0, 0);
AscendC::DataCopyPadExtParams<T> padParams(false, 0, 0, static_cast<T>(0));
AscendC::DataCopyPad(localDst, gmSrc[off], copyParams, padParams); // GM -> UB (4参)
AscendC::DataCopyPad(gmDst[off], localSrc, copyParams);            // UB -> GM (3参)
```

### 硬件原子写回（`kernel_operator_set_atomic_intf.h`）
> **红线**：`SetAtomicAdd/Min/Max<T>()` 为**带类型模板函数**，而 `SetAtomicNone()` **无模板参数**；原子累加前目标 GM 必须已清零（Host workspace/output 初始化或 Kernel `Fill`），搬出后必须调 `SetAtomicNone()`！
```cpp
AscendC::SetAtomicAdd<float>(); // 支持 float / half / int32_t / int16_t 等（以赛题精度为准）
AscendC::DataCopy(gmOut[off], localAcc, elemCount); // 或 DataCopyPad
AscendC::SetAtomicNone();       // 必须复位！另支持 SetAtomicMin<T>() / SetAtomicMax<T>()
```

### Scalar L1 D-Cache 一致性刷新（`kernel_operator_cache_intf.h`）
910B (`2201`) 上 `DataCacheCleanAndInvalid` 必须传 **3 个模板参数**（2 模板参重载仅限 `3510+`）：
```cpp
// 跨核 SyncAll 后通过标量读取共享 GM，或标量写 GM 后交由 MTE2 读取前必须调用：
AscendC::DataCacheCleanAndInvalid<int32_t, AscendC::CacheLine::SINGLE_CACHE_LINE, AscendC::DcciDst::CACHELINE_OUT>(gmSlot);
// 刷整片 D-Cache: CacheLine::ENTIRE_DATA_CACHE；910B 底层原语签名:
dcci(reinterpret_cast<__gm__ int64_t*>(ptr), cache_line_t::SINGLE_CACHE_LINE, dcci_dst_t::CACHELINE_OUT);

// GM 显存初始化清零（替代已弃用的 InitOutput，`kernel_operator.h` 直接可用）：
AscendC::Fill(gmOut, elemCountU64, static_cast<T>(0));
```

---

## 4. 内存管理与流水线事件同步

```cpp
AscendC::TPipe pipe_;
AscendC::TBuf<AscendC::TPosition::VECCALC> tmpBuf_;
pipe_.InitBuffer(tmpBuf_, totalBytes); // 32B 对齐

event_t evt = static_cast<event_t>(pipe_.AllocEventID<AscendC::HardEvent::MTE2_V>());
AscendC::SetFlag<AscendC::HardEvent::MTE2_V>(evt);
AscendC::WaitFlag<AscendC::HardEvent::MTE2_V>(evt); // 所有分支必须 1:1 成对！
AscendC::PipeBarrier<PIPE_V>();
```
常用事件对：`MTE2_V`/`V_MTE2`、`MTE2_S`/`S_MTE2`、`V_S`/`S_V`、`V_MTE3`/`MTE3_V`、`S_MTE3`/`MTE3_S`。

---

## 5. Vector 算术、比较选择、Gather / GatherMask 与规约

- **基础算术与乘加**：`Add/Sub/Mul/Div/Max/Min(dst, src0, src1, count)`；`Adds/Muls/Maxs/Mins(dst, src, scalar, count)`；标量乘加累加 `Axpy(dst, src, scalar, count)`（即 `dst += scalar * src`）；`Abs/Sqrt/Rsqrt/Exp/Ln/Reciprocal/Relu(dst, src, count)`。
- **填充与序列**：`Duplicate(dst, scalar, count)`；`CreateVecIndex(dst, firstValue, count)`；`Cast(dst, src, AscendC::RoundMode::CAST_NONE, count)`。
- **比较与掩码选择**：
  ```cpp
  AscendC::Compare(dstMask, src0, src1, AscendC::CMPMODE::LT, count);
  AscendC::Compares(dstMask, src0, scalarVal, AscendC::CMPMODE::LT, count);
  AscendC::Select(dst, selMask, src0, src1OrScalar, AscendC::SELMODE::VSEL_CMPMASK_SPR, count);
  ```
- **索引收集与位图紧缩提取**：
  ```cpp
  // srcOffsetU32 单位为字节偏移！dst[i] = src[(srcBaseBytes + srcOffsetU32[i]) / sizeof(T)]
  AscendC::Gather(dst, src, srcOffsetU32, srcBaseBytes, count);

  // 按自定义 uint32 位图或内置奇偶模式压缩提取：
  AscendC::GatherMaskParams gmParams(1, repeatTimes, 8, 0);
  uint64_t rsvdCnt = 0;
  AscendC::GatherMask(dst, src0, maskU32, /*reduceMode=*/true, elemCount, gmParams, rsvdCnt);
  // 内置奇偶模式（零额外 UB 掩码开销！tikicpulib 实测：pattern=1 提取偶下标 [0,2,4...]，pattern=2 提取奇下标 [1,3,5...]）：
  AscendC::GatherMask(reDst, complexSrc, static_cast<uint8_t>(1), true, totalFloats, gmParams, rsvdCnt);
  AscendC::GatherMask(imDst, complexSrc, static_cast<uint8_t>(2), true, totalFloats, gmParams, rsvdCnt);
  ```
- **规约**：`ReduceMax/ReduceMin/ReduceSum(dst, src, sharedTmpBuffer, count)`；单拍底层 `WholeReduceMax/Min/Sum`、`BlockReduceMax/Sum`。

### Raw `__ubuf__` DaVinci 底层原语签名（核验自 `stub_fun.h`，消除高层封装开销）
```cpp
// DMA 搬运（lenBurst: 对齐版单位为 32B Block，align_b16/b32 版单位为字节！）
copy_gm_to_ubuf(__ubuf__ void* dst, __gm__ void* src, uint8_t sid, uint16_t nBurst, uint16_t lenBurst, uint16_t srcStride, uint16_t dstStride);
copy_ubuf_to_gm(__gm__ void* dst, __ubuf__ void* src, uint8_t sid, uint16_t nBurst, uint16_t lenBurst, uint16_t srcStride, uint16_t dstStride);
copy_gm_to_ubuf_align_b32(__ubuf__ void* dst, __gm__ void* src, uint8_t sid, uint16_t nBurst, uint32_t lenBytes, uint8_t leftPad, uint8_t rightPad, uint32_t srcGap, uint32_t dstGap); // 同理 align_b16
copy_ubuf_to_gm_align_b32(__gm__ void* dst, __ubuf__ void* src, uint8_t sid, uint16_t nBurst, uint32_t lenBytes, uint8_t leftPad, uint8_t rightPad, uint32_t srcGap, uint32_t dstGap); // 同理 align_b16

// 掩码与填充（128-bit mask: mask1=高64位, mask0=低64位；离开局部尾块必须恢复 ~0ULL, ~0ULL）
set_vector_mask(uint64_t mask1, uint64_t mask0);
vector_dup(__ubuf__ T* dst, T val, uint8_t repeat, uint16_t dstBlkStride, uint16_t srcBlkStride, uint8_t dstRepStride, uint8_t srcRepStride);

// 双目 / 乘加 / 标量向量（连续满拍典型步长: blkStride=1, repStride=8）
// vadd / vsub / vmul / vmin / vmax / vmla 统一 10 参：
vmla(__ubuf__ T* dst, __ubuf__ T* src0, __ubuf__ T* src1, uint8_t repeat, uint8_t dstBlkStride, uint8_t src0BlkStride, uint8_t src1BlkStride, uint8_t dstRepStride, uint8_t src0RepStride, uint8_t src1RepStride);
vadds(__ubuf__ T* dst, __ubuf__ T* src, T scalar, uint8_t repeat, uint16_t dstBlkStride, uint16_t srcBlkStride, uint8_t dstRepStride, uint8_t srcRepStride); // 同理 vmuls (注意 vmuls 不支持 int32_t!)

// 比较 / 选择 / 规约 / 紧缩 / 收集
vcmpv_lt(__ubuf__ uint8_t* dstMask, __ubuf__ T* src0, __ubuf__ T* src1, uint8_t repeat, uint8_t dstBlk, uint8_t s0Blk, uint8_t s1Blk, uint8_t dstRep, uint8_t s0Rep, uint8_t s1Rep); // 同理 _gt/_le/_ge/_eq/_ne
vcmpvs_lt(__ubuf__ uint8_t* dstMask, __ubuf__ T* src0, T scalar, uint8_t repeat, uint16_t dstBlk, uint16_t srcBlk, uint8_t dstRep, uint8_t srcRep); // scalar 须传非 const 局部变量
vsel(__ubuf__ T* dst, __ubuf__ T* src0, __ubuf__ T* src1, uint8_t repeat, uint8_t dstBlk, uint8_t s0Blk, uint8_t s1Blk, uint8_t dstRep, uint8_t s0Rep, uint8_t s1Rep, uint8_t selectMode);
vcmax(__ubuf__ T* dst, __ubuf__ T* src, uint8_t repeat, uint16_t dstRepStride, uint16_t srcBlkStride, uint16_t srcRepStride, Order_t order); // 同理 vcmin; order=VALUE_INDEX
vreducev2(__ubuf__ uint32_t* dst, __ubuf__ uint32_t* src0, __ubuf__ uint32_t* src1Mask, uint16_t repeat, uint8_t src0BlkStride, uint8_t patternMode, uint16_t src0RepStride, uint8_t src1RepStride);
vgather(__ubuf__ uint32_t* dst, __ubuf__ uint32_t* srcOffsetBytes, uint32_t baseAddr, uint16_t dstRepStride, uint8_t repeat);

// 流水线同步
set_flag(pipe_t srcPipe, pipe_t dstPipe, event_t evt);
wait_flag(pipe_t srcPipe, pipe_t dstPipe, event_t evt);
pipe_barrier(pipe_t pipe); // 热循环仅用 PIPE_V 等单流水线，严禁 PIPE_ALL
```

---

## 6. 高阶三角/前缀和、TopK/归并排序与 AIC Cube `Matmul`（910B 实编通过）

### 高阶三角与前缀和（`#include "kernel_operator.h"` 已自动导出）
- **`Sin` / `Cos`**（适用 `ComplexExp` / 旋转因子生成；注意 `SinCos` 仅限 `3510+`，910B 必须分开调 `Sin` 与 `Cos`）：
  `AscendC::Sin(sinLocal, xLocal, sharedTmpBuffer, count);`
  `AscendC::Cos(cosLocal, xLocal, sharedTmpBuffer, count);`
- **`CumSum`**（行内/列内前缀和，支持 `half`/`float`）：
  `AscendC::CumSumInfo csInfo{outerAxisLen, innerAxisLen};`
  `AscendC::CumSum(dstLocal, lastRowLocal, srcLocal, sharedTmpBuffer, csInfo);`

### 910B 排序与 TopK
- `AscendC::Sort32(sortedDst, srcVal, srcIdxU32, repeatTimes)` + `MrgSort` + `Extract`（`kernel_operator.h` 直接可用）。
- `AscendC::TopK(...)`（需 `#include "lib/topk/topk.h"`，仅在 AIV 侧调用）。

### AIC Cube `Matmul`（910B `.run` 实编验证配方）
- **`*_tiling.h`**：`#include "ascendc/highlevel_api/kernel_tiling/kernel_tiling.h"`（内含 `TCubeTiling` 定义，兼容 `op_host` 的 `-I.../include` 头文件根路径）。
- **Host Tiling**（`#include "tiling/matmul/bmm_tiling.h"`）：
  ```cpp
  matmul_tiling::MultiCoreMatmulTiling mmTiling(platform);
  mmTiling.SetDim(usedCoreNum);
  mmTiling.SetAType(matmul_tiling::TPosition::GM, matmul_tiling::CubeFormat::ND, matmul_tiling::DataType::DT_FLOAT);
  mmTiling.SetBType(matmul_tiling::TPosition::GM, matmul_tiling::CubeFormat::ND, matmul_tiling::DataType::DT_FLOAT);
  mmTiling.SetCType(matmul_tiling::TPosition::GM, matmul_tiling::CubeFormat::ND, matmul_tiling::DataType::DT_FLOAT);
  mmTiling.SetShape(M, N, K);
  mmTiling.GetTiling(tiling.cubeTiling); // Workspace 至少分配 platform.GetLibApiWorkSpaceSize()
  ```
- **Kernel 侧**（`#include "lib/matmul_intf.h"`）：
  > **关键陷阱**：包含 `lib/matmul_intf.h` 后工程以 `MIX` 模式双通道编译（`mix_aic` + `mix_aiv`）。AIV 专有代码除 `if ASCEND_IS_AIV` 外，还须包裹 `#if !defined(__DAV_C220_CUBE__)` 以防 `mix_aic` 通道找不到 Vector 专有符号！
  ```cpp
  using AType = matmul::MatmulType<AscendC::TPosition::GM, CubeFormat::ND, float>;
  using BType = matmul::MatmulType<AscendC::TPosition::GM, CubeFormat::ND, float>;
  using CType = matmul::MatmulType<AscendC::TPosition::GM, CubeFormat::ND, float>;
  matmul::Matmul<AType, BType, CType, CType> mm;
  REGIST_MATMUL_OBJ(&pipe, GetSysWorkSpacePtr(), mm, &td.cubeTiling); // Kernel 侧注册！
  ```

---

## 7. CANN 9.0.0 910B 头文件防幻觉禁手清单（全目录扫描核实）

- ❌ **`3510/5102` 专属头文件（910B `2201` 实编报错不可用）**：
  - `simt_api/`、`reg_compute/`、`sort.h` 中的 `AscendC::Sort(...)`；
  - `lib/math/` 下的 **`sincos.h` (`SinCos`)、`hypot.h` (`Hypot`)、`fma.h`、`where.h`、`philox.h`、`rint.h`、`is_nan.h`、`is_inf.h`、`is_finite.h`、`bitwise_*.h`、`logical_*.h`**（全部仅限 `3510/5102`！910B 三角请用 `Sin`/`Cos`，防溢出模长请手写 `Max` 缩放 `Sqrt`）。
- ❌ **`Ascend910B`（无后缀）路径陷阱**：`msprof` 模拟器与 `tools/tikicpulib/lib/Ascend910B` 均软链到旧代 `Ascend910A / dav_1001`，必须显式使用 **`Ascend910B1`**（`dav_2201`）。
- ❌ **BiSheng `ccec` 与 910B 指令集易错怪癖（真机实测）**：
  - `vmuls` **不支持 `int32_t`**（在 `tikicpulib` 静默出错、真机异常；`int32_t` 算术优先用 `vadds` / `vmul`）；
  - `vcmpvs_*` / `vadds` 第 3 个标量参数传入 `const float` / `const half` 会触发 `ccec` 重载匹配报错（须传非 `const` 局部变量）；
  - `__aicore__` 禁止 `uint32_t` 与 `float` 直接 `static_cast`（必须先经 `int32_t` 中转）；
  - **严禁在 Kernel 内声明动态下标访问的 C 局部数组**：910B 无高速标量栈缓存，局部数组会溢出到 GM 栈空间导致毫秒级暴跌（`+10 ms`）。
- ⚠️ **已弃用接口替代**：`CompareScalar` → `Compares`；`GetReduceMaxMinCount` → `GetReduceRepeatMaxMinSpr`；`InitOutput` → `Fill`。
