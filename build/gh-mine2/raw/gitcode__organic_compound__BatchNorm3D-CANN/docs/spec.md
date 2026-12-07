# BatchNorm3D 题目规格（spec.md）

> 来源：`code/CLAUDE.md` 第 2 节 + 工程内注册信息（`op_host/batch_norm3_d_def.cpp`）+ golden 参考实现（`tests/ut/op_kernel/batch_norm3_d_data/gen_data.py`）交叉核对。
> 原始题面 zip（`/home/ma-user/work/sxm/BatchNorm3D_problem_449_template.zip`）已确认仅含空工程模板，无题面 md/json，规格以本文件为准。

## 1. 算子定义

- 算子名：`BatchNorm3D`（kernel 入口 `batch_norm3_d`，aclnn 接口 `aclnnBatchNorm3D`）
- 语义：训练模式 BatchNorm3D。对每个通道 C 独立统计，归约维度为 `(N, D, H, W)`；用该批统计量做归一化，再做 per-channel 仿射（scale/offset）；同时输出归一化所用统计量 save_mean / save_variance。
- 算子类型：**组合型**（多维归约 + 广播 + 逐元素 + 归一化），不是逐元素算子。

## 2. 输入

| 名称 | shape | dtype | format | 备注 |
|---|---|---|---|---|
| x | (N, C, D, H, W) | float16 / float32 | ND | REQUIRED |
| scale | (C,) | float32 | ND | 长度必须等于 C |
| offset | (C,) | float32 | ND | 长度必须等于 C |

## 3. 输出

| 名称 | shape | dtype | format | 备注 |
|---|---|---|---|---|
| y | (N, C, D, H, W) | 与 x 相同（fp16→fp16，fp32→fp32） | ND | 归一化结果 |
| save_mean | (C,) | float32 | ND | 归一化所用均值 |
| save_variance | (C,) | float32 | ND | 归一化所用（有偏）方差 |

aclnn 参数顺序：`(x, scale, offset, epsilon, y, save_mean, save_variance, workspace, ...)`（由 `examples/test_aclnn_batch_norm3_d.cpp` 确认）。

## 4. 属性

| 名称 | 类型 | 默认值 | 注册 |
|---|---|---|---|
| epsilon | float（OPTIONAL） | 1e-5 | `op_host/batch_norm3_d_def.cpp` `.Attr("epsilon").AttrType(OPTIONAL).Float(1e-05)` |

- epsilon 为 OPTIONAL：上游可能不传属性，**host tiling 必须判空并兜底 1e-5**。

## 5. 数学定义

```text
S       = N * D * H * W                    （归约长度）
mean[c] = sum_{n,d,h,w} x[n,c,d,h,w] / S
var[c]  = sum_{n,d,h,w} (x[n,c,d,h,w] - mean[c])^2 / S
y[n,c,d,h,w] = (x[n,c,d,h,w] - mean[c]) / sqrt(var[c] + epsilon) * scale[c] + offset[c]
```

- **方差为有偏估计：除以 S，不是 S-1。** 工程 golden（`gen_data.py` 用 `np.mean/np.var`，`ddof=0`）与题面一致。
- golden 为两遍法（先 mean，再平方偏差和），实现时应与之一致（见 implementation_plan.md 的算法决策）。

## 6. dtype 支持范围

- 支持：**float16、float32**（`def.cpp` 注册 x/y 为 `{DT_FLOAT16, DT_FLOAT}`；scale/offset/save_mean/save_variance 固定 DT_FLOAT）。
- 题面出现过 int32 精度条目，但输入 dtype 表无 int32，且原始题面文件不可得。**结论：本算子只按 float16/float32 实现**（CLAUDE.md 已裁定）。工程内 int32 代码均为模板残留（`gen_data.py` dtype 字典、`compare_data.py` 整数分支），不视为规格。
- fp16 输入时统计必须在 **fp32 域**累加（题面要求）；y 最后 cast 回 fp16；save_mean/save_variance 恒为 fp32。
- 注册无 BF16（tiling 代码中的 DT_BF16 分支是死代码，实现时删除或白名单化）。

## 7. shape 范围与约束

```text
N: [1, 4096]
C: [1, 4096]
D/H/W: [1, 1024]
不支持空 tensor（任一维不得为 0）
scale/offset 长度必须等于 C
x 恰好 5 维 NCDHW，format=ND（连续内存）
```

- 各维上界是逐维独立上限；最坏组合 N*C*D*H*W 可达 ~4.4e12（N=4096, D=H=W=1024 时仅 S 即 4.4e12），**所有元素数与偏移必须 int64**。
- scale/offset 长度 != C 时算子应返回失败（host tiling 校验，GRAPH_FAILED）。

## 8. 精度要求

两套判据并存，实现以更严一方为准：

**题面口径（CLAUDE.md）：**

```text
float32: atol < 1e-4, rtol < 1e-4
float16: atol < 1e-3, rtol < 1e-3
```

**工程 harness 口径（`compare_data.py`）：**

```text
float16: MERE(均值相对误差) < 2^-10 ≈ 9.77e-4；MARE < 10 * 2^-10
float32: MERE < 2^-13 ≈ 1.22e-4；MARE < 10 * 2^-13
相对误差分母 = max(|golden|, 1e-6)
```

差异说明：
- harness 的 1e-6 clamp 使**接近 0 的 golden 元素极敏感**（绝对误差 1e-6 即判 100% 相对误差）；"方差为 0 通道"（y 恒等于 offset）是典型场景，需保证 `(x-mean)` 与 golden 的舍入一致。
- 大 shape 下两套口径近似等价；实现时算法与 numpy 同构（两遍中心化 + 同顺序运算）是对齐 golden 最稳妥的方式。

## 9. 特殊值规则

```text
某通道方差为 0：sqrt(var+eps) = sqrt(eps)；归一化项为 0，y 应等于该通道 offset
不得产生 NaN/Inf
```

补充边界（"极小 epsilon"必测）：
- var=0 且 eps=0 时公式为 0/0。实现需保护：var 计算值 clamp 到 >= 0；`invStd = rsqrt(var+eps)`；若 (var+eps) 仍可能为 0，退化为直接输出 offset。
- fp16 输出时 "y == offset" 只到 fp16 舍入精度；golden 同样 cast，判据一致。

## 10. 必测用例（CLAUDE.md 第 9 节）

| # | 用例 | 覆盖点 |
|---|---|---|
| 1 | N=1, C=4, D=2, H=2, W=2, fp32 | 小规模、方差 0（全 1 数据） |
| 2 | N=2, C=32, D=8, H=8, W=8, fp32 | 中等规模 |
| 3 | N=8, C=512, D=8, H=32, W=32, fp32 | 真实场景 |
| 4 | fp16 典型 shape（如 N=2, C=32, D=8, H=8, W=8） | fp16 全链路 |
| 5 | C 不能被核数整除（如 C=3 或 C=10） | 多核切分 |
| 6 | DHW 不是分块大小整数倍（非对齐尾块） | 尾块 |
| 7 | 方差为 0 的通道 | 特殊值 |
| 8 | scale/offset 非 1/0 | 广播仿射 |
| 9 | 极小 epsilon（如 1e-7） | 属性边界 |
| 10 | DHW*sizeof(T) 非 32B 对齐（如 fp16 且 DHW 非 16 的倍数） | 搬运对齐 |
| 11 | 大均值小方差数据（安全网，验证中心化两遍统计） | 灾难性抵消 |

## 11. 规格层面风险清单

1. **C 轴归约不连续**：NCDHW 下通道 c 的数据是 N 段连续块（每段 DHW），块间步长 C*DHW；不能当简单 reduce。
2. **int64 强制**：S 与 N*C*DHW 可能超 int32；host/device 全程 int64。
3. **灾难性抵消**：若用 sumsq/S - mean² 求 var，大均值小方差数据会崩；baseline 用中心化两遍规避。
4. **fp16 统计精度**：必须 fp32 域归约。
5. **C 不整除核数 / 尾块**：按核切通道后每核通道数不等；DHW 分块余数。
6. **epsilon 缺省**：OPTIONAL 属性判空兜底。
7. **shape 校验缺失**：scale/offset 长度 != C、空 tensor 需在 host 拦截。
8. **精度判据不一致**：atol/rtol vs MERE/MARE，按更严口径设计并加绝对误差兜底断言。
