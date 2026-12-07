# REFDISTILL_1204 · refs 里「2.x µs」是怎么做到的（只读蒸馏，零提交）

> 范围：`refs/` 全树 + `refs/算子库_JSONL数据集/`（2134 份 `op_kernel/*` 记录、179 份逐行分析文档）。
> 扫描器：本文件同目录 [`refdistill_scan.py`](refdistill_scan.py)（只读，`keys/kw/us/g/doc/stat` 六模式）。
> 纪律：**找不到就说找不到**；任何数字都带出处；**refs 的 ms 级读数不许拿来给 µs 问题做算术**。

---

## §0 一句话

**refs 里没有我们这道题（Radius / 910B 判题机 / µs 四格）的 2.x µs 实测实例 —— 一个都没有。**
唯一带真机读数的 µs 档族是同平台**另一道题** `mhc_expand`（纯搬运算子，A2 判题机），它的 2.4 µs 被逐段拆成
**「1.2 µs 平地板 + 75~90 ns/核派发 + 0.1 µs 读 + 0.1 µs 写 + 0.3 µs 链 + 0.9 µs 标量 prologue」，字节项只值 1.5 ns/KiB**
⇒ 2.x µs 靠的是「**几乎不付核内固定量 ＋ 把核数压到 8 上下 ＋ 让数据量从账上消失**」，
不是靠算法快、不是靠向量化、也不是靠更少的 DMA 描述符（那是 1.5 µs 档以下才付的钱）。

⚠️ 但必须同时说清：那 24 支 `tbest ≤ 2.0 µs` 的队伍做的事，**没有一件是变长输出**
（mhc 是纯 copy、GDUT 是定长 6 列、fire 族是定长 6 列）。他们省掉的正是我们 `prep` 里那 1.381 µs 的「变长压实」。
⇒ **他们的地板可以抄，他们的"少一件事"抄不了。**

---

## §1 Q1–Q6

### Q1 入口/发射开销的**实测**空核数

| 来源（逐字） | 机器 | 核数 | 读数 |
|---|---|---|---|
| `mhc_expand_optimization.md:967` §19.2「启动是 1.2µs 的平地板 + 每核 ~75–90ns 的派发斜坡：`empty` 在 blk≤4 全是 1.2，8→1.5、16→2.1、40→3.9」 | A2（同族） | 1/4/8/16/40 | **1.2 / 1.2 / 1.5 / 2.1 / 3.9 µs** |
| 同文 `:2313` §34.2「`F` 的 medS 九点拟合 `T = 1104ns + 68.0ns·blk`（RMS 21ns）… 少开核真的能下压地板（8→3 省 0.33µs）」 | A2 | 3…40 | **1104 + 68.0·blk** |
| 同文 `:2376`「`arm0` **1036ns + 32.7ns/核**（RMS 34）… 裸入口的每核项 32.7ns，一旦在入口后挂上"读一次 tiling"就跳到 ≈74ns/核：那笔 GM 往返不是常数，是 **≈29ns/核** 的串行开销」 | A2 | 1…40 | **+29 ns/核** |
| `safety_belt_violation_geometry.cpp`(host)`:163-175`「**blockDim 恒取 8（两次线上评测标定，勿凭直觉改）** … ① MIN_ROWS_PER_CORE=1 → B=256 起 43 个 block，**单块固定开销被放大几十倍（B=256: 43 块 5.12µs → 4 块 2.54µs）** … ③ bd<=4 命中慢路径 … ④ bd=5 的 4 例 +1.39 ~ +1.69µs」 | 910B 判题机 | 4…43 | **≈66 ns/块** |
| 同上 `(op_kernel):63-69`「`GET_TILING_DATA_WITH_STRUCT` prologue 实测约 **3.0µs** 落在 aiv_scalar 上（单次 GM 标量读约 **0.48µs**）」 | 910B 判题机 | 8 | **3.0 µs/次** |
| 同上 `:58-59`「每次 `InitBuffer` 约 **30~40ns** 标量开销，与数据量无关，但会累加在每次 launch 上」 | 910B | 8 | 30~40 ns/次 |
| `refs/eigh-project/AGENTS-旧项目交接全文.md:168`「框架地板 **3.6~4.1 µs**（`W245`）」；`:75` n=64 的 544 µs = QL 193 + 向量 294 + 标量 39 + 拷贝 3 + **启动 15** | 上届 910B | — | 3.6~4.1 µs |

**和我们对照（这一条是本轮最硬的发现）**
- 我们自己的两点：`t0(1)=3.547` / `t0(20)=5.090` ⇒ 斜率 **(5.090−3.547)/19 = 81 ns/核**，与 refs 的 66~90 ns/核 **咬合**。
- 但 `AGENTS.md §0.1` 现在用的是 **0.363 µs/块**（由 `t0(40)−t0(20)=12.357−5.090` 得）—— 它是 refs 标定的 **5.4 倍**，
  且**与我们自家 `t0(1)→t0(20)` 那条 81 ns/核 自相矛盾**（81×20=1.62，实测 7.267）。
  ⇒ 0.363 这个数至少跨越了两个 regime（>40 块进入第二波），**不该当"每块价"用**；ms 四格地板 `40×0.363+1.381≈15.9 µs` 因此可能被高估一个量级。
- 同核数下的缺口：refs 同族拟合预测 `1104 + 20×68 = 2.46 µs`，我们实测 **5.090** ⇒ **缺口 ≈2.6 µs**，
  量级恰好压在 GDUT 那条 `GET_TILING_DATA` prologue 3.0 µs 上 ⇒ **入口里最大的一笔不是"发射"，是"读 tiling 的标量路径 + 对象构造"**。
  ⚠️ 两处 refs 自相矛盾必须点名：GDUT 说 tiling prologue **3.0 µs**（冷/首帧），mhc 说挂 tiling 只 **+29 ns/核 ≈0.135 µs**（热稳态），
  **差 20 倍，不许相减，只许 A/B**。

### Q2 prep 为什么能更便宜（①字节 ②`DataCopyPad` vs `DataCopy` ③多维参数 ④`Nd2Nz` ⑤host 预排）

① **字节几乎不计。** `mhc_expand_optimization.md:2149`：`T_floor = 2.235µs + 1.5ns/KiB · io`（RMS 0.040µs）。
⇒ 我们 prep 的 1.381 µs **不是字节钱**，是发起次数 + 标量造表的钱。推论：任何"少搬点字节"的优化上限 ≈0.1 µs。

② **`DataCopyPad` 的代价是"描述符数"，不是长度。** `safety_belt...cpp:51-54`（坑 2，逐字）：
「`DataCopyPad` 每块 32B 槽… `blockLen=4/blockCount=count` 每块 34~60ns，B=4096 每核 86 行 × 3 列 = 258 块 → `aiv_mte2 15.8µs、总时长 21.4µs`；**DMA 描述符数量是致命变量，必须保持 O(1)**」。
`DataCopy` vs `DataCopyPad`：同文 `:301-306` 走 `fastPath`（起址/长度都 32B 对齐）时用 `DataCopy(pbRaw, pbGm_[rowStart*4], 4*count)`，否则 `DataCopyPad` —— 差别是**要不要 pad 参数**,不是速度档。

③ **多维参数一次搬多行**（两条 verbatim，注意单位不同是硬事实）：
```cpp
// GM→UB：srcStride 单位 = 字节（refs/.../2024S6/把题做队/ArgMin/op_kernel/arg_min.h:369-374）
uint32_t stride = dimSize < cols ? 0 : (dimSize - cols) * sizeof(U);
DataCopyExtParams copyParams{(uint16_t) rows, (uint32_t) (cols * sizeof(U)), stride, 0, 0};
DataCopyPad(xTensor, xGm[offset * operatorTimes], copyParams, padParams);
```
```cpp
// GM→UB：dstStride 单位 = 32B（refs/others/code/op_kernel/linalg_pinv.cpp:46）
DataCopyPad(matrix, input[offset], DataCopyExtParams{(uint16_t)n, n*4, 0, (pitch-n)/8, 0}, DataCopyPadExtParams<float>{false,0,0,0});
// UB→GM：srcStride 单位 = 32B，一条写 n 行（同文件 :97）
DataCopyPad(result[offset], lowMatrix[n], DataCopyExtParams{(uint16_t)n, n*4, (pitch-n)/8, 0, 0});
```

④ **`Nd2Nz`：refs 里有（`refs/ascendc-ub/nd2nz_README.md`），但它是 AIC↔UB 的 layout 变换（GM 的 Nz 分形格式），与本算子无关。** 没有找到任何一个 µs 档实现用它省时间。

⑤ **host 侧 AoS→SoA 预排：refs 里一个都没有。** 输入张量由判题给定，host 只能算 tiling；
真实做法是**核内**解交错 —— `refs/ascend-c-910b/references/high-score-patterns.md:126-128`
（通用尺寸=预生成字节偏移表 + 3 次 `Gather`；`N≤2048`=9 条 `vector_dup` 造 `0x9249249249249249` 位图环 + `GatherMask`；`N≤128`=`uint64_t` 成对标量写 `STP`），
以及 `docs_analysis.jsonl :: 逐行对照_大佬代码/14_snnu_fire_重写版逐行.md:18` 的 `VecSync<N> = G12(AoS→SoA) → …`。
⇒ **我们"prep 里做解交错"与 refs 同构，不是浪费；把它挪到 host 是这条路线的死点。**

**refs 里唯一"整块搬 + UB 内解列"的完整样本**（最接近我们）：`safety_belt_violation_geometry.cpp:38-45`
「搬运保持「**整块连续**」（每 tile 只有 **2 条描述符**），列抽取用 3 次 vgather；下标向量在 Init 里 `CreateVecIndex+Muls+Adds` 一次构造，
**运行期没有标量逐元素循环，也没有按 tile 的 `PIPE_ALL`**」。我们同构 ⇒ prep 剩下的钱只在"发起次数"和"造表"两处，
而 `AGENTS.md §0.1` 已判「造表 0.798 µs 结构性、删不掉」。

### Q3 写回：逐元素 `SetValue/GetValue` 还是整块 `DataCopyPad`

**全库普查**（`refdistill_scan.py stat`，2134 份 `op_kernel/*` 记录）：
- 出现 `SetValue/GetValue` 的：**771 份（36 %）**；出现 **≥10 次**的：**305 份（14 %）**；
- **零标量写回 且 用 `DataCopyPad`** 的：**230 份（11 %）**。

⇒ µs 档的主流是「整块 DMA 出去，让 DMA 自己跳 stride」。四份 verbatim：

1. `safety_belt_violation_geometry.cpp:400-419` `StoreOutput`：一次 `DataCopy`（对齐）或 `DataCopyPad{blockCount=1, blockLen=count*sizeof(float), 0, 0}`；fp16 路径 `Cast`+`PipeBarrier<PIPE_ALL>`+`DataCopyPad`，仅当本核还有下一 tile 才补栅栏。
2. `linalg_pinv.cpp:97`：`DataCopyPad(result[offset], lowMatrix[n], DataCopyExtParams{(uint16_t)n, n*4, (pitch-n)/8, 0, 0})` —— **一条写 n×n**，`srcStride` 把 UB 的 padding 裁掉。
3. `mhc_expand.cpp:165 / :229 / :337 / :380`：每个 task 恰好一条 `DataCopyPad(o_gm_[…], o_local, w)`（读也是每 task 一条）。
4. `arg_min.h:370`：写出同样走 `DataCopyExtParams{(uint16_t)rows, cols*sizeof(U), stride, 0, 0}`。

⚠️ 但对我们只剩"别加码"的意义：`AGENTS.md §0.5` 第 4 条已闭「靠换一种批量 `DataCopy` 吃收益」（`v604/v606/v608` 在 c4/c5/c6 只差 0.03 %），
`v372` 起 burst sink 一直 8/8 在跑。**我们真正没做的就是"逐命中那次标量取出"**，而那是 `AGENTS.md §0.1` 已立项的 `q-vs`。

### Q4 最短的实现

**`refs/算子库_JSONL数据集` 不带耗时字段** —— 逐文件核过 schema：
`index.jsonl`（25025 行：id/category/season/team/operator/path/file/lang/lines/bytes/doc_no/summary）、
`docs_analysis.jsonl`（179 行）、`code_elec.jsonl`(1396)、`code_skill.jsonl`(1011)、`code_s5s6_2024.jsonl`(5749)、`code_cann.jsonl`(16690)
**全都没有 time/score/rank 字段** ⇒ 无法给出"最快批次"。**不许编。**

能给的只有**结构最短**与它们的共同特征（全部满足"一次读 + 一次写 + `workspace=0` + 无 `Sort` + 无 per-hit 循环"）：
`mhc_expand.cpp`（8 次 `InitBuffer` + 每 task 2 条 DMA + 零向量指令）、`safety_belt...cpp`（每 tile 2 条描述符）、
fire 族（6 列定长直出）。榜单分布可以从 mhc 文档间接拿到：`mhc_expand_optimization.md:2176-2184`
「c1 `tbest 1.36` / min 1.46 / p10 1.56 / **p50 3.84** … `≤2.0µs` 有 **24 队**(c1)/20 队(c5) ⇒ **1.5 档是结构选择的产物**」。

### Q5 有没有实现**故意用很少的核**

**有，而且三个独立来源。**
- `high-score-patterns.md:75`（逐字）「**档位 A（极小 Shape 减负档）**：`N ≤ 64`(FP32)/`128`(FP16) 或极小输出规模 —— **少开核甚至单核运行**（规避多核启动头开销与 512B L2 伪共享）、简化 `TPipe`/队列初始化与 Host Tiling 计算，零循环展开直出」；`:189` 同义。
- `safety_belt...cpp` host `:163-175`：**blockDim 恒取 8**，且是"两次线上评测标定"，把 bd=5 从配置空间里删掉（+1.39~1.69 µs 专属慢路径）。
- `mhc_expand`:2141「`A4/A8/A16 = 2.60/2.40/2.70 ⇒ 38ns/核`」⇒ **8 块是最优点，不是"填满"**。

**反面证据必须一起读**（否则会抄成事故）：
- `docs_analysis.jsonl :: 逐行对照_大佬代码/76_官方赛季剩余族A对照注释.md:275`「**【"8 核最优"不要外推】** —— ecjtu/GDUT 的 8 核结论是在它们的数据量级（B≤4096、每核几百行）下测的；B 更小或行更宽时最优核数不同。**抄 blockDim=8 要带着自己的扫参**」。
- `mhc_expand_optimization.md:1465`：用一组"工作分布逐字节相同、只有空核数不同"的三重对照**否掉了"空核税"**，七档**极差 15.5 % / 27.1 %** ⇒「**单条 sweep 的阶梯扫描可以用来立核数律**这件事本身」被否。
- 同文 `:3383`：榜首 c1 `1.54` 低于空核地板 `1.88`「⇒ 折 4~5 核」——**这是推断，不是读数**，不许当证据。

⇒ 我们的空白正好在 refs 的强项上：`AGENTS.md §0.5` 第 2 条明写「blockDim 四扫（16/20/24/48）… **8–12 从未扫过 ⇒「20 最优」不是连续最优**」。

### Q6 `eigh` 项目的教训

- **「小 shape 1.3–1.6× 能做到」**：`AGENTS.md §2.1` 逐字「上届：小 shape 1.3–1.6× 能做到，大 shape 17–49× 做不到」。
  逐格读数在 `refs/eigh-project/研读笔记-前三名eigh代码.md:263-270`：n=15 我方 65.0 / C 34.43 / `tbest` 29.7~30.8 ⇒ **1.9×**；n=16 **1.5×**。
- **「启动开销」**：`AGENTS-旧项目交接全文.md:168`「框架地板 **3.6~4.1 µs**（`W245`）⇒「31 µs 是启动费」**不成立**；`PIVOT.md` 的 15.3 µs 是拟合值不是读数」。
  `:75`：n=64 的 544 µs 里**启动只占 15 µs** ⇒ **µs 级赛题启动是主项，ms 级赛题启动不是**。这条正是我们今天处境的镜像。
- **「80+ 变体换到 38 分」**：`WA突破复盘-eigh-8of12到12of12.md:373`「**别为了 µs 改实现**（单核 TLE、多核写回还没稳定）。上一届用 **800+ 变体换到 38 分**就是这条的学费」。
  ⚠️ 语境是"多核写回没稳定 + 单核 TLE"的时期，**不是"µs 不可改"**；别把它读成禁令。
- **有没有结论"µs 地板固定不可降"**：**没有。** 相反，`研读笔记:277` 把它归因到可改的地方：
  「**小 n 的战场是「入口 + 标量链的 ILP」**：A 用 4 路交错、C 用单核 L1 常驻 + 3 条手写 Givens 核、B 用解析/私有路径。**没有一份是靠「向量化 QL」赢的**」。
  并且 `AGENTS-旧:197` 立了反向纪律：「**反解出来的常数不是读数；凡未直接测量的项一律不得进预算表**」。

---

## §2 手法 → 我们有没有用 → 我们能不能照抄

| # | 手法（refs 出处） | 我们有没有用 | 我们能不能照抄 |
|---|---|---|---|
| 1 | **核数压在 8 上下**（GDUT host:163「恒取 8，两次线上标定」；mhc `T=1104+68·blk`；hs-patterns:75「少开核甚至单核」） | ❌ µs 四格钳 20 | ✅ **能，但必须自己扫**（76_:275 明令不要外推） |
| 2 | 空块/空核走了就 `return`，不写 GM（GDUT host:176） | ⚠️ `blockDim=min(AIV,m)` 兜住"块多于 m"，但**每核查询数为 0 的路径没测过** | ✅ 能（顺手做，几乎零成本） |
| 3 | 整块连续搬 + UB 内解交错，每 tile 2 条描述符（GDUT kernel:38-45） | ✅ 已同构 | ✅ 无需抄（同构） |
| 4 | 2D `DataCopyPad{blockCount, blockLen, srcStride, dstStride}` 一条搬多行 | ⚠️ 只用过 1D `blockCount=1` | ⚠️ 只在"定长多行"结构下有用，我们没有 |
| 5 | 描述符数 O(1)（GDUT:51-54，258 块 = 15.8 µs） | ✅ 已闭（整块搬） | ✅ 无需抄 |
| 6 | **手工 `DataCopyPad` 32 B 取 tiling 代替 `GET_TILING_DATA_WITH_STRUCT` 的标量 prologue**（GDUT kernel:63-69） | ❌ **全仓 8/8 包都是 `GET_TILING_DATA_WITH_STRUCT`** | ✅ **能**，GDUT 有真实提交 |
| 7 | 小 shape 在 **读 tiling 之前** `return`，参数编译期写死（`refs/ascendc-example-celu/submissions/sohnkee/op_kernel/celu.cpp:29-39` 的 `MODE_4`/`MODE_12`） | ❌ | ✅ 能（`REGISTER_TILING_DEFAULT` 仍留入口） |
| 8 | `InitBuffer` 次数 ≤3 / 静态 `LocalTensor` 绕过 `InitBuffer`（GDUT:58-59；`docs_analysis :: 86_收官J_cannref…:274`「约 900 cycle、端到端约 0.5 µs」） | ✅ **已用满**（`v940` 源码 `InitBuffer=0`、`TPipe=0`） | ✅ 无需抄 |
| 9 | 零标量写回，全向量 `DataCopyPad` 出（11 % 的内核） | ⚠️ 无槽 `-1` 预填是向量，**逐命中取出仍是标量** | ❌ 不能照抄（他们是定长输出，我们是变长 first-K） |
| 10 | 合批把"每核发起次数"与"每核行数"解耦（mhc:1185） | ✅ prep 已是大批量 | ✅ 无需抄 |
| 11 | 两遍扫描 + `SyncAll` + 前缀和做变长输出（hs-patterns:154-159 Radius 变长输出） | ❌ | ❌ **不能**：要 workspace，撞 `workspace=0` 红线 |
| 12 | `GatherMask` 奇偶/模式 4-6-2 抽列（hs-patterns:171 真机确认） | ✅ 已用 `Gather/GatherMask` | ✅ 无需抄 |
| 13 | AoS→SoA 在 **host** 预排 | ❌ | ❌ **不能**（输入张量由判题给定） |
| 14 | 极小 shape 单拍直出 / 单核（hs-patterns:75 档位 A） | ❌ c1 只有 75 条查询却开 20 核 | ⚠️ 部分能（与 #1 同一件事，别重复报账） |

---

## §3 三条可执行建议

**建议 1（主菜）：µs 四格 `blockDim` 20 → 8（顺带取 12 一个点）**
- **改什么**：`ops/radius` host 那条 `blockDim = min(AIV核数, m)` 之后被 `wide_axis` 钳到 20 的链（`AGENTS.md §4(b)` 口径，`radius.cpp` host L112-152），为 µs 四格单独走 **8**，并留一个 12 的编译期档。
- **为什么**：refs 三处独立标定 —— GDUT host`:163-175`「恒取 8，两次线上评测标定」+「43 块 5.12 µs → 4 块 2.54 µs」（≈66 ns/块）；mhc`:2313` `T=1104+68.0·blk`「8→3 省 0.33 µs」；mhc`:967` empty 8→1.5 / 16→2.1 / 40→3.9。**我们自己的 `t0(1)→t0(20)` 斜率 81 ns/核 与它们咬合。**
- **预计省**：12 × 81 ns ≈ **0.9 µs**（保守 0.5~0.9）。c1 从 6.68 → ~5.75（`t/tbest` 1.30× → 1.12×）；报账按 `§0.7(b)` 四步两端算分，**不许乘斜率**。
- **怎么证伪**：预登记 —— 同包只改 blockDim，**c1 ≤ 5.75 且 c2 退化 ≤ 0.4 µs** 才成立（c1 噪声带 ±0.05，c2 ±0.18）。
  若 c1 纹丝不动 ⇒ 「每块价」在判题机上不是 81 ns，§0.1 的 0.363 与 81 ns 两个数同时作废；
  若 c1 变慢 ⇒ 每核查询数翻倍把每查询 `V→S` 串行项也翻倍（净亏），**立刻封顶不再扫**，并把这句写进 §0.5。

**建议 2：入口改「一次 `DataCopyPad` 32 B 把 TilingData 搬进 UB」**
- **改什么**：全部 8 个包入口那两行（`REGISTER_TILING_DEFAULT` + `GET_TILING_DATA_WITH_STRUCT`，例 `ops/radius/v940-c2vec/op_kernel/radius.cpp:296-297`）——
  `REGISTER_TILING_DEFAULT` **保留**（GDUT kernel`:491` 记"删掉那个类会 14 例全 ERROR"），只把取值改成 32 B DMA 进 `TBuf` 再按结构体读字段（UB 标量读 ~8 cycle vs GM 标量读 0.48 µs）。
- **为什么**：GDUT kernel`:63-69` 逐字「`GET_TILING_DATA_WITH_STRUCT` prologue 实测约 **3.0µs** … 这里改成：一次 `DataCopyPad` 把 32B TilingData 搬进 UB，再按结构体读字段」；
  mhc`:2376`「裸入口 32.7 ns/核，挂 tiling 读跳到 ≈74 ns/核 ⇒ GM 往返 ≈29 ns/核 串行」。
  ⚠️ 两处量级差 20×（3.0 µs 冷/首帧 vs 0.135 µs 热稳态）—— **不许相减，只许 A/B**。
- **预计省**：热稳态 **0.1~0.35 µs**（若判题取中位数，首帧那 3 µs 摊不进来）。
- **怎么证伪**：预登记 —— c1 与 c7 **同向动 ≥ 0.2 µs** 才算；两格都在 ±0.05 噪声内 ⇒ 编译器已把我们这句降到同形态，**写进 §0.5 闭线**；
  c1 变慢 ⇒ 手工 DMA 引入的 MTE2 依赖比标量读更贵，回滚并把"少开核就少付 tiling 串行项"这条也划掉。

**建议 3：先花一炮把"地板"在**同一窗口**重标定（否则建议 1 的报价 ×5 不确定）**
- **改什么**：一个只改 entry 的探针包族：①进入 `Process` 立刻 `return`；②只读 tiling 不干活；③只做 prep 不查询。**c1 一格就够**（c1 是 µs 四格里 m 最小、噪声最小的），c2 当窗口计。
- **为什么**：`refs/20261124/RADIUS_TBEST_ROADMAP.md:181`「固定开销诊断：同真实形状测合法 `r≤0` 空输出、仅定批+写空…比较启动/写入与实际扫描差额」；
  mhc`:2160-2168` 的 `E*` 零流量臂就是这么把 2.100 µs 地板钉死的。**我们现在的三个 `t0` 点来自三个不同包，斜率 81 vs 363 ns 自相矛盾，而建议 1 的 0.9 µs 报价正靠它。**
- **预计省**：不直接省时间；但把建议 1 的上界从"0.9 µs 或 4.4 µs"收敛成一个数，并判掉 ms 四格地板 `15.9 µs` 是否高估 5×。
- **怎么证伪**：判据 = 三点是否落在一条 **RMS < 10 %** 的直线上。落不上 ⇒ "地板是线性的"这个假设本身错，改用 mhc 的「平地板 + 斜坡」两段式（`1.2 µs + 75~90 ns/核`）。

---

## §4 负面清单：refs 里**看着像**提速、其实已经闭掉（`AGENTS.md §0.5`）

| refs 里的诱惑 | 为什么不能发 |
|---|---|
| `ASCENDC_TPL_KERNEL_TYPE_SEL(AIV_ONLY)` / `KERNEL_TASK_TYPE`（refs 里 `tiling_key_linalg_pinv.h` 用了 10 次） | Tiling 模板编程下 `KERNEL_TASK_TYPE` **不生效**（§4(a)）；唯一通道已测 `v983-kt`：8/8 Pass、−0.01/+0.07/+0.09 µs ⇒ **发射侧杠杆全关** |
| "执行符号瘦身 / 删死码 / 单枚举编译"（refs 多处提 I-Cache） | `p00entry` 执行符号 −96.7 % 热态 0 收益；+182 680 B 死码 = 0.005 µs/KB；`v385-onekey` = **−0.70 分** |
| "再扫一遍 blockDim（16/20/24/48）" | 已扫过，48 块 ⇒ 21.50 µs。**建议 1 是 8/12 空白点，不是"再扫一遍"** —— 两者别混报 |
| "换一种批量 `DataCopy` 吃写端收益" | `v604-msbulk`/`v606-kk512` 在 c4/c5/c6 只差 0.03 %；`v372` 起 burst sink 一直 8/8 在跑 |
| "造表向量化 / 倍长 / 换域"（refs 的 `CreateVecIndex`+`GatherMask` 造索引表） | 4/4 RE（`v365/v370/v371/v640`）；`ArithProgression` 已下架；`FACTS.md §22.5` 判收益 ≈0 |
| "减 `InitBuffer` 次数 / 绕 `TPipe`"（refs 说 30~40 ns/次） | **我们已经是 0 次**（`v940` 源码 `InitBuffer=0`、`TPipe=0`，全用静态 `LocalTensor`） |
| "用 2D Strided DMA / 合描述符 省字节" | refs 自己说字节只值 **1.5 ns/KiB**（mhc:2149）⇒ 省 100 KiB 只值 0.15 µs；我们拷的量远小于此 |
| "两遍扫描 + 前缀和做变长输出"（hs-patterns:154-159 的 Radius 方案） | 要 workspace，撞 `workspace=0` 红线（`v1691-wsprobe2`：任何非零 workspace ≈ +1.1 ms 固定罚） |
| "Cube / FixPipe 参一脚" | 无实测带宽、无语义通过记录；eigh 实测「AIC 一启动就白付 ~860 µs」（`AGENTS-旧:610`） |
| "`Gather` 本身太贵，先修 Gather" | refs 那条「`Gather ~18 µs` 固定开销」是 **ms 级/别的形状**的读数（`docs_analysis :: sync_49.md:43`），我们 `v836` 已判 8 次 drain 只 8 cycle ⇒ 别拿它当理由 |
| "少开核还能顺带省 tiling 的串行项" | mhc:2376 说 tiling 读 **+29 ns/核**，20→8 只省 ~0.35 µs ⇒ **与建议 1 的 0.9 µs 有重叠，别两头报账** |
| 官方 `mx_driving` radius 参考（`build/refhunt/_driving/…`） | 已在 `AGENTS.md §0.8` 记完（`Cast(int64←int32)` 可用、`Duplicate<int64_t>` 不可用），**不重复蒸馏** |

---

## 附：本轮扫描可复现命令（只读）

```powershell
python -X utf8 -B build\refdistill_scan.py keys                      # 各 jsonl 的字段表（证实无耗时字段）
python -X utf8 -B build\refdistill_scan.py us                        # 全库 µs + 开销词命中
python -X utf8 -B build\refdistill_scan.py g "<regex>" "<pathsub>"   # 带 file:line 的内容 grep
python -X utf8 -B build\refdistill_scan.py doc "<pathsub>" <lo> <hi> # 定点 dump（逐行带行号）
python -X utf8 -B build\refdistill_scan.py stat op_kernel 22         # 写回风格普查（2134 份）
```
