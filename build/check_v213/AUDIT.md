# v213-cacheline-split 真机语义审计（六问）

审计时间：2026-11-17 21:45–22:05（北京时间）。**只读审计**：未改动包内任何文件，未提交、未上机。
证据口径：`git diff --no-index --numstat` 得 host `11/1`、kernel `65/11`、tiling `2/0`；kernel 190 行、5 个差异 hunk 覆盖新文件 `38-185`，±15 行上下文后已几乎全域（我按 `:1-45`、`:55-190` 两段读，`:46-54` 直接取自 diff 输出）；host 读 `:1-125`，tiling 读全 20 行。
另做了两件独立复核：① 用区间模型穷举 **146,624 组 `(M,K,核数)`**（M∈0–299∪{333,399,400,511,512,513,777,1000,1024,1025,1299,2048,2049,4095,4096,100000}，K∈29 个取值（1、2…129、255…257），核数∈{1–8,12,16,20,24,32,40,48,64}），逐组检查槽/行/字的写者唯一性、区间覆盖与越界；② 复跑包自带 CPU 门禁（见 §7）。两件复核都**没有**发现反例。

## 结论表

| # | 问题 | 结论 | 关键证据行 |
|---|---|---|---|
| 1 | 64 B 缓存行单一写者 | ✅ **成立**（任意 M、K、核数），无反例 | `radius.cpp:115-121,125-129`（切点算式） |
| 2 | 32 B 写粒度跨核互踩 | ✅ 无跨核共享，切点同时是 32 B 边界 | `radius.cpp:115,119-121` |
| 3 | DCache 刷新 | ✅ 语义正确、互不踩；⚠️ 全仓唯一使用、从未在判题链编译过 | `radius.cpp:187-189` |
| 4 | 核数上界一致性 | ✅ host 与 kernel 同式同源常数；无空块/越界 | `op_host/radius.cpp:106-113` ↔ `radius.cpp:150-154` |
| 5 | 边界重算 | ✅ 不重复写槽、不写区间外 | `radius.cpp:47,50-52,124,127-128` |
| 6 | 退化情形 | ✅ 逐条有确定落点；`M=0` 在图构建期被拒 | `op_host/radius.cpp:15-18,77`、`radius.cpp:142,154-166` |

---

## 0. 记号（全文口径）

设 `E = M*K`（每行槽数），`t = E mod 8`（`radius.cpp:148`），`A = E - t`（`radius.cpp:114`，8 的倍数）。
第 b 个写核（b ∈ [0,B)，B = `splitBlocks`）的两个写区间是（`radius.cpp:115-121`）：

```
a_b (cutBegin) = 8 * floor( floor(E*b / B) / 8 )
c_b (cutEnd)   = (b == B-1) ? A : 8 * floor( floor(E*(b+1) / B) / 8 )
row0 slice = [a_b, c_b)            // 全局槽号，out 起
row1 slice = [ (b==0 ? 0 : a_b - t), (b==B-1 ? E : c_b - t) )   // 行内槽号，物理全局槽号 = E + 槽号
block 0 额外 seam slice = {row0: [A, E), row1: 空}   // radius.cpp:127
```

`out` 基址 64 B 对齐由 `radius.cpp:149` 保证（否则不进 split 分支）。

## 1. 缓存行单一写者（64 B = 8 个 int64）

**结论 ✅。** 证明分四步，全部落在 `radius.cpp:115-129` 这几行上。

**引理 0（块够厚）。** `B = min(blocks, splitLimit)`，`splitLimit = min(E/64, M/4)`（`radius.cpp:150-153`）⇒ `B ≤ floor(E/64)` ⇒ `E ≥ 64B` ⇒ `floor(E/B) ≥ 64`。
于是：`b ≥ 1` 时 `a_b ≥ 64`（取整到 8 的倍数仍是 8 的倍数，且 ≥64）⇒ `a_b - t ≥ 57 > 0`；且 `c_0 ≥ 64 ≥ 8`。

**引理 1（row0 是精确划分）。** `a_0 = 0`；`a_{b+1}` 的表达式与 `c_b` 逐字相同 ⇒ `a_{b+1} = c_b`；`c_{B-1} = A`；seam `[A,E)` 只给 block 0，且 `c_0 ≤ A`（`E/B ≤ E/2 ≤ E-64 < E-7 ≤ A`，因 `E ≥ 64`、`t ≤ 7`）。
⇒ row0 区间两两不交、并集 `[0,E)`。

**引理 2（row1 是精确划分）。** `begin1(0)=0`；`begin1(b+1) = a_{b+1} - t = c_b - t = end1(b)`（`radius.cpp:120-121` 的同一个 `cutBegin/cutEnd` 减去同一个 `t`）；`end1(B-1) = E`。⇒ 两两不交、并集 `[0,E)`。

**引理 3（行 1 的内部切点也落 64 B 边界）。** 行 1 起点是 `out + E`，行 1 槽 s 的物理全局槽号是 `E + s`。对 `b ≥ 1`：
`E + (a_b - t) = (E - t) + a_b = A + a_b`，两项都是 8 的倍数 ⇒ ≡ 0 (mod 8)；同理 `b ≤ B-2` 时 `E + (c_b - t) = A + c_b ≡ 0`。
行 1 **唯一**非 8 对齐的端点是 block 0 的 `s = 0`（物理全局槽号 `E`，`E mod 8 = t ≠ 0`）。

**引理 4（两行交界那条行只归 block 0）。** 因 `E ∈ [A, A+8)`，含 `E` 的唯一 64 B 行是 `L* = [A, A+8) = row0 槽 [A,E) ∪ row1 槽 [0, 8-t)`。
row0 段由 block 0 的 seam 扫描写（`radius.cpp:125-129`），row1 段 `[0, 8-t)` 落在 block 0 主扫描的行 1 区间 `[0, c_0 - t)` 内（引理 0 给出 `c_0 - t ≥ 64-7 > 8-t`）。⇒ **L\* 的唯一写者是 block 0**。

**定理.** 任取一条 64 B 行，起点物理槽号 `g ≡ 0 (mod 8)`。
- `g < A` ⇒ 该行完全在 row0 内；由引理 1，row0 区间端点全是 8 的倍数且成划分 ⇒ 恰一个核写。
- `g ≥ E` ⇒ 该行完全在 row1 内；由引理 2+3，行 1 内部端点都 ≡0 (mod 8) 且成划分 ⇒ 恰一个核写（末行可能越过缓冲区尾，但写者仍唯一）。
- `g = A` ⇒ 就是 `L*`，引理 4。
- `A < g < E` 不存在：`A` 到 `E` 之间只有 `t < 8` 个槽，没有第二个 8 的倍数。∎

**为什么 `- t` 这一项是承重的（反例演示，代码里已正确做了减 t）。** 若把 `radius.cpp:120-121` 的 `cutBegin - t` 写成 `cutBegin`，取 `M=9,K=15,E=135,t=7,B=2`：block 1 的行 1 会从行内槽 64 起（物理全局查询 199），而 `[192,200)` 这条 64 B 行里还躺着 block 0 的 row1 槽 57–63 ⇒ **一条行两个写者**，后刷的核整行覆盖，对方那 7 个槽被换成旧值（表现为输出槽错，而不是 RE）。现版 `120-121` 的两处 `- t` 正好消掉这个偏移；`radius.cpp:120,121` 是这条性质的**唯一**承重点。
**穷举复核：** 146,624 组中 `line_shared = 0`，且物理 64 B 行 `0 .. ceil(2E/8)-1` 连续覆盖无洞（也即每条行恰一主）。

## 2. 32 B 写粒度（4 个 int64）

**结论 ✅。** 32 B 字 = 4 个连续槽。上节已证：**任意两个核的分界物理槽号都是 8 的倍数**（row0 端点 ≡0 mod 8；row1 内部端点 = `A + a_b` / `A + c_b` ≡0 mod 8），因此也必然是 4 的倍数 ⇒ **没有一条 32 B 字被两个核写过**。唯一混合「row0 尾 + row1 头」的 32 B 字（当 `t mod 4 ≠ 0`）落在 `L*` 内，写者是同一个核 block 0（`radius.cpp:124` 主扫描 + `:128` seam 扫描），不构成跨核竞争。
**穷举复核：** 146,624 组中 `word_shared = 0`。

【推测】残下的一点是"同核两次写落在同一条 32 B 字里"（block 0 先在主扫描写 row1 头，再在 seam 扫描写 row0 尾，`radius.cpp:124` 先于 `128`）。若硬件对 8 B 标量 store 真做"盲写 32 B（另外 24 B 填垃圾）"，那 block 0 的 seam 写会反过来覆盖自己刚写的 row1 头。**但这条假设与已有真机证据矛盾**：v115 等 42 炮（用例 1 稳定 Pass、36.6 µs）全程用同一个标量 store 写 `(-1,-1)` 与 `(i,j)`，若 8 B 写会盲写 32 B，相邻槽必然被垃圾覆盖 ⇒ 不可能 Pass。⇒ 标量 store 是走 DCache 的按字节/按行更新（RMW 语义）。缺的证据：仓库里没有描述标量写落盘粒度的硬件文档；`AGENTS.md` §4.1 的 32 B 规则原文只针对 `Duplicate`/向量写。**建议**若仍不放心，把 `radius.cpp:124/128` 两次调用的顺序对调（seam 先、主扫描后）即可在"盲写"假设下也不自伤，成本为零。

## 3. DCache 刷新（`radius.cpp:187-189`）

**结论 ✅（语义与互踩都对），但附一条"从未编译过"的真机风险。**

- **用的哪个值**：`DataCacheCleanAndInvalid<int64_t, CacheLine::ENTIRE_DATA_CACHE, DcciDst::CACHELINE_OUT>(output)`（`radius.cpp:189`）。
- **语义**（官方文档，A2/A3 支持配 `dcciDst` 的原型）：
  - `ENTIRE_DATA_CACHE`：**传入地址无效，核内刷新整个 Data Cache**，耗时较大、性能敏感场景慎用。
  - `CACHELINE_OUT`：保证 DCache 与 **GM** 一致；`CACHELINE_ALL` 等价；`CACHELINE_UB` 是预留参数。
  - 约束：`entireType = SINGLE_CACHE_LINE` 时 `dst` 生效、`dcciDst` **不生效**（且地址非 64 B 对齐时只刷到对齐边界）；`ENTIRE_DATA_CACHE` 时 `dst` 不生效、`dcciDst` 生效。
  引：[DataCacheCleanAndInvalid（CANN 8.5 中文文档）](https://www.hiascend.com/doc_center/source/zh/canncommercial/850/API/ascendcopapi/atlasascendc_api_07_0177.html)、[asc-devkit 同页（master）](https://asc.gitcode.com/api/SIMD-API/basic_api/cache_control/DataCacheCleanAndInvalid.html)。
- **"每个写核只刷自己的行"？** 严格说不是"只刷自己的行"，而是**只刷自己核内的整片 DCache**；因为 DCache 是**每核私有**（文档："核内会刷新整个 Data Cache"），这一片里只有本核写脏的行，所以效果等价于刷自己的行。非写核在 `radius.cpp:158` / `:166` 提前 return，**不会执行这条刷新**（它们没有脏行，无需刷）。
- **多核各自整片刷会不会互相踩？** 不会，**前提正是第 1 节的一行一主**。文档示例 3 明写：多核即便写的是同一行的**不同地址**，也会"出现数据的随机覆盖…后执行的核会覆盖前面核的结果"。本包由于一行只有一主，且**没有任何核读 `out`**（`referenceRow` 只被写，`radius.cpp:47-52`），刷新顺序与时间差都不影响结果，所以不需要 `SyncAll`（也符合"`SyncAll` 只放最外层"的纪律）。
- **⚠️ 真机风险（全仓唯一）**：`build/check_v210/CHECK.md` 的 R1 已登记"173 个包里只有 v210 用这条 API ⇒ 在本套工具链上从未编译过"；本次复核再确认：`build/shotlog.tsv` 共 43 行（含表头 ⇒ **42 炮**），最新一条是 `v191-localj`（15:31），**没有任何 v21x 的记录** ⇒ **`radius.cpp:189` 从未在判题工具链上编译过**（连 `radius.cpp:149` 的 `reinterpret_cast<uint64_t>(out)` 也只在 v210/v213 出现过）。README 写明技术栈是 **CANN 9.0.0 · Ascend 910B（Atlas A2）**，A2 按文档支持该原型；但"文档支持 ≠ 本工具链编过"。注意：Atlas 推理系列产品 AI Core **不支持**带 `dcciDst` 的原型，若判题机其实不是 A2，这条就是**整包编译失败 = 8 格全 0**，而不是"变快变慢"。

## 4. 核数上界（host `groups` ↔ kernel 分块上限）

**结论 ✅ 一致，无空块、无越界。**

host（`op_host/radius.cpp:101-113`）：

```
if (m % queriesPerGroup == 0) groups = m / queriesPerGroup;          // :103-104 老路径
else { bySlots = m*neighbors/64; byQueries = m/4;                    // :106-107
       splitLimit = min(bySlots, byQueries); groups = splitLimit?:1; }// :108-109
blocks = min(cores<1?1:cores, groups)                                // :112   cores = GetCoreNumAiv()  :100
SetBlockDim(blocks)                                                  // :113
```

kernel（`radius.cpp:147-154`）：`slots = queryCount*neighbors`、`bySlots = slots/64`、`byQueries = queryCount/4`、`splitLimit = min(...)`、`splitBlocks = min(blocks, splitLimit)`、`split = aligned && tail != 0 && splitBlocks > 1`。
常数 `RadiusSlotsPerSplitBlock = 64`、`RadiusQueriesPerSplitBlock = 4` 在 `op_kernel/radius_tiling.h:7-8`，host 在 `op_host/radius.cpp:3` **直接 include 同一个头** ⇒ 不存在两份常量漂移。

**关键一致性引理：`tail == 0` ⟺ `m % queriesPerGroup == 0`。**
`queriesPerGroup` 是满足 `K*g ≡ 0 (mod 8)` 的最小 2 的幂（`op_host/radius.cpp:90-93`）。`E = M*K ≡ 0 (mod 8)` ⟺ `v2(M) + v2(K) ≥ 3` ⟺ `g | M`（`g` 是 2 的幂）⟺ `m % queriesPerGroup == 0`。
⇒ **host 走老路径时 kernel 必然 `tail == 0`（也必然走老路径）；host 走 split 分支时 kernel 必然 `tail != 0`。两条路由不会错配**（穷举 146,624 组，`route_mismatch = 0`）。
⇒ 在 split 分支下 `groups == splitLimit` ⇒ `blocks == min(cores, splitLimit) == splitBlocks`，kernel 里 `B == blockDim`，**每个核都拿到非空块**（引理 0/1：`E/B ≥ 64` 槽、`≥ ⌊E/B⌋/K ≥ 64/K ≥ 1` 个查询），`radius.cpp:157-159` 的提前 return 在 host 正常驱动下不可达（纯防御）。

**blockDim 上界/模式冲突**：`blocks ≤ GetCoreNumAiv()`（`op_host/radius.cpp:100,112`）⇒ 不超过平台 AIV 核数。`KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY)`（`radius.cpp:136`）是 **TU 级默认宏**（不是会被静默忽略的 `KERNEL_TASK_TYPE(<字面量>)`），AIV_ONLY 下 blockDim 计 **AIV** 数，与 host 用 `GetCoreNumAiv()` 一致 ⇒ **不存在 MIX ×2 的口径冲突**。该行写法在全仓 175 个包里逐字相同、且已有多炮真机通过。
**唯一"不一致"但无害**：host 看不到 `out` 基址；基址未对齐时仍会把 blockDim 设成 >1，而 kernel 在 `radius.cpp:165-166` 把 block 1..N-1 全部 return（**空转：不写、不刷**）。不越界、不丢数据，只是白放几个核；`NOTES.md:9` 已承认。

## 5. 边界重算

**结论 ✅ 不会把同一槽写两次，也不会写到自己区间外。**

- 写口只有一处：`StorePair`（`radius.cpp:46-54`），两个 `if` 分别用 `slice.begin0/end0` 与 `slice.begin1/end1` 逐槽过滤（`:47`、`:50`）。"重算"只是多算候选（多扫一两个查询），**写仍然被 slice 卡死**。
- 块首多扫：`first = slice.begin1 / k`（`:124` 向下取整），比本块第一个要写的槽 ≤ `k-1` 个槽；块尾 `last = ceil(limit/k)`。相邻两块在查询维度可以重叠（`k=1,t=7,B=2` 时重叠 7 个查询），但两块的 slice 在槽维度**不相交**（第 1 节引理 1/2）⇒ 重叠查询里对方的槽被过滤掉。
- seam 重算（`:125-129`）：`SlotSlice seam{A, slots, 0, 0}`（`:127`）⇒ 只写 row0 `[A,E)`，**row1 过滤条件恒假**；且 block 0 主扫描的 row0 上界 `c_0 ≤ A`（引理 1）⇒ 同核两遍也不重写同一槽。
- 重算代价：块首 ≤ 1 个查询 + block 0 seam 最多 `ceil(t/k)` 个查询（`k=1,t=7` 时 7 个）的整段候选扫描，是纯额外工作，不改语义（`NOTES.md:9` 已承认，但没给量化）。
- **穷举复核**：每个输出槽的写者数恒为 1（不是 ≥1），包括 seam 行。

## 6. 退化情形逐条

| 情形 | 落到哪条分支 | 证据 | 越界/漏写 |
|---|---|---|---|
| `M=0` | **到不了 kernel**：host `ValidOutput` 要求 `queries >= 1` ⇒ `GRAPH_FAILED` | `op_host/radius.cpp:15-18,77` | 不写；（与 v210 相同）图构建期被拒 |
| `K=0` | host `neighbors != 0` 不成立 ⇒ `groups = 1`；kernel 在**任何写之前** return | host `:102,112`；kernel `:142-144` | 不写、不刷；输出 `[2,0]` |
| `K=1` | `E=M`；split 需 `M%8≠0 且 blockDim>1 且 min(M/64,M/4)>1` ⇒ 约 `M≥128` | kernel `:150-154`；穷举；`NOTES.md:22` | 安全；`M=257–263` → 4 核（本地复跑确认 1→4 writers） |
| `M=1` | `byQueries = 1/4 = 0` ⇒ `splitLimit=0` ⇒ `splitBlocks=0` ⇒ `split=false` ⇒ 单核 | host `:107-109`；kernel `:153-166` | 安全（无跨核） |
| `E<64` | `bySlots = E/64 = 0` ⇒ `splitLimit=0` ⇒ 单核 | kernel `:150-154` | 安全 |
| `E%8==0` 但基址未对齐 | `aligned=false` ⇒ `split=false`；老路径也要求 aligned（`:160`）⇒ `:165` 只留 block 0 单核全写 | kernel `:149,154,160-166` | 安全：单核写满 2E 槽后整刷一次；门禁 skew=1 逐位一致、writers=1 |
| 基址对齐但 `E%8≠0` | split 当且仅当 `splitBlocks>1`；否则单核 | kernel `:154-166` | 安全 |
| `E%8==0` 且基址对齐 | 走 v210 原路径，切点 `q*grain` ⇒ 槽号 `q*grain*K` 是 8 的倍数，两行都行对齐 | kernel `:160-163`；host `:90-93` | 与 v210 逐位一致（门禁 870 组 0 差） |
| **`M=1, K=129`**（`NOTES.md:26` 写 1 核） | `E=129, t=1`；`byQueries=0` ⇒ `splitLimit=0` ⇒ **单核**；host `groups=1`、`blockDim=1` | host `:106-113`；kernel `:150-166` | **安全**：没有任何跨核共享，单核写 258 槽后整刷一次；`split=false` 时 seam 分支根本不执行 |

补充：`E` 与 `neighbors` 的上界由 host 卡死（`queries ≤ 1e6`、`neighbors ≤ 4e6/queries`、`op_host/radius.cpp:7-8,15-18`），kernel 侧全部用 `int64_t` 运算（`radius.cpp:147,150-153`），`slots*block` 最大约 4e6×64 = 2.6e8，无溢出。

## 7. 我这一轮复跑的本地证据（CPU 桩，非真机）

```
python refs/radius-research/test_v210_statement.py \
  --kernel ops/radius/v213-cacheline-split/op_kernel/radius.cpp \
  --baseline ops/radius/v210-statement/op_kernel/radius.cpp
→ 870 baseline/candidate configurations, 0 with differing output.
→ row_seam_1..7: 1 -> 4 aligned writers
   query_split_43_3: 1 -> 2 ; query_split_65_5: 1 -> 5
   query_split_9_129: 1 -> 2 ; query_split_1_129: 1 -> 1
```

与 `NOTES.md:18,22-26` 的声明一致。该驱动（`refs/radius-research/test_v210_statement.py:126-172`）**逐核独立跑、按倒序合并**，并断言：每槽只被写一次（`:150`）、每条 64 B 行只有一个 owner（`:151-153`）、不写越界（`:150`），且 `skew=1`（基址偏 1 个 int64，未 64 B 对齐）时 `writers <= 1` 且结果与对齐版逐位相同（`:164`）。
**它能证什么/不能证什么**：能证"槽级/64 B 行级的写者唯一 + 与 v210 逐位一致 + 未对齐基址自动退单核"；**不能**证 32 B 真实落盘粒度、DCache 回写内容、以及 `radius.cpp:189` 在真机上是否编译/是否生效 —— 这三条只能真机验（本地 hostsim 没有对齐/缓存规则，`AGENTS.md` §4 原话）。

## 8. 一句话总结

**风险不在切点，在 `op_kernel/radius.cpp:189`。**
切点数学（`:115-121,125-129`）在 M/K/核数任意取值下都成立：64 B 行与 32 B 字都是"一行一主"，边界重算不重复写、不越界，host/kernel 分块上限同源同式，六问里没有一条能构造出丢数据的反例（146,624 组穷举 + 870 组 CPU 桩对拍 + 官方 DCCI 语义文档三方一致）。
但这个包**不是"只会变快"**：① `radius.cpp:189` 的 `ENTIRE_DATA_CACHE + CACHELINE_OUT` 在全仓只有 v210/v213 使用，`build/shotlog.tsv`（42 炮，最新 v191）里没有任何 v21x ⇒ 这条 API **从未在判题工具链上编译过**，一旦平台/头文件不支持带 `dcciDst` 的原型（Atlas 推理系列 AI Core 就不支持），就是 **8 格全 0** 而不是变慢；② 即便编译通过，v213 把"1 次整核刷 DCache"变成"每个写核各 1 次"（官方文档：整片刷"耗时较大，性能敏感场景慎用"）外加边界重算，`NOTES.md:9` 自己也写了"耗时收益需用真机验证" ⇒ **性能方向未证，小 shape 上可能倒挂**。
