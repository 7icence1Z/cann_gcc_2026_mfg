# 04 点云计算 Radius —— 外部情报侦察报告（web-recon）

> 侦察范围：本地仓（`refs/`、`docs/`、`ops/radius/`、`refs/算子库_JSONL数据集/`）+ 公开网络（GitCode / GitHub / 昇腾社区 / arXiv / 第三方榜单站 `cann.aw4w.com`）。
> 只写本目录：`build/research/web-recon/`（产物清单**见文末附 §A**）。**未调用 `tools/cannjudge.py`、未改 `ops/`、`tools/`、`refs/` 下任何文件。**
> 标注约定：**【实测】**=本仓/本题真机读数；**【算术】**=由实测数推的算术；**【推断】**=无直证；**【外部】**=外部原文（链接见括号）。
> 时效：榜单快照 `capturedAt=1795090322868`（radius）/`1795093267154`（ballquery），官方 `tbest` 快照 11-19 22:24。

---

## ① 情报摘要（10 条，按"能不能动 k"排序）

1. **【最强单条】**`refs/算子库_JSONL数据集` 里躺着一支**别人真的写出来的 Ascend radius kernel 的逐行解剖**（`docs_analysis.jsonl` 第 48 条，`dump/team48_radius_poisson.md`）。它的最终版（813 行，`cand/hist8788`）结构是：**候选块在外、查询 tile 在内**（`cand:2-5`，明说参考官方 `loss/chamfer_distance`）、**`Gather` 偏移表拆 3 交错列**（`cand:564-579`）、**`Compare` 出 bit-packed 掩码再逐位 emit**（`cand:680-703`）、**row0/row1 先全填 `-1` 再覆写**（`cand:7-8,331-334`）。⇒ 我们要的 V1（内层向量化）**在昇腾上是被别人跑通过的路，不是理论**。
2. **同一份材料还把两个"必踩的坑"提前说了**【外部】：① `Compare` 掩码的**位序**（LSB-first / 字节反序）依赖硬件，必须**用浮点逐元素计数当权威自校准**（`cand:680-703`）；② `Gather` 偏移表的**单位是字节还是元素**因平台而异，也要**自校准**，失败退标量建列（`cand:616-637`）。⇒ 我们若做 V1，**必须先花 1–2 次提交做这两个探针**，否则读数会静默错。
3. **语义上"剪枝类加速"对我们 8 格基本不合法**【推断，但依据是已定案的契约】：题面定案的头是**全数组 `[0,n)` 升序 `F` 的前 `min(c,K)` 个**（`AGENTS.md` §0 顶部块），⇒ 任何**改变候选枚举顺序**的 cell/grid/hash 剪枝都会改 `c` 与头的成员。别队 4 份 radius 设计里 3 份主推 `GRID_3D`/`HASH_GRID`（`dump/ty1202_design.md` L360、`dump/zhouzirui_design.md` L452、`dump/gcw_HFxe2py0_design.md` L189）——**它们可以被"做对"，但必须按全局下标有序合并**，收益抵不上分桶开销。**结论：不要把额度花在 GRID_3D 上。**
4. **别队 4 份 radius 设计全部是 950PR(`dav-3510`) 的 SIMT VF（`__simt_vf__` + 256 线程）**，官方 `BallQuery`（`cann/ops-math` PR#4210）也是 **SIMT VF + Grid-Stride、一线程一查询**。我们板子是 **910B4 AIV**，**没有 SIMT 通道**【外部 + 本仓 `docs/speedup-playbook.md` L55 E9 的警告】。⇒ **"一查询一线程"这条大批量并行路线，我们抄不了**；能抄的只有"把 k（每点单价）压到 1/64"。
5. **官方 `BallQuery` 的算子语义与我们 04 Radius 拓扑同构**【外部：<https://gitcode.com/cann/ops-math/pull/4210>】："对每个查询中心点，在 `xyz[b]` 中**按 `k=0..N-1` 顺序**查找满足距离条件的点，**收集前 `sample_num` 个**，不涉及原子操作"。⇒ **它就是我们这道题**，而且是**华为自己实现的**（切分维 = `totalQueryPoints`、`PER_CORE_MIN=64`）。⚠️ README 产品表写 **Atlas A2 √**（910B 属 A2），但 PR 描述写"支持 Ascend950"、kernel 是 `ball_query_simt.h` ⇒ **到底能不能在 910B 上编译，必须实测**，本报告不敢定性（见 §⑤）。
6. **参考实现（golden 血统）已取到原文**【外部：<https://github.com/rusty1s/pytorch_cluster/blob/master/csrc/cuda/radius_cuda.cu>】：`torch_cluster` 的 CUDA `radius` 就是**逐查询暴力扫本批 `[ptr_x[b],ptr_x[b+1])`**，`if (count >= max_num_neighbors) break;`，输出**预填 `-1`**。⇒ ① "命中满 K 立刻停"是**参考语义的一部分**，我们 `v324` 已在做（`op_kernel/radius.cpp` `goto radius_done`，L205-329）；② 但**它不回绕**，与我们定案的"尾 = 从 `xbe` 回绕"**不同源** ⇒ 我们的 golden 不是这版（我们 8/8 Pass 且用例 1 空槽 18100 个仍对，说明 golden 确实补了回绕）。**别拿它当 oracle，只当"扫描序前 K"这一条的血统证据。**
7. **榜单格局（本题只有 14 队上榜，是全 16 题里竞争最少的之一）**【外部：`cann.aw4w.com`，产物 `board_radius.txt`】：**没有任何一支队八格全优**（合并前沿 96.17 > 单队最高 83.02，前沿由 **3 支队**拼出来：`尼古` 拿下 TP1/TP4/TP7，`sow 的队伍` 拿下 TP2/TP5/TP6/TP8，`bewater114 的队伍` 拿下 TP3）。⇒ **我们的目标不该是"抄一个人"，而是"两套实现覆盖 8 格"**。
8. **前四名的逐格时间 = 我们要打的靶子**【外部】：TP3 ≤ 57.5、**TP4 ≤ 499.0**、**TP5 ≤ 207.3**、TP6 ≤ 148.5 µs；而我们在 **133527 / 106347 / 4431.9 / 3503.4**。**第 5 名起直接掉到 1244/1310/683** ⇒ 榜面在 TP4/TP5 上有 **2.5×–6.4× 的第二梯队断层**，说明这两格**难在"能不能向量化"而不是"调参"**。
9. **k 掉 64 倍的收益是"均分 14.7 → ≈75"**【算术，按 11-19 22:24 的 `tbest`】：把基线 8 格全部 ÷64 ⇒ `[0.87, 0.21, 69.2, 2086, 1662, 54.7, 1.34, 0.30] µs` ⇒ 逐格分 `[100,100,61.7,22.0,16.2,100,100,100]` ⇒ **均分 ≈75.0**（榜首 `尼古` 83.02）。⇒ **值得为它烧完全部剩余额度**；且这条路径**不需要**任何算法剪枝、不破契约。
10. **一次金额外的结构性发现**：本题 radius 榜只有 **14 队**，而同一场次的 `ballquery` 有 **51 队**（`board_ballquery.txt`），且 **radius 前两名 `尼古`/`sow` 也正是 ballquery 的第 2、11 名左右**、`gcw_OTnEiQgj` 是 ballquery 第 1 名（88.75）。⇒ ① radius 的"墙"可能只是**没人认真打**（14 队 vs 51 队）；② 两个算子同族，**谁在 ballquery 上拿了 3.4–4.1 µs，就有现成的"前十命中"实现**，可以顺着 `gcw_OTnEiQgj`（我们已读过其决赛仓，`docs/final-repo-study.md`）这条线追。

---

## ② 手法清单（`k` = 每点/每槽单价；"做过没有"以 `ops/radius/v324-nospin` 为准）

| # | 手法 | 出处（URL / 文件+行） | 机制一句话 | 对我们哪一格有效 | 预估收益档位 | 我们做过没有 |
|---|---|---|---|---|---|---|
| **V1** | **内层扫描向量化：一块候选点做成向量、`Compare` 出掩码、逐位 emit** | `dump/team48_radius_poisson.md` L84、L101-102（原 kernel `cand:680-703`）；<br>`docs/speedup-playbook.md` L84-91（V1 设计） | 1 条 `Sub/Mul/Add` 算 64 个点，替代 64 次标量 GM 读+算；掩码置位者才回写 | **全部**；决定 c3/c4/c5/c6 | **10×–50×**（k 上限 ÷64）【推断】 | ❌（playbook 设计了，没落地） |
| **V1a** | **候选块在外、查询 tile 在内（x 外查询内）** | `dump/team48_radius_poisson.md` L18（`cand:2-5`，抄官方 `loss/chamfer_distance`）；`dump/gcw_HFxe2py0_design.md` L391；`dump/ty1202_design.md` L388 ③ | 候选块从 GM **只搬一次**，服务整个查询 tile；把"每查询扫一遍 n"变成"n 只搬一遍" | c4/c5（大 n） | 与 V1 **叠加**，5×–20×【推断】 | ❌ |
| **V1b** | **`Gather` 偏移表拆 `(N,3)` 12 B 交错 / 或 `GatherMask` 自定义位图压缩** | `dump/team48_radius_poisson.md` L21、L102（`cand:564-579,616-637`）；`docs/speedup-playbook.md` L66-68；GatherMask 官方页 <https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/compare_and_select/GatherMask.html> | 用偏移表把 `x[3k..3k+2]` 抽成 3 条连续向量（或整块压紧） | 全部（V1 的**前置**） | 不是收益项，是 **V1 能不能做**的开关 | ❌ |
| **V1c** | **掩码位序自校准** | `dump/team48_radius_poisson.md` L101（`cand:680-703`：浮点逐元素计数当权威，反推 `mode_ 0/1/2`；无命中的块不参与校准） | `Compare` 出来的 bit-packed 位序依赖硬件，**不许假定 LSB-first** | 同上（正确性前提） | 不涨分，但**不做会静默全错** | ❌ |
| **V2** | **输出先全填 `(-1,-1)` 再覆写命中槽** | `dump/team48_radius_poisson.md` L84（`cand:7-8,331-334`）；`docs/speedup-playbook.md` L92-96 | "槽位 `[i*K,(i+1)*K)` 独占"先立后填，**空槽天然正确**，事后补写整段消失 | c1/c7/c2/c8（空槽多：用例 1 空 18100 个）、c3–c6 未填满时 | **µs 级**（playbook 估 c1/c7 省 3–4 µs） | ❌ |
| **V3** | **大 K 流式落盘（`CAP=512` 攒批，满即 flush）** | `dump/team48_radius_poisson.md` L23（`cand:443-538` `ProcessBig`） | 命中多于 UB 容量时边算边写，不攒 | c4/c5（若 K 大、命中多） | 中等（省 UB/省一次重扫） | ❌ |
| **V4** | **两次 UB→GM 之间强制屏障** | `dump/team48_radius_poisson.md` L82（`cand:437`，注释原话"必须挡住，否则先发的会被后发的覆盖/丢弃"） | 连续两次写回必须挡流水 | 向量化写回后**必踩** | 不涨分，防丢数据 | ❌（现在全是标量写，还没这问题） |
| **V5** | **`blockDim = GetCoreNumAiv()`** | 我们已在做：`ops/radius/v324-nospin/op_host/radius.cpp:19,87-92`；官方依据 `docs/speedup-playbook.md` L47（E1） | 纯 Vector 算子按 AIV 核数开块 | 全部 | 已完成 | ✅ **已做** |
| **V6** | **命中满 K 立即停** | `op_kernel/radius.cpp`（`goto radius_done`，L205-329）；参考实现同一行为 <https://github.com/rusty1s/pytorch_cluster/blob/master/csrc/cuda/radius_cuda.cu> | 本批命中数够 K 就不再扫 | c1/c2/c7/c8（高填充率格） | 已完成 | ✅ **已做** |
| **V7** | **TilingData 直读（省 `GET_TILING_DATA` 拷贝）** | `docs/speedup-playbook.md` L49（E3，官方原文"拷贝耗时为 us 级别"）、L36 | 小 shape 上 tiling 拷贝就是 µs 级固定开销 | c1/c2/c7/c8 | **1–3 µs**（c1/c7 是 55.7/86 µs 的 2–5%） | ❌（仍用 `GET_TILING_DATA_WITH_STRUCT`） |
| **N1** | ~~cell/grid/hash 剪枝（3/9/27 邻域）~~ | `dump/gcw_HFxe2py0_design.md` L189（Tier2 均匀网格）、`dump/ty1202_design.md` L360（`GRID_3D`）、`dump/zhouzirui_design.md` L452（`HASH_GRID`，64-bit hash + CAS 链）、Hoetzlein 2014（见 §③①） | 只扫邻域 cell，把 `n` 降到 `27·ρ·V_cell` | 理论上 c4/c5 | 若合法 5×–20× | ❌ **且建议不做**：改候选**顺序** ⇒ 破"全局升序 `F[0:c]`"契约；做对需按全局下标有序合并，成本吃掉收益【推断】 |
| **N2** | ~~SIMT VF 一线程一查询~~ | 官方 BallQuery `ball_query_simt.h`（PR#4210）；别队 4 份设计（`dump/*_design.md`） | 256 线程/块，每线程扫一段 | c4/c5 | 3×–8×（在 950 上） | ❌ **不可用**：910B4 无 SIMT 通道 |
| **N3** | ~~随机截断 / priority 采样取 min-K~~ | `dump/zhouzirui_design.md` L481（Philox4x32 priority = 均匀采样） | 用抽样概率代替精确前 K | — | — | ❌ **契约冲突**：我们要求确定性"扫描序前 K"，不是采样 |
| **N4** | ~~`SetAtomicAdd` 做跨核归并~~ | `docs/speedup-playbook.md` L56（E10：A2 支持 dtype 列表**无 `int64`**） | 原子加累加 | — | — | ❌ 我们是 `int64` 输出 ⇒ 物理不适用 |

---

## ③ 论文 / 参考实现（8 条，每条带链接 + 机制 + 能不能迁移）

| # | 标题 | 链接 | 机制一句话 | 能迁移？ |
|---|---|---|---|---|
| 1 | *Fast Fixed-Radius Nearest Neighbor Search on the GPU*（Hoetzlein, 2014） | <https://ramakarl.com/pdfs/2014_Hoetzlein_Fast_Neighbors.pdf> | 空间均匀网格（cell 边长 = r）⇒ 只需查 `3^d` 个邻域 cell；逐点一线程 | **部分**：网格把"候选数"降下来，但**枚举顺序变了** ⇒ 对我们只能"扫完再按全局下标归并"（成本高）。⚠️ 本报告**只取到检索摘要，全文 PDF 两次抓取超时，未读原文**【诚实标注】 |
| 2 | *Massively Parallel Nearest Neighbor Queries for Dynamic Point Clouds on the GPU*（SBAC-PAD 2009） | <https://www.computer.org/csdl/proceedings-article/sbac-pad/2009/3857a019/12OmNqIhFMJ> | 检索（kNN 查询）+ 建树/哈希都在 GPU 内完成，避免 host-device 往返 | **部分是**：它证"查询批量化 + 片上数据结构常驻"是主收益来源，与我们 V1a 同构；但它是 kNN（有距离上界剪枝），我们是"扫描序前 K"，剪枝不适用 |
| 3 | *PANDA: Extreme Scale Parallel K-Nearest Neighbor on Distributed Architectures*（arXiv 1607.08220） | <http://arxiv.org/abs/1607.08220v1> | 把 KNN 规约成**分块矩阵乘式**的稠密计算（tiling + 片上复用），用算力换访存 | **是（思路）**：正是 V1a 的"块内复用"；说明"近邻搜索当 GEMM 打"是主流解法，**不靠剪枝靠复用** |
| 4 | *Hybrid KNN-Join: Parallel Nearest Neighbor Searches Exploiting CPU and GPU Architectural Features*（arXiv 1810.04758） | <http://arxiv.org/abs/1810.04758v2> | 低维 KNN-join：CPU 管分桶/调度、GPU 管稠密比较 | **部分**：分桶思想可用，但我们是单核簇、无 host 侧并行 |
| 5 | *GPU Multisplit: an extended study of a parallel algorithm*（arXiv 1701.01189） | <http://arxiv.org/abs/1701.01189v2> | 一次 pass 把元素按 key 分到多个桶（radix partition 原语） | **否**：分桶要跨核前缀和/临时缓冲，`workspace_bytes` 必须 = 0 这条硬规则直接把它钉死 |
| 6 | *A Memory Bandwidth-Efficient Hybrid Radix Sort on GPUs*（arXiv 1611.01137） | <http://arxiv.org/abs/1611.01137v2> | 低位 radix + 合并，访存最低 | **否**，同 #5（要 workspace） |
| 7 | `pytorch_cluster` CUDA `radius` 参考实现 | <https://github.com/rusty1s/pytorch_cluster/blob/master/csrc/cuda/radius_cuda.cu> | 每线程一查询、按 `j` 升序暴力扫、**满 K 即 break**、输出预填 `-1` | **是（契约血统）**：证实"扫描序前 K + 满 K 即停 + 空槽 `-1`"三条我们已实现；**它不回绕**，故不能当 oracle |
| 8 | PyG PR#10757「澄清 radius 文档：CPU 用 kd-tree，GPU 是暴力」 | <https://github.com/pyg-team/pytorch_geometric/pull/10757> | 上游明确：`radius` 的 GPU 路径就是暴力，不做空间索引 | **是（反证）**：说明"暴力 + 向量化"是这个算子的**主流正统解**，不是我们想不到花招 |

> **额外一条（不是论文，但是同级证据）**：`dump/team48_radius_poisson.md`（`refs/算子库_JSONL数据集/算子库_JSONL/docs_analysis.jsonl` 第 48 条，14 314 字符）是一支**写过 Ascend radius 的队**对自己 393 行 / 813 行两版 kernel 的逐行解剖，本报告 §② 的 V1–V4 全部出自它。它同时给出**反面教材**：早期版 `BuildPlanes` 用"标量 `GetValue` 读 GM → 标量 `SetValue` 写 UB"做整矩阵转置，被同一位作者判为"整版最慢段"（L122）——**与我们现在"标量 GM 读"的病同一个病**。

---

## ④ 榜单观察（源：`cann.aw4w.com`，本次现抓，产物 `board_radius.txt` / `board_ballquery.txt`）

### 4.1 我们的位置

| 用例 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| 我们 µs（`v324-nospin`）【实测】 | 55.7 | 13.4 | 4431.9 | **133527.4** | **106347.2** | 3503.4 | 86.0 | 19.2 |
| 官方 `tbest` µs | 7.09 | 5.35 | 53.9 | 493.7 | 205.3 | 145.2 | 7.11 | 5.18 |
| 倍数 | 7.9× | 2.5× | 82× | **270×** | **518×** | 24× | 12× | 3.7× |
| 第 1 名 µs | 7.23 | 5.37 | 54.6 | 499.0 | 207.3 | 148.5 | 7.48 | 5.18 |

### 4.2 前四名分数曲线（14 队全部上榜，只有 4 队在"同一档"）

| 队 | 均分 | TP1 | TP2 | TP3 | TP4 | TP5 | TP6 | TP7 | TP8 |
|---|---|---|---|---|---|---|---|---|---|
| 尼古 | 83.02 | 7.2 | 5.4 | 57.5 | **499.0** | 248.0 | 232.2 | 7.5 | 5.5 |
| sow 的队伍 | 78.33 | 16.1 | 5.4 | 54.8 | 575.8 | **207.3** | **148.5** | 15.7 | **5.2** |
| bewater114 的队伍 | 53.51 | 17.1 | 9.3 | **54.6** | 561.0 | 270.3 | 231.1 | 19.8 | 8.1 |
| 算容升豪 | 52.65 | 13.2 | 6.8 | 55.2 | 683.4 | 455.2 | 290.7 | 12.5 | 7.1 |
| lonesomex 的队伍 | 48.73 | 8.6 | 6.4 | 80.0 | **1692.1** | **1310.8** | 324.2 | 9.0 | 6.6 |

**三条读法**：
1. **TP4/TP5 是第一梯队与第二梯队的分水岭**（499/207 vs 1692/1311 ⇒ 3.4×–6.3×）。我们不是"慢一点"，是**跨了两个数量级**，只能靠换实现方式。
2. **`尼古` 与 `sow` 的强项互补**（`尼古` TP1/TP4/TP7 最好，`sow` TP2/TP5/TP6/TP8 最好，且 `sow` 在 TP1/TP7 上 16.1/15.7 µs——**比 `尼古` 差 2.2×**）。⇒ 这是**典型的两套实现拼装**：一套走"少核/低固定开销"（小 shape 强），一套走"多核/低每点单价"（大 shape 强）。**这正好对应官方 E1/E2 的冲突**（`docs/speedup-playbook.md` L47-48）。
3. **本题 14 队、`ballquery` 51 队**；`radius` 榜面 24h 活跃度 **0**（`data/hist/official_tbest.json` `activity24h: 0`、`drops_all: 0`）⇒ **`tbest` 短期不变，可以放心按"同一时刻 µs"对比**，不必担心跑步机把分数吃掉。

### 4.3 合并前沿（决定了"这场比赛的上限在哪"）

- 前沿分 **96.17**（每格取全榜最快），而单队最高 **83.02** ⇒ **13.15 分躺在"没有任何一支队吃到"的格子里**（`fetch_tbest_hist.py` 报表"洞"表：`radius` 拼装队数 = **3**，holders = `bewater114 的队伍` / `sow 的队伍` / `尼古`）。
- 这与我们的处境**恰好相反**：榜首的缺口是 **TP5(1.21×)/TP6(1.60×)** 这种"差一点"，我们的缺口是 **270×/518×**。⇒ **我们先不需要打败任何人，只要把 k 压下去，就能一次性吃掉前沿都没吃到的 13 分。**

---

## ⑤ 明确"没找到"的部分（不编）

1. **没找到任何 910B 上开源的 Ascend C `radius` kernel**。`cann/ops-gnn` 只有 golden/CPU 侧语义（本仓 `AGENTS.md` 教训 5-6 已记），`cann/ops-math` 只新增了 **`BallQuery`/`StackBallQuery`** 两个 950 向算子（README 的产品表虽标 A2 √，但 PR 文本写 950、kernel 是 `*_simt.h`）⇒ **"910B 能不能编译这套 SIMT kernel"我没有证据，必须实测，别默认可用。**
2. **没找到 CannJudge「制造行业专场 / 04 Radius」的官方题解或赛后分享**（搜了掘金/知乎/B站/CSDN 与 `CannJudge` 站点，只有赛事首页与题库页 <https://cannjudge.cn/problems>，无题解）。
3. **没找到 `四个别队 radius 设计文档` 对应的源码**。`refs/算子库_JSONL数据集/算子库_JSONL/code_cann.jsonl`（150 MB）**不含 radius 族算子代码**：用 `operator` 字段筛 `radius|ball|neighbor|grid|cluster|poisson` 得 **0 行**；用 k48 文档里的特征串（`RadiusHalfToFloat`/`ProcessBig`/`slotCap`/`ProbeGather`）全文搜也 **0 命中** ⇒ 那份 813 行 kernel **原文不在本仓**，只有解剖文档。
4. **`hoetzlein` 那篇 PDF 两次抓取超时（30 s），未读到全文**；§③① 的机制描述来自检索摘要，**结论按"未读原文"降级引用**。同理 `s2`/`openalex` 两次 429、`bing` 多次返回 0 结果 ⇒ 论文段**只收到 5 篇可核实链接的**，没有堆到 10 篇（宁少不编）。
5. **没拿到逐队提交代码/逐队设计文档**（平台不公开）；能拿到的只有"逐队逐用例耗时"（§4.2）与"洞/前沿/holders"。
6. **判题 8 个用例的真实 shape（`M/N/D/K/dtype`）依然未知**，我没能从任何外部源反推出来。⇒ §①-9 的"÷64 ⇒ 均分 75"是**在同 shape 下按比例缩放的算术**，不含"换了实现反而固定开销变大"那一面。
7. **没找到"把 `Compare` 掩码用在 Ascend radius 上并公布耗时"的公开博客**——所以 V1 的收益档位**只能给区间（10×–50×），给不出实测倍数**。

---

## §A 本次产物（全部在 `build/research/web-recon/`）

| 文件 | 内容 |
|---|---|
| `REPORT.md` | 本报告 |
| `fetch_board.py` | 只读抓 `cann.aw4w.com/api/monitors/<id>/history`，导出逐队逐用例耗时（不含任何提交动作） |
| `board_radius.txt` / `board_radius_snapshot.json` | radius 榜快照 + 8 格逐队排行 + 全表 |
| `board_ballquery.txt` | ballquery 榜（51 队）同格式，用于跨题对照 |
| `dump/team48_radius_poisson.md` | **最高价值**：别人写过的 Ascend radius kernel 逐行解剖（813 行版 + 393 行版） |
| `dump/{gcw_HFxe2py0,ty1202,zhouzirui,KuaaMU}_design.md` | 别队 4 份 radius 设计文档（950 SIMT 路线） |
| `dump/ball_query_README.md` / `dump/stack_ball_query_README.md` | 官方同族算子的 README（含产品支持表与语义定义） |
| `dump/radius_task_doc.md`、`dump/knn_*_design.md`、`dump/static_multimap_design.md`、`dump/_headers.txt` | 社区任务书 / kNN 类设计 / 头部索引 |
| `scan_radius.py`、`scan_code.py`、`scan_docs.py`、`dump_docs.py`、`index_radius_hits.txt`、`code_hits_list.tsv`、`docs_skill_hits.txt` | 对 `算子库_JSONL` 的检索产物与命中行号（可复核） |

**给 lead 的一句话建议**：把剩余额度押在 **V1（内层向量化）+ V1b/V1c（`Gather` 偏移表与掩码位序两个自校准探针）+ V2（预填 `-1`）** 上；**不要**碰 `GRID_3D`/`HASH_GRID`/SIMT（§② N1/N2）。V1b/V1c 那两个探针**正是"5 行探针"要验的东西**，且 `dump/team48_radius_poisson.md` 已经把"两种步长各试一遍 / 用浮点计数反推位序"的写法写清楚了（`cand:616-637`、`cand:680-703`），可以直接照抄思路。
