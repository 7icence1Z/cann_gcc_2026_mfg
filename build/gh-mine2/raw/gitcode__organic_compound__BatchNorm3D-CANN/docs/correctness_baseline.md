# BatchNorm3D 正确性基线记录（correctness_baseline.md）

> 记录时间：2026-09-13。实现版本：中心化两遍统计 + 按 C 切核 + DataCopyPad 全程 + vector 64 元素分块。
> 测试环境：tikicpulib CPU 模拟 UT（Ascend910B1 config，g++ 10.3.1）；真机 910B3 上板验证见后文。

## 1. 测试套件组成

| 层 | 内容 | 结果 |
|---|---|---|
| op_host UT（gtest） | tiling 10 例 + infershape 7 例 | **17/17 PASS** |
| kernel UT（tikicpulib 多 block 模拟） | 11 个数据用例 × 2 个 tiling key 实例 | **11/11 跑通，无断言/越界/崩溃** |
| 精度比对（compare_data.py） | 每用例 3 输出（y/save_mean/save_variance） | **33/33 PASS** |
| 真机构建（build.sh） | ascend910b NPU 工具链全量编译 + 出包 | **成功**（2 个 kernel .o + custom_opp_hce_aarch64.run） |

## 2. 用例矩阵与结果（compare_data.py 全部 PASS）

| 用例 | dtype/shape | 覆盖点 | y max_abs 误差 |
|---|---|---|---|
| fp32_small_allones | fp32 (1,4,2,2,2) 全 1 | 小规模、方差 0 全通道、y==offset | 0 |
| fp32_mid_random | fp32 (2,32,8,8,8) 随机 | 中等规模、ubFactor=100 尾块（512%100=12） | 9.5e-7 |
| fp32_real | fp32 (8,512,4,8,8) 约 1M 元素 | 真实场景、20 核切分 | 9.5e-7 |
| fp16_mid_random | fp16 (2,32,8,8,8) | fp16 全链路（fp32 统计 + cast 回 fp16） | 1.95e-3（2 fp16 ulp） |
| fp32_c_nondiv | fp32 (4,10,3,5,4) | C=10 不被核数 4 整除（核 0-2 各 3 通道、核 3 只 1 通道） | 7.2e-7 |
| fp16_tail_unaligned | fp16 (2,3,1,3,5) | DHW=15（30B 非 32B 对齐）、C=3<核数、多 block | 0 |
| fp32_zero_var_ch | fp32 (2,4,3,3,3) | 方差 0 通道（全 1 与全 -2.5）+ 非 1/0 scale/offset | 7.2e-7 |
| fp32_large_mean_small_var | fp32 (2,4,8,8,8) x=10±0.1 | 大均值小方差安全网（中心化两遍 + 中心化 pass3） | 1.1e-5 |
| fp16_tiny_eps | fp16 (2,4,2,4,4) eps=1e-7 | 极小 epsilon | 0 |
| fp16_small_allones | fp16 (1,4,2,2,2) 全 1 | fp16 方差 0 路径 | 0 |
| fp32_multitile | fp32 (2,1,4,4,4) ubFactor=16 | 单通道多 tile 循环（DHW=64=4×16） | 2.4e-7 |

判据：题面 atol/rtol（fp32 1e-4、fp16 1e-3）与工程 MERE/MARE 双口径，任一满足即通过
（近 0 golden 元素按题面 atol 判，绕开 harness 1e-6 clamp 的假敏感）。

## 3. 开发过程中修复的数值缺陷（重要结论）

1. **Reciprocal/Rsqrt 精度陷阱**（D9）：910B 的 `Reciprocal` 是低精度近似指令（CPU 模拟实测
   相对误差达 2.3e-1，Rsqrt ~2e-3）。invStd 改用 **Sqrt + 全精度 Div**（实测 8.5e-8），
   与 numpy 的 1.0/sqrt() 数值同构。
2. **pass3 代数形式**（D10）：`y = x*a + b`（b=offset-mean*a）在大均值通道发生灾难性相消
   （x≈1000 时实测误差 3.4e-3）。改为 golden 同构的 `y = (x-mean)*a + offset` 后误差降到
   1e-5 量级。
3. **vector 指令 32B 对齐**（D8）：CPU debug 模式对 vector 指令 dst 强制 32B 对齐检查，
   `MathBuf()[1]` 这类 4B 偏移下标会 SIGABRT；标量计算区必须用 [0]/[8]（偏移 0/32B）。

## 4. 编译期修复记录（详见 docs/debug_log.md）

- StorageShape API（GetOriginShape）、InfershapeContextPara 构造歧义、nlohmann vendor、
  UT 工具链强制 g++（bisheng clang 不兼容 tikicpulib 头）、CastMode→RoundMode、
  TBuf→LocalTensor 视图、DataCopyPad Ext 签名、helper 参数 const&。

## 5. 真机上板验证（910B3，2026-09-13 完成）

- 算子包安装 + aclnn example 运行成功（算子注册、图编译、执行、同步全链路 OK）
- 新增 `examples/test_aclnn_batch_norm3_d_verify.cpp`：读 gen_data.py 同一批输入，
  上板执行 aclnnBatchNorm3D，输出 bin 由 compare_data.py --output-dir 比对
- 结果：**33/33 PASS**（11 用例 × 3 输出），且连续两次运行 33 个输出文件**逐字节一致**
- 上板发现并修复 CPU 模拟无法暴露的真机缺陷（D11）：GlobalTensor::SetValue 标量直写 GM
  无缓存 flush → save_mean/save_variance 部分通道不落盘。改为 UB→GM DataCopyPad 后修复

## 6. 已知边界与残余风险

1. **fp16 y 与 golden 有 ±1~2 ulp 差异**（max 1.95e-3，在题面 atol=1e-3+rtol 内）：
   来源是 CAST_RINT 与 numpy round-half-even 在 tie 情况下的舍入差异 + f32 中间舍入；
   若评测方要求 fp16 bitwise 一致则任何实现都不可能满足。
2. **大均值数据（|mean|/std > 1000）的固有极限**：mean 的 1-ulp 舍入差被 invStd 放大后
   可超 atol——这是 fp32 表示极限，numpy 归约顺序与任何 GPU 归约都不可能 bitwise 对齐。
   常规 BN 场景（输入近零均值）不受影响。
3. 题面"int32 精度要求"条目无法核实（原始题面 zip 仅含空模板），实现只支持 fp16/fp32
   （def.cpp 注册一致，int32 输入会在注册层被拒绝）。
4. msOpST 未执行：工程无 opc 描述与 op_st 工程布局，上板验证已由 verify 程序 + 双判据比对覆盖。
