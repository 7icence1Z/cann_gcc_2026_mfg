# c4 的 UB 标量访问 —— 调用点分桶（`build/c4ops/BUCKETS.md`）

生成：2026-12-04 17:0x ｜ 探针：`build/c4ops/site_probe.py` ｜ 原始 dump：`build/c4ops/site_raw_v2442-c4ops.txt`
被测包：`ops/radius/v2442-c4ops`（= `v2335-us4-fma` 逐字节副本，**内核未改**）｜ c4 形状：n=24025 / m=7585 / k=64 / f32 / D=2 ／ bn=40 ／ **ok=PASS**

---

## 结论（先看这五条）

1. **那 46 % 的真相不是 `Gather`。** `Gather`（`shim2dt.h` L233-236）的逐元素循环 **只 `++g_n_gath`，一个 GetValue/SetValue 都不调**（已逐字核）。
2. **真凶是内核源码里自带的两个「本地门禁模拟器」`Cast` 重载**：`radius.cpp` **L1237–1246**，在 `#if defined(FPGATE_LAND)` 里 —— 这个宏**只有本地探针 TU 定义**（`#define FPGATE_LAND 8`），判题机不定义。两个重载都是**逐元素标量循环**：
   - **L1239-1242** `Cast(LocalTensor<int64_t> dst, LocalTensor<int32_t> src, RoundMode, count)`：`for k<count: dst.SetValue(k, (int64_t)src.GetValue(k))`
   - **L1243-1246** `Cast(LocalTensor<int32_t> dst, LocalTensor<float> src, RoundMode, count)`：`for k<count: dst.SetValue(k, (int32_t)src.GetValue(k))`
   这两条占全部标量访问的 **91.06 %**（= **505.1/查询**）。**真机上 `Cast` 是一条向量指令（lane = count），硬件标量价 = 0。**
   ⇒ **「553 × 7.4 = 4 092 ≈ 帧 4 022 的 102 %」这个闭环作废。** 它是拿模拟器的逐元素展开当硬件价。
3. **真标量只剩 49.6/查询**（376 028/40 核/189.6）= **367 cycle = 帧的 9.1 %**（按 7.4 cycle/次）。**c4 回到未归因**：91 % 的帧仍没有模型解释。
4. 这也顺带解释了 `3→20` 那段"源码里没有 GetValue/SetValue 却有 8 090 次/批"的怪现象：**调用点不在那段源码里，而在 L1241 那个被内联进来的重载体里**。`addr2line` 直接指到 L1241。
5. **没有可删项。** 真标量 49.6/查询里最大的一项是 stage-4 的逐点 CSR 落位（每点 1 次，`n/40 = 601/核 = 3.17/查询` ×6 类），删掉全部也只值 9.1 %，且它们是 CSR 重排的语义本体。**不建议为此建包。**

---

## 仪器与两道交叉校验（这条结论的可信度）

方法：不改 shim 文件，只对 `laneprobe.patch_shim()` 产出的 **shim 文本字符串**再打三个补丁，生成一次性 TU（`build/v2202_suite/_out/_tu_site_v2442-c4ops.cpp`）：

1. `GetValue`/`SetValue` 各加 `__attribute__((noinline))`（**必须**：`-O2` 内联后 `__builtin_return_address(0)` 拿到的是外层函数地址，不是调用点）；
2. 体内插 `site_rec(__builtin_return_address(0), kind)`（`kind=1` GET / `kind=2` SET，**两类分开计**）；
3. 桶表 = 400 项定长数组 + `__atomic_exchange_n` 自旋锁（无 include 依赖），析构时打 `SITE <addr> <kind> <count>`。

地址 → 行号：`-g` 构建 → `nm` 取 `g_siteTally642` 的静态 VMA、运行时 dump 同一符号的真实地址 ⇒ 求 ASLR 偏移（本次 `0x7ff6693d0000`）⇒ `addr2line -f -C`。TU 是拼接文件，再用**原文唯一匹配**翻回 `radius.cpp` 行号（`R:` 列）。

**交叉校验 ①**：分桶表总计 `SITETOT = 4 206 788`；区段探针（`c4ops_zone_*`）的线程本地标量总计 = `105 169.7/核 × 40 = 4 206 788` ⇒ **两个独立仪器逐位一致**，说明本表的桶覆盖了 **100 %** 的标量访问，没有漏桶。
**交叉校验 ②**：`ZONETOT` 的 `g_n_get+g_n_set`（非原子）只有 `2 224 199` ⇒ 丢更新 **1.89 倍**，与上一轮的结论一致（父包 `59 001/核` 用的就是这个非原子值）。

---

## 表 1 · 91.06 % = 本地模拟器 `Cast`（硬件价 0）

| 源码行 | 原文 | GET/查询 | SET/查询 | 合计/查询 | 占全部 |
|---|---|---|---|---|---|
| **L1239-1242** | `Cast(int64_t←int32_t)` 逐元素重载（`FPGATE_LAND`） | 128.00 | 128.00 | **256.00** | **46.16 %** |
| **L1243-1246** | `Cast(int32_t←float)` 逐元素重载（`FPGATE_LAND`） | 124.54 | 124.54 | **249.08** | **44.90 %** |
| — | 合计 | 252.54 | 252.54 | **505.08** | **91.06 %** |

- L1241 组的 128.00/查询 = `24 272/核 ÷ 26.4 格 = 919 lane/格 ≈ 2 × (nb·kk8 ≈ 458)` ⇒ **每格两次 int64 行缓冲 cast**（stage-5 行回写 **L5352** `Cast(u.row64(), u.row32, …)` + stage-6 批写 **L5649**），其中 **L5649 就落在 `3→20` 段（L5582–L5644）里** ⇒ 46 % 那个桶定案。
- L1245 组由 4 个调用点构成（`L5239 Cast(rw, dd[tq*as], CAST_NONE, nc8)`、`L5609 Cast(u.row32, u.tmp, CAST_ROUND, totN)` 等），按 lane 数分摊。
- **真机价**：`#if defined(FPGATE_LAND)` 在判题机构建里**不成立** ⇒ 这两条落到 CANN 真 `Cast`，各 **1 条向量指令**（lane = count），**0 次标量访问**。
  （`Cast(int64←int32)` 真机可用已由 `v809` 8/8 Pass 证实；`AGENTS §0.8` 第 1 条。）

## 表 2 · 真标量 49.6/查询 逐行（8.94 %）

| 源码行 | 算什么 | 次/查询 | 循环体 |
|---|---|---|---|
| **L4551** | `u.cAcc.SetValue(cid, u.cAcc.GetValue(cid)+1)` — 逐点格内累加器 (GET+SET) | 6.34 | stage-4 逐点（`601/核 = 3.17`） |
| **L4552** | `cidP.SetValue(cidBase+pb0+t, cid)` — 逐点 cid 缓存（2 平面） | 6.34 | stage-4 逐点 |
| **L4792/4793** | `u.raw.GetValue(t*DD+0/1)` — 取点坐标 x/y | 6.34 | stage-4 逐点 |
| **L4796** | `cidP.GetValue(cidBase+pb0+t)` | 3.17 | stage-4 逐点 |
| **L4823/4824** | `cAccI.GetValue/SetValue(cid)` — int32 累加器 (GET+SET) | 6.34 | stage-4 逐点 |
| **L4570/4571** | 查询侧 `qAcc` 累加 + `cidP` 写 | 3.00 | stage-4 逐查询（`190/核 = 1.0`） |
| **L4857/4858, L4861, L4865/4866** | 查询坐标读取 + 查询侧 cid 缓存 + `qAccI` | 5.00 | stage-4 逐查询 |
| **破排序自检** L3886/3901/3902/3906/3907 | `pi/res/ri.GetValue` 校验（`if (… != 262-s) return 0`） | 4.1 | 每核几十次 |
| **L5236** | `nhv[tq]` 读（`GatherMask` 的 rsvdCnt） | 1.00 | stage-5 逐查询 |
| **L5326/5331/5332/5335** | 命中槽插入排序（每查询 ≤ 8 槽） | ~0.2 | stage-5 |
| 其余（`L5565` ramp、`L4451-4454` bbox、`L4111/4121` 索引表、`L4145` 尾槽、`L3881` 基点自检…） | 一次性/每核常数 | ~1.0 | — |

**可删性**：表 2 里没有任何一项能"删"，都是 CSR 重排的语义本体（逐点落位 / 逐查询落位 / 有序插入）。唯一"可换形态"的是 L4551+L4552+L4823 的 **三次读改写**（6.34+6.34+6.34 = 19/查询 ≈ 141 cycle ≈ 3.5 % 帧）—— 但换形态要先证明它真花钱，而本轮已证明**7.4 cycle/次的单价模型整条不可信**（见下）。

---

## 台账更正（本轮作废的三条）

| 旧说法 | 谁写的 | 现状 |
|---|---|---|
| 「UB 标量 = 553/查询 × 7.4 = 4 092 ≈ 帧的 102 % ⇒ c4 是标量链受限」 | 本 agent 上一轮 | 🔴 **作废**：553 里 91.06 % 是本地模拟器的 `Cast` 展开，真标量 49.6/查询 = **9.1 %** |
| 「`3→20` 段的 46 % 可能是 `Gather` 的逐元素模拟」 | lead（本轮假设 2） | 🔴 **机制错**：`Gather` 不碰 GetValue/SetValue；真凶是 `FPGATE_LAND` 的 `Cast(int64←int32)` 重载，被内联进该段 |
| 「`g_n_get/g_n_set` 59 001/核」「`dcCalls` = DataCopyPad 次数」 | 父包 `c4sel_lane_v2335-us4-fma.txt` | 🔴 已作废（丢更新 1.89×；错计数器） |

由 1 与 2 得：**c4 的帧现在没有任何已成立的模型解释**（vector 指令 1 582/核 说明不了；真标量 49.6/查询 = 9.1 % 说明不了；律 A/律 B 已证 GM 存与 DMA 描述符不花钱）。这与"c4 上每一次向量侧/标量侧改动都返回 0"（`v2441` −0.29 %、`v2440` −6.4 %）自洽。

## 下一步建议（时域，不是计数域）

计数域的账已经算干净并且否掉了自己 ⇒ 继续数指令没有意义。要定位那 91 %，必须换**时间域**：

1. 真机插桩探针包：在 stage-1/2/3/4/5/6 的边界各插一次 `AscendC::GetSystemCycle()`（或 `GetSystemTick`）累加，落一个 GM 标量，用一发判题读回六段的 cycle 占比。这一发的语义与计时都可绿（只多 6 次读数），是本项目**第一次能直接测出 c4 各段真价**的实验。
2. 若 `GetSystemCycle` 在 AICore 不可用（需先查 API 文档），退化为"**减段法**"：三个探针包分别把 stage-4 / stage-5 / stage-6 的 `if constexpr` 体型换成空实现（保留 GM 写以保证语义通过判题），用判题 µs 的差值反解段价 —— 每包一发，3 发定案。
3. 在这之前，**c4 不应再发任何计数域补丁**。
