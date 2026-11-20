# Radius（04 点云计算：Radius）算子 · v365-vtab

fp32/fp16、单批/多批点云半径邻居检索。输出 `(2, E)` `int64`，`E = M × max_num_neighbors`；
每个查询按**扫描序**取前 K 个命中，未命中槽写 `(-1, -1)`。

## 本版相对第 155 炮（`v361-fp16grid`）的唯一改动

索引表的构造方式：稠密臂每核 **4096 次标量 `SetValue`** → **`CreateVecIndex` + 一条 `Muls`**。

| 表 | 旧 | 新 |
|---|---|---|
| `ix`（`Gather` 字节偏移 `e*DD*4`） | 2048 次标量写 | `CreateVecIndex` + `Muls(...,DD*4,...)` |
| `ixs`（`GatherMask` 恒等表 `e`） | 2048 次标量写 | `CreateVecIndex` |

## 路由

| 条件 | 臂 |
|---|---|
| `!seg && n >= 256`（fp32 / fp16） | `RadiusGridScan<DD,FP16>` 稠密向量扫（块升序 × `Gather` 拆平面 × `CompareScalar` × `GatherMask` 压实） |
| `!seg && n >= 256` 前置分支未命中 | `RadiusVecGateScan` / `RadiusVecGateScanHalf` 门控全扫 |
| `!seg && qblk > 0` | `RadiusRunRangeBlocked` 分块退路 |
| 其余（含 `seg`） | `RadiusScanQuery` 逐查询标量基线（批号二分 + 单调前进） |

## 契约要点

`first-K` 按**扫描序**截断（不是最近 K）；空槽两行 `(-1,-1)`；`ignore_same_index` 按**全局**下标剔除 `j == i`；
`out` 为 `int64`；`r = 0` 的查询整段 `(-1,-1)`；禁止跨 batch 配对；批内视窗 `[ptr_x[b], ptr_x[b+1])` 起扫，
其余槽从 `ptr_x[b+1]` 起环绕写满。

## 上传文件（8 个）

`op_host/radius.cpp`、`op_host/CMakeLists.txt`、`op_kernel/radius.cpp`、`op_kernel/radius_tiling.h`、
`op_kernel/CMakeLists.txt`、`op_kernel/tiling_key_radius.h`、`CMakeLists.txt`、`README.md`。
`workspace_bytes = 0`；无 `PRINTF` / `getenv`。
