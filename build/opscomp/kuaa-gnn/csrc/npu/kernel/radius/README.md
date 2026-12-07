# radius kernel（Ascend C SIMT）

radius / radius_graph 算子的 Ascend 950PR NPU kernel 实现。

## 文件

- `radius_kernel.cpp` — SIMT kernel 主实现（空间网格剪枝 + 排序数组 top-K + early-break）
- `radius_kernel.h` — kernel 启动模板声明
- `radius_tiling.h` — tiling 数据结构

## 接口

Python 层接口见 `python/ops_gnn/radius.py`，完整算子说明见
`python/ops_gnn/radius_README.md`。

## 算法

1. 3D 空间网格：点按 (batch, cell) 排序，探测 27 邻域 cell
2. 排序数组 top-K：维护升序 top[K-1] 门槛，early-break 剪枝
3. 输出 x-index 升序（与 CPU 参考一致）
