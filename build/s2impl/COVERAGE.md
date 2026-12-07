# 覆盖证据：cells 臂的 8 个用例到底有几个真跑新分支（变异测试）

> 交付包：`ops/radius/v1013-cellcmpt3`（S1+S2）、`ops/radius/v1012-cellcmpt2`（S2 单独）。
> 工具：`build/s2impl/cover_mut.py`（**不碰交付包**：把内核复制到 `build/s2impl/mut/`，注入一行破坏，
> 再用 `build/_suite_cells.py` 的同一份逻辑跑 8 个用例；套件源码只被替换了 `KERNEL`/`HERE` 两个常量）。
>
> 逻辑：新分支若**被真跑**，破坏它必然让 A/B 列结果分叉 ⇒ 套件必须 FAIL；
> 若它是死码，破坏它不可能改变任何输出 ⇒ 套件仍 PASS。这就是"空覆盖"的判别器。

## 结果（2026-11-25，`python -B build/s2impl/cover_mut.py`）

| 变异 | 注入位置 | 捕获（FAIL） | 结论 |
|---|---|---|---|
| **M1** `rows := st`（所有行指向 slab 首个点） | `RadiusCellScan` 内 1 行 | **7 / 8** | 新解交错循环逐 lane 执行 |
| **M2** 批步长 `u.nc → 2*u.nc` | `RadiusQueryCells` 分批循环 | **7 / 8** | 分批/格枚举真执行 |
| **M3** `__builtin_trap()` | 紧跟 `RadiusCellUB u;`（= S2 代码起点**之前**） | **7 / 8** | 7 个用例进到了 S2 起点 |
| **M4** `__builtin_trap()` | `RadiusQueryCells` 函数体第一行（入口闸**之前**） | **8 / 8** | 8 个用例都进了该函数 |

M3 与 M4 的差集是唯一的关键读数：**`cells-c4like-k8` 进了函数、但在既有入口闸（L1743–L1786，
两个包**逐字节未改**的区域）里 `return false` 退回标量链** ⇒ 它对 S2 **零覆盖**。

> ⚠️ 如实更正一个口径：任务书里"`v1010` 的 8/8 个 cells 用例真跑新分支"应读作 **7/8**
> （`cells-c4like-k8` 那一格从来就没进过 cells 臂 —— 这是父包既有的性质，不是 S2 造成的；
> M4 证明它进了 `RadiusQueryCells`，M3 证明它没走到 S2 起点，差别在 L1743–L1786 那段
> 两个包逐字节相同的入口闸）。M1/M2 在 k8 上同样不可见，三条独立变异互相印证。

## 逐用例（M1 注入后）

```
cells-c4like-k64       A==B: False  首个差异 @ offset 182
cells-c4like-dense64   A==B: False  首个差异 @ offset 135
cells-c4like-k8        A==B: True            <-- 不进臂（见 M3/M4）
cells-c4like-k128      A==B: False  首个差异 @ offset 376
cells-c4like-d3-k32    A==B: False  首个差异 @ offset 102
cells-c5like-f16-k64   A==B: False  首个差异 @ offset 198
cells-c5like-f16-d2    A==B: False  首个差异 @ offset 71
cells-ign-k16          A==B: False  首个差异 @ offset 46
RESULT: FAIL   (7 个用例不一致 / 共 8)
```

**所以"四道门全绿"不是空覆盖**：7 个用例、覆盖 `DD=2/3`、fp32/fp16、`k=16/32/64/128`、
稀疏(`r=6.0`)/稠密(`r=2.0`)、`ignore_same_index` 开/关，全部逐 lane 走过 S2 的
slab-外/cell-内循环与按格分区的 `packed/ys/counts/rows`。

## 结论对判题的映射（`[UNVERIFIED]`）

判题 c4/c5 的形状（`n≈20480 / 61440`、`m≈5.1e3~6e3`）与本地 7 个"进臂"用例同档
（`n=16384…61440`、`m=5100…20000`）；c6（`n<8192`）的 `armWorth` 恒负、从不进 cells 臂，
本包与父包同样不受影响。⇒ 本地覆盖对 c4/c5 有意义，对 c6 是零覆盖（父包亦然）。

## 最可能一枪打死本改动的读数

`xslab` 2048→1024 让**点集侧迭代数与 DMA 次数各 ×2**，`slab` 2048→512 让 **y 侧 DMA 次数 ×4**。
若真机"每次迭代固定价（DMA 发起 + `PIPE_ALL`）"远大于模型里的 300 cycle，则 −81 µs 的
permute 收益会被吃掉。判据：**c4 ≥ 490 µs ⇒ 停线**（模型"解交错占建候选 78%"被推翻）；
**c4 与父包持平 ⇒ 固定项吃光了收益**，应回到"`xslab` 保持 2048、只把 4 格塞进一次 slab"的变体。
