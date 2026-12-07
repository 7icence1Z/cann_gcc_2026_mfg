# PLAN —— 标量尾巴普查（scalarhits）

生成者：subagent `scalarhits`；生成时间：2026-11-26 05:4x
唯一可写区：`build/cb01/scalarhits/`。不建变体包、不改既有文件、不上平台、不 git 写。

## 0. 本任务的性质

**画地图，不做优化、不做测量、不做设计。** 产出 = 一张"逐命中/逐候选/逐查询用标量干"的区域表 + 判词。

## 1. 普查对象（先按"进臂路由"排序，再按"臂内自顶向下"）

不照抄题面给的名单：**先用 `RadiusRunRange`（AGENTS §0.4 给的是 L1798–1867）读出现行路由**，
路由指向哪些函数，就普查哪些函数；路由表里没提但在 cells 臂内部被调用的（`RadiusCellGroup` / `RadiusCellUB` / `RadiusCellRows`），
按调用链补进来。**名单以我读到的为准，最后在 CENSUS.md §0 里列出"实读到的函数清单"与"计划外新增/未读到的"。**

| 顺序 | 对象 | 目的 | 预算（radius.cpp 行） |
|---|---|---|---|
| 1 | `RadiusRunRange` 路由块 | 定臂、定格可到性依据 | 70 |
| 2 | `grep` 全仓函数定义清单 | 拿到真实行号，不猜 | ~0（只 grep） |
| 3 | `RadiusCellExact` | 逐命中标量循环（题面点名 L1603） | 90+60 |
| 4 | `RadiusCellRows` | 每查询建盒 / 行扫 | 50 |
| 5 | `RadiusCellUB` | 同上 | 45 |
| 6 | `RadiusCellGroup` | cells 臂外层：逐查询/逐槽 | 70 |
| 7 | `RadiusQueryCells` | cells 臂入口：逐格/逐查询 | 70 |
| 8 | `RadiusGridScan` | 掩码字标量扫描（`if (!segGate)` 两读点） | 110 |
| 9 | `RadiusScanChunk` | grid 臂内层 | 60 |
| 10 | `RadiusVecGateScan*` | grid 臂的掩码→命中标量取出 | 80 |
| 11 | `RadiusRunSegVecF32` | seg 臂 | 60 |
| 12 | `RadiusScanQuery` | 纯标量回退臂 | 50 |
| 13 | 写路径（`RadiusWriteRow*` 之类，若存在） | 逐命中标量 GM 存 | 60 |
| 14 | `v1231-idrow`（8 槽向量写） | 唯一"现成替代品"候选 | ~80（非 build/，计入） |

**硬预算：radius.cpp ≤1200 行。** 超了就停，写"未读到"。

## 2. 阅读纪律

- 每一段读完 **立刻 append 到 `CENSUS.md`**，不攒到最后（CENSUS.md 是活文件）。
- 每次 `read` **只读一个函数、≤90 行**；禁止通读 2201 行。
- 行号只写我这次真读到的。读不到（模板实例化 / 只在别处定义）写"未读到"。
- 每段读完在 CENSUS.md 记一行 `[已读 Lxxx–Lyyy, N 行]` 作为预算台账。

## 3. 判据来源（引用，不重测）

- `FACTS.md` §51（c6 掩码字标量扫描，插桩确认）
- `build/cb01/rowcov/REFUTE_c4.md`（c4 每查询 627 点、2.61 cycle/点、0.126 = 8/64）
- `AGENTS.md` §0.3 / §0.4（逐格形状、路由、`v1231-idrow` 覆盖）
- 本仓无 NPU/CANN ⇒ 一切 cycle 标 `[反解]` / `[UNVERIFIED]`，带依据 + 反证条件。

## 4. 交付

1. `CENSUS.md`：表（10 列）+ 判词（≤400 字）
2. `PORTS.md`：只列"已有现成向量化实现可移植"的行（源实现行号 / 目标位置 / 结构障碍 / 会不会真快 + 反证条件）
3. 最终答复里的 ≤200 字"给下一个实现者的话"

## 5. 状态（**全部完成，06:2x 收口**）

- [x] 路由（`RadiusRunRange` L1799–1874）
- [x] cells 臂（`RadiusCellLoad/Rows/Exact/Group` + `RadiusQueryCells`）
- [x] grid 臂（稠密路 + 分段路 + 落盘 + 查询开场）
- [x] seg 臂 + 标量回退（`RadiusRunSegVecF32` = 纯包装；`RadiusScanQuery` 逐点）
- [x] 写路径（`RadiusPut` / `RadiusPut2` / `RadiusGridSink` / burst 攒批 / `DataCopyPad`）
- [x] `v1231-idrow` 对照（该包 L1270–1446，含 `rowOK` 门与 8 槽写）
- [x] `PORTS.md`（7 条）
- [x] 判词（CENSUS §5，≤400 字）

## 6. 计划表的实测修正（读之前不知道的）

| 计划行 | 实际 |
|---|---|
| #9 `RadiusScanChunk` | **不存在**。本版只有 `RadiusScanBlock`(L330) / `RadiusRunRangeBlocked`(L438)，且我**未读**（预算） |
| #13 "写路径 `RadiusWriteRow*`" | **不存在**。写路径只有 `RadiusPut`(L154) / `RadiusPut2`(L930) / `RadiusGridSink`(L905–926) + 两处 `DataCopyPad`(L1389/L1594) |
| #14 `v1231-idrow` | 读了 L1270–1446（86 行），比计划多 6 行；**探到一处两份文档互相矛盾的关键量**（`segGate` 在 c6 上的真假），见 `PORTS.md` P3 障碍 2 |
| 预算 | `radius.cpp` 实读 **1 002 行 / 1 200**（其中 60 行是重复读到同一段，已记在 CENSUS §1）；加 `v1231-idrow` 148 行 = 1 150 |
