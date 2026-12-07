# 异常排查记录（debug_log.md）

## 2026-09-13 第一轮 op_host UT 编译（test-runner 报告）

### D1. nlohmann/json.hpp 缺失（harness 环境缺口）
- **现象**：`tests/ut/common/tiling_case_executor.cpp:3` 编译失败 `'nlohmann/json.hpp' file not found`
- **依据**：全机仅有 `/modelarts/authoring/notebook-conda/include/nlohmann/json.hpp`（v3.11.2）；harness 代码未修改过（首建）
- **修复**：vendor 到 `tests/ut/common/nlohmann/json.hpp`（单头文件库，`#include "nlohmann/json.hpp"` 相对 include 生效），构建自包含，不依赖机器特定路径
- **风险**：无。vendor 的文件与源一致，仅增加约 190KB 工程文件

### D2. gert::StorageShape 无 GetDimNum/GetDim
- **现象**：`op_host/batch_norm3_d_tiling.cpp` 12 处 `no member named 'GetDimNum'/'GetDim'`
- **依据**：CANN 8.5.2 中 `StorageShape` 是 POD（origin_shape_/storage_shape_/reserved_），维度 API 在 `gert::Shape` 上；正确路径 `xShape->GetOriginShape().GetDimNum()`
- **修复**：tiling.cpp 统一走 `GetOriginShape()` 取 `const gert::Shape&`
- **验证**：infershape.cpp 用的是 `gert::Shape`（InferShapeContext::GetInputShape 返回 `const gert::Shape*`），编译通过，说明两个 context 的 GetInputShape 返回类型不同——**tiling 返回 StorageShape，infershape 返回 Shape**，混用会编译失败

### D3. InfershapeContextPara 构造歧义
- **现象**：`test_batch_norm3_d_infershape.cpp` `call to constructor is ambiguous`（第 4 参 `{}` 同时匹配 `vector<OpAttr>` 和 `vector<uint32_t>` 两个构造）
- **修复**：显式声明 `std::vector<gert::InfershapeContextPara::OpAttr> attrs;` 传参

### D4. op_host UT_EXE 未依赖 OP_HOST_SO
- **现象**：单独 `make batch_norm3_d_op_host_ut` 不编译 op_host 源码
- **依据**：UT 主程序 `test_op_host_main.cpp` 运行时从 exe 同目录 dlopen `libbatch_norm3_d_op_host_ut_lib.so` 注册算子实现；run.sh 用 `make -j`（all）能顺带编译，但定向 make 会漏
- **修复**：`tests/ut/op_host/CMakeLists.txt` 给 UT_EXE 加 `add_dependencies(${UT_EXE} ${OP_HOST_SO})`（不改 run.sh/build.sh）

## 2026-09-13 第二轮全量编译（test-runner 报告）

### D5. nlohmann vendoring 不完整
- **现象**：vendored `json.hpp` 是 split-source 顶层（include `<nlohmann/detail/...>` 子头），缺 detail 子目录
- **修复**：整个 nlohmann include 树拷贝到 `tests/ut/common/nlohmann/`（含 detail/、thirdparty/）

### D6. UT 构建工具链错误（bisheng clang 不兼容 tikicpulib 头文件）
- **现象**：`source set_env.sh` 导出 CC/CXX=clang（BiSheng clang 17），空 kernel 探针编译即报 4 错（`constexpr half` 非字面类型、narrowing）；GCC 10.3.1 同样代码 0 错
- **依据**：tikicpulib 是 host 模拟库，按 g++ 设计；bisheng clang 只用于真机 kernel 编译
- **修复**：`tests/ut/CMakeLists.txt` 在 project() 前检测并强制 `CMAKE_CXX_COMPILER=g++`（仅影响 UT 构建；真机 kernel 编译走 op_kernel/CMakeLists 的 ascendc 工具链，不受影响）

### D7. kernel AscendC API 误用（我写的代码，3 类）
- **CastMode 不存在**：本 CANN 版本的枚举名是 `RoundMode`（`RoundMode::CAST_NONE`/`CAST_RINT`），位于 `impl/basic_api/utils/kernel_utils_mode.h`
- **TBuf 不是 LocalTensor**：`TBuf<QuePosition::VECCALC>` 成员不能直接当 tensor 用，需 `tb.Get<float>()` 取视图；kernel 中已加 AccBuf()/SqBuf()/WorkF32()/MathBuf() 四个视图方法并全量替换
- **DataCopyPad GM→VECIN 约束核实**：CPU debug 检查只要求 `blockLen % sizeof(T) == 0`（元素大小整除），len×sizeof(T) 天然满足 → fp16 30B 尾块安全，无需改

## 2026-09-13 第三轮（test-runner 报告）

### 结果：op_host UT 17/17 全过（tiling 10 + infershape 7）；gen_data.py 11 用例生成 OK
- host 侧（TilingData/tiling/infershape/注册）至此冻结 ✅

### D8. kernel 第三类编译错误（rvalue 绑定 + DataCopyPad 签名）
- **rvalue 绑定**：`Vec*(AccBuf(), ...)` 传临时视图给非 const 引用参数 → 7 个 helper 的 dst 参数全部改为 `const LocalTensor<>&`（与 AscendC 官方 API 风格一致）
- **DataCopyPad 无 3 参字节长度重载**（CANN 8.5.2）：
  - GM→UB：`DataCopyPad(dstL, srcG, DataCopyExtParams{1, lenBytes, 0, 0, 0}, DataCopyPadExtParams<T>{})`（blockLen 单位字节，uint32_t）
  - UB→GM：`DataCopyPad(dstG, srcL, DataCopyExtParams{1, lenBytes, 0, 0, 0})`
  - 约束核实：CPU debug 检查 `blockLen % sizeof(T) == 0`（len×sizeof(T) 天然满足）；UB 侧地址必须 32B 对齐（队列 tensor 保证）；align 系列硬件指令支持任意字节长度尾块
- **注意**：GCC 报错会隐藏模板实例化深处的后续错误（只报 4 个，实际 14+4 个）——修复后需反复编译直至 TU 干净；本轮已本地 `make` 验证 kernel UT 编译通过

## 2026-09-13 第五轮：真机上板验证（test-runner 报告）

### D11. GlobalTensor::SetValue 标量直写 GM 无缓存 flush（CPU 模拟测不出的真机缺陷）
- **现象**：上板（910B3）跑 11 用例，y 11/11 全对，但 save_mean/save_variance 只有部分通道落盘
  （fp32_real 512 通道只有 ~246 个可见，其余保持初始 0；两次运行可见通道数不同——非确定性）
- **依据**：
  1. 落盘的值全部 bit 正确 → 通道数学、切分、尾块都对
  2. y 用 DataCopyPad（MTE2）写，全对 → MTE2 路径有缓存一致性保证
  3. SetValue 是 S 单元直写 GM，无 flush → 脏 cache line 未写回 HBM 就被 host 读走
  4. CPU 模拟无缓存，测不出该缺陷
  5. 可见通道呈每核 13 通道连续段（= channelsPerCore=ceil(512/40)），与切分一致
- **修复**：统计量写回改走 UB->GM DataCopyPad（Duplicate 写 mathBuf [96]/[104] 两个 32B 对齐槽
  → DataCopyPad 4 字节搬出）。CPU UT 33/33 无退化
- **教训**：kernel 里所有 GM 写都应该走 MTE（DataCopy/DataCopyPad）；GlobalTensor::SetValue
  只适合不要求落盘/由后续 MTE 冲刷的场景

## 2026-09-13 第六轮：O2 优化（Level 0 批量 repeat）调试

### D12. Duplicate Level 0 签名不是 UnaryRepeatParams
- **现象**：`wrong number of template arguments (2, should be 1)` + 参数不匹配
- **依据**：Duplicate 的 Level 0 用裸 stride 参数 `(mask, repeatTime, uint16_t dstBlockStride, uint8_t dstRepeatStride)`；Adds/Muls/Cast 等才是 UnaryRepeatParams 结构
- **修复**：`Duplicate<float, false>(dst, v, MASK_PLACEHOLDER, full, 1, 8)`（块步长 1、repeat 步长 8=256B）

### D13. vcvt（Cast）单 repeat 固定 64 个 dst 元素，跨 dtype 的 repeat stride 必须显式给
- **现象一**：f16→f32 Cast 用默认 stride {1,1,8,8} → CPU 模拟检查报
  "srcLocal size needs to be at least 1920 bytes, current 1024"（srcRepStride=8 按 256B 步长
  计算了 half 源，实际每 repeat 只消费 128B）
- **现象二**：f32→f16 若按"128 dst/repeat"分块 + {1,1,8,16} → 输出 NaN（repeat 单位
  实为 64 dst 元素，full=count/128 少算一半且 stride 越界读未初始化 UB）
- **修复**（已验证 33/33）：f16→f32 用 `{1,1,8,4}`（src 64 half=128B=4 块）；
  f32→f16 用 `{1,1,4,8}`（dst 64 half=128B=4 块，src 64 f32=256B=8 块），
  两者均按 64 dst 元素/repeat 分块
- **教训**：跨 dtype 向量指令的 repeat 单位按 64 元素（dst 视角）而非 256B；
  stride 错误在 CPU 模拟下表现为 SIGABRT 或 NaN，两种症状都要先怀疑 stride

## 已确认的 SDK 语义（写 kernel 前调研）

- vector 指令 Level 2 API（`Adds/Muls/Mul/Add/Duplicate/Cast(..., count)`）内部 repeatTime=1，单次调用最多处理 256B（fp32 64 元素 / fp16 128 元素）；Level 0 API 可显式 repeatTime（≤255）
  → kernel 所有 vector 计算按 ≤64 元素分块调用（ELEMS_PER_REPEAT=64），mask 处理尾块
- `ReduceSum(dst, src, workTmp, count)` Level 2 在 910B(2201) 走 mask 路径（scalar acc），count≤64 安全；内部自带 V→S 同步，GetValue 前无需额外同步
- `LocalTensor::SetValue/GetValue` 与 `GlobalTensor::SetValue/GetValue` 均带 `__inout_pipe__(S)` 标注，跨 pipe 顺序由编译器自动同步管理 → 标量 GM 读写直接走 GlobalTensor::SetValue/GetValue，不需要 DataCopyPad+事件
- `DataCopyPad` 仅要求 UB 侧地址 32B 对齐（TBuf/队列 tensor 保证），GM 侧任意对齐安全
- 标量 sqrtf 无公开 API → per-channel invStd 用 vector 单元计算（Duplicate→Sqrt→Reciprocal + V→S 事件）
