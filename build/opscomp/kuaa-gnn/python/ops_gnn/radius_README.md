# radius

## 产品支持情况

| 产品 | 是否支持 |
|:---|:---:|
| <term>Ascend 950PR/Ascend 950DT</term> | √ |
| <term>Atlas A3 训练系列产品/Atlas A3 推理系列产品</term> | × |
| <term>Atlas A2 训练系列产品/Atlas A2 推理系列产品</term> | × |
| <term>Atlas 200I/500 A2 推理产品</term> | × |
| <term>Atlas 推理系列产品</term> | × |
| <term>Atlas 训练系列产品</term> | × |

## 功能说明

- 算子功能：实现 `torch_cluster.radius` 与 `torch_cluster.radius_graph` 的
  NPU 版本。对 `y` 中每个查询点，在 `x` 中查找欧氏距离满足
  `‖x−y‖ < r` 的所有点，且仅在**同一 batch** 内搜索；当邻居数超过
  `max_num_neighbors` 时，保留扫描顺序前 `max_num_neighbors` 个（与
  torch_cluster CUDA/CPU 参考一致，确定性截断）。输出 `edge_index [2, E]`
  （int64）。`radius_graph` 基于 `radius` 实现，额外处理 `loop` 与 `flow`
  语义。

- 接口与 `torch_cluster >= 1.6.0` 完全一致，验收以 PyTorch 层为准。

- 计算公式：查询点 `y_q` 与候选点 `x_p` 的欧氏距离平方
  `dist2 = Σ_d (x[p,d] − y[q,d])²`，候选条件 `dist2 <= r²`（比较平方距离避免
  开方且单调）。float16 / bfloat16 输入在设备端提升为 float32 累加，降低
  精度损失。

## 参数说明

### radius

| 参数名 | 输入/输出/属性 | 描述 | 数据类型 | 默认值 |
|:---|:---|:---|:---|:---|
| x | 输入 | 邻居候选点集，形状 `[N, F]` | FLOAT16 / BFLOAT16 / FLOAT32（L1）；FLOAT64（L2 CPU 回退） | 无 |
| y | 输入 | 查询点集，形状 `[M, F]` | 同 x | 无 |
| r | 属性 | 搜索半径，必须 > 0 | FLOAT | 无 |
| batch_x | 输入 | x 的 batch 归属，须 sorted | INT64 | None |
| batch_y | 输入 | y 的 batch 归属，须 sorted | INT64 | None |
| max_num_neighbors | 属性 | 每查询点最多返回邻居数 | INT | 32 |
| num_workers | 属性 | 并行 worker 数（NPU 忽略） | INT | 1 |
| batch_size | 属性 | batch 数（为 None 时自动推断） | INT | None |
| ignore_same_index | 属性 | True 时忽略 `x[i]` 与 `y[i]` 同 index 的候选 | BOOL | False |
| edge_index | 输出 | 边索引，形状 `[2, E]` | INT64 | 无 |

### radius_graph

| 参数名 | 输入/输出/属性 | 描述 | 数据类型 | 默认值 |
|:---|:---|:---|:---|:---|
| x | 输入 | 点集，形状 `[N, F]` | FLOAT16 / BFLOAT16 / FLOAT32（L1）；FLOAT64（L2 CPU 回退） | 无 |
| r | 属性 | 搜索半径，必须 > 0 | FLOAT | 无 |
| batch | 输入 | 点集 batch 归属，须 sorted | INT64 | None |
| loop | 属性 | True 时允许自环（内部 `ignore_same_index=not loop`） | BOOL | False |
| max_num_neighbors | 属性 | 每查询点最多返回邻居数 | INT | 32 |
| flow | 属性 | `'source_to_target'` 或 `'target_to_source'` | STRING | source_to_target |
| num_workers | 属性 | 并行 worker 数（NPU 忽略） | INT | 1 |
| batch_size | 属性 | batch 数（为 None 时自动推断） | INT | None |
| edge_index | 输出 | 边索引，形状 `[2, E]` | INT64 | 无 |

## 约束说明

- `batch_x` / `batch_y` / `batch` 必须**已排序**；搜索严格限制在同一 batch 内。
- `r` 必须大于 0；`r` 为 float 标量（非 Tensor）。
- 仅验收前向。
- 数据类型分级：
  - **L1**：float16 / bfloat16 / float32，NPU 路径（性能考核）。
  - **L2**：float64，CPU 回退 bit-wise 一致（不参与性能考核）。
- 邻居数超过 `max_num_neighbors` 时截断，验收按**邻居集合等价**
  （固定 seed 下与 CPU 参考 bit-wise 一致）。
- 空输入返回 `[2, 0]` LongTensor。
- 1 维输入自动展平为 `[N,1]` / `[M,1]`；非连续输入自动 contiguous。
- `ignore_same_index` 与 `radius_graph` 的 `loop` 参数关系与原版一致：
  `radius_graph` 内部调用 `radius(..., ignore_same_index=not loop)`。

## 实现说明

- Python 层：`radius()` / `radius_graph()` 与 `torch_cluster >= 1.6.0` 接口一致；
  空输入早退、1 维展平、`ptr_x` / `ptr_y` 构造（batch > 1 时由 batch 推断）。
- Host 层：校验（device/contiguous/F 一致/dtype/r>0）、tiling 参数计算、kernel
  在 torch 当前流启动、输出 device 端压缩为 `[2, E]`。
- Kernel 层：Ascend C SIMT（`__simt_vf__` + `VF_CALL`），核心策略：
  1. 3D 空间网格：点按 `(batch, cell)` 排序，探测 27 邻域 cell；
  2. 排序数组 top-K：维护升序 `top[K-1]` 门槛，early-break 剪枝；
  3. 网格构建在 device 端完成（min/max、cell、sort、index_select、offsets），
     免 CPU `torch::sort` 瓶颈；
  4. cell 数超阈值时自动回退暴力扫描（细网格无收益）。
- float16 / bfloat16 输入在设备端提升为 float32 累加，降低精度损失。

## 调用说明

```python
import torch
from ops_gnn import radius, radius_graph

# 基础 radius：y 中每点找 x 中距离 < r 的邻居
x = torch.rand(100, 3, dtype=torch.float32).npu()
y = torch.rand(50, 3, dtype=torch.float32).npu()
edge_index = radius(x, y, 0.5, max_num_neighbors=32)
# edge_index: [2, E] int64, row0 = y 索引, row1 = x 索引

# batched radius
batch_x = torch.zeros(100, dtype=torch.long).npu()
batch_y = torch.zeros(50, dtype=torch.long).npu()
edge_index = radius(x, y, 0.5, batch_x, batch_y, max_num_neighbors=32)

# ignore_same_index：忽略 x[i] 与 y[i] 同 index
edge_index = radius(x, x, 0.5, max_num_neighbors=32, ignore_same_index=True)

# radius_graph：默认 flow='source_to_target', loop=False
edge_index = radius_graph(x, 0.5, max_num_neighbors=32)

# radius_graph 带 loop 与 flow
edge_index = radius_graph(x, 0.5, loop=True, max_num_neighbors=32,
                          flow='target_to_source')
```

| 调用方式 | 样例代码 | 说明 |
|:---|:---|:---|
| PyTorch | [test/test_radius.py](../../test/test_radius.py) | 通过 `ops_gnn.radius` / `ops_gnn.radius_graph` 调用 |
| AscendOpTest | [aot/radius/](../../aot/radius/) | 验收用 FrameworkLaunch 包装（见 `aot/radius/`），3/3 用例 bit-wise PASS |

> 说明：生产实现为 torch-extension 形态（pybind + ACL stream 启动 Ascend C
> SIMT kernel），接口与 `torch_cluster >= 1.6.0` 一致，不暴露 `aclnnRadius`
> 接口；AscendOpTest 验收使用 FrameworkLaunch 测试包装（`aot/radius/`）。
