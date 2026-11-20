# 对手为什么快 3 倍 —— radius 对手材料纯调研（只读）

> 任务：从对手 radius 设计文档里挖"为什么比我们快 3 倍"。**未提交、未碰远端/NPU、未改 `ops/`/`tools/`/`data/`/`shotlog.tsv`。**
> 标注：`[原文]`=带 `文件:行号` 的原文；`[推断]`=无直证，我自己推的；`[本仓]`=引用本仓已有实测/文档。
> 写的日期 2026-11-20。所有引用行号已逐行回原文核对（本文写作时有脚本验过）。

## 0. 先说最要命的一件事：那 4 份"对手文档"不是我们这个赛题

| 事实 | 原文 |
|---|---|
| 它们是 **2026 年 8 月 CANN 社区任务**《radius 算子开发》，落 `cann/ops-gnn` | `dump/KuaaMU_design.md:12`、`gcw_HFxe2py0_design.md:3`、`zhouzirui_design.md:733`（提交路径 `04_tasks/.../20260801-radius/`） |
| 硬件是 **Ascend 950PR**，走 **SIMT VF**（`__simt_vf__`、1024 线程/块） | `KuaaMU_design.md:201`「每个 SIMT 线程处理一个查询点，与 CUDA 参考的"一 query 一线程"完全同构」；`ty1202_design.md:77` |
| 输出契约是 **动态紧凑 `[2,E]`**（`masked_select`/前缀和压实），不是我们"每查询 K 定长槽 + `(-1,-1)`" | `ty1202_design.md:245-254`；`zhouzirui_design.md:404-407` |
| 超限截断**允许随机采样**；我们题面钉死"扫描序前 K" | `gcw_HFxe2py0_design.md:138`；`ty1202_design.md:270` |
| 它们的绝对数字全是 **ms 级**（A100 基线 / 950PR 实测），没有一格是 µs 级 | `KuaaMU_design.md:129`（kernel 4.4ms→1.5ms）、`gcw:397-401`、`ty1202:380-384`、`zhouzirui:595-601` |

⇒ **结论 1（必须先认）**：这 4 份文档**解释不了**我们 8 格 2.8–8.2× 的差距 —— 板子、契约、切分轴、验收口径全不同。
⇒ **结论 2**：真正能对上"µs 级格"的证据不在那 4 份里，而在**同题库里另外两支队的实测**（§Q2）。这是本次调研最大的收获。

**另：`refs/others/` 在磁盘上只剩一个 `README.md`**（里面写的是 `linalg_pinv` 提交包 37 文件，与 radius 无关）。
4 份 radius 设计文档的真身在 `refs/算子库_JSONL数据集/算子库_JSONL/code_cann.jsonl` 第 **4585–4588/7536–7539** 条，
已导出到 `build/research/web-recon/dump/`（`KuaaMU/gcw/ty1202/zhouzirui_design.md`，320/548/479/748 行）。本文行号均指这 4 个导出文件。

---

## Q1 对手的快来自哪几类机制（逐条，附省掉的是什么）

### A. launch / tiling / 包装层（**µs 格的钱都在这**）

| # | 机制 | 原文 | 省掉的是什么 |
|---|---|---|---|
| A1 | **空的 tilingkey 面**：布尔位并进 tilingkey，kernel 内运行期分支，"**避免重复实例化核**" | `gcw_HFxe2py0_design.md:244` | 每多一档模板 key = 多一份**完整 kernel 体**的指令足迹。我们 `ASCENDC_TPL_SEL` 是 `DT_X` 两档（`ops/radius/v373-ntab/op_kernel/tiling_key_radius.h:7-12`）⇒ 两份 98 KB 级实例 |
| A2 | 同上，**不用外部多档 key** | `KuaaMU_design.md:139`「…否则回退暴力扫描。无需外部 tiling 多档 key」 | 同上 |
| A3 | tiling **不当值传聚合结构**，按原始字节拷 GM、kernel 逐字段读 | `KuaaMU_design.md:125`「SIMT 启动路径不按值传聚合结构（已证实不可靠），改由 GM 指针传递」 | 每次 launch 的结构体拷贝。我们 `GET_TILING_DATA_WITH_STRUCT`（`radius.cpp:1587`）+ 52 B 结构（`radius_tiling.h:9-28`，13 字段）⇒ 这笔我们本来就小 |
| A4 | 核数**跟规模走**，不开满 | `gcw:240`「`coreNum=min(GetCoreNumAiv(), M)`」；`ty1202:222`「`blockNum=ceil(M/queriesPerBlock)`」（queriesPerBlock=256） | 每核唤醒的固定开销。我们 `block_dim=min(AIV,m)`（`op_host/radius.cpp:108-113`）⇒ 与 gcw 同形态，**不是缺口** |
| A5 | `workspace=0` | 我们 `op_host/radius.cpp:116-117` 已是 0 | 我们无缺口（rival 反而用 workspace，`zhouzirui:404-407`） |
| A6 | host 短路：空输入**不启核** | `ty1202:237`「空输入在 host 短路，不启动 kernel」；`zhouzirui:338`「EMPTY … 不启动 kernel」 | 一次完整 launch。**我们 8 格 N/M 全非空 ⇒ 对我们恒为 no-op，别抄** |
| A7 | stream 复用，不每次 `aclrtCreateStream/Destroy` | `KuaaMU_design.md:158` | 每次调用一次流创建。判题框架侧的事，kernel 层动不了 |
| A8 | **没有一支队观测到"空核 13 µs / 启动 15 µs"这种量级** | 4 份全文搜 `启动/µs/空核` 只有 `ty1202:258`「masked_select+stack 启动开销占比过高」一句，无量值 | ⚠️ 这一条是**负结论**：4 份里没有可用的"固定开销"实测（见 Q2，另有其队） |

### B. c4/c5/c6（ms 格，我们 5.3–8.2×）

| # | 机制 | 原文 | 省掉的是什么 |
|---|---|---|---|
| B1 | **候选块在外、查询 tile 在内**（被查 x 段从 GM 只搬一次，服务整个 tile） | `dump/team48_radius_poisson.md:18`「cand:2-5：候选块（被查 x 段）在外、查询点 tile 在内」 | 重复 GM 流量。**我们已有**：`qblk`="一次读点、QB 条查询复用"（`radius_tiling.h:23-27`、`op_host/radius.cpp:95-105`） |
| B2 | **27 邻域空间网格剪枝** | `gcw:406`「候选评估量从 `M·N_b` 降至 `M·27·avg_cell_pts`…约 8.8e8 次（较暴力法 ~4.3e9 降低 ~5×）」（**只是估算，无实测**）；`KuaaMU:119`、`zhouzirui:395` | 扫描总量。⚠️ **改枚举顺序 ⇒ 改 `c` 与头成员 ⇒ 破我们的契约**（`[推断]`，依据题面 L255"扫描序前 K"） |
| B3 | **升序 top-K + early-break**："一旦 `idx >= top[K-1]` 即 break（早停，**剪枝 4.8x**）" | `KuaaMU:180`（4.8× 是四份里**唯一有实测数的剪枝**） | 已满 K 之后的扫描。**我们已有**：`if (cnt == k) goto radius_done;`（`radius.cpp:289/296/303/310`） |
| B4 | `if (count == K) break;` | `ty1202:322` | 同上 |
| B5 | fp16：**整块一次 Cast**，不是逐元素解码 | `team48:20`「fp16 用 uint16 原始位 + 手工位解码 `RadiusHalfToFloat`（cand:21-41），整块只做一次 Cast（cand:553-561）」 | 逐元素解码的标量活。**我们有** `RadiusVecGateScanHalf`（`radius.cpp:720`） |
| B6 | 位打包掩码 + 逐位 emit | `team48:22`「Compare 出 bit-packed 掩码再逐位 emit（cand:680-703）」 | 每元素一次比较→一次写。同类：我们 `CompareScalar`+`GatherMask`（`radius.cpp` 内，官方 265 行同形态） |
| B7 | 大 K **流式落盘**：`CAP=512` 攒够就 Flush | `team48:23`「k>slotCap 走 ProcessBig 满缓冲即落盘（cand:443-538）」 | UB 驻留上限与一次性落盘。见 D1 |
| B8 | 反模式警告：**标量 `GetValue` 读 GM + 标量 `SetValue` 写 UB** 是"整版最慢段" | `team48:122`「radius agent 旧版 BuildPlanes 的标量 GM 写（agent:201-206）…把 GM 当随机访问内存逐元素读，N 大时每核串行 `n×d` 次标量 GM 读，是整版最慢段；cand 版改为 `DataCopyPad` 整块进 UB 后标量只碰 UB」 | — |

⚠️ **四份里没有一份提出"密度自适应 / 两趟变一趟"**；B2/B3 就是它们全部的算法加速，且 B2 破我们契约。

### C. c1/c2/c7/c8（我们 2.8–3.2×，tbest 5.2–7.1 µs）

| # | 机制 | 原文 | 说明 |
|---|---|---|---|
| C1 | 小规模走**单 kernel brute-force，不建索引** | `zhouzirui:696`「小规模/F>3 走单 kernel brute-force，避免建索引开销」；`ty1202:77`「避免了网格建表、排序、前缀和及多 kernel 调度开销」 | 我们已不做网格；但**我们每核还在造 2×2048 项标量表**（`[本仓]` AGENTS §0 第 158 条：`NB=2048` 是唯一真源，每核 4096 次 `SetValue`） |
| C2 | 小 shape 走标量直通、**别上 Gather** | `electric` 库结论（Q2 表内 ebc1285b3f2f:14）「`SMALL_CASE_CAND=1024` 的标量直通是对的，`Gather` ~18µs 固定开销压死小 shape」 | 与 C1 同族：小 n 上任何"建表/打包"都是纯亏 |
| C3 | 少开核 | 同 A4；反向实测"每核 +0.065µs/核"、"小档 8→40 反向 +41%"（Q2 表） | `[推断]` 最多值 ~1 µs，非主因 |
| C4 | **没有任何一支队公布 ≤7 µs 的实测** | 4 份 µs 级数字为 0 | ⇒ c1/c2/c7/c8 的答案只能从 Q2 的"地板"推 |

### D. 写端

| # | 机制 | 原文 |
|---|---|---|
| D1 | 逐命中标量写候选缓冲，再前缀和 scatter | `gcw:333-335`「`candRow[count]=i; candCol[count]=j; count++`」+ `gcw:377-383` CompactKernel |
| D2 | 先写满 `[M,K]` int64，再 `masked_select` 压实 | `ty1202:245-254`「`rowBuffer`：INT64 `[M,K]`，初始化为 `-1`」 |
| D3 | 攒批流式写（`CAP=512`） | `team48:23` |
| D4 | **反面尺度**：多核细粒度跨步写 GM 是灾难 | `docs/01-前三名eigh代码研读-20261109.md:194`（C 队注释原文）「32 核 × 512 次 64 B 跨步写 ⇒ 1.6 万离散事务，HBM 拥塞 ~65 µs」 |
| **我们** | **逐 pair 两条 int64 标量 GM 写 + 两次区间判断，17 处调用点** | `radius.cpp:197-202`「`if (s>=a0 && s<b0) { o0[s]=vi; }`」 |

### E. 向量宽度 / 数据类型
- 四份**都没有 128 通道的概念**：它们没有向量域，只有 SIMT 线程（`KuaaMU:201`）。KuaaMU 自称的"F 维向量化"紧跟一句"对 F=3 展开为 3 条独立乘加"（`KuaaMU:265`）——**两句互斥**，实为标量 FMA（`[推断]`，同 `build/research/rivals/RIVALS.md:67-70`）。
- `D=3` **没人拆三个平面**：全是 `x+i*F` 连读 F 个分量（`gcw:328-332`、`ty1202:299-306` 9 条标量语句、`zhouzirui:400`）。
- 没有一份用 `MulAddDst`/FMA 融合（四份全文 `MulAddDst` 0 命中）。

---

## Q2 有队伍公布"每发一次算子的固定开销"实测吗？**有，而且不止一支**

⚠️ 关键：这些数**不在那 4 份 radius 设计里**（它们只有 ms），而在**同题库其它队写进 kernel 注释/实测报告**的原文里，
由本仓既有语料 `refs/算子库_JSONL数据集/.../docs_analysis.jsonl` 逐行保存。下表每行都可复核（`docs_analysis.jsonl` 按 `id` 定位）。

| 读数 | 原文 | 出处（`docs_analysis.jsonl` id / path / 行） |
|---|---|---|
| **空 kernel = 3.742 µs**，完整 = 4.14 µs，**榜首 = 3.482 µs**，噪声 ±0.26；⇒ 框架固定开销 ≈3.7 µs，内核净耗时 0.4 µs | 「空 kernel case1=3.742、完整 4.14、榜首 3.482」 | `e61146270fbb` / `48_我方radius与poisson逐行.md:134`（该文档自己转引 `PoissonNllLoss_优化经验总结.md` §0.2-1/§6.2；**该总结本体不在库内**） |
| **首 launch `aiv_scalar_wait_ib` 1.8 µs / 总 1.85 µs**；「判题环境每 dtype 组前 1~2 个用例为**冷启动**，耗时**几乎全由 kernel 指令足迹决定**」 | rival kernel 注释原文（`op_kernel/…cpp:23-49`，`msOpProf` 实测） | `4ea004502a59` / `76_官方赛季剩余族A对照注释.md:49` |
| **手工 DMA 取 TilingData = 省 ~3 µs/launch**（"通用"） | 「sb/GDUT `ReadTiling` :199-228 —— 省 ~3µs/launch」 | `4ea004502a59` / 同上 `:324` |
| **2560 次标量 `SetValue` ≈ 20 µs**，改 7 条向量指令替掉（"gate shape 上最大的一笔固定开销"） | ceprei 队 `pack` 重排表 | `5c0fe92902a7` / `37_fire_ceprei_GDUT_xjtu_NJPJI逐行.md:47` |
| **450 B tiling 二次拷贝**：`15²/16² 点整核 ~8 µs，拟合 `t=8µs+b·n³` ⇒ ~95% 是固定开销`；改引用绑定 | v131（`linalg_pinv.cpp:2857-2864`） | `d16ca523b93f` / `35_snnu_我方v189_下半逐行.md:162`；`cd4aaab1f010` / `sync_35.md:12` |
| 「removes two full struct copies from every launch … matters most on the small shapes where **the whole kernel is ~14 us**」 | 英文 kernel 注释 | `aa0c4809b497` / `70_我方历史版本残角逐行.md:103` |
| **每核固定开销 = +0.065 µs/核**（空跑探针实测）；「硬底 **2.0 µs@8 核 / 4.1 µs@40 核**」；小档核数 8→40 反向 **+41%** | 交接结论 | `ebc1285b3f2f` / `sync_49.md:9`、`:40` |
| **DataCopyPad 每块 34~60 ns**；258 块 = **15.8 µs**（"逐元素多块 Z 是反模式"） | sb/GDUT 量化结论 | `4ea004502a59` / `76_…:206` |
| 固定开销明细：drain 0.11 µs｜小 DMA 150 ns｜`InitBuffer` 30 ns｜`SetValue` 9.6 ns｜**floor 5 µs** | 汇总表 | `33046e0ac9e2` / `01_AI_完整阅读文档.md:604` |
| 榜首 1.89 µs vs 我方 7.14 µs ⇒ **框架固定开销 ~5 µs** | 反算表 | `3f00481dce70` / `06_snnu_致远队_即我方代码_v154.md:125` |
| `workspace_size` 必须 0：线上计时含 `aclrtMalloc`，实测 **+920~1020 µs** | 榜首 C 队注释原文 | `docs/01-前三名eigh代码研读-20261109.md:192` |
| 代码布局敏感：`EIGH_PAD*` 只为把循环挪到 64 B I-cache 边界，**±8 B 抖动可致 5~18 µs 变化** | 榜首 C 队注释原文 | `docs/01-前三名eigh代码研读-20261109.md:198` |

**⇒ 交叉验证**：独立三处（3.742 / 3.482 / 1.89+约5 / 硬底 2.0–4.1）都落在 **1.9–4.1 µs**。
与本仓 `[本仓]` AGENTS「平台地板 3.6~4.1 µs」、`FLOOR.md` 完全一致，**且都远低于我们的空核 13.283 µs**。
⇒ **那 6–10 µs 不是"平台地板贵"，是我们自己每核每发都要跑的活**；对手给的三条可对照机制是：
① 指令足迹支配冷启动（同表第 2 行）② 每核标量 `SetValue` 建表（第 4 行，ceprei 的 20 µs 与我们的 4096 次同构）
③ 每次 launch 的结构体拷贝（第 3/5/6 行）。

---

## Q3 `refs/算子库_JSONL数据集/` 里到底是什么

```
算子库_JSONL数据集/算子库_JSONL/          7 文件 / 236 MB
├─ catalog.json            875 B    生成时间 2026-11-17 21:39；analysis_docs=179, source_files=24846
├─ index.jsonl             12.9 MB  25 025 条 = 全库索引（12 字段，见下）
├─ docs_analysis.jsonl      5.9 MB     179 条  同事/前人对"大佬代码"的逐行分析（含 radius 1 条）
├─ code_cann.jsonl        157.8 MB  16 690 条  CANN/官方/社区参赛队源码全文（radius 全在这）
├─ code_elec.jsonl         17.7 MB   1 396 条  电力专场源码（SwiGLU/linalg_pinv 等）
├─ code_s5s6_2024.jsonl    36.5 MB   5 749 条  S5/S6/2024 冠军赛源码
├─ code_skill.jsonl        10.9 MB   1 011 条  Skill 库
└─ code_cann_3963.txt       9.5 KB  单条导出样例（= radius_task_doc.md 全文，177 行）
```

字段：`index.jsonl` = `id(sha1前12)/category/season/team/operator/path/file/lang/lines/bytes/doc_no/summary`；
`code_*.jsonl` 把 `summary` 换成 **`content`（整份文件全文）**；`docs_analysis.jsonl` 同为 `content`。
`category ∈ {analysis_doc, sync, ledger, root_meta, source_code}`，`season ∈ {电力赛S5|S6|2024冠军赛|CANN案例|官方公开|Skill库|项目}`。

**radius 相关的全部命中（我按 `path` 全库扫过，10 条 = 5 个唯一文件 × 2 份重复）**：
`08-7-radius/{KuaaMU,gcw_HFxe2py0,ty1202,zhouzirui}/docs/design.md` + `docs/202608/radius_task_doc.md`。

⇒ **判断：没有 radius 的 kernel 源码；没有我们赛题的 shape/耗时表。**
唯一的"真机耗时"是那 5 个场景的 A100 基线 + KuaaMU 的 950PR ms 级实测（N=8K~64K）。
"有没有官方同题 kernel"：本仓另有单取的 `build/refhunt/_driving/kernels__op_kernel__radius.cpp`（265 行，DrivingSDK，
二维 + UB 双平面 + `CompareScalar`/`GatherMask` + `outTemp/outFinal` 两段 + `GET_TILING_DATA` + 非零 usrWorkspace），
它**不在**本数据集内。同族 `ball_query`/`stack_ball_query` 只有 README/CMake/UT，`op_kernel` 源码只有 1 个。
`[推断]` 这份 265 行官方实现是我们向量臂的血统，但它用 workspace + 2×32 KB UB + 逐 query 全批扫，**不是"低固定开销"的样板**。

---

## Q4 对撞表（只留「对手有 / 我们没有 / 风险可控」，按预期收益降序）

| # | 机制 | 对手有（原文） | 我们有 | 若加，预期省多少 | 要动哪段 | 风险 |
|---|---|---|---|---|---|---|
| 1 | **写端攒批**：UB 攒 pair，1–2 次 `DataCopyPad` 落 GM（`CAP=512` 满即 flush） | `team48:23`；反例尺度 `docs/01:194`（1.6 万离散事务 ⇒ HBM 拥塞 ~65 µs） | **否**：`RadiusPut` 逐 pair 两条 int64 标量写 + 两次区间判断（`radius.cpp:197-202`，17 处调用） | c4/c5（1572/1024 µs）大幅、c6 次之；`[本仓]` 同字节 A/B 10/10 已验 ⇒ 语义零风险 | `RadiusPut` 全 17 调用点 + 一个 UB 攒批缓冲 | **中**：UB 预算、K 超大时回退；v372 包已在册 |
| 2 | **砍/延后每核无条件标量建表**（对手根本不建表：SIMT 直读 GM；ceprei 用 7 条向量指令替 2560 次 `SetValue`） | `KuaaMU:201/172`；`5c0fe92902a7:47`（≈20 µs）；`ty1202:77` | **部分**：v373 已把界收到 `min(NB,n)`，但仍是 2×2048 项 | `[本仓]` 真机探针「造表后即 return」增量 **+2.1/+10.1/+10.3/+16.7/+19.1 µs @ n=320/900/1025/2048/4097** ⇒ c1/c3 量级可省 ≈10 µs | `RadiusGridScan` 造表段（L947 之前） | **高**：三次向量化全 RE（int32 `Muls`/`Cast`/`ArithProgression`）⇒ 只能"减少/延后/按需"，不碰原语 |
| 3 | **单实例化**（布尔位并进 tilingkey、运行期分支，别用多档模板） | `gcw:244`「避免重复实例化核」；`KuaaMU:139`「无需外部 tiling 多档 key」 | **否**：`DT_X` 两档（`tiling_key_radius.h:7-12`）⇒ 两份完整 kernel 体 | 冷启动足迹减半；对手实测"耗时几乎全由 kernel 指令足迹决定"（1.85 µs 到达底部） | `tiling_key_radius.h` + kernel 内 `IsSameType` 分派改为运行期 flag | **中**：热循环多一个运行期分支；须 `_suite_vec.py` 逐字节过 |
| 4 | **tiling 指针化 / 手工 DMA 取 tiling** | `4ea004502a59:324`（~3 µs/launch）；`aa0c4809b497:103`（"two full struct copies"） | **部分**：`GET_TILING_DATA_WITH_STRUCT` 一次拷贝（`radius.cpp:1587`），结构仅 52 B | ≤1 µs（我们的字节数只有对手的 1/9） | kernel 入口 L1587 + host L56 | **低**，但收益也是四行里最小 |
| — | 27 邻域网格剪枝（5×/4.8×） | `gcw:406`、`KuaaMU:180` | 否 | 看起来最大 | — | **剔除**：改枚举顺序 ⇒ 改 `c` 与头成员，**破契约**（题面 L255） |
| — | host 空输入短路 | `ty1202:237`、`zhouzirui:338` | 否 | 0 | — | **剔除**：8 格 N/M 全非空，恒 no-op |
| — | 少开核（`ceil(M/256)`） | `ty1202:222` | 部分（`min(AIV,m)`） | ≈0，且 m=20 时减核会串行化 | — | **剔除**：每核仅 +0.065 µs/核（`ebc1285b3f2f:9`） |

**一句话给 lead**：能解释我们 µs 格 3× 的不是那 4 份 radius 文档，而是 **Q2 那张地板表**——
对手把"每发一次"压到 **1.9–4.1 µs**（三处独立、含一支队写进 kernel 注释的 `msOpProf` 原文），
我们的空核是 **13.283 µs** ⇒ 差的 **6–10 µs 是每核每次都执行的标量活（建表最像）＋指令足迹**，两样都有对手原文可对照；
ms 格唯一"对手有我们没有"的机制是 **写端攒批**（我们逐 pair 标量写 GM，17 处调用点），网格剪枝必须放弃（破契约）。
