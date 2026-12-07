# v1910 · 硬件 `Sort32`/`MrgSort` 归序 + 2D 网格空间索引：设计与价格（纯架构，不含实现）

> ⚠️ **2026-11-28 18:5x 口径更正（权威见 `FACTS.md §65`）**：`v1882-c6half`（`6b0aae7985ad43bbe0ff83d3`，带 `a.m >= 10000`）与 `v1883-c4probe`（`6b0aaf4885ad43bbe001ffcc`，带 `a.m >= 10000`）双双 8/8 Pass，证明 `m(c4) < 10000` 且 `m(c6) ≈ 43264` 存重大疑点。本文涉及 `m(c6)=43264` 的摊销与 `v1882` 门控口径请按 `FACTS.md §65` 读取。

**本文件是设计文档，不是变体包。** 没有新 `ops/radius/vNNNN-*` 目录，没有改任何既有包/脚本，没有 git 写，没有提交平台。
所有 `[REAL]` 一律带 sid 或带出处文件行号；所有 `[UNVERIFIED]` 一律写「预期值 + 依据 + 反证条件」。

---

## 0. 一句话结论 + 预登记判据

| 问题 | 结论 |
|---|---|
| `Sort32`/`MrgSort` 能不能替掉 `v1841` 的 3894 cycle 标量 `best[]` 插入排序？ | **能，量级差 130~200×**。`Sort32` 官方 **2 elem/cycle = 0.5 cycle/elem**，1 repeat（32 elem）= **16 cycle 管道 + ~3 cycle 开销**；而 `sv ≤ 32` 时替换的就是 3894 cycle ⇒ **≈ 216×**。见 §3.1 公式与 §2.4 表 |
| 是否违反 first-K（按扫描序截断）契约？ | **不违反。** 排序键不是距离，是 **扫描序本身**（`score = -j`，`j ≤ 8192 < 2^24` 在 fp32 精确）。`FACTS.md` L8376「`Sort32` 按键值（只能是距离）排」的前提是「只有一条数据路径可排」，用 `-j` 当键即证伪。见 §2 |
| c6 的 2D 网格能不能做到 64~128 候选/查询？ | **能，且和「候选少」互为充要**：取格宽 `c = r`、`3×3` 邻域 ⇒ `C = 2.86h`；同时 `C = 9n/NS²` ⇒ `NS = ceil(3√n/8)` 保证 `C ≤ 64`。**可行性等价于 `h ≤ 22.3`**，而这正好是「排序只要 1 个 repeat」的条件 ⇒ 两个约束是同一个约束。见 §3.2 |
| 那 c6 能省多少？ | **688 → 271 cycle/查询**（边际价律）⇒ `389.594 µs → ~163 µs` ⇒ c6 单格 `10.03× → 4.19×` ⇒ **均分 +0.89**。官方表价律给 **2.88× / +1.09**；坏价律（`Gather` 1.19 cycle/lane）只剩 **1.22× / +0.10** ⇒ **必须先打一发 Gather 单价探针**。见 §3.7 |
| `v1841-c6bin4` 的 `prec = 0.9438` 是桶号折叠造成的吗？ | **量化后否定。** 折叠若发生必然使 50% 的值偏 1 桶 ⇒ 元素错率 ≥10%，与 5.6% 不符；FMA 只会影响 ~1e-7 的值 ⇒ ~0%。⇒ **WA 不在分桶，别再往「±1 桶保护」上花钱**；正确处置是「把两条链写成**结构上不可能分歧**的形态」+「±1 兜底作为可选的保险」。见 §5 |
| 现在该做什么？ | ① 打 **Gather 单价探针**（1 发，§3.9 判据）；② `v1882-c6half` 照原计划跑（决定模型 L/T）；③ **Family 2 别等 Family 1**——它是 40 行、零新增 UB、可立即打包的保险单，模型 L 成立时值 **+1.24 均分** |

**预登记判据（写死在前面，不许事后改）**

1. **P1（Gather 单价）**：探针包在判题机 c6 上若 `c6 ≤ 250 µs` ⇒ Gather 便宜，Family 1 **GO**；若 `c6 ≥ 340 µs` ⇒ Gather 贵，Family 1 **NO-GO**（转 Family 2 单走）。见 §3.9。
2. **P2（模型 L/T）**：`v1882-c6half` 的 c6 若 `≤ 250 µs` ⇒ 模型 T（取消 Family 2 的 c6 版）；`≥ 340 µs` ⇒ 模型 L（Family 2 立刻打包）。
3. **P3（c6 形状）**：任何 Family 1 读数必须附「`NS`/`NC`/`C`/`h` 实算值 + 全部核 `ok=1` 计数 + `Σnq == m`」，缺一不算证据（AGENTS §9 第 20 条）。
4. **P4（`ignore_same_index`）**：c6 是否 `ignore=1` **目前`[UNVERIFIED]`**（本地 fixture `build/v1841_c6bin4/_case_in.txt` 第 3 行写的是 `1`，但那是本仓自造，不是平台读数）。若 c6 `ignore=1`，Family 1 的自我剔除必须走 `Select` 或 §2.5 的备选；**`Select` 在 A2 上本仓未跑过** ⇒ 这是 Family 1 唯一的**阻塞型**未验证 API。

---

## 1. 官方 API 一手核实（逐字，带 URL）

> 判题工具链是 **CANN 9.0.0 商用版**（与 `v1882` 同族），所以商用文档优先于 master。
> 本机 `C:\Program Files\Huawei` 下递归搜 `*proposal*` **零命中** ⇒ 本机无 CANN 头，**不能编译校验**，一切 API 事实来自官方文档逐字摘录。

### 1.1 `Sort32`（Atlas A2 ✅）

出处：<https://www.hiascend.com/doc_center/source/zh/canncommercial/900/API/ascendcopapi/atlasascendc_api_07_0231.html>

```cpp
template <typename T>
__aicore__ inline void Sort32(const LocalTensor<T>& dst,
                              const LocalTensor<T>& src0,
                              const LocalTensor<uint32_t>& src1,
                              const int32_t repeatTime);
```

逐字要点：

| 项 | 官方原文要点 |
|---|---|
| 支持型号 | Atlas A2 训练/推理 ✅（A1/A3 另有差异，不用） |
| `T` | `half` / `float`。**`int32` 不是合法 `T`** ⇒ 键值只能是浮点 |
| `repeatTime` | `[0, 255]`；A2/A3 上 `repeatTime = 0` 是 **NOP**（不是「排 0 个」也不是越界） |
| 每次迭代 | 对 **32 个元素**按 `src0` 的 score **降序**排，同时把 `src1` 的 index 一起搬动 |
| `dst` 元素 | **8 B/elem**。`float` 分数：**高 4 B = index，低 4 B = score**；`half` 分数：高 4 B = index，低 2 B = score，中间 2 B 保留 |
| 迭代步长 | `src0`/`src1` 各跳过 **32 个元素**；`dst` 跳过 **32 × 8 B = 256 B** |
| 对齐 | `dst` **起始 32 B 对齐**（master 文档另要求每次迭代 256 B，故实现里给 256 B 对齐基址最稳）；`src0`/`src1` 32 B 起始对齐（master：float 下每迭代 128 B / 64 B） |
| tie 规则 | `score[i] == score[j]` 且 `i > j` ⇒ `score[j]` 排在前 ⇒ **相等分数按 index 升序** |
| 范围 | **只在一次迭代的 32 元素内排序**，跨迭代不排序（跨迭代归并要用 `MrgSort`） |

master（asc-devkit，commit `98df57ee4206`，构建 2026/11/28 16:58:21）同页，额外给出头文件：
<https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/sort_and_merge_ISASI/Sort32.html> ⇒ `#include "basic_api/kernel_operator_proposal_intf.h"`（**属于 Proposal 类接口**，不是基础算术类）。

### 1.2 `MrgSort`（Atlas A2 ✅）与 `MrgSort4`（A2 ❌）

出处：<https://www.hiascend.com/doc_center/source/zh/canncommercial/900/API/ascendcopapi/atlasascendc_api_07_0232.html>

```cpp
template <typename T>
__aicore__ inline void MrgSort(const LocalTensor<T>& dst,
                               const MrgSortSrcList<T>& src,
                               const MrgSort4Info& params);
```

| 项 | 官方原文要点 |
|---|---|
| 语义 | 把 **≤ 4 条已降序排好的队列**归并成 1 条降序队列，元素仍 8 B/elem |
| `elementLengths[4]` | `uint16`，各 ∈ `[0, 4095]`（**单队列 ≤ 4095 元素**） |
| `validBit` | 只许 `{3, 7, 15}`（2/3/4 条队列） |
| `repeatTimes` | ∈ `[1, 255]`，**仅当 4 条队列等长、连续、且 `ifExhaustedSuspension = false` 时才有效** |
| tie | 分数相等 ⇒ 下标小的在前 |
| 对齐 | `src` **8 B** 对齐，`dst` **32 B** 对齐 |
| **重叠** | **`src`/`dst` 重叠不支持** ⇒ 必须各占一块 |
| 结构体 | `MrgSort4Info` 定义在 `${INSTALL_DIR}/include/ascendc/basic_api/interface/kernel_struct_proposal.h` |
| `MrgSort4` | **Atlas A2 不支持** ⇒ 用 `MrgSort`，别用 `MrgSort4` |

> **[UNVERIFIED] 阻塞项 V1**：低层 `MrgSort` 签名**没有 tmp 参数**，但部分 CANN 版本另有 `GetMrgSortTmpSize` / 隐含 tmp。
> 预期：9.0.0 上 `Sort32`/`MrgSort` 的 tmp 由内部 `TPosition::VECCALC` 自取，无需外部申请。
> 依据：两条签名就是上面这些，无 tmp 形参（已逐字核）。
> **反证条件**：真机首次编译或运行回执出现 tmp/UB 相关错误 ⇒ 改为按 `GetSortTmpSize` 的形态预留一块 `≥ 4×32×8 B` 的 UB（本文 §3.4 已留 47 KB 冗余，够）。

### 1.3 高层 `Sort` / `GetSortTmpSize`（**不用**，但要写清为什么）

- `template <typename T, bool isFullSort> void Sort(dst, concat, index, tmp, repeatTime)`，A2 用「排布方式一」，`isFullSort=true` 排整个输入；
  必须先 `Concat` 预处理、再 `Extract` 取出；`tmp` 由 `GetSortTmpSize`（host 侧、`PlatformAscendC`）算。
  出处：<https://asc.gitcode.com/api/SIMD-API/adv_api/sort_operations/Sort.html>
- **`SortConfig`（升序 / radix）只在 950PR & 950DT 可用** ⇒ A2 上**没有升序选项** ⇒ 要升序只能编码成 `score = -j`。
- 不用它的理由：① 它按「全量排序」设计，而我们要排的是**每查询 32~64 个候选**，`Concat`+`Extract` 的固定开销远大于一次 `Sort32`；② 它的 `index` 是 `uint32` 且语义固定，不容我们塞 `j`。

### 1.4 官方 A2 吞吐表：`Sort32`/`MrgSort` 是全表最慢的一格

出处：`FACTS.md` L7205–L7232 摘录的官方 A2 per-primitive 吞吐（§63.36.4），同表相关行：

| 原语 | elem/cycle | cycle/elem |
|---|---|---|
| `Gather` | 5 | 0.20 |
| `Gatherb`(uint32) | 21 | 0.048 |
| `GatherMask`(float) | 32 | 0.031 |
| `Select` | 64 | 0.016 |
| `Compare`/`Compares` | 64 | 0.016 |
| `And`/`Or`/`Not`(16 bit) | 128 | 0.008 |
| `Cast`(int32→int64) | 32 | 0.031 |
| `Duplicate`/`CreateVecIndex` | 64 | 0.016 |
| **`Sort32`/`MrgSort`** | **2** | **0.5** |

⇒ **`Sort32` 是全表最慢一项（比 `Compare` 慢 32×）**，所以它**必须单独计价，绝不许混进「向量算均摊 0.156 cycle/lane」**（`FACTS.md` L7205 段已立此规）。
但 0.5 cycle/elem 的绝对量很小：32 elem = 16 cycle。**它慢，但它替掉的是 3894 cycle**。

---

## 2. 契约：为什么「排序」不违反 first-K

### 2.1 契约原文要点（`data/statements.md`，raw-LF 行号）

- 输出行 = **按扫描序（`j` 升序）**取得的**前 K 个命中**，不是「最近 K 个命中」。
- `out` 是 int64，两个平面 `(i, id)`；未命中槽 `(-1, -1)`；`ignore_same_index` 剔 `j == i`（**全局号**，L279）；`r = 0` 该查询全 `(-1,-1)`；不许跨 batch 配对。

### 2.2 事后把顺序恢复出来，是否等价？

**等价，且是唯一的正确读法之一。** 「按扫描序取前 K」= 「对命中集合按 `j` 升序排序后取前 K」。任何能给出同一集合同一顺序的算法都合法。
`FACTS.md` L8376 的原文是：

> 「`Sort32`/`MrgSort` 按键值（**只能是距离**）排 ⇒ 排完就是「最近 K」，直接违反 first-K」

它的前提是**键值只能是距离**。用 §2.3 的编码即可证伪：键值是**扫描序的像**，不是距离。这不是钻空子——`v1791` 的 `RadiusSmallDirect`（8/8 Pass）本来就是「先算掩码再按序取」，本文只是把「按序取」这一步换成硬件排序，行的内容**逐位相同**。

### 2.3 编码 `score = -j`（精确性证明）

要求：fp32 下 `-float(j)` 对 `j ∈ [0, n)` 是**单射且有序反演**。

- `n ≤ 8192 < 2^24` ⇒ 所有 `j` 在 fp32 里**精确可表示**（fp32 尾数 24 bit）。
- `Muls(-1.0f)` 是符号位翻转，`|x|` 不变 ⇒ **无舍入**，精确。
- `sort` 降序 ⇒ `-j` 大者在前 ⇒ `j` 小者在前 ⇒ **升序 `j` = 扫描序** ✅
- `j` 互不相同 ⇒ 无 tie ⇒ tie 规则（分数相等取小 index）不影响正确性。

`-j` 平面怎么造（**不用 `Cast`**，避开 §0.5 第 1 条的 `int↔float Cast` 坑）：倍长 + 取负。

```cpp
// host 侧给出 nmax（片上规划用的上界），kernel 里 TPosition::VECCALC 一段 float 平面 sf
sf.SetValue(0, 0.0f);                                   // 1 次 UB 标量写
for (int32_t L = 1; L < nmax; L <<= 1) {                 // ≤ 13 轮
    Adds(sf[L], sf[0], (float)(int32_t)L, (uint32_t)L);  // 纯 float，精确到 2^24
}
Muls(sf, sf, -1.0f, (uint32_t)nmax);                     // 精确，符号翻转
```

`Adds<float>` 倍长在**本仓已有先例**（`id4`/`id8` 恒等表就是这么造的，`v1841` L2295 一带），且 `Muls` 是 float 不是 int32（`v365` 的 int32 `Muls` RE 不适用）。
成本：13 次 `Adds` + 1 次 `Muls`，每次 `nmax/64` lane ⇒ `n=8192` 时 `14 × 128 = 1792 cycle`，**每核一次** ⇒ `1792/1082 = 1.66 cycle/查询` ✅ 免费。

### 2.4 关键构造：把「未命中」编码进 score（本设计最核心的一步）

**目标**：排序之后**前 K 个元素就是答案行**，既不用压实（`GatherMask`）、也不用一次 V→S。

```
score[e] = (-j_e)  -  M · max(d2_e - r2, 0)          // M 取 2^24
```

- 命中（`d2_e ≤ r2`）：`max(...,0) = 0` ⇒ `score = -j_e` **逐位精确**（加 `0.0f` 不改变有限数）。
- 未命中（`d2_e > r2`）：`score = -j_e - M·(d2-r2) < -M` ⇒ **比任何命中的 score 都小** ⇒ 降序排后**落在所有命中之后** ✅
- 溢出到 `-inf` 也无害：`-inf` 排序仍在最后，且它下标的位置已被 `Select` 改成 `(-1,-1)`。

于是：

> **排序输出的前 K 个 8 B 元素 = 「命中按 `j` 升序，然后全是未命中」** = **契约要求的整行**。
> 少命中时尾部的那些「未命中」正好要被写成 `(-1,-1)` ⇒ **不是缺陷，正是需求**。

这一步把「压实 + 取前 K」这件事**整体消掉**，等价于把 `v1841` 的
`CompareScalar`→`GatherMask`→`PIPE_ALL`→标量读 `sv`→逐命中 `GetValue`（每查询 12 次 V→S）**全部删掉**。

运算符序列（全部是基础向量指令，无新 API）：

```cpp
Adds (a, x, -qx,   C);   Mul (a, a, a,   C);      // dx^2
Adds (b, y, -qy,   C);   Mul (b, b, b,   C);      // dy^2
Add  (d2, a, b,    C);                             // d2
Adds (d2, d2, -r2, C);   Maxs(d2, d2, 0.0f, C);    // max(d2-r2,0)
Muls (d2, d2, M,   C);                             // M*max(...)
Sub  (sc, sf, d2,  C);                             // score = -j - M*max(...)  ← `Sub` 可用；若不可用改 AddNeg
```

**⚠️ 不许把 `d2` 写成 FMA**（`Adds`+`Muls` 分两步，禁止融进一条 `axpy`）——`FACTS.md` §0.2 末段明写「FMA 融进 `d2`（单次舍入改末位 ⇒ 必 WA）」。上面 9 条里没有一条是 `a*b+c` 形态（`Mul` 后跟 `Add`，但 `Add` 的两个操作数都不是 `Mul` 的直接结果——`a` 与 `b` 都是已落地的中间量）⇒ **结构上无 FMA 机会** ✅。

### 2.5 `ignore_same_index`（唯一需要 mask 的地方）

`d2 = 0` 出现在 `j == qi`（且点互异）时。**必须剔掉，但 `d2 == 0` 判别不安全**（点集允许重合点）。

三种机制，按「已证程度」排序：

| 机制 | 形态 | 状态 |
|---|---|---|
| **A（首选）** | `CompareScalar(mk, idPlane, qi, EQ, C)` + `Select(d2, mk, BIG, d2, …)` = 2 条 op | `CompareScalar` 是本仓真机证过的（v344/v352/v653）；**`Select` 带 mask 形态本仓未跑过** ⇒ **[UNVERIFIED]** |
| **B** | 借用 `v1791` L2012–2016 的已证原语 `d2.SetValue(lane, GRID_FAR)`（两道 `PIPE_ALL` 夹住）——但**前提是 `lane == qi`**，对**重排后**的候选平面不成立 | 原语已证（8/8），**索引域不匹配** ⇒ 需额外的逆置换表（`n` 条 int32 = 32 KB） |
| **C** | 只用 `Adds`/`Muls`/`Abs` 算术：`pen = BIG / (Abs(sf - qsf) + tiny)`，`j == qi` 时 `sf - qsf = 0` ⇒ `pen = +INF` ⇒ `score = -INF` | **[UNVERIFIED]**：依赖「float 除零 = +inf」与 `Div`/`Abs` 在 A2 的行为；本仓热路径**从未用过 `Div`**（一律预算 `invw` 之类倒数）⇒ 不推荐首版用 |

**判定**：机制 A 优先；**探针包必须同时把 A 打一次**（`P5`）。若 A 不可用，退化顺序是 B（+32 KB UB，`n=8192` 时有空间，见 §3.4）→ C。
若三者全不可用，Family 1 对 `ignore=1` 的 c6 **整臂关闭**（fail-closed 回父臂），此时它只服务 `ignore=0` 的形状。

### 2.6 取 `j` 的三种途径（决定 `src1` 填什么）

| 方案 | `src1` | 排序后 `j` 怎么来 | 评价 |
|---|---|---|---|
| **S1（推荐）** | 候选的 **`j` 平面**（int32，`ReinterpretCast<uint32_t>`） | `dst` 高 4 B 就是 `j`，用**固定步长 `Gather`**（表 `{4,12,20,...}`）取出，`k ≤ 63` lane 一次搞定 | 精确、无 `Cast`、1 条 op ✅ |
| S2 | 恒等表 `0..C-1`（lane 号） | 排完得到 lane 排列，再 `Gather` 三个平面（x,y,j） | **多 3 次 `Gather`** ⇒ 贵，否 |
| S3 | `j` 平面 | `Muls(sortedScore, -1)` + `Cast(float→int32)` | 踩 `int↔float Cast`（v371 RE）坑 ⇒ 否 |

⇒ **S1**。注意 S1 下**不需要任何逆置换表**：`j` 是随分数一起被搬动的 payload。

---

## 3. 算法族 1：2D 网格 + 硬件归序

### 3.1 先算「替掉 3894 cycle」到底要花多少（本节的定价基础）

`v1841` 实测 `4542 cycle/查询`（`build/v1875_wall_diag/REPORT.md`，2730.3 µs WA），其中扫描只有 `648/4.5 ≈ 144`，**剩下 ~3900 是标量 `best[KMAX]` 插入排序**（`radius.cpp` L2427–L2455）。这就是「空间重排 ⇒ 顺序被打乱 ⇒ 必须用排序换回来」的代价，且它是 `O(nh · k)` 标量比较 + `int64` 数组读写。

**替换公式**（`R = ceil(sv/32)` 条 run，`levels = ceil(log4 R)`）：

```
T_sort(sv) = 0.5·sv·(1 + levels)  +  3·(R + merges)     [cycle]
           ↑ 排序/归并管道（官方 2 elem/cycle）  ↑ op 调用固定开销(~3 cycle/条，见 §3.7 校准)
```

| `sv` | `R` | `levels` | 归并次数 | 管道 cycle | + 开销 | 合计 | vs 3894 | 形态 |
|---|---|---|---|---|---|---|---|---|
| **32** | 1 | 0 | 0 | 16 | +3 | **19** | **205×** | 1×`Sort32`(repeat=1) |
| **64** | 2 | 1 | 1 | 64 | +9 | **73** | **53×** | 2×`Sort32`(repeat=2) + 1×`MrgSort`(validBit=3) |
| 128 | 4 | 1 | 1 | 128 | +15 | **143** | 27× | 4×`Sort32` + 1×`MrgSort`(15) |
| 256 | 8 | 2 | 3 | 384 | +33 | **417** | 9.3× | 8×`Sort32` + 2 级归并 |
| 512 | 16 | 2 | 5 | 768 | +63 | **831** | 4.7× | 16×`Sort32` + 2 级归并 |
| 1024 | 32 | 3 | 11 | 2048 | +129 | **2177** | 1.8× | 3 级归并 |
| 3894 | — | — | — | — | — | ≈ 3894 打平 | 1.0× | **硬件排序的盈亏平衡点就在 `sv ≈ 3900`** |

（`管道 = 0.5·sv·(1+levels)`，`开销 = 3·(R + 归并次数)`，`3` 取 §3.7 律 A 的 64-lane op 价。）

⇒ 两条硬结论：
1. **只要 `sv < 3900`，硬件归序就比标量插入快**，且 `sv ≤ 128` 时快 **≥27×**。
2. **`sv` 必须被几何卡在 64 以内**，否则（`sv ≥ 512`）收益掉到 5× 以下，不够付网格的账。这就是 §3.2 把 `C ≤ 64` 当硬约束的原因。

### 3.2 几何自洽方程（AGENTS §0.8 第 6 条要求的「写不出就是没设计完」）

设：点云 `n` 点、外接盒边长 `Lx, Ly`（取 `L = max`，按方形网格）、查询半径 `r`、每查询命中数 `h`、格宽 `c`、每轴格数 `NS`、格总数 `NC = NS²`、每格点数 `λc = n/NC`、邻域格数 `W`、每查询候选数 `C`。

```
(1) 均匀性假设：h = π·n·(r/L)² = π·λ·r²            （λ = n/L²）
(2) 候选数：    C = W·n/NC = W·λ·c²
(3) 格宽比：    k_c ≡ c/r ≥ 1   （3×3 正确的充要条件）
(4) 代入：      C = W·λ·k_c²·r² = (W/π)·k_c²·h
(5) 硬约束：    C ≤ 64     （⇒ 每条向量 op 只占 1 个 64-lane 块，§3.1）
(6) 推导：      W=9, k_c=1 ⇒ C = 2.864·h ≤ 64 ⇒ h ≤ 22.3
                此时 NC = (L/r)²/k_c² = πn/h ≥ πn/22.3 = 0.1409·n
(7) 取整：      NS = ceil(3·√n / 8)   ⇒  NC = NS² ≥ 9n/64 ⇒ C = 9n/NC ≤ 64  ✅
```

`NS(n) = ceil(3√n/8)` 的取值：

| `n` | `NS` | `NC` | `λc = n/NC` | `C = 9λc` | `h_max = πn/NC` | `Sort32` repeat | 备注 |
|---|---|---|---|---|---|---|---|
| 544（模型 L 读法） | 9 | 81 | 6.7 | 60 | 21.1 | 2 | 见 §3.3 |
| 4608（模型 T 读法，`B_q=9`） | 26 | 676 | 6.8 | 61 | 21.4 | 2 | 主力档 |
| 8192（§0.3 上界） | 34 | 1156 | 7.1 | 64 | 22.3 | 2 | 上界档 |

⇒ **`C ≤ 64` 与 `h ≤ 22.3` 是由同一个 `NS` 同时满足的**，不是两个独立约束。**这是本设计能闭合的唯一原因**，也是 `v1542-c6csr`（作废）没写出来的那组方程。

**若数据比均匀假设更密（`h > 22.3`）**：`NS` 必须退到 `L/r`（不变 `k_c = 1` 但 `NC` 变小或变大？——`h` 变大意味着 `r/L` 变大 ⇒ `L/r` 变小 ⇒ `NS` 被 `L/r` 卡住 ⇒ `C = 2.864h > 64`）。此时：
`C = 2.864h` ⇒ 成本近似线性涨；**硬门：`C > 128 ⇒ 整臂关闭回父臂**（fail-closed，见 §3.8）。

### 3.3 形状歧义怎么处理（★必须显式声明，不许选一个当已知）

c6 的 `n` 有两套互相矛盾的读数，**都写在这里**，设计对 `n` 参数化：

| 来源 | 读法 | `NS` | 是否自洽 |
|---|---|---|---|
| `v534-nruler`（sid `6b0246f185ad43bbe07cb710`，8/8 Pass）§0.3：**c6 `n < 8192`** | `n ∈ [4097, 8192)` | 27~34 | ✅ 上界档 |
| `v1875` §3.4 的**模型**推导：`n ≈ 544`、每核 1 块、12 次 V→S/查询 | `n ≈ 544` | 9 | ⚠️ **`B_q = 9` 是该模型的输出，不是测量** |
| `v1875` §4.3 反解：`648.4 cycle/查询`、`B_q=9` 块（`NB=512`） | `n ∈ (4096, 4608]` | 26 | ⚠️ 同上 |

**处置**：`NS` 由 host 按 `n` 算（`n` 是 host 已知的入参，`m`/`k` 才是未测量的）；本文所有账**同时**给 `n=4608` 与 `n=8192` 两列，`n=544` 那一列只用来证「同一个公式在 1 块量级也成立」。**不许把任何一列当唯一真值拿去写死常量。**

### 3.4 UB 预算（严格 ≤ 188 KB，`workspace_bytes = 0` 红线）

`n = 8192`（最坏档），`D = 2`，fp32：

| 块 | 内容 | 大小 (B) | 对齐 |
|---|---|---|---|
| `oX0` | 按格重排后的 `x` 平面（float） | 32 768 | 64 |
| `oX1` | 按格重排后的 `y` 平面（float） | 32 768 | 64 |
| `oSF` | 按格重排后的 `-j` 平面（float） | 32 768 | 64 |
| `oID` | 按格重排后的 `j` 平面（int32，**存 `j` 本身**，见下） | 32 768 | 64 |
| `oCS` | 格起始表 `cellStart[NC+1]`（int32） | 4 628 | 64 |
| `oCN` | 计数 / 段内偏移（int32） | 4 628 | 64 |
| `oCX` | 候选 x 窗（64 lane float） | 256 | 64 |
| `oCY` | 候选 y 窗 | 256 | 64 |
| `oCS2` | 候选 score=(-j) 窗 | 256 | 64 |
| `oCI` | 候选 j 窗（int32） | 256 | 64 |
| `oOFF` | `Gather` 的字节偏移表 | 256 | 64 |
| `oM` | 掩码（`uint32[2]`） | 8 | 64 |
| `oS32` | `Sort32` 的 `src0`（float 64×4） | 256 | 256 |
| `oS32I` | `Sort32` 的 `src1`（uint32 64×4） | 256 | 256 |
| `oDST` | `Sort32`/`MrgSort` 的 dst（64×8） | 512 | 256 |
| `oMG` | `MrgSort` 的第二级 dst（64×8） | 512 | 256 |
| `oJB` | 取出后的 `j`（int32 64） | 256 | 64 |
| `oOB0` | 输出行 `i`（int32，`k+8` 槽） | 288 | 64 |
| `oOB1` | 输出行 `j`（int32，`k+8` 槽） | 288 | 64 |
| `oOB0L` | `Cast` 到 int64 的 `i` | 576 | 64 |
| `oOB1L` | `Cast` 到 int64 的 `j` | 576 | 64 |
| **合计** | | **145 136** | |

`145 136 B` 对 `188 × 1024 = 192 512 B` ⇒ **余量 47 376 B（24.6%）**。§2.5 的机制 B 需额外 `32 768 B`（逆置换表）⇒ **合计 177 904 B，仍过**（余量 14 608 B）。

**查询侧不铺 512 条**：`QM = 512` 那种「整块查詢铺 UB」要 `512 × k × 4 B × 2` ≈ 258 KB（`k=63`）⇒ **不可能**。本设计**每查询独立小行缓冲**（`k+8` 槽），`DataCopyPad` **每行一次**（`k·8 B`，基址 `8·k·qi`）。这正是 `v1791` `RadiusSmallDirect` 的形状（L2044–2057：一次 `Cast` + 两次 `DataCopyPad`）✅。

`n = 544`（模型 L）：四个主平面 `4×544×4 = 8704 B`，总计 **≈ 24 KB** ⇒ 余量巨大（可再上 16 核并行或更细网格）。

### 3.5 建表（每核一次，摊到 1082 条查询）

三步：

1. **物化 + 分桶**（复用 `v1841` 的已跑通形态，`radius.cpp` L2240–L2309）：点 DMA → 解交错成 `x/y` → 7 条 op 算格号（`Adds(-xmin)`、`Muls(invw)`、`Adds(8388608)`、`Adds(-8388608)`、`Maxs(0)`、`Mins(NS-1)`）——**但格号公式必须换成 §5.4 的 `CAST_FLOOR` 形态**（`v1841` 的 magic 链就是 WA 的头号嫌疑）。
2. **计数 + 前缀**（`NC` 次标量）：每格 `CompareScalar` + `GatherMask` 取 `sv` ⇒ 写 `cnt[b]`；然后一遍标量前缀
   `round_up8` 累加成 `cellStart[]`（复用 `v1841` L2312–L2330，**已跑通**）。
3. **落位 + 物化**（`NC` 次）：`GatherMask` 把散播表压进 `oSID[dp]`（`v1841` L2339–L2368，已跑通），再两趟 `Gather` 出 `oSX0`/`oSX1`，外加**第三趟** `Gather` 出 `oSF`（`-j` 平面）——`v1841` 是两趟，因为多要一个 score 平面；`oSID` 本身由散播直接写好，不占 `Gather`。

**⚠️ 一处必须改的细节（否则输出全错）**：`v1841` 的散播表是 `idc[i] = 4·(st+i)`（L2354），`Sid` 因此存的是 **`4j`**（它是给 `Gather` 当**字节偏移**用的）。本文要拿它当 `Sort32` 的 `src1`，而 `src1` 是**逐字搬进 index 域**的 ⇒ 排完得到的 index 字段会是 `4j`。两种修法：
- **(a) 推荐**：把 L2354 改成 `Adds(idc, id4, (int32_t)st, QCH)`（**去掉 ×4**），散播得到的 `Sid` 直接存 `j`；
  代价 = 建表处**多一条 `Muls(idc, idc, 4)`**（只在落位那趟跑，`NC` 遍里每遍 1 条，摊到查询 < 0.1 cycle）。**零 UB 增量**。
- (b) 加一个 `oSJ` 平面存 `j`：**+32 768 B**（`n=8192` 时合计 177 904 B，仍过 192 512；但 §2.5-B 也要 +32 768 B ⇒ 两者不能同时用）。

⇒ 取 **(a)**。这也顺带把 `Sid` 的语义从「字节偏移」改成「下标」，`Gather` 侧改用 `off` 表（§3.6 的 v1–v4 就是它）——**两条路不再共用一个数组，语义更干净**。

**成本**（`NC = 1156`，每格两遍 ≈ 18 cycle）：

| 步 | cycle/核 | cycle/查询（÷1082） |
|---|---|---|
| DMA 55 KB + 解交错 2×`Gather` | ≈ 2 000 | 1.8 |
| 分桶 7 条 op × `n/64` | ≈ 900 | 0.8 |
| 计数 `NC` 遍 | 1156×18 = 20 808 | 19.2 |
| 前缀 `NC` 次标量（2×7.4） | 1156×2×7.4 = 17 109 | 15.8 |
| 落位 `NC` 遍 | 20 808 | 19.2 |
| 物化 3 趟 `Gather` | 3×128 = 384 | 0.4 |
| **合计** | **≈ 62 000** | **≈ 57 cycle/查询（8.8%）** |

`n = 4608`（`NC=676`）⇒ **≈ 34 cycle/查询（5.2%）**；`n = 544`（`NC=81`）⇒ **≈ 4 cycle/查询**。

**能不能压？** 试过三条，都不划算：
- 用 `Sort32`/`MrgSort` 把 `n` 个点按格号整排（`0.5·n·(1+levels) ≈ 4 000~20 000 cycle`）**确实比 40k 便宜**，但排完还得知道每格从哪开始 ⇒ 仍需 `NC` 遍扫描或二分（`12` 次标量读/格 ⇒ 更贵）⇒ **净不省**。
- 格子放大 `k_c = 2`：`NC` 降到 1/4（省 45 cycle/查询），但 `C = 4×` ⇒ `sv = 256` ⇒ 排序 `350` vs `57`，扫描 op 从 1 块变 4 块 ⇒ **净亏 ≈ 300 cycle** ⇒ 否。⇒ 这就是 §3.2 里 `k_c = 1` 的自证。
- `Histogram`/`Prefix`/`Cumulative` **910B3 上不存在**（`FACTS.md` L4389）⇒ 没有便宜的一步直方图。

### 3.6 查询侧指令序列（逐条，`C = 64`）

```
// ── 标量段（每查询）──
s1: cy = bin(yq) ; cx = bin(xq)                       // 2 次标量 bin，复用 host 下来的 invw/xmin
s2: 读 3 对 (start,end)：row0=cy-1, row1=cy, row2=cy+1  // 每对打包成 int64 ⇒ 3 次 UB 标量读
     三段的 lane 数 l0,l1,l2 = end-start
s3: (若 l0+l1+l2 > 64 ⇒ 截断到 64 ⇒ 语义上不可能，见 §3.8 闸)

// ── 向量段：把 3 段拢成 64 lane 候选（3 段都是连续区间）──
v1: Adds(off[0..], ramp0, 4*st0)   // 段0 的字节偏移表
v2: Adds(off[l0..], ramp0+.., 4*st1)
v3: Adds(off[l0+l1..], ramp0+.., 4*st2)
v4: Duplicate(off[Σl..], 4*n)       // 尾巴指向 Ax[n] 毒槽（见下）

// ── 3 次 Gather 取 (x, y, -j)；第 4 次 Gather 取 j（`src1` 用）──
v5: Gather(cx, oX0,  off, 0, 64)
v6: Gather(cy, oX1,  off, 0, 64)
v7: Gather(csf, oSF, off, 0, 64)
v8: Gather(cid, oID, off, 0, 64)     // j 平面（= §2.6-S1 的 src1，见下）

// ── 距离 + 罚项（§2.4 的 9 条）──
v9..v17: Adds/Mul/Adds/Mul/Add/Adds/Maxs/Muls/Sub

// ── 自我剔除（§2.5 机制 A，仅 ignSame）──
v18: CompareScalar(mk, cid, qi, EQ, 64)
v19: Select(d2, mk, BIG, d2)

// ── 排序 ──
v20: Sort32(dst, score, idAsU32, 2)        // 2 个 repeat = 64 elem
v21: MrgSort(dst2, {dst[0], dst[32], Ø, Ø}, {32,32,0,0}, validBit=3)

// ── 取前 k 并写行 ──
v22: Gather(jb, dst2_as_int32, off8, 0, k)     // 高 4 B 步长表 {4,12,...} ⇒ j 序列
v23: CompareScalar(mk2, scoreSorted, NEG_BIG, GT, k)   // 「是命中」= score > -1e29
v24: Select(jb, mk2, jb, minusOneVec, …)                // 未命中 ⇒ -1
v25: Duplicate(ob0, qi, k) ; Select(ob0, mk2, ob0, minusOneVec)  // i 平面
v26: Cast(ob0l, ob0, …) ; Cast(ob1l, jb, …)                     // int32→int64（v809 已证）
v27: DataCopyPad(g0 + qi*k, ob0l, {1, k*8, 0, 0}) ; 同 g1
```

**毒槽技巧**：`off` 尾巴填 `4·n` ⇒ 指向 `oX0[n]`。但物化平面 `[0, mlen)` 是全覆盖的，`n` 处**不是毒**——所以改用**格号哨兵**：尾巴 lane 的 `cid` 填 `n`（⇒ `j = n` 不在任何真实候选里），`csf` 填 `-n`（最负）⇒ 排序后必在最后；`cx/cy` 随便（`d2` 被罚项压死）。
**更稳的写法**：尾巴 3 条 `Duplicate` 直接把 `csf` 填 `-1e30f`、`cid` 填 `n`、`cx/cy` 填 `1e30f` ⇒ `d2 = inf` ⇒ `score = -inf` ⇒ 排序必在最后、且 `mk2` 判为未命中 ⇒ 输出 `-1` ✅ **不依赖任何「平面 [0,mlen) 之外是毒」的假设**（`v1841` NOTES §5.3 就是因为依赖了这个假设才要去论证毒槽）。

每查询 op 计数：标量 3 次 UB 读 + 2 次 bin（≈ 40 cycle）+ **19 条向量 op**（`Adds/…/Gather` 共 8 条 + 距离 9 条 + 2 条 Select）+ 4 条排序相关（`Sort32`/`MrgSort`/`Gather`/`Compare`）+ 6 条写行 = **≈ 29 条 op**。

### 3.7 周期账单（三种价律并列，**不许混用**）

项目里有三条互不相容的价律，本节**三条都算一遍**，让读者看到区间而不是一个假精度：

- **律 A（边际律，本设计用来出主数）**：`cost(op 调用) ≈ 2 + lanes/64`。
  校准依据：c6 基线 `63 条 op × 10.29 = 648.4 cycle/查询`，而基线的 op 是 **512 lane** ⇒ `2 + 8 = 10` ⇒ **63×10 = 630，残差 2.9%**，律 A 被这个基线**自带校准**过。
- **律 B（归因律）**：`GatherMask`/`Gather` = **1.19 cycle/lane**（`FACTS.md` §17.1）。按它，3 次 `Gather` × 64 lane = **228 cycle**，直接吃光收益。
- **律 C（官方表，§1.4）**：`Gather` 5 elem/cycle ⇒ 64 lane = 12.8 cycle；`Compare`/`Select` 64/cycle ⇒ 1 cycle。

| 项 | 律 A | 律 B（Gather 处） | 律 C |
|---|---|---|---|
| 每查询固定开销（基线的 2.9% 残差） | 19 | 19 | 19 |
| 标量：3 次 int64 UB 读 + 2 次 bin | 40 | 40 | 40 |
| 4 次 `Gather`（x,y,-j,id） | 12 | **305** | 4 |
| 距离 + 罚项 9 条 | 27 | 27 | 9 |
| `CompareScalar` + 2 `Select` | 9 | 9 | 3 |
| `Sort32`(2 rep) + `MrgSort`（= §3.1 的 `sv=64` 行） | 73 | 73 | 73 |
| 取 `j` + 2 `Cast` + 2 `DataCopyPad` | 15 | 15 | 15 |
| 屏障 2 道（1.04/道） | 2 | 2 | 2 |
| 建表摊销（§3.5，`n=4608`） | 34 | 34 | 34 |
| **合计 cycle/查询** | **231** | **524** | **199** |
| 含写端残差（+40）对比基线 688 | **271** | **564** | **239** |
| **倍数** | **2.54×** | **1.22×** | **2.88×** |
| c6 µs（`0.6009 µs / (cycle/查询)`） | **163 µs** | **339 µs** | **144 µs** |
| c6 单格分（`tbest=38.9`，基线 14.96） | 22.1 | 15.8 | 23.7 |
| **均分增益**（8 格等权） | **+0.89** | **+0.10** | **+1.09** |

（算法：`score = 100/(1+ln(t/38.9)/ln1.5)`；`Δ均分 = (score − 14.96)/8`。）

> **这张表就是 P1 判据的全部理由**：同一份设计在三种价律下是 `+0.10 ~ +1.09` 均分。
> **律 B 下不值得发**（低于 +0.5 门槛），律 A/C 下值得发。而**律 B 是否适用于 `Gather` 是我们从未单独测过的**——
> `FACTS.md` §17.1 的 1.19 cycle/lane 是从 `GatherMask`+`Gather` 混在一起的测量里归因出来的，**不是 `Gather` 的纯单价**。
> ⇒ **必需一发纯 `Gather` 单价探针**，见 §3.9。

### 3.8 fail-closed 闸（一条不满足就 `return false` 回父臂，`v1841` 的 8 道闸是模板）

| # | 闸 | 理由 |
|---|---|---|
| G1 | `a.D == 2 && !FP16 && !a.seg && a.bx == 1 && a.by == 1 && a.n0 == 0 && a.head == 0` | 只做单批 2D fp32 |
| G2 | `a.r > 0.0f && a.k >= 1 && a.k <= 64` | `r=0` 全 miss；`k>64` `Sort32` 排不动也不该铺 |
| G3 | `n >= 256 && n <= 8192` | `n` 上界 = §0.3 |
| G4 | `nq > 0`（每核查询数）且 `Σnq == m` | 分区自检（AGENTS §9 第 20 条） |
| G5 | `NC = NS² ≤ 2048` ⇒ `NS ≤ 45` | 建表 ≤ 45 cycle/查询 |
| G6 | 建表后实测 `Cmax = max(Σ l_i) ≤ 64`（**每查询用实算 `l_i` 判，不是用假设**） | 超了就走父臂，**不许靠均摊假设** |
| G7 | `ubEnd ≤ 188 * 1024` | UB 红线 |
| G8 | `!a.ignSame || §2.5 机制可用` | 见 P4 |
| G9 | 32 B 对齐：输出行基址 `8·k·qi % 32 == 0` 或走 4 行分组（§4.3 定理） | `ACL 507035` 红线 |

**G6 是最重要的一条**：`C ≤ 64` 是**均匀性假设的推论，不是定理**。所以每个查询落地前用真实 `l_i` 判一次；任一查询超 64 ⇒ 该查询回父臂（而不是整臂关闭）。这既是正确性保护，也**天然自带 P3 要求的插桩计数**。

### 3.9 探针包（P1）设计：一发回答「`Gather` 值多少」

**不要**直接上 Family 1（500 行，风险高，读数难归因）。先发一个 **结构上等价于 Family 1 的骨架**：

- 只改 c6 那一臂，`n` 与查询数**照旧**；把「63 条 op × 512 lane」整段换成
  **「4 次 `Gather`(64 lane) + 9 条算术(64 lane) + 1 `Sort32`(2 rep) + 1 `MrgSort` + 2 `Cast` + 2 `DataCopyPad`」**，
  **候选窗用假数据（`cellStart` 全填 0）**：语义是错的（会 WA），但**不写坏内存**。
- 判读法：c6 的 µs 直接给出「29 条 op + 4 次 `Gather` 在 64 lane 上的真实价」。
  因为语义错 ⇒ 平台会给 WA，但 **`t` 读数仍然产出**（WA 也带 µs）。
- 预登记：
  - `c6 ≤ 250 µs` ⇒ 律 A/C 成立 ⇒ **Family 1 GO**；
  - `250 < c6 < 340` ⇒ 边际；按「预期均分 > +0.5」门槛**不发**，转 Family 2；
  - `c6 ≥ 340 µs` ⇒ 律 B 成立 ⇒ **Family 1 NO-GO**，并且**顺手闭掉「`Gather` 1.19 cycle/lane」这条价律在 c6 上的适用性**（这是负结果，也值钱）。
- **必须同时打 P5**（`Select` 带 mask）：把 `Select` 那一行加进探针；若编译失败 ⇒ `Select` 不可用 ⇒ Family 1 走 §2.5-B/C，或对 `ignore=1` 关闭整臂。
  ⚠️ 编译失败也算读数（`build\_read_compile_msg.py <sid>` 读 `result[i].msg`），**别浪费一发**。

---

## 4. 算法族 2：c6 零 V→S 向量发射（Plan A 的落地版）

> 这一族**不依赖 Sort32，也不依赖网格**。它只做一件事：把 c6 当前「每查询 12 次 V→S + 逐命中标量 GM 存」换成「**每行 1 次 V→S（或 0 次）+ 批量向量写**」。

### 4.1 现状：钱花在哪（逐行）

`ops/radius/v1791-small-direct-gm/op_kernel/radius.cpp`：

| 行 | 内容 | 次数/查询 |
|---|---|---|
| L1299–L1301 | `GatherMask(sel, ix, mk8, …, selv)` + `PipeBarrier<PIPE_ALL>` | `1 × ⌈n/512⌉` = `B_q` 次 |
| L1302 | `int64_t nh = (int64_t)selv`（**V→S**） | `B_q` 次 |
| L1305–L1335 | `sel2.GetValue(...)` 每 2 命中 1 次 64 bit 读 ⇒ **V→S** | `⌈nh/2⌉` 次 |
| L1350–L1352 | `segGate` 支：每 32 lane 一次 `GatherMask` + `PIPE_ALL` | `B_q × 16` 次调用，非零段才真跑 |
| L1357/L1364 | `sel.GetValue(r)` 逐命中读 | `nh` 次 |
| L1387 | `RadiusPut2(..., -1, -1, ...)` 空槽收尾，**逐槽标量 GM 存** | `k − cntq` 次 |

`v1875` §3.4 的**模型 L** 认为 `648` 里 **≈504** 是这条 V→S 往返（n≈544、1 块、12 次/查询）。**这是假设，`v1882-c6half` 未跑** ⇒ 两个模型的处方相反（P2）。

### 4.2 目标形态：预填 + 压实 + 1 次 `CompareScalar` 修复（**不用标量修复**）

`v1791` 的 `RadiusSmallDirect`（L1890–L2061，**8/8 Pass 的真机先例**）已经是这个形状，只是门太窄（`n ≤ 2048 ∧ kk%8==0 ∧ nq ≤ 16`）。Family 2 = **把这个形状抬到 c6**。

```
// 每查询 q（慢路：k%8 != 0 或 off != 0）
1) Duplicate(ob1, -1, kk+8)                  // j 平面预填 -1（32 B 粒度 ⇒ 多填 8 槽兜底）
2) Duplicate(ob0, -1, kk+8)                  // i 平面预填 -1
3) Duplicate(qiVec, qi, kk)                  // 全 qi 常表（供 GatherMask 取）
4) GatherMask(ob1, ix, mk8, true, al, {1,1,0,0}, selv)   // j = 命中下标（掩码序 = 扫描序 ⇒ 天然 first-K）
5) GatherMask(ob0, qiVec, mk8, true, al, {1,1,0,0}, selv)// i = qi 重复 nh 次
6) PipeBarrier<PIPE_ALL>(); nh = selv;                    // ← 唯一一次 V→S（每查询 1 次）
7) CompareScalar(mk2, laneTab, (float)nh, GE, kk);        // lane ≥ nh ⇒ 未命中
8) Select(ob1, mk2, minus1, ob1, …)                       // 把 32 B 粒度多写的垃圾刷回 -1
9) Select(ob0, mk2, minus1, ob0, …)
10) Cast(ob0l, ob0); Cast(ob1l, ob1)                      // int32→int64（v809 已证）
11) DataCopyPad(g0 + qi*kk, ob0l, {1, kk*8, 0,0}); 同 g1
```

变化：**V→S 从 `12/查询` 降到 `1/查询`**；逐命中标量 GM 存（L1387）**整段消失**；标量修复 0 次（第 7/8/9 步用 2 条 op 替掉 `v1841` 的「≤7 次 `SetValue`」）。

**第 7–9 步是本设计相对 `v1841` 的实质改进**：`v1841` 用「标量刷回哨兵 ≤7 次/段」处理 32 B 粒度多写（`radius.cpp` L2364–L2366），本文用 `CompareScalar`+`Select` 一次搞定，**且不需要知道 32 B 边界在哪**。

### 4.3 32 B 对齐三条定理（决定能不能打包）

输出行 `qi` 的字节基址 = `8 · kk · qi`。`DataCopyPad` 的 GM 基址**只需 32 B 对齐**（`FACTS.md` §0.5 第 5 条：长度够但**基址**非 32 B ⇒ 已知死法）。

**定理 1（`kk % 4 == 0`）**：`8·kk·qi ≡ 0 (mod 32)` 恒成立 ⇒ **逐行独立写，无需分组**。`kk = 16` ⇒ 行宽 128 B，**永远 32 B 对齐** ✅
**定理 2（`kk % 4 == 2`）**：需 `qi` 偶数 ⇒ **2 行分组**：`2` 行 = `16·kk` B，基址 `8·kk·(2t) = 16·kk·t`，`kk%4==2` ⇒ `kk = 4u+2` ⇒ `16·kk = 64u+32 ≡ 0 (mod 32)` ✅
**定理 3（`kk` 奇）**：`8·kk·qi % 32 = 8·kk·(qi%4)` ⇒ 需 `qi % 4 == 0` ⇒ **4 行分组**：`4` 行基址 `32·kk·t ≡ 0 (mod 32)` **对任意 `kk` 成立** ✅

⇒ **通用规则：4 行分组对任意 `kk` 都安全**；`kk%4==0` 时退化到 1 行。分组内的行必须**完全属于本核**（`[a0,b0) ∩ [a1,b1)` 的槽窗口覆盖整组），否则**该组退标量 `RadiusPut2`**（逐槽，已在跑，安全）。

### 4.4 `off != 0` / `kk % 8 != 0` 的慢路

- `off != 0`（本核槽窗口起点不在行首）⇒ **首行残段走标量**（`RadiusPut2`），从下一行起向量化。
- `kk % 8 != 0` ⇒ **第 1 步 `Duplicate` 要多填到 `kk+8`**（32 B 粒度写会溢出 `kk` 槽），并且**必须**第 7–8 步修回 `-1`；`kk % 8 == 0` 时这两步仍要留（防御，不留分支）。
- `kk < 8`（例如 `kk=5`）⇒ `DataCopyPad` 一次 `kk*8 = 40 B`（不是 32 B 倍数，但 `DataCopyPad` 允许任意长度，只要**基址**对齐）⇒ 按定理 3 走 4 行分组。
- **`v838` 禁令**（`FACTS.md` §63.51.4）：`DataCopyPad ≥ 1` / `MTE3_* ≥ 1` / `PIPE_ALL > 1` **不许出现在行循环里**。本设计是**每查询 1 次 `DataCopyPad`**（或每 4 行 1 次），不在「行内循环」⇒ **不落进 `v838` 的形态** ✅

### 4.5 UB 布局（零新增，只借）

`v1791` 的 `RadiusGridScan` 已有 int32 行缓冲与 int64 行缓冲槽位（UB 布局区 L941–L1010；`RadiusSmallDirect` 在 L1890 起引用它们）。
Family 2 **复用同一批槽**，**不新增任何平面**：

| 槽 | 复用自 | 大小 | 用途 |
|---|---|---|---|
| int32 行 `i` | 现有「输出 i 平面行缓冲」 | `(kk+8)·4` | 预填 -1、压实、`Select` 修复 |
| int32 行 `j` | 现有「输出 j 平面行缓冲」 | `(kk+8)·4` | 同上 |
| int64 行 ×2 | 现有「Cast 目标」 | `(kk+8)·8` 各 | `Cast` 之后的落盘源 |
| `oqV` | 借 `oMK` 之后的 8 B 对齐区 | `kk·4` | 全 `qi` 常表 |
| `oLT` | 借 `oIXB`（已存在的字节偏移表） | 现有 | lane 表（第 7 步比较用） |
| `oM2` | 借 `oMK` 的第二字 | 4 B | 第 7 步掩码 |

⚠️ **[UNVERIFIED] V11**：上表「复用自」列的具体槽名/偏移**本文未逐行读码确认**（只确认 `RadiusSmallDirect` 用的就是 `RadiusGridScan` 那套行缓冲）。
反证 = 打包时读 L941–L1010 的 UB 布局行：若其中没有 `(kk+8)·4` 与 `(kk+8)·8` 两组行缓冲，则改为把 `oMK` 之后的空闲区切出来（仍属「零新增平面」）。

⇒ **UB 增量 = 0**（若 `oMK` 只够 2 个掩码字，则 +8 B）。**这是 Family 2 的最大优点：不动布局 ⇒ 不惩罚别的 shape**（AGENTS §5 第 5 条「加代码会惩罚你没碰的 shape」，根因就是布局整体移位）。

### 4.6 精确改动清单（行号级，等 P2 一确认即可打包）

基线包：`ops/radius/v1791-small-direct-gm`（`op_kernel/radius.cpp` 147 817 B / 2 484 行）。**md5 必须在打包时当场 `Get-FileHash` 记录，本文不预填**（AGENTS §8 第 3 条：读数必须带「生成时间 + 命令 + 源文件 md5」）。

| # | 位置 | 动作 |
|---|---|---|
| **E1** | `radius.cpp` L1336–L1369（`segGate` 的 else 支） | **整段替换**为 §4.2 的 1–11 步。原「每 32 lane `GatherMask` + `PIPE_ALL` + 逐命中 `GetValue`」全删 |
| **E2** | L1305–L1335（`sel2` 成对 64 bit 取出两条路径） | **整段删除**（`ignSame` 与 else 分支都删；自我剔除改由掩码侧完成，见 E4） |
| **E3** | L1380–L1390（空槽收尾 `if (!bs)` 的逐槽 `RadiusPut2(-1,-1)`） | **整段删除**（预填 + `Select` 已经写好 `-1`）。⚠️ 只删 `!bs` 支；`bs` 支的 chunk 头 `Duplicate` 保留 |
| **E4** | L1342 之前（`CompareScalar` 之后、`GatherMask` 之前） | **插入** `if (a.ignSame) { PipeBarrier<PIPE_ALL>(); d2.SetValue((uint32_t)(qi_i - nbase_i), GRID_FAR); PipeBarrier<PIPE_ALL>(); }` —— **逐字照抄 L2012–L2016**（`RadiusSmallDirect`，8/8 Pass）。⚠️ 仅当本块是「整段、`nbase==0`、`qi` 在窗内」时成立；否则 `ignore` 查询回退父路径（fail-closed） |
| **E5** | L1294–L1296 注释 + `ix` 的语义 | `ix` 已是**字节偏移表**（`hit*(DD*4)`）⇒ `GatherMask` 出来是 `hit·DD·4`，除以 `DD*4` 还原。E1 里第 4 步仍用它 ⇒ **`ix` 不动**；第 6 步的 `nh` 直接从 `selv` 取，不再需要 `/ (DD*4)` |
| **E6** | L1371–L1373（`qct.SetValue` / `qfl.SetValue` / `--remain`） | **保留**（`qct` 仍被别处读？——`!bs` 支删掉后只有 burst 支读 `qct`，故保留即可，不动） |
| **E7** | L1890（`RadiusSmallDirect` 的 `kk&7==0` 门） | **不动**。c6 的慢路走 E1 的新支，与 `SmallDirect` 互不干扰 |
| **E8** | `op_host/radius.cpp` | **零改动**（不动 tiling、不动 UB 尺寸、不动 blockDim） |

**每行/每组的守卫**（E1 内部，必须显式写）：

```cpp
// rows [rq0, rq1) 完全属于本核 && (kk%4==0 || 分组整除) 才向量化
const bool rowOK = (kk % 4 == 0) || ((kk % 2 == 0) && ((rq0 + rq1) % 2 == 0)) || ((rq0 % 4) == 0);
if (!rowOK) { /* 逐槽 RadiusPut2，与现状同 */ }
```

### 4.7 预期（两个模型下）

| 模型 | 机制 | c6 预期 | 单格分 | 均分 |
|---|---|---|---|---|
| **L**（V→S 往返 ≈504/648） | 12→1 次 V→S：`648 − 504×(11/12) + 30 ≈ 216 cycle/查询` | `389.594 → ~130 µs` | 25.2 | **+1.28** |
| **T**（吞吐受限，写端只占 32–51） | 只删写端 5–8% | `→ ~366 µs` | 15.3 | **+0.05** |

⇒ **Family 2 的全部价值都押在 P2 上**。这就是为什么它「**设计好、不打包、等 `v1882-c6half`**」。
但注意：**它同时也是 P2 的生产版验证**——若模型 L 成立，打包后 c6 应落在 `≤ 160 µs`；若落在 `380 µs` 附近，则模型 L 被就地证伪，比 `v1882-c6half` 的探针更直接。

---

## 5. `v1841-c6bin4` 的 `prec = 0.9438` 根因诊断

### 5.1 先说被排除的：桶窗漏点（**这一类可以整类划掉**）

`v1841` 的桶号函数（`radius.cpp` L2121–L2131，标量）与 L2286–L2309（向量）：

```
v = x - xminS
v = v * invw
v = v + (-0.5f)
v = (v + 8388608.0f) - 8388608.0f      // = rint(v)
b = (int32_t)v ;  b = clamp(b, 0, NB1-1)
```

**定理（桶窗是命中集的超集）**：设 `β(x)` 为点侧桶号、`σ(x)` 为查询侧桶号，两者用**同一数值链**。则
`x1 ≤ x2 ⇒ β(x1) ≤ β(x2)`（`-xminS`、`*invw`、`rint(·-0.5)`、`Maxs`、`Mins` 全部单调非减）。
若点 `p` 是查询 `q` 的命中（`|p−q| ≤ r`），令 `a = σ(q−rr)`、`c = σ(q+rr)`（`rr = r·1.000001f ≥ r`）⇒ `a ≤ β(p) ≤ c` ⇒ **`p` 必在窗口 `[basv[a], basv[c+1])` 内** ⇒ 一个都不漏。

⇒ **`bLo`/`bHi` 的边界、`-0.5` 的半偶舍入、`rr` 的 1.000001 余量，都不可能是漏点原因。**
⇒ `prec = 0.9438` **不是**「桶窗少取了一个桶」。这一条能省掉一整类排查（也说明「加 `bLo-1, bHi+1` 保护」**不解决任何问题**，它是保险而不是修复）。

### 5.2 再排除：`best[]` 插入排序的重复命中（已被我上一轮读码证伪）

我先前怀疑「`GatherMask` 越读 `[c2, round_up64(c2))` 的 lane 会把邻桶的点当命中重复插入」。**证伪**：这些 lane 属于 `bHi+1` 桶（`x > q+rr`）⇒ 距离 `> r` ⇒ `CompareScalar` 不给命中位；越过 `tot` 之后是 `POISON = 1e30f` ⇒ `d² = inf` ⇒ 也不命中。⇒ **不成立**。

### 5.3 三条**可证**的链分歧源（这才是「折叠」的真实形态）

> 整个数值链单调 ⇒ **窗内不漏**。**只有当两条链（标量 vs 向量）对同一个 `x` 给出不同桶号时**，超集性才被破坏。
> 因为点侧用向量链、查询侧用标量链，**两条链必须逐位一致**。三条能破坏它的机制：

| 源 | 机制 | 误差签名（可用于判别） |
|---|---|---|
| **D1 magic 折叠（不对称）** | `(v+2^23)-2^23` 是**两条独立 `Adds`**。编译器若把 `-ffast-math`/`-fassociative-math` 或 bisheng 的等价改写**在一条链上**折掉，该链退化成 `trunc(v)` = `trunc(u-0.5)` = `floor(v-1)`（非整数处）。**frac ≥ 0.5 的 ~50% 的值偏 1 桶** | 元素错率 **≥10%**（丢的是窗口某一侧整桶的命中）⇒ 与 5.6% **不符** |
| **D2 FMA 收缩（不对称）** | 标量写的是 `v = v*invw; v = v + (-0.5f);` ⇒ `a*b+c` 形态 ⇒ `-O2` 默认 `-ffp-contract=fast` **可融**成 FMA（单次舍入）；向量链是 `Muls` + `Adds` 两条 op，**结构上不可能融** ⇒ 两侧差 1 ulp ⇒ 只在离桶界 1 ulp 内才翻桶 | 影响值比例 **~1e-7** ⇒ 元素错率 **≈0%** ⇒ 与 5.6% **不符** |
| **D3 常量折叠改了 clamp 门** | `if (!(f > -1.0f)) f = 0;` 与 `if (!(f < (float)(int32_t)(nb1m+1))) f = nb1m;`——若 `(int32_t)(nb1m+1)` 与向量侧 `Mins(NB1-1)` 的阈值不一致（`nb1m = NB1-1`，向量 `Mins(NB1-1)`，标量上界 `nb1m`）⇒ **恰好一致**，无分歧 | 无 |

⇒ **D1 太大、D2 太小、D3 无分歧 ⇒ 5.6% 三者都对不上。**

**那 5.6% 是什么？** 下面是我能给出的、**有代码依据**的定量映射与判别方案（不是结论，是排除法剩下的）：

若「每错一行只错 1 个元素」⇒ 错行比例 = `5.62% × k`。
- `k = 16` ⇒ **90% 的行各错 1 个元素** ⇒ 签名 = 「**系统性丢掉最后一个命中**」，即槽 `k−1` 从真命中变成 `(-1,-1)`；
- `k = 63` ⇒ 需要每行错 **3.5 个**元素 ⇒ 签名 = 「尾部 3~4 槽整片错」。

两种签名指向完全不同的机制：前者像「窗口恰好少覆盖一层」，后者像「`best[]` 插入时尾部被覆盖」。**必须用真机读数定案**（见 §5.5 判定实验）。

### 5.4 绝对安全桶号公式（不依赖 magic 折叠、不依赖 FMA 语义）

**主式**（两侧结构上逐位一致，且**结构上不存在 FMA 机会**）：

```
标量：  int32_t b = (int32_t)((x - xminS) * invw);      // v ≥ 0 ⇒ 截断 == floor
        if (!(b >= 0)) b = 0;                            // NaN / 负 都归 0
        if (b > NB1 - 1) b = NB1 - 1;
向量：  Adds(t, Ax, -xminS, al);
        Muls(t, t, invw,   al);
        Cast(bi, t, RoundMode::CAST_FLOOR, al);          // 1 条 op，精确 floor，无 magic
        Maxs/Mins 在 int32 域（或先 Cast 前用 float 比较，见下）
        CompareScalar(mkq, bi, (int32_t)b, EQ, al);      // 整数比较
```

**为什么这是「绝对安全」**：

1. **没有 magic 数** ⇒ 不存在「折叠成 `trunc(v)`」的可能（少一个 ±1 的自由度）。
2. **`(x - xminS) * invw` 里没有「乘后加」** ⇒ **FMA 无机会融合**（这正是当前公式 `v*invw + (-0.5f)` 的原罪：它就是 FMA 的形状）。⇒ 两侧**不可能是不同的舍入**。
3. **`v ≥ 0`**（`x ≥ xminS` 由 bbox 保证；`x < xminS` 时 `v < 0`，截断给 0，且被 `b>=0` 兜住）⇒ `(int32_t)v` **就是 `floor`**，不需要 magic、不需要 `rint`、不需要 `floorf`（`floorf` 是 libm 调用，在 AICore 上是表查，不可取）。
4. **`CAST_FLOOR` 的正确性**：`RoundMode` 里 `CAST_FLOOR` 就是向 −∞ 取整；`v ≥ 0` 时与截断一致 ⇒ **与标量式逐位同**。
   ⚠️ **[UNVERIFIED] V2**：`Cast<float→int32, CAST_FLOOR>` 在本仓**没跑过**（`v371` 是 `int↔float Cast` 的 RE，§0.5 第 1 条，但那说的是「那个位置有毒」，已被 `v719` 部分撤销）。预期可用；反证 = 探针包里那一行编译失败或 RE。
   **若 V2 不成立**：退化到「float 域比较」——`Maxs(t,t,0)`、`Mins(t,t,NB1-1)` 后仍用 `CompareScalar(mkq, t, (float)b, EQ, al)`（与现状同），但**两侧都改用 §5.4 的无 magic 链**，此时 `t` 是 `rint`-free 的实数、`(float)b` 是整数，`EQ` 比较要求 `t` 恰为整数才命中——**这会让点落在桶中间的都命不中** ⇒ 不可行。⇒ 所以 V2 是这一式的**硬依赖**；V2 失败则改用「**区间比较**」：`b = floor(v)` 用 `CompareScalar(mkq, t, (float)b, GE)` 再与 `LT (b+1)` 的掩码按位与——而**掩码按位与（`And`）正是本仓未验证的那一步**（用户明确要求不许用未验证的 `And`）。
   ⇒ 结论：**V2（`CAST_FLOOR`）是首选；失败则接受「±1 兜底」并用 magic 链**（见下）。

**兜底式（若 V2 失败，或编译器行为不可控）——把「±1」变成不可能漏的证明**：

```
bLo = clamp(σ(qy0 - rr) - 1, 0, NB1-1)
bHi = clamp(σ(qy0 + rr) + 1, 0, NB1-1)
```

**证明**：设点侧实现 `β`、查询侧 `σ`，二者都满足 `|f(x) − floor((x−xmin)·invw)| ≤ 1`（对 `{rint(u), trunc(u), floor, CAST_FLOOR}` 四种变体**都成立**：`rint(u) ∈ {floor(u), floor(u)+1}`，而 `floor(v) = floor(u+0.5) ∈ {floor(u), floor(u)+1}` ⇒ 差 ≤ 1 ✅）。
点 `p` 命中 `q` ⇒ `a = floor((q−rr−xmin)·invw) ≤ floor((p−xmin)·invw) =: g ≤ c = floor((q+rr−xmin)·invw)`。
则 `β(p) ∈ [g−1, g+1] ⊆ [a−1, c+1]`，而 `σ(q−rr) ≥ a−1`、`σ(q+rr) ≤ c+1` ⇒ **`β(p) ∈ [σ(q−rr)−1, σ(q+rr)+1]`** ⇒ 窗口覆盖 ✅
（`Maxs/Mins` 的 clamp 也是单调非减，且在端点把一切压进 `[0, NB1−1]` ⇒ 不会把窗内点挤出窗。）

**代价**：窗口两侧各多 1 个桶。`NB1 = 24`、窗宽 2~3 桶时 ⇒ 候选 `×2`。这就是为什么 §3 的 2D 网格**不能带兜底**（`5×5` 让 `NC` 涨 2.5×、建表涨 2.5×、`C` 涨 2.8× ⇒ 净亏，§3.5 已算过）⇒ **2D 臂用「`CAST_FLOOR` + 一次性自检」换掉兜底**，1D 臂（`v1841` 那条线）用兜底。

**一次性自检（替代兜底，把「不可能分歧」变成「测过一致」）**：
建表时取 64 个采样点 × 8 个阈值，同时用标量式与向量式算桶号，`Compare` 后 `ReduceSum` 一次 ⇒ 若不等则**整臂 fail-closed**。
成本：`64×8 = 512 lane` 的比较 + 1 次归约，**每核一次 ≈ 40 cycle** ⇒ 摊到 1082 条查询是 **0.04 cycle/查询** ✅ 免费。

### 5.5 判定实验（预登记，**不许事后改**）

| 实验 | 做法 | 判据 |
|---|---|---|
| **X1（错位签名）** | 用 c6 真机输入跑 `v1841` 的臂，逐行 diff，统计「每错行错几个元素」与「错在哪些槽」 | 全是最后一槽 ⇒ **D1/D2 类（分桶）**；尾部 3~4 槽 ⇒ **`best[]` 类**；散布 ⇒ **归属/32 B 粒度类**（hostsim 看不见） |
| **X2（链一致性）** | 在包内加一个**只统计不输出**的自检：对每个查询的 `bLo/bHi`，用向量式重算一遍，`CompareScalar` 后计数不等次数 | 不等 > 0 ⇒ **D1/D2 证实**；恒 0 ⇒ **分桶彻底排除**（把 5.6% 逼到 `best[]`/归属/粒度三选一） |
| **X3（归属粒度）** | 把输出写改成「**只由 owner 核写、且整 32 B 块写**」（即关掉 `RadiusPut2` 的 per-slot 特例），跑同一输入 | 若 diff 消失 ⇒ **`prec` 是 32 B 粒度/归属问题，与算法无关** |
| **X4（基准对照）** | 同夜重交 `v1791-small-direct-gm` 基线，与 `v1841` 逐格比 | A/B 必须同窗口（AGENTS §5 第 5 条） |

**X1 是决定性的且最便宜**（不需要发炮：用本地 hostsim + 判题机输入文件就能做，只要拿到 c6 的真输入）。**在 X1 出来之前，不许再改桶号公式**——因为 §5.1 已经证明桶窗是超集，改公式是在修一个不存在的问题。

---

## 6. 两条线的组合与优先级

```
                 ┌─ P2: v1882-c6half（已在队列，必须跑）
c6 ──────────────┤
                 ├─ 模型 L 成立 ⇒ Family 2 打包（E1~E6，40 行，零 UB 增量）⇒ c6 ~130 µs，+1.28 均分
                 │                └─ 再上 Family 1 ⇒ 两族同源（消除 V→S + 削扫描）⇒ ~110 µs
                 └─ 模型 T 成立 ⇒ Family 2 值 +0.05（不发），只走 Family 1
                                   └─ P1: Gather 单价探针（1 发）⇒ GO/NO-GO
```

| 优先级 | 动作 | 成本 | 预期 | 风险 |
|---|---|---|---|---|
| **1** | `v1882-c6half`（**已在队列，别停**） | 1 发 | 定 P2 | 低 |
| **2** | **Family 2 打包**（模型 L 时） | 40 行、1 文件 | c6 `−67%`，**+1.28 均分** | 中（32 B 对齐是唯一真风险，§4.3 三定理已覆盖） |
| **3** | **P1 探针** | 1 发（WA 也出 µs） | 定 Family 1 去留 | 低（语义故意错，但**不越界写**） |
| **4** | Family 1 全量 | 500 行、新增 4 平面 | c6 `2.5~2.9×`，**+0.89~+1.09 均分** | 高（`Select`/`CAST_FLOOR` 两个未验证 API + 建表成本） |
| **5** | `v1841` 的 X1 诊断 | 0 发（本地） | 定 5.6% 真因 | 无 |

**一句话**：**Family 2 是「几乎免费、模型相关」的保险；Family 1 是「结构性、价律相关」的大改。先打保险单，再打探针，最后上大改。**

---

## 7. 未验证项总表（每条带反证条件；打包前必须逐条清）

| ID | 未验证项 | 预期 / 依据 | 反证条件 |
|---|---|---|---|
| **V1** | 低层 `Sort32`/`MrgSort` 是否隐含 tmp | 9.0.0 签名无 tmp 形参（已逐字核）⇒ 内部自取 | 真机首次编译/运行报 tmp/UB 错 ⇒ 预留 `≥ 4×32×8 B`（§3.4 已留 45 KB 余量） |
| **V2** | `Cast<float→int32, CAST_FLOOR>` 可用 | `RoundMode` 有此枚举；`Cast(int32→int64)` 已证（v809） | 编译失败/RE ⇒ 退到 magic 链 + §5.4 兜底（1D 臂）或对 2D 臂关整臂 |
| **V3** | `Select` 带 mask 形态可用 | 官方吞吐表列 `Select` 64 elem/cycle；语义是标准 masked move | 编译失败 ⇒ 退 §2.5-B（逆置换表，+32 KB）或 C（`Div`/`Abs` 算术）；两者都失败 ⇒ `ignore=1` 形状关整臂 |
| **V4** | `Gather` 的真实单价（律 A/律 C vs 律 B） | 官方表 5 elem/cycle（律 C）；基线自校准给律 A | **P1 探针**：`c6 ≥ 340 µs` ⇒ 律 B ⇒ Family 1 NO-GO |
| **V5** | c6 是否 `ignore_same_index = 1` | 本地 fixture 写 `1`，但那是本仓自造 | 真机若 `ignore=0` ⇒ 可先跳过 V3 直接上 |
| **V6** | c6 的真实 `n` | §0.3 给 `n < 8192`；`B_q=9` 给 `(4096,4608]`；模型 L 给 `544` | 设计对 `n` 参数化（§3.3），**不写死**；`n` 变化只改 `NS` |
| **V7** | `MrgSort` 的 `MrgSortSrcList` 是否允许 3 条队列（第 4 条给空 tensor） | `validBit ∈ {3,7,15}` 就是 2/3/4 条 ⇒ 允许 | 若必须 4 条 ⇒ 第 4 条给 `elementLengths[3] = 0` 的空 run |
| **V8** | `Sub`（float）在 A2 的可用性 | 基础算术；本仓用过 `Add`/`Adds`/`Muls`/`Mul`/`Maxs`/`Mins` | 不可用 ⇒ `Muls(d2, d2, -1)` 再 `Add`（多 1 条 op） |
| **V9** | `Duplicate<int64_t>` 不支持（§0.8 第 1 条已证） | 已证 | — |
| **V10** | 输出行 `i` 平面在未命中槽必须是 `-1` | 契约（`(-1,-1)`） | 已按 §4.2 第 7–9 步保证 |
| **V11** | Family 2 复用的行缓冲槽名/偏移 | `RadiusSmallDirect` 用的就是 `RadiusGridScan` 那套行缓冲（已读码） | 打包时读 L941–L1010 布局行确认 `(kk+8)·4` 与 `(kk+8)·8` 两组存在；不在则从 `oMK` 之后空闲区切（仍属零新增平面） |
| **V12** | `v1841` 的 `Sid` 存的是 `4j` 不是 `j` | L2354 `Adds(idc, id4, 4*st, QCH)` ⇒ 是 `4j`（已读码） | §3.5 的修法 (a)：去掉 ×4、建表处补一条 `Muls(idc,idc,4)`；打包时验证 Gather 仍能取到正确字节偏移 |
| **V13** | `oSF`（`-j` 平面）用 §2.3 的倍长 `Adds` 造，`nmax` 上界 | `n ≤ 8192 < 2^24` ⇒ 精确；倍长 13 轮 `Adds<float>` | 若 `nmax` 超过 2^24（不可能，但万一）⇒ 改成分段 `Adds` 免溢出 |

---

## 8. 引用

**官方文档（一手，逐字核过）**

1. `Sort32`（CANN 9.0.0 商用）：<https://www.hiascend.com/doc_center/source/zh/canncommercial/900/API/ascendcopapi/atlasascendc_api_07_0231.html>
2. `MrgSort`（CANN 9.0.0 商用）：<https://www.hiascend.com/doc_center/source/zh/canncommercial/900/API/ascendcopapi/atlasascendc_api_07_0232.html>
3. `Sort32`（master / asc-devkit，commit `98df57ee4206`）：<https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/sort_and_merge_ISASI/Sort32.html>
4. 高层 `Sort`（A2 排布方式一、`SortConfig` 仅 950PR/950DT）：<https://asc.gitcode.com/api/SIMD-API/adv_api/sort_operations/Sort.html>
5. Kernel 类型 / `blockDim` / `ASCENDC_TPL_KERNEL_TYPE_SEL`：<https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0218.html>
6. 核数头开销 / 同地址访问冲突（master，commit `764fc683e9b2`）：<https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/core_count_kernel_type.html>

**本仓文件（行号为 raw-LF 口径）**

| 文件 | 用途 |
|---|---|
| `FACTS.md` | L4389（910B3 无 `Histogram`/`Prefix`）、L7205–L7232（官方 A2 吞吐表 §63.36.4，`Sort32`=2 elem/cycle）、L8376（「只能按距离排」——**本文 §2 证伪**）、L8378（C1/C2/C3 排布约束）、§63.51.4（`v838` 禁令）、§63.51.5（掩码 LSB-first）、§17.1（1.19 cycle/lane 归因律） |
| `build/v1875_wall_diag/REPORT.md` | 基线 `v1791-small-direct-gm`（sid `6b09740885ad43bbe08b4efc`，8/8 Pass、34.58）；c6 `389.594 µs` / `648.4 cycle/查询` / `m ≈ 43264` / `1081.6 查询每核` / `tbest 38.9` / `10.03×`；`c4 551.681`、`c5 222.454`；模型 L vs T；Plan A（§4.1/§5）；`v657-qm256` c6 `408.556`；`v1702-bd20all` c6 RE；`v1841-c6bin4` `2730.3 µs` |
| `ops/radius/v1841-c6bin4/op_kernel/radius.cpp` | L857 `GRID_MAGIC`、L2121–L2131 标量桶号、L2147 `NB1=24`、L2240–L2309 分桶、L2312–L2330 前缀、L2339–L2368 落位（含 L2364–L2366 标量刷哨兵）、L2374–L2386 物化、L2392–L2466 查询、L2427–L2455 `best[]` 插入排序 |
| `ops/radius/v1841-c6bin4/NOTES.md` | §4 整面投毒、§5.3 毒槽论证、§5.4 等价性三条、§6 门禁读数 |
| `ops/radius/v1791-small-direct-gm/op_kernel/radius.cpp` | L941–L1010 `RadiusGridScan`；L1294–L1301 `GatherMask`；L1302–L1335 `sel2` 逐命中 V→S；L1336–L1369 `segGate` 32-lane 压实；L1380–L1390 空槽标量收尾；L1890–L2061 `RadiusSmallDirect`（**Plan A 的已验证先例**，L2012–L2016 是 `d2.SetValue` 自我剔除）；L2044–L2057 `Cast` + 2×`DataCopyPad` |
| `build/v1841_c6bin4/trap_v1841.log` | 自证 3/3 + 12 个本地 `n` 用例全 OK/40-40、`Σnq == m` |
| `data/statements.md` L242–L312（raw-LF） | first-K 按扫描序、`out` int64、`(-1,-1)`、`ignore_same_index` 全局号（L279）、`r=0` 全 miss |

**价律（三条，互不相容，本文 §3.7 并列给出，不许混用）**

1. 边际律：`cost(op) ≈ 2 + lanes/64`，由 c6 基线自校准（`63 op × 10.29 = 648.4`）。
2. 归因律：`GatherMask`/`Gather` = `1.19 cycle/lane`（`FACTS.md` §17.1）。
3. 官方表：`Gather` 5 elem/cycle、`GatherMask` 32、`Select`/`Compare` 64、`Cast` 32、`Sort32`/`MrgSort` **2**（§1.4）。
4. 标量单价：UB 标量访问 **7.4** cycle、GM 标量读 **73**、`PipeBarrier<PIPE_ALL>` **1.04**（`FACTS.md` §24 / `OPLAW.md` §2）。
