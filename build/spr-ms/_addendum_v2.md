
---

# 13. v2 增量：**覆盖本文件 §6 / §7 的选路判断**（2026-11-26 00:2x）

> 本文件 §6 我选了「路线 A：稠密化候选表示」，§7 给了它的容量账。**跑完实测探针后，A 的前提被推翻了一半**：
> cells 臂**已经**是一个空间索引（`RadiusQueryCells`，128 格 × 全量重扫），而 c4/c5 在判题机上**根本不进**
> `RadiusGridScan`。所以"给稠密臂加空间结构"对 c4/c5 是**重复建设**。下面按证据重排。

## 13.1 一句话修正

**四格的共因不是"候选表示不稠密"，而是"每查询一条标量尾巴"（`F`）；而在 cells 臂里这条尾巴的最大单项
是 `k − 命中数` 个空槽的逐槽标量 GM 存。** 空间索引这条路对 c4/c5 已经用上了，再叠一层没有边际。

## 13.2 `F` 的统一量化：**85% ~ 93% 的差距全在这一项**

用「实测 µs ÷ 每核查询数 − 建模的候选工作量」反解 c4/c5/c6 的每查询固定价 `F`：

| 格 | 实测 µs | 每核查询数（bn=40） | 每查询总 cycle | 候选工作量（建模） | **反解 `F`** | 对手的等价量 |
|---|---|---|---|---|---|---|
| c6 | 385.774 | ~175 | ~2 001 | ~140 | **~1 860** | ~300 |
| c4 | 584.988 | ~150~250 | ~2 100 | ~350 | **~1 750** | ~300 |
| c5 | 266.638 | ~128 | ~2 100 | — | **~1 750** | ~250 |

（周期按 910B2 的 AIV 主频折算；`m` 见 §3 与 §13.3。单位：**cycle / 查询**。`[UNVERIFIED]`：主频与每核查询数
都有 ±30% 的不确定度，但 `F` 的量级在三个格上一致，这是本条结论的强度所在。）
仓库自己的拟合值 `F ≈ 1400 cycle/查询`（v722 在 c5 上反解）与上表同量级 ⇒ **两条独立路径互证**。
对手在同样三格上的等价量是 **202 ~ 307 cycle/查询** ⇒ **对手的 `F ≈ 0`**。
⇒ **`F` 占差距的 85%~93%。把候选再造得稠密，最多动那 7%~15%。**

**这条直接解释了 §0.1 那句「别人只是发射便宜」为什么是错的**：别人不是发射便宜，是**每查询没有标量尾巴**。

## 13.3 `m_c4 ≈ 1.0e4`：两条独立佐证

1. 简报的暴力上界（0.87 ms 稠密 roofline）反解；
2. 仓库自己的 `T_base = ρ·m·n`（ρ = 0.156 cycle / 第（query, point）对），代入 n = 2e4、判题机 20 核 ⇒ `m ≈ 1.0e4`。

⇒ 后面所有「每核查询数 = m/40」的账都用 `m_c4 ≈ 1.0e4`（`[UNVERIFIED]`，反证条件：若 `v438` 式扫描块数探针
给出 c4 的块数 ≠ `n/2048` 的整数倍序列，则 `m` 需重估）。

## 13.4 官方指令价表（`[DOC]`，逐字摘自 CANN 官方"Vector 指令理论性能汇总"，Atlas A2/A3）

| 指令 | float 吞吐 | 换算 | 结论 |
|---|---|---|---|
| `Compare` / `CompareScalar` | **64 el/cycle** | 0.0156 cyc/el | 掩码生成**免费** |
| **`GatherMask`** | **32 el/cycle** | **0.031 cyc/el** | 448 lane ⇒ **14 cycle** |
| `Gather` | **5 el/cycle** | 0.2 cyc/el | 比 `GatherMask` 贵 6.4× |
| `Sort32` / `MrgSort` | **2 el/cycle** | 0.5 cyc/el | **排序族绝不能用**（这条替我们封死了一整族方案） |
| `Duplicate` | 64 el/cycle | | |
| `Cast` int32→int64 | 32 el/cycle | | 本包 v1035 用的就是它 |
| `DataCopy` UB→UB | 256 B/cycle | | |
| `GetBitCount` / `CountLeadingZero` / `GetSFFValue` | **CPI = 1** | | 位运算基本免费 |
| `Brcb` | 8 in / 64 out | | |

**两条直接后果：**

1. **§0.1 里「`gatherb` ≈ 1.5 µs/核」这个归因是错的，错 1.5~2 个数量级。**
   官方 `GatherMask` float = 32 el/cycle ⇒ 447 lane = **14 cycle**，不是「447 lane × 1~2 cycle」。
   ⇒ 那 3.05 µs 里被记在 `GatherMask` 头上的部分**必须重新分配**（候选只剩：标量回读 + 标量 GM 存）。
   这是四格成本归因的一个**硬修正**，也解释了为什么"截短 `GatherMask` calCount 省 lane"那条线一分钱不省（`v648` 之后已验证）。
2. **掩码/位运算维度上，"读 64 位一次而不是 32 位一次"是免费的**（`GetBitCount` 等 CPI = 1）⇒
   v1034 那条配对机制在**指令价**上成立；它退役的原因不是价，是**覆盖面**（§13.5）。

## 13.5 🔴 覆盖探针：**c4/c5 走 cells 臂，c6/c3 走 GridScan**（实测，非推理）

`build/spr-ms/_mutprobe.py`（变异测试：把待测分支的产出改坏，看哪一格的输出随之改变），bn=40 判题拓扑：

| 探针 | 变异点 | 结果 |
|---|---|---|
| v1034（`RadiusGridScan` 的 `segGate` 支） | `nh = 0` 清空命中取出 | **c6(k≥24)：执行；c3(k=128)：执行；c4/c5：不执行** |
| v1035（`RadiusCellGroup` 的空槽回填） | `-1` → `-7` | **c4/c5：执行；c6：不执行；r=2.0 稠密：不执行** |

⇒ **判题机的 8 格里，两条臂是干净分工的**：
`armWorth` 判据 `n(ρ − 6/cells) > F + n·cells/m`（ρ=0.156、cells=128、F=1400）把
**c4（+355）、c5（+3755）** 收进 cells 臂，把 **c3（−1012）、c6** 留在 GridScan。
（c3 的 −1012 与仓库 `v725/v726` 笔记里逐字写下的数字**完全一致** ⇒ 判据读法自证。）

**由此纠正一条仓库内流传的错误说法**：`v998-vecout/NOTES.md` 说「c3/c4/c5/c6 走 `segGate` 分段支」——
在 v940 基线上**不成立**。任何继续改 `RadiusGridScan` 的包，对 c4/c5 都是零覆盖；
反过来任何改 cells 臂的包，对 c3/c6 是零覆盖。**这条应当写进 AGENTS §0.4 的进臂路由表。**

## 13.6 修正后的路线（取代 §7）

| 格 | 实际执行的臂 | `F` 里最贵的单项 | 该动的地方 |
|---|---|---|---|
| **c4 / c5** | `RadiusQueryCells`（cells） | **空槽回填 = `(k − 命中)` 次标量 GM 存 ×2**（`RadiusCellGroup` L1682–1685） | **已建包 `v1035-celltailvec`** |
| c6 | `RadiusGridScan` | `segGate` 支每（查询, 块）的 `nseg` 次标量掩码字回读 + 逐命中取出 | `v1034-seg64pair`（覆盖面太大才够本，单发不值） |
| c3 | `RadiusGridScan`（仅当 `k=128`） | 同 c6 | 同 c6 |

**为什么"写回"此前没人做**：`v649-outprefill` / `v650-coldprefill` / `v626-vecfill` / `v604` / `v606` / `v608`
**全部改在 `RadiusGridScan` 侧**，而 c4/c5 一次都不进那条臂。AGENTS §0.7 第 3 条据此写的
「铺底 / 写端整族关闭」**只对 c3/c6 成立，对 c4/c5 不成立** —— 这是本次最重要的发现。

## 13.7 本包（`v1035-celltailvec`）的账

- **机制**：`RadiusCellGroup` 收尾的空槽 `(-1,-1)` 回填，从**逐槽标量 GM 存**改为
  「`Duplicate<int32>` 铺 −1 → `Cast` 成 int64 → **2 次 `DataCopyPad`** 整段搬」。
  四个 API 形态**逐字抄自本文件既有代码**（L1581 / L1583 / L1594 / L1597），不引入任何本文件没跑过的调用。
- **五道 fail-closed 闸**（`k ∈ (0,256]`、`k%4==0`、`slot%4==0` 即 **32 B 基址对齐**、长度 32 B 整倍、GM 指针对齐）。
  第 3 条正是 `v863-qtile` 死亡的那条，这次显式挡在入口。
- **预期**：c4 `585 → 340~470 µs`、c5 `267 → 175~225 µs` ⇒ **均分 +0.5 ~ +1.5（中值 +1.0）**。
  单价依据 `DECOMP_1124.md` 的 24 cycle/次；但 c4 每查询总价只有 ~1 470 cycle ⇒ **24 偏高**，
  故区间取 8~24 cycle/次。`[UNVERIFIED]`
- **门禁**：`_suite_vec` **29/29**、`bn=40` 8 用例 **8/8**、变异探针确认 **c4/c5 执行**、CRLF 0、+4 224 B。

## 13.8 本次**否掉**的（连同理由，避免后人重走）

| 方案 | 否掉的理由 | 强度 |
|---|---|---|
| 把 `v775` 的 64 位配对搬到 `segGate` 支（= `v1034`） | 覆盖面只有 c6（+c3 若 k=128）⇒ 上限 +0.1 均分 | **实测** |
| 排序族（`Sort32`/`MrgSort`） | 官方 **2 el/cycle** ⇒ 比稠密臂本身（0.156 cyc/对）还贵 | **官方文档** |
| `Gather` 做候选压实 | 官方 **5 el/cycle** = 0.2 cyc/el ⇒ 比现有稠密路径贵 | **官方文档** |
| 空间重排进 c4 | `x` 131~196 KB / `n` 上限 2.4e4 ⇒ UB 放不下两份；被迫走 `Gather`（0.2 cyc/el）⇒ 吃掉的正好是省下的 | 容量+官方价 |
| query-tile（`v861`–`v864`） | `v863` 真机：WA prec 0.999675 且**慢 6%**；`v864` 从未发 | **实测** |
| `blockDim` / 发射侧 | `AIV_ONLY` 零收益（`v983`）、`blockDim` 四扫已定 20 | **实测** |

## 13.9 §10 补：外部依据（我搜了什么、结论是什么）

> 简报禁止只在该给的思路里挑，所以这一轮搜的是**算法族**与**官方性能实践**两侧。

1. **官方 Vector 指令理论性能汇总**（上表全部数字）——
   <https://asc.gitcode.com/api/appendix/vector_instruction_theoretical_perf_summary.html>
   ⇒ 拿到逐指令 el/cycle，第一次能把四格的 3.05 µs 按**指令**而不是按"感觉"分账，并否掉排序/`Gather` 两族。
2. **官方"基于全局掩码复用的计算性能优化"（优先级 高）**——
   <https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/vector_compute/mask_reuse_optimization.html>
   ⇒ 逐字：每次带 `isSetMask=true` 的 vector 调用会重复 `SetMaskCount`+`SetVectorMask`+`ResetMask`+`SetMaskNorm`
   = **每次调用 4 cycle**；全局设一次掩码、后续传 `isSetMask=false` 即可。官方示例：180 次连续 `Adds` ⇒ 省 **720 cycle**。
   **对我们的意义**：c1 已实测「全部查询的 8 条向量算术 + `CompareScalar` ≈ 0」（`v637`），
   所以这条**不是 c4/c5 的钱**；但它给"小计算量场景下掩码开销占主导"下了官方背书，
   与 §13.2 的 `F` 归因（标量尾巴而非算术）**方向相反地互证**：算术确实便宜。
3. **`GatherMask` API 参考** —— <https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/compare_and_select/GatherMask.html>
   ⇒ 确认 `src1Pattern`、`reduceMode` 与 32 lane 掩码的边界，用于判断 `v1034` 的配对是否越界（结论：不越界）。
4. **`core_count_kernel_type.html`** ——
   <https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/core_count_kernel_type.html>
   ⇒ 官方确认「同地址访问冲突」「头开销随核数增加」，与 `t0(B) = 3.547 + 0.0812·B` 方向一致；
   但**官方不给量化比例**，所以这条只能定性。
5. **未能取到**：GitHub `cann`/`ops-nn` 里没有与本问题（fixed-radius first-K）同构的算子；
   公开的 GPU fixed-radius NN / collision-detection 文献（cell list / spatial hashing / LSH）**全部指向
   "先建 cell list 再逐查询查邻格"** —— 而这**正是 `RadiusQueryCells` 已经在做的事**。
   ⇒ 从算法族角度看，**c4/c5 已经站在正确的一族上，差距不在族，在每查询的标量尾巴**。
   这条与 §13.2 的 `F` 结论相互独立地指向同一处。

## 13.10 给 lead 的三条

1. **先发 `v1035-celltailvec`**（预期均分 +0.5~+1.5，中值 +1.0）—— 它打的是 c4(6.85×)/c5(3.96×)，
   且是**唯一一条"改动落在 c4/c5 真正执行的臂上"的候选**。预登记判据见其 `NOTES.md` §5（6 条，含退役条件）。
2. **`v1034-seg64pair` 不发**，但它的副产品 `build/spr-ms/_mutprobe.py` 建议升格为常设工具：
   AGENTS §9 ⑳ 要求"报告哪几格真的执行到"，而这个变异探针**比每核 `ok` 计数更强**（对任意分支都适用）。
3. **`AGENTS.md` 有两处需要改**（我不动冻结区，只报告）：
   (a) §0.7 第 3 条「铺底/写端整族关闭」→ 限定为"对 c3/c6 成立"；
   (b) §0.4 进臂路由表补一句 `armWorth` 判据把 c4/c5 收进 cells 臂、c3/c6 留在 GridScan。
