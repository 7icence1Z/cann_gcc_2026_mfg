# v2264-c3-stream —— c3「流式 + 私有光环池」臂（换族，单变量）

## 0. 一句话

把 c3 从「查询 × 全量点」的逐块扫描，换成**按空间切超格 + 每核私有池**：每核把全量 `n` 点只流式过**一遍**，
把落进本格矩形（外扩 `r`）的候选压进 UB 私有池，之后每条查询只对**池**做球测。
c3 现在 `61.985 µs`（`tbest = 31.851`），本臂目标 **25–35 µs `[UNVERIFIED]`**。

## 1. 血统与唯一变量

- 血统包：`ops/radius/v2221-s4pack-c4dma`（整目录复制；`op_host/radius.cpp`、`op_kernel/radius_tiling.h`、
  `op_kernel/tiling_key_radius.h` **逐字节未动**）。
- 唯一变量：`op_kernel/radius.cpp` 里**纯新增**一段（`struct RadiusC3UB` / `RadiusC3Box` / `RadiusC3Stream`
  / 一处派发）。基线既有代码一行未改、一行未删。
- 派发位置：`KernelRadius::Process` 里 `kIsFp16` 的 `d == 2u` 支，**先于** `RadiusGlobalCSR<2, true>`。
  ⇒ 客观后果：c4（fp32）被 `kIsFp16` 挡掉、c5（`DD==3`）被 `td_.d == 2u` 挡掉、c7/c8 是 `seg` —— **只有 c3 进得来**。

## 2. 为什么不是已闭线

已闭的是「造表向量化 / 块级 AABB 预筛 / 一维 F2 桶 / 标量 qgrid / 写端攒批 / FMA / fp16 打包」。
本臂是**另一个算法族**：把「候选集合」在第 4 层从"按块扫全量"改成"离线的、每核私有的、按空间裁剪的池"，
每查询比较量从 `n` 降到池长（稀疏 c3 实测池峰 `360–1784` lane / 查询集，即 ~1 000 lane 量级 vs `n = 16 385~20 480`
⇒ 名义 16–20× 的候选削减）。**排除了**排序、直方图、GM scratch（`workspace_bytes` 严格还是 0）。

## 3. 设计（P1–P5）

1. **门（P0）**：只看 shape / 对齐 / UB 预算 —— `bn ≥ 2`、`(kk & 7) == 0 ∧ 8 ≤ kk ≤ 512`、`2048 ≤ n ≤ 40960`、
   `m ≥ 1`、`r` 有限正、`o0/o1` 32 B 对齐。**与数据、与核号无关 ⇒ 全核判决必然一致 ⇒ 零 `SyncAll`、零死锁。**
   `kk > 512` 的 c3 形状（若有）走旧路，不冒险。
2. **超格（P2）**：`bc` = 满足 `bc*bc ≤ bn` 的最大 `bn` 因子，`br = bn/bc`（`bn=40 ⇒ 8×5`）。
   从点集前 32 点采包围盒（64 次标量 UB 读 ≈ 0.26 µs），外扩半个格宽得到 32 格点阵，边缘格外扩到 `±1e30`。
3. **池（P3）**：本核把全量 `n` 点按 `CH = 1024` 分块 `Gather` 出 x/y，用一次 `w = Σ max(lo-p, 0) + max(p-hi, 0)`
   + 一次 `CompareScalar(w, 0, LE)` 判「在不在本格矩形 + r」，再 `GatherMask` **按 j 升序**压进池
   （`sx`/`sy` 浮点 + `sj` int32 下标 + `sjf` 浮点 j，四条池数组，`PCAP = 5120`）。
   `poolN` 按 8 lane 向上取整（真机向量写 = 32 B 粒度），池区**一次性铺 `1e30`** 中和空洞与尾 lane。
4. **查询（P4）**：本核按**空间**认领查询（`QCH = 512` 块），逐查询对本核池做球测。
   池路径溢出（`poolN > PCAP`）⇒ **P4b 逐查询全域重扫**（j 升序、满 `k` 即停）：不跨核回退，因为本臂与基线
   分查询的方式不同，部分核回退会漏行/双写。
5. **写回（P5）**：`hit` 缓冲先铺 `-1`，`GatherMask` 只覆前 `cnt` lane ⇒ 空槽天然 `-1`；plane1 走
   `Cast(int64←int32)` + `DataCopyPad`；plane0 走「`qi` 常量段（`Duplicate(0.0f)` + `Adds<int32>`）+ 前缀掩码
   `GatherMask` 压到行头」。

## 4. 预期增益与**预登记反证条件** `[UNVERIFIED]`

本机没有 NPU，一切时间都是 `[UNVERIFIED]`。预期：c3 `61.985 → 25–35 µs`（依据：每查询 lane 数 16–20× 削减，
IR 强相关；P4 负载不均 ≈1.45× 已计入）。**反证条件（预登记，逐条可判）**：

1. c3 实测 **> 55 µs** ⇒ 「池的候选削减」没兑现（先看池峰与 `trunc` 计数，再看 P4 不均）。
2. 40 核**没有全进**（任一核 `ok = 0`）⇒ 门/预算与实际 shape 不符，收益归零。
3. 池峰贴顶（`poolN ≥ PCAP`）⇒ 大量查询走 P4b 全域重扫，退化为"每查询扫两遍"。
4. 任一用例 **WA / RE** ⇒ 先查 32 B 对齐（`poolN` 8 lane 推进、`hit` 行写基址）。

## 5. 证据（本地，只证语义）

- `build/v2202_suite/run_suite.py v2264-c3-stream` ⇒ **34/34 PASS**（含排序链覆盖 11 用例）。
- `build/v2264_stream.py v2264-c3-stream 40` ⇒ **20/20 PASS**（**判题拓扑 `bn=40`**）：
  `进核 = 40/40`、`Σnq ≥ m`、池峰 `360–1784 ≤ PCAP`、`trunc = 0`（稠密溢出探针故意 `40` 核走 P4b）、
  A/B 逐字节相同。
- 追加两条「本臂不得进入」：`shape-c4-n24k-m25600-f32`（fp32/D=2）、`shape-c5-n57k-m5120-f16-d3`（fp16/D=3）
  ⇒ **进核 = 0** 且与基线逐字节相同（`V2264_SHAPES=1` 时跑，22/22 PASS）。
- ⚠️ `build/v2264_stream.py` 是**新建的一次性脚本，不是常设门禁**，不许当台账依据。

## 6. 与本仓门禁的已知关系

`_suite_vec.py` 编不过这一血统的向量列（缺 `Sort32/MrgSort` 桩，**未改动的基线同样编不过**）⇒ 对该包无证据力；
本包用 `build/v2202_suite/run_suite.py`（自带完整排序 shim）+ 自带 `bn=40` 门禁。

## 7. 与 approved PLAN（`build/v2253_c3plan/PLAN.md` Option A）的偏离（逐条披露）

1. **无 P1 直方图、无 `SyncAll` 汇总**：改固定 `br×bc` 超格 ⇒ 零同步、零死锁；代价 = P4 负载不均 ≈1.45× `[UNVERIFIED]`。
2. **无环形扫描**：池天然给严格 `j` 升序；且 `GatherMask` 掩码基址须 32 lane 对齐，环切点非对齐会破坏它。
   同址 DMA 争用风险 `[UNVERIFIED]`，留作后续。
3. 溢出走**臂内 P4b 全域重扫**而非跨核一致回退（理由见 §3 第 4 条）。
4. `PCAP = 5120`（不是 6912）+ 第 4 条浮点池数组 `sjf`（`ignSame` 惩罚链必须要 j 的**浮点值**：
   int32 池当 float 读会把 `-1` 变成 `NaN`、小整数变成次正规）。

## 8. 已知残余风险（诚实登记）

- 查询正好落在格边界上 ⇒ 同时属于两格 ⇒ 两核写同一行；两核算出的 j 列表逐位相同（球测完全一致）⇒
  重复写**同值**，不产生错误。随机浮点下概率为 0；0.5 格点 fixture 下可能真发生（图的是"同值"，不是"唯一写"）。
- `kk > 512` 的 c3 形状不覆盖（走旧路）。
- **交付包里零脚手架**：本机测试钩子、`[v2264gate]` 诊断、排序桩、`a.bn/a.bid` 补位、32 B 对齐门去除
  全部在 `build/v2264_stream.py` 里**文本注入**，`ops/radius/v2264-c3-stream/**` 四个上传文件里没有任何
  测试残留、没有 `PRINTF`/`getenv`、没有 `unsigned↔浮点` 强转（`CRLF = 0`）。

## 9. 交付前过审修掉的 3 处真机隐患（本地 hostsim 查不出）

1. **池路径命中压实落点越界（507035）**：GatherMask 原来压实进 hit（仅 KMX = 512 槽），
   而一条查询在池里的命中数可到 poolN ≤ PCAP = 5120 ⇒ 写穿 hit 的容量。**改**：先在 w1I
   （容量 PCAP）里铺 -1（
b8 = max(poolN, k)，两者皆 8 对齐），再压实进 w1I，
   最后只把前 k 槽搬进 hit（Adds(hit, w1I, 0, kkU)）。因为池本身按 j 升序，压实后前 k 槽
   正是「首 K（按扫描序）」⇒ 契约不变。代价 ≈ 每条查询 2 条向量 op（[UNVERIFIED] ≈ 30–50 cycle）。
2. **空超格 poolN == 0**：池为空 ⇒ 本格矩形（已外扩 
）内无任何点 ⇒ 该格查询结果必然全 -1。
   **改**：if (trunc == 0 && poolN > 0)，并加 else if (trunc == 0) { /* nhit 保持 0 */ }，
   避免把 0 lane 的向量调用（CompareScalar/GatherMask）交给真机。
3. **V→S 少一道屏障**：采样包围盒在 RadiusCsrLoadPts（以 PipeBarrier<PIPE_V> 收尾）之后**立刻**
   用标量 
aw.GetValue ⇒ 可能读到脏数据（包围盒错乱 ⇒ 全格塌）。**改**：中间插 PipeBarrier<PIPE_ALL>()。

**未采纳**的一条：要求把 CompareScalar 的 calCount 一律向上取整到 64 的倍数。依据反对：
本基线 23 处 CompareScalar 中多处传运行时任意长度（l / mcnt / 	t / w，如 L136 mcnt = 75、
L1109 l = 尾块），而**未改动的基线在判题机上 8/8 Pass**；且 GatherMask 按传入 len 截断，
掩码 [len, len64) 的位即使被写也读不到。向量写的 32 B 粒度风险由「落点缓冲整段预铺中性值
（1e30 / -1）+ 容量 ≥ 压实上限」这条不变量覆盖，已在上表第 1 条修掉。

## 10. 交付前最后两处（过审抓出）

1. **RadiusC3Stream 漏 __aicore__**：本文件另外 5 个 __attribute__((noinline)) 函数都是
   __aicore__ __attribute__((noinline))；漏写在毕昇 AICore 侧是 Compile Error。已补。
2. **查询归属是闭区间 ⇒ 边界查询被两核同时选中**：实测证据 = 交付前的 Σnq >= m（dense-overflow
   Σnq = 906 / m = 512、
8192-m1250-ign1 1259 / 1250、
24576-m1250-ign0 1263 / 1250），
   即同一条查询被相邻格重复认领 ⇒ 两个核对同一行 gO0/gO1 并发写（内容相同，但非原子、有竞争面）。
   **改**：查询循环里读出行号后加 1 行标量门
   \if ((col > 0 && qx <= qx0) || (row > 0 && qy <= qy0)) { continue; }\ ⇒ 归属区间变半开
   \(-inf, qx1]\（首列）/ \(qx0, qx1]\（其余列），两轴同理 ⇒ **严格互不相交且完备覆盖**。
   复跑后**每个用例 Σnq == m 精确相等**（512/512、1250/1250、4096/4096、8192/8192；
   dense-overflow 906 -> 512）。代价 = 每查询 2 次浮点比较（≈2 cycle）。

## 11. 平台 HTTP 400 ⇒ 交付包内禁用串清零

首交被平台以 `提交代码中存在不合规内容` 拒回（未扣额度）。根因 = 包里残留两处本机仪器：
头部 `#if defined(RADIUS_C3_STREAM_STATS)` + `#include <stdio.h>`、尾部 `#ifdef ... fprintf(stderr, ...) #endif`。
即便宏永不定义，**静态字符串扫描仍会命中 `fprintf` / `stdio` / `stderr`**。

**改**：两块连同注释整段删除；统计输出改为在 `build/v2264_stream.py` 里文本注入（B 列定义宏才打印）。
交付包四文件对 `printf/fprintf/stdio/stderr/cerr/getenv/puts(` **大小写不敏感计数全 0**
（`cout` 的 3 处命中是基线既有标识符 `vecOut0`，不是输出函数，未动基线）。

体积降至 **389 342 B**（`其中 op_host / tiling 三个文件与血统逐字节相同`）。
