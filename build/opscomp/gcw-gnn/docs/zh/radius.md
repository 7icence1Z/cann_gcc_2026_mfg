# radius / radius_graph 算子（NPU）

## 功能概述

`radius` 为图神经网络（GNN）邻域查询原语：对查询点集 `y` 中的每一点，找出参考点集 `x` 中欧氏距离 **< r** 的所有邻居点（每点最多 `max_num_neighbors` 个），输出边索引 `edge_index [2, E]`。`radius_graph` 是 `radius(x, x, ...)` 的自环特例，用于 PointNet++、DGCNN 等点云/几何 GNN 的自监督建图。

接口与 [pytorch_cluster](https://github.com/rusty1s/pytorch_cluster)（≥ 1.6.0）的 `torch_cluster.radius` / `radius_graph` 完全一致，NPU tensor 调用时自动分发到本实现。

## 数学定义

对查询点 `y_i ∈ R^F`（i = 0..M-1），其 batch 为 `b = batch_y[i]`：

```
edge_index 中所有满足下式的点对 (i, j)：
    j ∈ [ptr_x[b], ptr_x[b+1])
    ‖x_j - y_i‖² = Σ_{d=0}^{F-1} (x[j,d] - y[i,d])²  <  r²
    且 (ignore_same_index == false 或 j != i)
```

输出 `edge_index[0] = i`（y 查询点索引）、`edge_index[1] = j`（x 邻居索引）。

## 接口定义

### radius

```python
def radius(
    x: Tensor,
    y: Tensor,
    r: float,
    batch_x: OptTensor = None,
    batch_y: OptTensor = None,
    max_num_neighbors: int = 32,
    num_workers: int = 1,
    batch_size: Optional[int] = None,
    ignore_same_index: bool = False,
) -> Tensor:
```

### radius_graph

```python
def radius_graph(
    x: Tensor,
    r: float,
    batch: OptTensor = None,
    loop: bool = False,
    max_num_neighbors: int = 32,
    flow: str = 'source_to_target',
    num_workers: int = 1,
    batch_size: Optional[int] = None,
) -> Tensor:
```

## 参数说明

| 参数 | 类型 | 说明 |
|------|------|------|
| `x` | Tensor `[N, F]` | 参考点集，L1 支持 fp16/bf16/fp32，须位于 NPU |
| `y` | Tensor `[M, F]` | 查询点集，与 `x` 同 dtype、同 F |
| `r` | float | 搜索半径，`> 0`（Python 标量，非 Tensor） |
| `batch_x` / `batch_y` | OptTensor (Long) | 逐点 batch 向量，**须 sorted**；`batch_size > 1` 时两者都必须提供 |
| `max_num_neighbors` | int | 每查询点最多返回邻居数，默认 32 |
| `num_workers` | int | NPU 上忽略（接口保留） |
| `batch_size` | Optional[int] | batch 数，缺省自动计算 |
| `ignore_same_index` | bool | True 时跳过 `j == i` 点对（`radius_graph` 用 `not loop`） |
| `loop` | bool | `radius_graph`：True 时含自环 |
| `flow` | str | `radius_graph`：`'source_to_target'` / `'target_to_source'` |

## 返回值

- `radius`：`edge_index [2, E]`，dtype `torch.int64`；`edge_index[0]` 为 y 索引、`edge_index[1]` 为 x 索引。
- `radius_graph`：按 `flow` 重组行列后的 `edge_index [2, E]`。
- 空输入（`x` 或 `y` 为空）返回 `[2, 0]` LongTensor。

## 支持的数据类型

| 级别 | dtype | 路径 |
|------|-------|------|
| L1 | float16 / bfloat16 / float32 | NPU（Ascend C SIMT 核，距离累加用 fp32 中间精度） |
| L2 | float64 | CPU 回退（Python 层），结果 bit-wise 一致，不做性能考核 |

## 约束限制

1. `batch_x` / `batch_y` 必须 sorted；搜索限定在同一 batch 内；
2. `r` 为 Python float 标量，`> 0`；
3. `x` / `y` 须 contiguous，`F` 一致且 `F ≥ 1`；
4. 仅支持前向（与 torch_cluster 一致）；
5. 命中数超过 `max_num_neighbors` 时默认按扫描序确定性截断（与当前参考实现一致）；随机采样语义由内部 tiling 开关 `useReservoir` 启用（非确定性，验收按集合等价）；
6. 空输入返回 `[2, 0]` LongTensor。

## 实现架构

- **Kernel 模式**：SIMT（`__simt_vf__` + `VF_CALL`），每查询点一线程（同 CUDA 参考）
- **算法分级**：
  - Tier1 暴力搜索：遍历同 batch 全部 x 点（小输入/高维/大半径默认）
  - Tier2 均匀网格加速：cell 边长 = r，仅扫描相邻 `3^F` 个 cell 内候选（`F ≤ 3` 且大输入自动启用）
- **Tiling**：`RadiusTilingData`（host/kernel 共用单头文件），含网格参数（gridMin/gridExtents/gridStride）
- **输出组装**：搜索核写候选 → host 侧 `torch.cumsum` 前缀和 → SIMT 压缩核 scatter 为 `[2, E]`

**调用链：**

```text
ops_gnn.radius(x, y, r, batch_x, batch_y, ...)
    → torch.ops.torch_cluster.radius()      # TORCH_LIBRARY(PrivateUse1) 分发
        → radius_npu()                        # Host：校验、tiling、网格构建、Launch
            → RadiusSearchKernel<T>           # SIMT 搜索核（Tier1/Tier2）
            → RadiusCellOffsetKernel          # Tier2 网格偏移构建
            → RadiusCompactKernel             # 压缩 scatter
```

## 性能数据

> 待阶段二（Ascend 950PR 环境）实测填实；性能要求：所有用例 ≥ 0.6 倍 A100 标杆（任务书 §7）。

| 场景 (点数, r) | A100 fp32 基准 | NPU（实测） |
|----------------|----------------|-------------|
| N=8K,  r=0.8   | 2.118 ms       | TBD |
| N=16K, r=0.5   | 3.916 ms       | TBD |
| N=32K, r=0.3   | 8.446 ms       | TBD |
| N=64K, r=0.2   | 20.830 ms      | TBD |
| N=64K, r=0.3   | 20.902 ms      | TBD |

## 使用示例

```python
import torch
import ops_gnn

# radius：bipartite 邻域查询
x = torch.tensor([[-1, -1], [-1, 1], [1, -1], [1, 1],
                  [-1, -1], [-1, 1], [1, -1], [1, 1]], dtype=torch.float32, device='npu')
y = torch.tensor([[0, 0], [0, 1]], dtype=torch.float32, device='npu')
batch_x = torch.tensor([0, 0, 0, 0, 1, 1, 1, 1], dtype=torch.long, device='npu')
batch_y = torch.tensor([0, 1], dtype=torch.long, device='npu')

edge_index = ops_gnn.radius(x, y, 2, batch_x, batch_y, max_num_neighbors=4)
# edge_index[0] = y 索引；edge_index[1] = x 索引

# radius_graph：自环建图（PointNet++/DGCNN 常用）
x4 = torch.tensor([[-1, -1], [-1, 1], [1, -1], [1, 1]], dtype=torch.float32, device='npu')
edge_index = ops_gnn.radius_graph(x4, r=1.5, loop=False, flow='source_to_target')
```

## 测试

```sh
# 全部测试（NPU 用例在无 NPU 环境自动跳过）
pytest test/test_radius.py -v
# 性能基准（需 NPU）
pytest test/test_radius_perf.py -v
```

## 代码位置

| 文件 | 说明 |
|------|------|
| `python/ops_gnn/radius.py` | Python 层接口（含 float64 CPU 兜底） |
| `csrc/npu/host/radius/radius.cpp` / `radius.h` | Host 入口 + TORCH_LIBRARY 注册 |
| `csrc/npu/kernel/radius/radius_kernel.cpp` / `.h` | SIMT 搜索核 / 网格核 / 压缩核 |
| `csrc/npu/kernel/radius/radius_tiling.h` | TilingData（host/kernel 共用） |
| `test/test_radius.py` / `test_radius_perf.py` | 功能/精度/性能测试 |
