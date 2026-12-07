# 四份 radius 实现能否直接拿来发平台 —— 裁决

**时刻**：2026-12-05 17:3x · **裁决人**：`lead`
**触发**：用户指令「检查下这几份 radius 符不符合题面语义和门禁，符合的话直接拿来发平台检测一下」

## 裁决：**不能。三个独立否决，每一个单独即致命。**

| # | 否决项 | 证据 |
|---|---|---|
| 1 | **ISA 不存在于我们的目标芯片** | 四份全部用 `__simt_vf__` / `AscendC::Simt::VF_CALL`；`ty-gnn` 内核注释逐字 `Ascend 950PR, arch 3510`。我们判题机是 `ascend910b` = arch22 |
| 2 | **不是算子提交形态** | 四份 host 都是 `torch::Tensor radius(torch::Tensor x, torch::Tensor y, torch::Tensor ptr_x, torch::Tensor ptr_y, double r, int64_t max_num_neighbors, bool ignore_same_index)` —— PyTorch NPU 扩展；自己 `aclrtCreateStream`、`torch::empty`，末尾 `torch::nonzero` + `index_select` 在 **host 上压缩 `-1`**。没有 `ASCENDC_TPL_ARGS_DECL` / `tiling_key_*.h` / `GET_TILING_DATA` |
| 3 | **契约不符** | 他们的 `‖x−y‖ < r` 严格、`max_num_neighbors` **随机**截断、输出紧凑 `[2, E]`；我们 `dist² ≤ r²`、**x 升序扫描序前 k**、`(-1,-1)` 填充、int64、`workspace` 严格 0 |

## 否决项 1 的两条硬证据

### (a) 我们的目标芯片，写在自己的源码里

`ops/radius/v2564-nettabcap/op_host/radius.cpp` **L316**，逐字：

```cpp
.AddConfig("ascend910b");
```

⇒ 目标 = **Ascend 910B = arch22 = Atlas A2**。

### (b) 比赛仓自己的文档说 SIMT 在 arch22 上不存在

`build/opscomp/gcw-comp/04_tasks/01_community-task-2026/tasklist/算子实操工坊-北京-aclblasSgbmv算子开发(A2A3)/H_hhewr/docs/design.md` **L27**，逐字：

> 因此本任务不是"从零新增算子"，而是**为已有算子补齐 arch22（A2/A3）实现**。arch35 版本采用 SIMT 编程模型（`__simt_vf__` / `asc_vf_call` / `threadIdx`，依赖 `simt_api/asc_simt.h`），**该模型在 arch22 上不可用**——经全仓检索确认，`blas/*/arch22/` 下无任何文件引用 SIMT 头或 `asc_vf_call`，arch22 统一使用经典 Ascend C SIMD（MEMBASE）模型（`TPipe` / `TQue` / `LocalTensor` / `DataCopy` / `Mul` 等向量指令）。**故 arch22 实现需按 SIMD 模型重新设计，不能复用 arch35 内核代码**

⇒ **同一批比赛组织者，对「arch35 的 SIMT 代码搬到 A2」这件事给出的官方结论，就是「不能复用」。**

## 顺带推翻我们自己的一个用法（重要）

`raddocs` 的交付里，KuaaMU 的实测数字被标为 `[950PR + 社区契约]`。
既已确认 arch 不同，则：**四份设计文档里的所有实测时间/加速比，全部是 950PR 另一颗芯片上的读数 ⇒ 一条都不能当我们的目标值、一条都不能进算式。**

连带作废：我给 `qtilewide` 的那句

> 「T-SIMT `43.9 ns ≈ 57 cycle`，我们 `F ≈ 1400 cycle`，24× 的唯一解释是 `1024 线程/核 vs 64 lane/核 = 16×`」

是**跨 ISA（SIMT vs SIMD）+ 跨芯片（950PR vs 910B）**的比较。**「16× 线程宽度」这个归因作废**，已发消息撤回。
（query-tile 方向本身仍成立，但依据必须换成我们自己的：`AGENTS.md` §0.2 的「查询维仍逐查询串行」＋ §0.1 段③的「每查询一次 V→S」。）

## 这条的代价与收益

- **代价：0 发炮。** 全部靠 grep 我们已有的语料 + 一行我们自己的源码。
- **收益：永久关掉一条会吞掉很多炮的线。** 因为 arch35 SIMT 代码长得很像"正确答案"（注释完整、有验收说明、有实测表），一个不做 arch 检查的人会花几十炮去适配它。
- 也解释了 `radcode` 的「零个 `TBuf`/`TPipe`/`TQue`」：**SIMT 线程直访 GM，本来就不用 UB 缓冲**。那不是他们的缺陷，是另一种编程模型。所以「UB 元数据是空集」这条不该读成"他们写得烂"。

## 升格为纪律

> **看到一份外部实现，第一件事是查 arch 与编程模型，第二件事才是查算法。**
> `arch35 / 950 / SIMT（__simt_vf__ / VF_CALL / asc_vf_call / simt_api/asc_simt.h）` 的代码，
> 在我们的 `ascend910b / arch22` 目标上**一条都用不了**，包括它所有的实测数字。

## 已查过、确认没有的东西

- `build/opscomp/gcw-comp`（8 746 文件，全比赛仓镜像）里 **只有** `04_tasks/01_community-task-2026/tasklist/08-7-radius` 一个 radius 目录，**其下只有 `docs/design.md`，没有任何代码**（与 `raddocs` 的独立结论一致）。
- 全仓无 `tiling_key_radius.h` / `radius_kernel*.cpp` / `radius_tiling.h` ⇒ **没有官方的 radius 提交包可对照**。

---

# 附：SIMT 到底是编译器还是硅？—— 逐字核实

**用户追问**：「虽然用不了SIMT，但是你全网搜索一下有没有什么东西可以把那个搬过来？或者说那个只是编译器的影响，实际上写成机器码还是可以跑的？」

## 结论：**是硅，不是编译器。而且"写机器码"这条路在本赛制里根本不存在。**

### 证据 1（架构描述，逐字）

<https://asc.gitcode.com/guide/programming_guide/advanced_programming/advanced_ai_core_programming_model/simd_simt_hybrid_programming/overview.html>
（master，commit `edda3b16cf2f`，构建于 **2026/12/05 16:13:14**）

> 为提升向量计算在复杂控制流、离散访存等场景下的编程灵活性，在SIMD与SIMT深度融合的混合编程架构中：矩阵计算单元延续SIMD设计，**向量计算单元则在SIMD基础上引入SIMT能力**。这一设计确立了以SIMD为主、SIMT为辅的混合编程模型。
>
> 说明 该编程模型适用于如下型号：
> - **Ascend 950PR&950DT系列产品**

⇒ 是**向量计算单元这个硬件部件**在 950 上新增了 SIMT 能力。910B（arch22）的同一类部件没有。
⇒ 「只是编译器开关」被否定。

### 证据 2（API 产品支持表，逐字）

<https://asc.gitcode.com/api/SIMD-API/c_api/reg_compute/vf_call/asc_vf_call.html>

> `asc_vf_call` ## 产品支持情况 ## **Ascend 950PR&950DT系列产品：支持**

⇒ 只有 950 系列。没有 A2、没有 A3、没有 910B。

### 证据 3（第三方独立记载）

[DeepWiki: SIMT API](https://deepwiki.com/xiaobingling93-pixel/cann-asc-devkit/3-simt-api)
> The SIMT (Single Instruction Multiple Threads) programming model provides a high-level abstraction for executing parallel kernels on **Ascend 950PR/950DT NPUs (dav-3510/5102 architectures)**.

⇒ `dav-3510` / `dav-5102` 是**芯片架构代号**，不是编译器选项。

### 为什么「写机器码」也不行（两条，各自独立就够）

1. **赛制上没有这条路**：我们只提交 **4 个 C++ 源文件**（`*_tiling.h` / `tiling_key_*.h` / `op_host/*.cpp` / `op_kernel/*.cpp`），由**平台**编译；不能提交二进制、不能加编译选项、不能链接自造库、自造头文件不上传（`AGENTS.md` §3①）。
2. **硬件上没有这个东西**：SIMT 需要每线程的上下文/状态，910B 的向量单元没有这套硬件。机器码只能在硬件有的东西上换编码，不能在硬件没有的东西上变出来。

## 但 SIMT 的收益不是没查清 —— 已查清，且已在合法形态下试过，**结构性不可达**

SIMT 对 radius 的价值 = **一条查询一个线程 ⇒ 查询间零同步、各自维护自己的 K 列表**。
它的 SIMD 等价物是**循环转置**（外层 = 点升序，lane = 查询），即 `q-tile`。已派 `qtilewide` 专门做，结果：

- **lane 总量守恒**：`Q·n·d/64 = 3n` 条向量 op，转置前后**完全相同**（我在派工时就给了这条算术）。
- **收益只来自摊薄每查询固定开销**，而 `X_fixed` 实测只有 **332 cycle/查询**，整条 body 只有 **239 cycle** ⇒ 「`X ≥ 600`」门槛**物理上不可达**。
- **UB 预算把所有 `(Q, NB)` 组合杀光**：`Q=64` 只剩 `NB=128`（块访问 ×16 = 自杀）；`Q=16` 要 `NB=512`（`v381-nb512` 已判负）。
- **致命的一条**：`Q ≤ nq ≈ 4–7`（host L251 `cap=12` ⇒ 每核只有 4–7 条查询）⇒ **64 条 lane 里 89 % 恒空**。转置在 `blockDim=20` 下结构性不可能。

⇒ **q-tile 关闭，理由是结构（每核查询数太少），不是"没努力"。**

## 换来的真东西：两个 agent 独立指向同一处

- `qtilewide`：`X_fixed = 332 cycle`，其中 **219 / 332 = 66 % 是每查询那 3 次 GM 标量读 `y[0..2]`**（3 × 73 cycle）。
- `vskill`（独立，全核 V→S 台账）：唯一「有量级、且不碰 `v838` 那道坎」的点 = **每查询 3 条 GM 标量读 = 219 cycle/查询**，并指出 `v2564` 自己在 A 段**已经用 `DataCopyPad` 把数据搬进 UB 了**，只是没铺到 `y` 上。

⇒ **两个独立标的同一处 ⇒ 下一发炮 `v2571-yub`：把 `y` 的坐标用 `DataCopyPad` 一次性搬进 UB，杀掉每查询那 3 次 GM 标量读。** 已按此下令施工。
