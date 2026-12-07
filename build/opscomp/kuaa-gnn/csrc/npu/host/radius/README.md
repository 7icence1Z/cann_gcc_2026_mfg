# radius host（Ascend C host 端）

radius / radius_graph 算子的 host 侧实现（Ascend 950PR）。

## 文件

- `radius.cpp` — host 逻辑（device grid build、kernel 启动、输出压缩）
- `radius.h` — host 接口声明

## 接口

Python 层接口见 `python/ops_gnn/radius.py`，完整算子说明见
`python/ops_gnn/radius_README.md`。

## 关键逻辑

1. Device 侧网格构建（单 batch 路径）：min/max、cell、sort、index_select、
   offsets 全在 NPU 执行
2. Kernel 在 torch 当前流启动，`aclrtSynchronizeStream` 保持 host-sync
3. 输出压缩：device 端 `repeat_interleave` + `masked_select` 压缩为 [2, E]
