# radius / radius_graph 算子 README

> 对应任务书「验收交付件」第 4 项：算子目录下的 README。
> 实现与 `torch_cluster.radius` / `torch_cluster.radius_graph`（≥1.6.0）**接口完全一致**的 NPU 版本。

---

## 1. 算子简介

`radius` 对 `y` 中每个查询点，在其所属 batch（或全量）范围内按 `x` 索引升序扫描，
收集欧氏距离 `< r` 的邻居，最多 `max_num_neighbors` 个；输出 `edge_index [2, E]`。
`radius_graph` 内部调用 `radius(x, x, r, batch, batch, ..., ignore_same_index=not loop)`，
并按 `flow` 调整行序，用于构建半径邻接图（PointNet++ / DGCNN 等图神经网络常用）。

- 设备：Ascend 950PR（`--npu-arch=dav-3510`）
- 语言：Ascend C（SIMD+SIMT 混合内核）
- 前向：仅支持推理（forward）

---

## 2. 接口

### 2.1 radius

```python
def radius(
    x: torch.Tensor,
    y: torch.Tensor,
    r: float,
    batch_x: Optional[torch.Tensor] = None,
    batch_y: Optional[torch.Tensor] = None,
    max_num_neighbors: int = 32,
    num_workers: int = 1,
    batch_size: Optional[int] = None,
    ignore_same_index: bool = False,
) -> torch.Tensor
```

| 参数 | 类型 | 说明 |
|---|---|---|
| x | Tensor `[N, F]` | 节点特征，float16/bfloat16/float32，NPU |
| y | Tensor `[M, F]` | 查询点，与 `x` 同 F，NPU |
| r | float | 搜索半径，欧氏距离 `‖x-y‖ < r` |
| batch_x / batch_y | Optional[LongTensor] | 批向量，**须已排序** |
| max_num_neighbors | int | 每 y 点最多返回邻居数，默认 32 |
| num_workers | int | 兼容参数，NPU 忽略 |
| batch_size | Optional[int] | 样例数 B，不传自动计算 |
| ignore_same_index | bool | True 忽略 `x[i]` 与 `y[i]` 同 index |

返回：`edge_index [2, E]`（`torch.long`），`row0 = y` 查询索引、`row1 = x` 邻居索引；空输入返回 `[2, 0]`。

### 2.2 radius_graph

```python
def radius_graph(
    x: torch.Tensor,
    r: float,
    batch: Optional[torch.Tensor] = None,
    loop: bool = False,
    max_num_neighbors: int = 32,
    flow: str = 'source_to_target',
    num_workers: int = 1,
    batch_size: Optional[int] = None,
) -> torch.Tensor
```

- `flow='source_to_target'`：`row0 = 邻居(x)`、`row1 = 查询(x)`；`target_to_source` 反之。
- `loop=True` ⇔ `ignore_same_index=False`。

---

## 3. 支持的数据类型 / 形状

| 级别 | dtype | 路径 | 说明 |
|---|---|---|---|
| L1 | float16 / bfloat16 / float32 | NPU | 距离统一 float32 计算 |
| L2 | float64 | NPU 低精度拼接 | Python 层 `x=x.float()` 降精度后走 NPU，不做性能考核 |

- 形状：`F = x.size(1)`，支持任意 `N/M`；`F <= 256`（寄存器缓存约束）。
- 约束：`batch_x/batch_y` 须已排序；仅前向；输入须位于 NPU 且连续。

---

## 4. 精度策略

- **L1**：每个查询点半径内邻居集合与 CPU 标杆一致；邻居按 `x` 索引升序返回，
  超出 `max_num_neighbors` 时取前 N 个（确定性，与 `torch_cluster` 1.6.0 及当前 master 实际实现一致）。
- **L2（float64）**：降精度到 float32 走 NPU（低精度拼接，README 文档化；任务书允许"CPU 回退或低精度拼接"）。
- 输出 `edge_index [2, E]`，`row0 = y`、`row1 = x`，与 `torch_cluster.radius` 一致。

> 说明：任务书 §2/§8 描述"邻居数超限时随机采样"，但 `torch_cluster` 1.6.0 与当前 master 的
> CPU/CUDA 实现均为"按 x 升序取前 `max_num_neighbors` 个"（无随机采样），且验收测试用
> `torch.equal` 精确比较。故本实现按确定性"升序取前 N"实现。

---

## 5. 性能数据（任务书 §7，Ascend 950PR）

数据：`torch.rand(N,3)` uniform [0,1]³，`x==y` 自搜索，`max_num_neighbors=32`。
验收口径：NPU ≤ A100 标杆 / 0.6（≤1.667× 标杆）。

| shape (N, r) | fp32 实测 | fp16 实测 | fp32 上限 | fp16 上限 | 判定 |
|---|---|---|---|---|---|
| N=8K  r=0.8 | 0.673ms | 0.572ms | 3.530ms | 3.782ms | 达标 |
| N=16K r=0.5 | 0.588ms | 0.609ms | 6.527ms | 7.373ms | 达标 |
| N=32K r=0.3 | 1.103ms | 1.263ms | 14.077ms | 16.803ms | 达标 |
| N=64K r=0.2 | 2.874ms | 3.014ms | 34.717ms | 47.363ms | 达标 |
| N=64K r=0.3 | 1.241ms | 1.281ms | 34.837ms | 47.450ms | 达标 |

全部达标，实测为 A100 标杆的 0.045~0.318×（约 3~22× 快于 A100 标杆）。（early-exit 早停 + SIMD/SIMT 并行）

---

## 6. 构建与复现

```bash
# 1) 加载 CANN 环境
source ${ASCEND_HOME_PATH}/bin/setenv.bash

# 2) 构建
cd /path/to/ops-gnn
python setup.py build_ext --inplace

# 3) 导入本仓库包
export PYTHONPATH=/path/to/ops-gnn/python
```

功能/精度：

```bash
python -m pytest test/test_radius.py -v        # 59 passed，TC-01~07 全 PASS
```

性能：

```bash
python benchmark/run_benchmark.py --op radius
```

---

## 7. 目录结构（radius 相关）

```text
python/ops_gnn/radius.py                     # Python 接口（radius / radius_graph）
csrc/pybind.cpp                              # PYBIND11 绑定
csrc/npu/host/radius/radius.cpp / radius.h   # host：tiling、launch、同步、压缩
csrc/npu/kernel/radius/radius_kernel_simt.cpp# SIMD+SIMT 内核
csrc/npu/kernel/radius/radius_kernel.h       # Launch 声明
csrc/npu/kernel/radius/radius_tiling.h       # tiling 数据结构
test/test_radius.py                          # 59 精度用例
benchmark/run_benchmark.py                   # 性能基准（--op radius）
```
