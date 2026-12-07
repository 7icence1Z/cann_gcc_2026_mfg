# v2569-qvsvec —— 「把每查询一次 V→S 从核里摘掉」：**V→S 台账 + 空白对照（不可发炮）**

> **状态：未改一行代码，本包与血统包逐字节相同，是空白对照，不是候选臂。**
> 结论（先读这四条，§2 是证据）：
>
> 1. **`c1/c7/c8` 所走的 `RadiusSmallDirect` 里，逐命中的「`GatherMask` → 读计数 → 逐命中标量取下标」结构已经不存在**
>    —— 它在本仓是 `v2093`/`v2541`/`v2548`/`v2557` 四代改造之后的产物（向量"魔数链"直接产出 `(qi,j)` 对，`selv`/`rsvdCnt` 写了没人读）。
>    ⇒ 派工前提「c1 body 里每查询一次 V→S」**在当前内核里为假**。这里只剩 **3 条 UB `GetValue`/查询**（y 坐标），~22 cycle/查询。
> 2. **派工里「`prep` 的 35× 差距主要是 V→S 等待」这个假设已经被 `v2568-prepcut` 判死**：`prep` 2276 cycle 里
>    **66 % 是 3 条 de-interleave `Gather` 的逐 lane 计价（1596 cycle）**，24 % 是 `O(log n)` 造表，**V→S 残差 134 cycle = 5.6 %**。
>    「35×」是**单位错配**（`Gather` 按输出 lane 计价，不按带宽），不是等待。见 §9-F1。
> 3. **真正还留着「每查询一次 / 每命中一次 V→S」的是 `RadiusGridScan`**（§2 表 B 段），而它服务的是 **c2**（以及 ms 格的 c3/c6、大的 `n`），
>    **不是 c1/c7/c8**。⇒ 这条线的兑现格是 **c2/c3/c6**，而 c1 的派工目标（`≤5.90 µs`）在这条线上**结构上不可能**（§7 给账）。
> 4. 因此本包**不改代码**。它交付的是**本仓第一份逐点位 V→S 台账**（§2）+ 把残余 V→S 的**上界算成 µs/分**（§7）+ 三条反证条件（§9）。
>    按 `v2568` 的先例，空白对照**不可发炮**。

## 1. 血统与体积

| 项 | 值 |
|---|---|
| 血统 | `ops/radius/v2564-nettabcap` **整目录 `Copy-Item -Recurse`**，未改任何字节 |
| `op_host/radius.cpp` | 23 620 B · md5 `B1388428C26C362B432E9D82A2A81A3F` |
| `op_kernel/radius.cpp` | **363 466 B** · md5 **`4E90E5C9A4B6AF032A6493B93B0ECCAD`** |
| `op_kernel/radius_tiling.h` | 1 562 B · md5 `1036A15004028CF2B3069319C56A7618` |
| `op_kernel/tiling_key_radius.h` | 3 430 B · md5 `AFADA4AE46BF3485043760DD0BD40BDE` |
| **4 文件合计** | **392 078 B < 399 360 B** ⇒ 余量 **7 282 B** |
| `workspace_bytes` | **0**（host 未改，`L154-156` 原样） |
| `blockDim` | 未改（`wide_axis` 钳到 20；µs 四格 B=20，ms 四格 B=40） |
| 体检 | LF 计数见 §5 末尾；CRLF=0 / 裸 CR=0 / BOM=False / `\ufffd`=0 / 控制符=0 |
| kernel 行数 | 6 378 行 |

**唯一变量：无。** 这是本包存在的**全部理由**：它是「V→S 台账」这一份证据的可复现载体，同时也是一份新跑过三门的空白对照。

## 2. ★ V→S 点位台账（本仓第一份，逐点：行号 / 所属函数 / 谁吃这个标量 / 能不能向量化）

术语与单价（`OPLAW.md` §2，`AGENTS.md` §0.7 第 5 条）：**GM 标量读 ≈73 cycle / UB 标量访问 ≈7.4 cycle / 依赖向量 op ≈73 cycle / `PipeBarrier` ≈1.04 cycle**。
判据「per-query」= 每一条查询付一次；「per-core」= 每个核付一次；「per-hit」= 每个命中付一次（最贵的一类，因为它乘命中数）。

### A 段 —— `RadiusSmallDirect`（**c1 / c7 / c8 的实走路径**，`SMALL_US=1` 时 `RadiusRunRange` L3635 第一优先）

| # | 行号 | 函数 | 语句 | 谁吃这个标量 | 频次 | 能否向量化 |
|---|---|---|---|---|---|---|
| A1 | 2679-2681 | `RadiusSmallDirect` | `yy0/1/2[t] = rawYf.GetValue(yb+d)` | 紧接的 `Adds(d2,c0,-yy0,al)` 等 3 条向量加法的**标量操作数** | **per-query ×3**（fp16 分支） | **能**：`Brcb`(1 条/批) + `BinaryRepeatParams{1,1,0,·,8,0}` 的 `Sub`，见 §3-A |
| A2 | 2683-2685 | 同上 | `yy0/1/2[t] = rawY.GetValue(yb+d)` | 同上（fp32 分支） | **per-query ×3** | 同上 |
| A3 | 3049-3050 | 同上 | `p0/p1[s] = o0i/o1i.GetValue(rr*kk8+tt2)` | `DataCopyPad` 之后的**标量尾**，写 `p0/p1` | **per-hit**，但仅 `kk8 != kk` 时才进，且 `gtot-gdma ≤ 3` 个/核 ⇒ **≈3 次/核，实为 per-core** | 不能（`int64` 标量写回，长度依赖值）；**量级可忽略** |
| — | 2675/2683/2690 | 同上 | `yUb ? UB 读 : RadiusLoadPoint<>` | —— | `yUb=false` 时改走 GM 标量读（更贵） | c1/c7 的 `yUb=true`（`ynd=nq·DD=12 ≤ YN=384`、`yby=48 B`）⇒ **不进这条路** |

**A 段合计 per-query V→S = 3 条 UB 读 ≈ 22 cycle/查询 ≈ 0.009 µs/查询（2.5 GHz）。** 这就是「c1 body 里全部 V→S」。
`v2548` 的注释（L2707 附近）已记：**`selv` 写了没人读** ⇒ `GatherMask` 的计数回读在这一臂上是**死的**（详见 §3-B）。

> 旁证（门②实测，非推断）：`seg-n128-by3`（c8 形）`薄路:ok=40` ⇒ **c8 确实走本函数**；
> `seg-n512-bx2` / `seg-n128-bx3`（c2 形）`薄路:ok=0` ⇒ **c2 不走本函数**。两条读数把 A/B 两段的归属钉死。

### B 段 —— `RadiusGridScan`（**c2 的实走路径**：`RadiusRunSegVec` L3649 → L3079；也是 c3/c6 与大 `n` 的兜底）

| # | 行号 | 函数 | 语句 | 谁吃这个标量 | 频次 | 能否向量化 |
|---|---|---|---|---|---|---|
| B1 | 992-994 | `RadiusGridScan` | `qy0/1/2.SetValue(q, yf[0/1/2])` | `yf[]` 是**GM 标量读**（`a.y.GetValue`），每查询 3 次 **≈219 cycle** | per-query ×3 **GM** | **能**：`v2564` 自己就在 A 段用 `DataCopyPad` 把 y 搬进 UB（L2471-2496，48 B）⇒ 同一招搬到 B 段即可；**本仓已证、无新 API** |
| B2 | 1088 | 同上 | `qfl.GetValue(q)` | 跳过已完成查询的判断 | per-query ×1 | 能（批内向量化） |
| B3 | 1089-1091 | 同上 | `qy0/1/2.GetValue(q)` | 3 条 `Adds` 的标量操作数（L1096/1098/1100） | per-query ×3 | **能**，同 A1 的 `Brcb`+stride 法 |
| B4 | 1108 | 同上 | `qct.GetValue(q)` | 起始命中计数 `cntq` | per-query ×1 | 难（要当循环初值） |
| B5 | 1192 | 同上 | `qct.GetValue(q)` | 尾部 `(-1,-1)` 填充的起点 | per-query ×1 | 能（预填 + 常量长度写） |
| **B6** | **1122 / 1129 / 1137 / 1144 / 1155 / 1166 / 1173** | 同上 | `sel.GetValue(r)` / `sel2.GetValue(r>>1)` / `mkw.GetValue(s)` | **`GatherMask` 压实后的命中列表**，逐命中取点号，喂 `RadiusPut2` | **per-hit**（乘 `nh`；判题命中率 10~20 %，`nh` 可达 `kk`） | **本包认为能、但不该由我发**：`ORDER_VALUE_INDEX` + `Gather`（ref 有跑通先例）能把 `(值,下标)` 一次取出；但见 §3-C 的两条反对理由 |
| B7 | 1508-1509 | 同上（第二拷贝，`oQY0` L1321 起） | `y0v[na] = qy0/qy1.GetValue(q)` | 同 B3 | per-query ×2 | 同 B3 |
| B8 | 900-903 | 同上 | `c0/c1/c2.GetValue(e)` ×8 | `#if NRC_GM_PLANE` 调试自检 | **编译期关闭**，不进二进制 | —— |
| B9 | 1079-1081 | 同上 | `c0/c1/c2.SetValue(p, GRID_FAR)` ×`head` + `PipeBarrier<PIPE_ALL>` | head 段毒化 | **per-(查询块)**，`head==0` 时恒 0 次 | 能（`Duplicate`） |
| B10 | 1180-1181 | 同上 | `qct.SetValue` / `qfl.SetValue` | 回写本查询的命中数/完成位 | per-query ×2 | 能（但见 §3-C） |

**B 段合计（c2 口径，`nq` 每核未知 ⇒ 只给单价）**：每查询 `3×73 + (1+3+1+1+2)×7.4 ≈ 219 + 59 = 278 cycle ≈ 0.111 µs/查询`，
**再加 per-hit `7.4` cycle × `nh`**。这是 `AGENTS.md` §0.1 ③ 说的那 0.7 µs/查询的**真正所在**。

### C 段 —— 其它 `GetValue`（与本派工的 c1/c7/c8/c2 无关，列全以免误派）

| 行号 | 函数 | 归属 | 说明 |
|---|---|---|---|
| 141/144/145 | `RadiusBandHit` | cells 臂（c4/c5/c6） | per-hit，cells 臂的已知成本 |
| 557-560 / 698-701 | `RadiusVecGateScan(Half)` | 门控校准，per-core 少量 | 不影响 µs 四格主路径 |
| 1241/1245/1256-1257 | 本地 shim 里的 `Cast`/`MulAddDst` 弱实现 | **本地门禁专用**，真机不编 | 台账里出现但不计费 |
| 1796-1797/1805/1830-1835/1855-1887 | `RadiusCellRows` / `RadiusCellExactFast` / `RadiusCellGroup` | cells 臂 | 与本派工无关 |
| 1951/1966/2018 | `RadiusCellExactFast` | cells 臂 | 同上 |
| 2086/2181-2182 | `RadiusCellGroup`/`RadiusQueryCells` | cells 臂 | 同上 |
| 2880-2911 | `RadiusSmallDirect` 的 `assumeK` 二分块（L2826-2918） | **`segA=false` 硬关**（`v2323` 判死：c2 ≥7.10 µs × 21 发） | 这一段**有**「`GatherMask`→读计数→逐命中标量取下标」的旧结构，但**它是死的** |
| 3220/3283-3284/3315-3316/3369-3370/3419-3420/3475-3476/3506/3558 | `RadiusUbDirect` 系 | `SMALL_US=0` 且大 `n` 才进 | c1/c7/c8 不进（`SMALL_US=1` 直接 `return`） |
| 3620-3621 | `RadiusSortPoolG` 取回 | c3 排序链 | 与本派工无关 |
| 4020-4025 | `RadiusSortCalib` | 排序链标定 | per-core |
| 5465/5498/5724/5782/5855/5876 | `Process`/探针 | per-core | 与本派工无关 |

## 3. 删了哪些点 / 为什么本包一个都没删

**本包删了 0 个点。** 按派工里给的优先级逐条对账：

### 3-A 优先级 (1)：`RadiusSmallDirect` 的 y 标量取指（A1/A2）——**能删，但值 1/5 发炮线，且参数形态本地无判据 ⇒ 不发**

- **形态**（已把参数顺序读死，`build/c4ops/bcast_gate.py:44-51` 的 shim 与 `BinaryRepeatParams` 字段序一致）：
  `BinaryRepeatParams{ dstBlkStride, src0BlkStride, src1BlkStride, dstRepStride, src0RepStride, src1RepStride }`。
  ⇒ 本处应为 `{1, 1, 0, al>>3, 8, 0}`，`mask = UINT64_MAX`，`repeatTimes = al/64`。
- **位等价**：`Adds(dst, src, −y)` 与 `Sub(dst, src, bcast(y))` 是同一个加法器、同一组操作数（`−y` 先算出再入向量）⇒ 逐位同，含 ±0/±Inf/NaN。
- **为什么仍然不发**：
  1. **量级不够**（§7 有账）：A 段全删 = c1 **−0.053 µs**、c7 **−0.13 µs**（含 fp16 那条 `V_S` 排空）⇒ 均分 **+0.11 ~ +0.24**，**低于 +0.5 发炮线**，且这是上界。
  2. **`Brcb`/`BinaryRepeatParams` 的正确参数形态在本仓没有本地判据**。`ops/radius/v2444-c4bcast/NOTES.md` §4 记了同一件事上的一次**实错**
     （`src0BlkStride=0` + `mask=64` ⇒ 三个用例「命中全丢」`got(-1,-1)`），§5 还留着两条它自己消不掉的未决风险
     （① `mask` 是逐 bit 掩码还是参与个数；② `al≠64` 时只能靠 stride 组合）。**照抄必错**，而修好之后也只剩 1.4 %（同 §7 的实测价）。
  3. 本地门禁对 `Brcb` **没有桩**（`run_suite` 的 `SHIMBASE` 里没有 `Brcb`，`bcast_gate.py:87` 的 `assert` 就是为此写的）
     ⇒ 用它就必须套 `bcast_gate.py` 那层补丁跑门，**「三门全绿」这句话当场作废**（那是我自己写的语义模型，不是冻结 shim）。

### 3-B 优先级 (1) 的前置事实：**A 段的「压实 → 读计数 → 逐命中取下标」已经被删掉了**

`RadiusSmallDirect` 的 `!q2c`（c1/c7）路径现在是：`Duplicate(tmpf,-1,rem*asw)` → `GatherMask(tmpf[t*asw], ixf, mk8U, true, nvu, {1,1,0,0}, selv)`（L2806-2812，**`selv` 写了从不读**）
→ `Muls/Adds(cS[t*kk8], tmpf[t*asw], …)` → 向量"魔数链"（L2940-2957）：
`Duplicate(qv,(float)(int32_t)(qs0+1),kk8i)` + `Adds` 倍长 → `Cast(o1i,cS)` → `Mins/Adds/Mul/Adds` → `Cast(o0i,ft)`。
**`o0i/o1i` 就是 `(qi, j)` 对**，一次到位，中间**没有任何标量回读**。⇒ §0.1 ③ 描述的旧结构在这一臂上**已经不存在**。

### 3-C 优先级 (2)：`RadiusGridScan` 的 B6（`GatherMask` → 计数 → 逐命中取下标）——**结构上能删，但这是 c2 的臂，不是 c1 的**

三条反对理由，按强度排：
1. **派工的成功线是 c1，而 c1 根本不进这个函数**（门②读数：c2 形 `薄路:ok=0`，即 `RadiusSmallDirect` 拒收；c2 → `RadiusRunSegVec` → `RadiusGridScan`）。
   ⇒ 改了它，c1 一分不动。**这是最关键的一条。**
2. **`AGENTS.md` §0.7 (d) 的 `v838` 形态在这里成立**：B6 的下游 `RadiusPut2(sk, a, qrow+cntq, qi, g, …)` 要按命中序把 `(qi, g)` 装进**输出行**，
   即「跨行重排 `(i,id)` 对」—— `v838` 判负 **+8.4 µs** 就死在这 6 条/命中的向量取出 op 上；
   而 `v626-vecfill` 能成，是因为它只需「预填 + 压实到前段 + 写 `[0, rsvdCnt)`」，**不做跨行重排**。B5/B10 的「预填 `-1` + 常量长度写」属于后者（可以），B6 属于前者（不行）。
3. `v1460-gmask` 及其 8 个后续变体（`v2015`/`v2018`/`v2107`/`v2231`/`v2235`/`v2237`/`v2263`/`v2276`）把「`Gather`→`GatherMask` 解交错」这条线**在判题机上判了负**（8/8 Pass，均分 −1.26）⇒ 在这个位置换压实原语，本仓有 9 发反证。

### 3-D 优先级 (3)：蒸馏 §5 ⑥（Counter 模式 `GatherMask` 后复位）

**不适用**：本仓 `GatherMask` 只用了**张量掩码的 reduce 形态** `GatherMask(dst, src0, maskTensor, true, len, {1,1,0,0}, rsvd)`，
**从头到尾没有用过 `uint8_t src1Pattern` 的 Counter 形态**（`grep` 全核 0 处）⇒ 没有「Counter 模式没复位」这个 bug 可修。
（`src1Pattern` 的**真机可用性**本身已在本仓消掉争议：`build/elecops/ref/treeline_xjtu_qingmeng/op_kernel/batch/`
`tree_batch_process_abs.h:450-451` 逐字为 `GatherMask(tileLo_,record_,uint8_t(1),GatherMaskParams(1,2,8,0));`
`GatherMask(tileIdx_…ReinterpretCast<float>(),record_,uint8_t(2),GatherMaskParams(1,2,8,0));` —— 是**运行中的代码**。
但本包**没有用它**，所以这条 API 风险与本包无关。）

## 4. 官方逐字引用（每条带 文件 + 行号）

1. **`1.459×`**（摘掉 `GetValue` 的 V→S 等待）：`build/distill/CANN_DISTILL.md` §1 行 1 原表
   —— `27.716 → 19.004 µs` = **1.459×**；长行 `172.016 → 120.284` = 1.430×。
2. **`步长设 0`**：`build/distill/_repo/cann-samples/Samples/2_Performance/softmax_membase_story/src/v04/softmax_common.h`
   —— **L115 逐字**：`// 全程使用Vector指令，避免GetValue等待V->S同步而打断DB流水。`
   三步实现（同文件 L103-118）：`ReduceMax/ReduceSum<float, Pattern::Reduce::RA, false>(dst, src, tmp, repeatShape, true)`，
   `repeatShape[2] = {repeatTimes, UB_REPEAT_ELEMS}`（即把输入当 `[repeat数, 64]` 折成 64）→ `WholeReduce` → `Brcb` 广播到前 32 B；
   **下游按 stat 源 `stride 0` 读**。
3. **`Brcb` + `RepeatStride = 0`**（一个标量 × 32 lane × 6 组）：
   `build/elecops/ref/treeline_xjtu_qingmeng/op_kernel/batch/tree_batch_search_spatial_static_state.h`
   —— **L340** `Brcb(…, uint8_t(g_dup), BrcbRepeatParams(1, 8));`、**L342** `BinaryRepeatParams{1,1,0,8,4,8}`（`src1BlkStride = 0`）、
   **L341/L346** `SetVectorMask<float, MaskMode::NORMAL>(32)`、**L515-516** `CompareScalar` + `Select` with `__builtin_inff()`。
4. **`ORDER_VALUE_INDEX` 一次取到值 + 下标**：
   `build/elecops/ref/treeline_xjtu_qingmeng/op_kernel/batch/tree_batch_certify_refined_body_return.h:142-145`
   —— `WholeReduceMin(record_, FixedFewW(0), 8, 1, 1, 1, 8, ReduceOrder::ORDER_VALUE_INDEX);` 然后
   `Gather(offset_, record_…int32, outputOffset_…uint32, 4U, 1);` / `Muls(offset_, offset_, int32_t(4), 1);` /
   `Gather(tileIdx_…float, record2_, offset_…, 0U, 1);` —— **全程无 `GetValue`**。
5. **`GatherMask` 的 `count==0` 是 NOP 且不写** ⇒ 零命中查询可以不分支直接发（`build/elecops/ELEC_DISTILL.md` §5）。
6. **剪枝必须写 `+inf`、不许删元素，且界要放宽 ×`1.0000152587890625F`（= 1+2⁻¹⁶）**
   （`tree_batch_search_spatial_static_state.h` L353/L356：`Muls(…,1.5258847270160913e-5F,64)` / `Muls(…,1.0000152587890625F,64)`）。
7. **反例**：「减少 `reduce` 次数」只在噪声内值 3.2 %。

## 5. 三门读数（**串行、独占，一次跑一门**）

命令与原始输出分别存于 `build/vskill/g1_suite.txt` / `g2_bn40.txt` / `g3_us4verify.txt`。

| # | 命令 | 结果 |
|---|---|---|
| ① | `python -X utf8 -B build\v2202_suite\run_suite.py v2569-qvsvec` | **`用例 34/34 PASS`** · `RESULT: PASS` · 排序链覆盖：`Sort32>0` 11 例 / `MrgSort>0` 11 例 / `RadiusSortPoolG>0` 11 例 · 单元自检 PASS |
| ② | `python -X utf8 -B build\uslean2\harness_uslean32.py v2569-qvsvec --bns=40` | **`用例 102/102 PASS`** · `RESULT: PASS`（4.6 s） |
| ③ | `python -X utf8 -B build\us4verify\run_us4verify.py v2569-qvsvec` | **`用例 25/25 PASS`** · `RESULT: PASS` · 排序链覆盖：各 1 例 |

**门② 的逐核 `ok=B/B` 与 `Σnq==m`（派工硬要求，本包全绿）**：102 例中 98 例 `薄路:ok=B/B` 且 `Σnq==m`，例外 4 例属**结构性空核**
（`edge-n64` `ok=20/20` 空核 20、`edge-n2048` `ok=20/20` 空核 20、`bound-n2049`/`bound-n4096` `ok=20/20` 空核 20），
以及派工已知的「c2/c3/c6 形不进薄路」用例（`seg-n512-bx2` / `seg-n128-bx3` / `big-n8192` 等 `薄路:ok=0`，**这是设计而非缺陷**，见 §2 旁证）。
逐格原样读数摘录（全部 40 核满工作、`Σnq==m`）：

```
sp-n2048-m75-d3k32  b40 PASS ok=40/40 空核 0 cov=OK tok=OK 薄路:call=40 ok=40 Σnq=75/75 ==m
full-n128           b40 PASS ok=40/40 空核 0 cov=OK tok=OK 薄路:call=40 ok=40 Σnq=75/75 ==m
f16-n2048           b40 PASS ok=40/40 空核 0 cov=OK tok=OK 薄路:call=40 ok=40 Σnq=75/75 ==m
ign-n200            b40 PASS ok=40/40 空核 0 cov=OK tok=OK 薄路:call=40 ok=40 Σnq=200/200 ==m
seg-n128-by3        b40 PASS ok=40/40 空核 0 cov=OK tok=OK 薄路:call=40 ok=40 Σnq=60/60 ==m
```

**文件体检**：`op_kernel/radius.cpp` 6 378 行，CRLF=0，裸 CR=0，BOM=False，`\ufffd`=0，控制符=0（`\n`/`\t` 除外）；四文件 392 078 B。

## 6. 变异自证（**必须有区分力，否则“本机零覆盖”**）

脚本 `build/vskill/mut_proof.py`（只在自己进程里改字节 → 落盘 → 跑门② → 还原 → 验 md5），原始输出 `build/vskill/mut_proof.txt`。

| 变异 | 改的哪一处 | 门② 结果 | 判定 |
|---|---|---|---|
| **基线（未改）** | —— | **102/102 PASS** | 绿 |
| **M1** | `RadiusSmallDirect` 的 y 标量取**错维**：`yy1[t] = rawYf.GetValue(yb + 1u)` → `GetValue(yb)`（fp16 + fp32 各一行） | **45/102 PASS，72 格红**（例：`sp-n64-m75-d2k32` `q10[s0] got(10,49) gold(-1,-1)`） | **红 ⇒ 门② 对 A 段有满区分力** |
| **M2** | `RadiusGridScan` 的逐命中标量取下标**错步长**：`sel.GetValue(r) / (int32_t)(DD*4)` → `/ (int32_t)(DD*4+1)`（4 处同源拷贝） | **94/102 PASS，17 格红**（例：`seg-n512-bx2` `q1[s0] got(1,145) gold(1,164)`；`big-n8192` `q3[s0] got(3,76) gold(3,83)`） | **红 ⇒ 门② 对 B 段也有区分力** |
| **还原** | —— | **md5 = `4e90e5c9a4b6af032a6493b93b0eccad` = 原值 MATCH** | 干净 |

**结论**：两道门最容易被怀疑“零覆盖”的点（c1/c7/c8 的 y、c2 的逐命中取下标），门② **都有区分力**。
这与派工里那条警告（「改坏 2 个表槽，门①③仍全绿，只有门②变红」）**方向一致**：结论一律挂在门②上。

## 7. Δ 两列预测（四步法，逐格两算再相减；`tbest = [5.130, 4.450, 30.554, 77.606, 58.199, 30.931, 5.197, 4.507]`）

`score_c = 100 / (1 + ln(t_c/tbest_c)/ln1.5)`，`ln1.5 = 0.4054651`。**本包 `t` = 血统包母线 ⇒ Δ ≡ 0。**

**基线 `v2564`（= 本包）逐格**：

| 格 | c1 | c2 | c3 | c4 | c5 | c6 | c7 | c8 |
|---|---|---|---|---|---|---|---|---|
| `t` µs | 6.693 | 6.867 | 65.813 | 418.653 | 196.127 | 186.670 | 7.217 | 7.187 |
| `t/tbest` | 1.30 | 1.54 | 2.15 | 5.39 | 3.37 | 6.04 | 1.39 | 1.59 |
| 分 | 60.389 | 48.311 | 34.573 | 19.392 | 25.023 | 18.405 | 55.254 | 46.493 |

**均分 = 38.4799**（与派工口径一致）。

**prep / body 前后估计（`t = t0(B) + prep + ⌈m/B⌉·body`，`B = 20`，`t0(20) = 5.090`，2.5 GHz）**：

| | `prep` µs | `body` µs/查询 | c1 预测 | c7 预测 |
|---|---|---|---|---|
| **前（本包 / v2564）** | **0.964** | **0.184** | `5.090+0.964+4×0.184 = 6.790`（实测 6.693 ⇒ 误差 −1.4 %，口径自洽） | `5.090+1.206+4×0.236 = 7.240`（实测 7.217，−0.3 %） |
| **后（若发 §3-A 臂）** | **0.964（不动）** | **0.175**（去掉 3 条 UB `GetValue`：`3×7.4/(m/B) = 22/4 ≈ 5.5`→ 按每核 6 条查询实测为 `18×7.4=133` cycle ⇒ −0.053 µs/格；c7 另去 fp16 `V_S` 排空 ⇒ −0.13 µs） | **6.637** | **7.087** |

> 只用判题机三点 `t0(1)=3.547` / `t0(20)=5.090` / `t0(40)=12.357`。**不使用已撤销的 `t0(B)=3.466+0.0812·B`**（910B2 外机拟合）。
> `prep` **不动**是有依据的：`v2568-prepcut` §2.2 把 `prep` 2276 cycle 的 13 段逐段结了账（`Gather`×3 = 1596、造表 = 577、其余 = 103），
> 且 §3 论证三条「减 prep」的臂全死。

**§3-A 假设臂的四步账（这才是「不发」的量化理由）**：

| 格 | 前 `t` | 后 `t`(上界) | 比值 | 类 | 步② ÷0.405465 | 步③ +1 | 步④ 100÷ | Δ分 |
|---|---|---|---|---|---|---|---|---|
| c1 | 6.693 | **6.637** | 1.2939 | ln = 0.25766 | 0.63540 | 1.63540 | **61.15** | **+0.76** |
| c7 | 7.217 | **7.087** | 1.3636 | ln = 0.31025 | 0.76520 | 1.76520 | **56.65** | **+1.40** |
| 其余 6 格 | —— | 不动 | —— | —— | —— | —— | —— | 0 |

**均分 Δ = (0.76 + 1.40)/8 = +0.27**（四舍五入后 `38.48 → 38.75`）。
⇒ **上界 +0.27 < 发炮线 +0.5**，且这是**乐观端**（① 忽略 `Brcb` 自身 2 条 op 的价；② 假定 fp16 `V_S` 排空能整条删；③ 假定 `Brcb`+stride 形态一次就对）。

**反向对账：c1 的派工目标 `≤5.90 µs` 需要什么** —— `5.90/5.130 = 1.150` ⇒ 74.35 分 ⇒ c1 单格 **+13.96 分** ⇒ 均分 **+1.75**。
要在 `prep=0.964` 不动的前提下做到，`body` 需从 `0.184` 降到 `0.0810 µs/查询`（**降 56 %**），
而 `body` 里每批次共 26 条向量 op（28 条减去 c8 那 2 条毒化：4 `Duplicate` + 12 算术 + 1 `CompareScalar` + 2 `GatherMask` + 1 `Abs` + 1 `Mins` + 4 填充），
**全删光也只能到 0.1184 µs/查询**（= `26×73+...`）—— 所以 `≤5.90` 还要求 `prep` 一起降。
⇒ **结论：c1 的这条目标在「V→S」这条线上不可达，与发不发无关。**

## 8. 预登记（照发炮标准写，便于将来任何一臂直接套用）

- **窗口度量 = `c2`**（四格中唯一"窗口计"，同码可漂 +18 %）。
- **本包（空白对照）**：不可发炮。若被误发，预期 8 格**逐格与 `v2564` 在重复性内相同**（`c1 ±0.05 / c2 ±0.18 / c7 ±0.15 / c8 ±0.05 µs`）。
- **§3-A 臂（若将来有人发）**：兑现 = **c1 `≤6.62 µs` 且 c7 `≤7.10 µs`**；半兑现 = 只有 c7 兑现；**反证 = c1 `≥6.70` 或 c7 `≥7.20`（同窗口）⇒ 弃臂不回滚**；任一格 WA/RE ⇒ 弃臂不重试。
- **§3-C 臂（若将来有人碰 c2 的 `RadiusGridScan`）**：兑现 = **c2 `≤6.47 µs`**（需 ≥0.4 µs 才能在窗口噪声里可信）；**反证 = c2 `≥7.20` 或 c1/c7/c8 任一 ≥基线 +0.1 µs**（因为它加的是每命中 op，会外溢）。
- **回滚线**：本包无改动，无需回滚；两臂一旦越过反证线**不回滚、只结案**（`AGENTS.md` §5 第 1 条：不许开"分数没涨就回滚"的贪心门控）。

## 9. 反证条件（本包结论在什么情况下作废）

- **F1（针对「`prep` 的 35× 是 V→S 等待」这个假设）**：若有人在**判题机**上测出
  ① `prep` 的 `V_S`/`GetValue` 相关指令被整段删掉后 `c1` 仍动 >0.3 µs，或
  ② `Gather` 的实际单价 ≫ 1.19 cycle/lane（`v2568` §2.4 的账就塌），
  ⇒ 则 §1 结论 2 作废，`prep` 重新成为候选。**测法**：`v637-gmfloor` 那样只留 `prep` 的探针 + 把 3 条 `Gather` 换成 `GatherMask` 后读数（`v1460` 已有一次负读数，但那是在别的窗口）。
- **F2（针对「A 段只剩 3 条 UB `GetValue`」）**：若 `yUb` 在判题机上不是 `true`（即 `nq·DD > YN=384` 或 `yby == 0`），
  则 A 段改为走 `RadiusLoadPoint` = **3 条 GM 标量读/查询（≈219 cycle）**，量级从 0.009 变 0.088 µs/查询，§7 的上界要 ×10。
  **测法**：`v2548` 已有的 `ybuT`/`yby` 打印，或把 `YN` 改小看 `c1` 是否突增。
- **F3（针对「c2 走 `RadiusGridScan`」）**：若判题机的 c2 实际 `m ≤ 20`（即每核 1 条查询）或 `n < 8192` 使 `SMALL_US` 变 1，
  则 c2 可能落进 `RadiusSmallDirect`，B 段整张表对 c2 失效。**测法**：门②已在 `seg-n512-bx2` 上给出 `薄路:ok=0`，
  但那是本机构造的形状；判题机形状未证（`AGENTS.md` §0.3 ④「`m(c2/c8)` 未知」）。
- **F4（针对门禁覆盖）**：若将来 `run_suite` 的 shim 加了 `Brcb` 桩，§3-A 第 3 条反对理由（门禁会失去冻结 shim 的背书）自动作废。
- **F5（针对路由归属）**：若有人改 `RadiusRunRange`（L3631-3670）的 `SMALL_US` 判定或 `RadiusSmallDirect` 的入口门（`entryFull`），
  则 A/B 两段的归属要重测。**本包的 A/B 归属以门② 的 `薄路:ok` 字段为唯一凭证。**

---

### 一句话交接

**「每查询一次 V→S」在 c1/c7/c8 上已经不存在了（只剩 3 条 UB 读，值 +0.27 均分，低于发炮线）；它只活在 c2 的 `RadiusGridScan` 里，而那里要过 `v838` 那道 6 op/命中 的坎。**
**派工里 `c1 ≤ 5.90` 这条成功线在这条线上不可达——需要 `body` 降 56 % 或 `prep` 降 82 %，两者都被本包 §2/§7 判死。**
