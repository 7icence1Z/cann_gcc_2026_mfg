# refmine：`mx_driving` radius 内核到底挖出了什么

> 依据：本人逐行读完 `build/refhunt/_driving/kernels__op_kernel__radius.cpp`（265 行，全文）、同目录 host/tiling/py/test 四份，
> 以及 `ops/radius/v2335-us4-fma/op_kernel/radius.cpp` 的**定点窗口**（L176–205 / L361–422 / L796–823 / L1085–1240 / L3492–3596 / L5742–5888，共约 470 行，未通读）。
> `build/refhunt/REPORT.md`、`REF_STRUCT_1128.md`、`_doc48.md` **一份都没引用**；本文每条结论都带行号 + 原码摘录，未落地的标 `[未证]`。
> **没有任何实测**：本文所有时间/倍数一律 `[模型]`，我没有 NPU、没有判题额度。

---

## 0. 一句话判决 + 这一发最值得抄的 3 个东西

**一句话**：厂商实现属于「逐查询串行（标量取 y）+ 点铺 lane 向量扫 + `CompareScalar` 掩码 + `GatherMask` 压实 + 压实结果整段向量落盘」这一族 —— **和我们完全同族**。最大的单点差异是：它把「压实后的下标向量」**直接当输出写出去**（每查询 2 次变长 `DataCopyPad`，L164–166），而我们的 ms 主臂要先把压实结果**逐命中回读成标量**再逐命中写两次（L1129/1144 + L1135–1147；`bs=1` 时写成 UB，`bs=0` 时写成 GM 标量，L801–805 / L184–185）。
`[模型]` 结论：把这个差异全部吃干，c4 也只值 **+0.10 均分**（8 % 提速口径；按报账 2.9 % 则 +0.04），**它不是 c4 的 4.4×、c6 的 5.1× 的答案**——厂商就是"同族地板"，而 `tbest` 已经在这条地板之下。

**最值得抄的 3 个（带行号）**

| # | 东西 | 行号 | 为什么值钱 / 值多少 |
|---|---|---|---|
| 1 | **压实即落盘**：`GatherMask` 把下标向量就地压实 → `DataCopyPad(blockLen = selectCnt*4)` 一次写完，全程没有逐命中 `V→S` | 厂商 L155–157、L164–166 | 直接删掉「逐命中标量回读 + 逐命中 2 次标量存」。`[模型]` 上限 = 报账 FACT 的 **39.3 cycle/查询 ≈ c4 的 2.9 %**；而我们的 **burst 支（L801–805 / L1199–1219）已在 `bs=1` 的核上把它做到了**，`bs` 的门见 L965（要求整段写入落在本核独占区间内）⇒ 可兑现部分只剩 `bs=0` 的核 |
| 2 | **`selectCnt` 先截断到 K 再写**（写长度 = 实际命中数，不是 K） | 厂商 L160–162 | 这是 `workspace=0` 契约下唯一合法的"省写"；我们已有同构（L1117 `if (nh > NB) nh = NB`），可当"此点已闭合"的对照证据 |
| 3 | **掩码原语 64 lane（256 B）对齐**：`ALIGN_NUM_64` + 注释 "CompareScalar function requires 256B alignment" | 厂商 L15、L116–117 | 给我们一个**外部**硬约束证据：掩码 lane 数必须 64 对齐（我们靠 `al` 隐式满足，但仓里没写"为什么"） |

**反而最该记住的是"绝对不能抄"的那条**：厂商的并行轴是 **batch**（L41–47），我们 c3–c6 全是**单批** ⇒ 照抄 tiling = 39 个核空转、1 个核干全部。见 §5.3 第 2 条。

---

## 1. 基线算术（四步法，`build/refmine_calc.py`）

```
score = 100 / (1 + ln(t/tbest)/ln1.5),  ln1.5 = 0.405465
```
实例（c4）：`422.002/80.106 = 5.268` → `ln = 1.6616` → `÷0.405465 = 4.098` → `+1 = 5.098` → `100÷ = 19.61`。
八格均值复算 **38.8326**（题面给的 38.84 是 µs 四舍五入差，残差 0.007 < 0.005×8）。

| 格 | 我们 µs | `tbest` | 比 | 分 | 70 分需 t ≤ | 需倍数 |
|---|---|---|---|---|---|---|
| c1 | 7.170 | 5.130 | 1.398× | 54.77 | 6.10 | 1.175× |
| c7 | 7.177 | 5.197 | 1.381× | 55.68 | 6.18 | 1.161× |
| c2 | 6.683 | 4.460 | 1.498× | 50.06 | 5.31 | 1.259× |
| c8 | 6.917 | 4.660 | 1.484× | 50.66 | 5.54 | 1.248× |
| c3 | 64.311 | 31.128 | 2.066× | 35.85 | 37.04 | 1.736× |
| c5 | 196.424 | 60.555 | 3.244× | 25.63 | 72.05 | 2.726× |
| c4 | 422.002 | 80.106 | 5.268× | 19.61 | 95.31 | **4.428×** |
| c6 | 187.501 | 31.061 | 6.037× | 18.40 | 36.96 | **5.074×** |

（70 分反解式：`1.5^(100/70−1) = 1.1898`，`score(1.19) = 69.98` ✓）

---

## 2. A1 · 算法族判定（逐条，带原码）

### A1.1 逐查询标量扫？逐查询向量扫（点铺 lane）？查询铺 lane？——**点铺 lane，查询串行**

```cpp
141:        for (int32_t pointIdx = 0; pointIdx < numBatchPointsY; pointIdx++) {   // 外层 = 逐查询（串行）
142:            y1 = -1 * pointsYLocal.GetValue(pointIdx);                          // 标量取 y（V→S 一次/查询）
143:            y2 = -1 * pointsYLocal.GetValue(numLocalPoints + pointIdx);
144:            Adds(distLocal, pointsXLocal, y1, numBatchPointsAlignedX);          // 点铺 lane：整 slab 一次 Adds
145:            Adds(tempLocal, pointsXLocal[numLocalPoints], y2, numBatchPointsAlignedX);
147:            Mul(distLocal, distLocal, distLocal, numBatchPointsAlignedX);
148:            Mul(tempLocal, tempLocal, tempLocal, numBatchPointsAlignedX);
150:            Add(distLocal, distLocal, tempLocal, numBatchPointsAlignedX);       // d2（未开方）
152:            CompareScalar(maskUint8, distLocal, r, CMPMODE::LT, numBatchPointsAlignedX);
```

- **逐查询**：L141 外循环，L142–143 用 `GetValue` **标量**读 y 的两个分量 ⇒ 查询维**没有**铺进 lane（不是 query-tile / 不是 q-vs）。
- **点铺 lane**：L144–152 每条向量算子都吃 `numBatchPointsAlignedX`（= 整批 X 点数，64 对齐）⇒ 一个查询扫一整 slab 的点。
- **不是**空间分桶/网格：全文件无格子号、无 cell/cut、无排序、无堆（`Sort32`/`MrgSort`/`Sort`/`heapsort` 一个都没有；`grep -c` = 0）。
- **不是**按 `|y|²` 排序剪枝、**不是**第 K 小堆：只有 L152 一条 `CompareScalar`，没有上界收缩、没有 `Min`/`ReduceMin`。
- **不是**按距离取最近 K：见 A1.3。

### A1.2 它怎么做到 first-K 按扫描序？

**它其实不做"槽位 first-K"，它做"压实 + 长度截断"，靠 `GatherMask` 的源序保持性拿到扫描序。**

```cpp
155:            Duplicate(indexYTensor, pointIdxAbs, numBatchPointsAlignedX);     // row0 = 查询全局号（整段复制）
156:            CreateVecIndex(indexXTensor, ptrXLeft, numBatchPointsAlignedX);   // row1 候选 = [ptrXLeft, ...) 的 arange
157:            GatherMask(indexXTensor, indexXTensor, maskUint32, true, numBatchPointsX, {1,1,0,0}, selectCnt);
...
160:            if (selectCnt > maxNumNeighbors) {
161:                selectCnt = maxNumNeighbors;                                  // ★ 写之前就把长度砍到 K
162:            }
164:            DataCopyExtParams outCopyParams {1, static_cast<uint32_t>(selectCnt * sizeof(float)), 0, 0, 0};
165:            DataCopyPad(outTempGm[outputGmOffsetX + numOutputPoints], indexXTensor, outCopyParams);
166:            DataCopyPad(outTempGm[outputGmOffsetY + numOutputPoints], indexYTensor, outCopyParams);
167:            numOutputPoints = numOutputPoints + selectCnt;                    // 全核全局紧凑游标
```

- **顺序性**：`GatherMask` 按掩码 bit 序（LSB-first = 扫描序）把命中项压到前段，所以 `[0, selectCnt)` **就是扫描序前 selectCnt 个**；截断到 K 后即"扫描序前 K 个"。这与它的 golden 完全一致：
  ```python
  # tests__torch__test_radius.py
  55:                index_x = index_x[distance < r * r][:max_num_neighbors]
  ```
- **未命中槽**：厂商**根本没有"槽"的概念**——`out` 是**全 batch 紧凑拼接流**，长度由 `actual_num_neighbors` 给出：
  ```python
  # mx_driving__ops__radius.py
  24:        return output[:, 0:actual_num_neighbors[0]]
  ```
  ⇒ 它**不做 `(-1,-1)` 填充**，也**没有定槽位输出**。这是它和赛题契约最大的语义断层。
- **跨 slab 的 first-K**：**它没有**。L124–127 一次 `DataCopyPad` 把**整个 batch** 的 X/Y 拷进 32 KB `xBuf`（L60–61），所以隐含要求 `numBatchPointsX ≤ 4096`（`numLocalPoints = 32768/2/4 = 4096`，host L76）。点数更多就**直接越界**，不是"分块续扫"。⇒ c4（n ∈ [16k,24k)）在它的形态下**根本跑不起来**。

### A1.3 它怎么处理 `k` 的选取？用了 `Sort32`/`MrgSort` 吗？

- **既不是部分选择、也不是全排序、也不是插入**：只有"压实 + 长度截断"（L157 + L160–162）。语义上等价于 first-K 前缀，但**没有比较、没有交换、没有排序网络**。
- `Sort32` / `MrgSort` / `Sort` / `GetSortLen` / `Compare`（除 `CompareScalar`）/ `Select`：**全 0 次**（`grep` 逐词核过）。
- ⚠️ **直接照抄会 WA 的一处**：L152 是 `CMPMODE::LT`（`d2 < r`），赛题契约是 `d2 <= r*r`（题面"若 d2 <= r*r"）。它的 golden 也是 `<`（test L55）。**照抄 = 边界点全丢**。

### A1.4 它一轮处理多少点 / 多少查询？UB 占多少？

| 项 | 值 | 出处 |
|---|---|---|
| 每轮点数（X slab） | **4096 点**（`numLocalPoints = bufferSizePoints/2/sizeof(float)` = 32768/2/4），且**必须 64 对齐** `numBatchPointsAlignedX = (n+64)/64*64` | host L74–76；kernel L116–117 |
| 每轮查询数 | **一整批的全部查询**（没有查询 tile、没有上限常量；外层只按 batch 循环） | kernel L81–85 |
| 每核工作集 | 该核分到的**整批** X（≤4096 点 × 2 分量）+ 逐查询串行消耗 | kernel L81–85、L104–129 |
| `NB`（点块） | **无此概念**：一次 `DataCopyPad` 拷完，不分块、无流水（`BUFFER_NUM = 1`） | L11、L121–127 |
| UB 总量 | `xBuf 32K + yBuf 32K + distBuf 16K + tempBuf 16K + maskBuf 4K + indexXBuf 16K + indexYBuf 16K + ptrX/Y 64B + numNeighbors 8B + numNeighborsCore (usedCoreNum+1)*32B` ≈ **132 KB + 1.3 KB** | L58–68 |
| 并行轴 | **按 batch 切核**：`batchPerCore = (batchSize+coreNum)/coreNum`，`blockIdx < headCoreNum ⇒ batchPerCore else Tail` | L41–47、host L61–71 |

`[未证]`：`132 KB` 是**静态 `InitBuffer` 之和**（L58–68），不是实测 UB 峰值；没有真机 footprint 读数。

---

## 3. A2 · 与我们的逐阶段对照表（ms 主臂 = `RadiusGridScan`，L818–1239）

> 进臂路径（本包）：`RadiusRunRange` L3499–3530 —— `armWorth` 门（L3500–3503）→ `RadiusQueryCells`；再 `RadiusUbDirect`（L3507）、`RadiusRunSegVec`（L3510）、`RadiusTile4Scan`（L3515）、`RadiusGridScan`（L3517/3526）、`RadiusVecGateScan`。
> c3–c6 具体落哪一臂取决于未知的 `m`（`armWorth = 0.109·n − 1400 − 128·n/m`，L3500–3501）⇒ `[未证]`。**下表按"向量扫这一层"逐阶段对，所有向量臂共用同一套阶段**。

| 阶段 | 我们（算子 + 次数） | 厂商 | 它是否根本不做 | 可省 cycle `[模型]` |
|---|---|---|---|---|
| ① 造下标表 | 预建 `ix`（lane 里存 `jj*DD*4` 字节偏移），靠它让 `GatherMask` 直接产偏移；表是结构性的 | **不做**：每查询 `CreateVecIndex(indexXTensor, ptrXLeft, n)` 现造 arange（L156），且与 `Duplicate` 一起是**整段 n lane** 的一次向量 op | 是（相对"预建表"而言） | 0 ～ 负：厂商每查询多付 2 条 n-lane op（`Duplicate`+`CreateVecIndex`）；按 128 lane/cycle、n=16384 计 ≈ **256 cycle/查询**，比我们的预建表更贵 |
| ② 点 DMA | `DataCopyPad` 点块（`NB` 2048/4096/512 分档，L822–823），每 (查询块, 点块) 一次 | 每 batch 一次，整批 ≤4096 点（L121–127） | 否，但**次数结构不同** | `[未证]`；n>4096 时它这套形态**不可用** |
| ③ 平方距离 | 5 条（D=2）/8 条（D=3）向量 op：`Adds,Mul,Adds,Mul,Add`（L1096–1100，D=3 再加 L1101–1104） | **逐条相同**：L144–150 | 否 | **0**（同族，同 op 数） |
| ④ 掩码 | `CompareScalar(..., CMPMODE::LE, al)` L1106（`LE` ✓ 合契约） | `CompareScalar(..., CMPMODE::LT, ...)` L152（**`LT` ✗ 不合契约**） | 否 | 0（还得多一条改 LE） |
| ⑤ 压实 | `GatherMask(sel, ix, mk8, true, nvu, {1,1,0,0}, selv)` L1113；分段变体 L1159 | `GatherMask(indexX, indexX, mask, true, n, {1,1,0,0}, selectCnt)` L157，**就地压自己** | 否 | 0（同一原语、同参数形态） |
| ⑥ 取下标 | **逐命中** `sel.GetValue(r)`（标量 UB 读，L1129/1144）+ 每 2 命中一次 `sel2.GetValue` 64 位打包读（L1122/1137） | **不做**：压实后的 vector 就是答案，直接当输出源 | **是** | `nh × 7.4 cycle`（UB 标量价，AGENTS §0.7 第 5 条）；sparse 判题数据下 `nh = K`，≈ **470 cycle/查询**（64×7.4）— 这是整条链里**唯一量级可观**的差 |
| ⑦ 写回 | `RadiusPut2` → `RadiusGridSink::Put`：两条 `u0.SetValue/u1.SetValue`（L801–805）；非 burst 时退化成 `RadiusPut` 两次**标量 GM 存**（L184–185）。burst 支每 `WCHUNK` 一次 `DataCopyPad(blockLen=len*8)`（L1206–1219） | 每查询 **2 次** `DataCopyPad(blockLen = selectCnt*4)`（L165–166），**int32** | 否，但**形态最省** | `bs=1`（L965 门）的核上 ≈ 0；`bs=0` 的核上 = 报账 **39.3 cycle/查询**（c4 的 2.9 %）。c3–c6 的 `bs` 占比 `[未证]`（要看 40 核的行段切分） |
| ⑧ first-K | 累计 `cntq` 到 `kk` 即 `qfl=1` 停扫（L1181），写前 `if (nh > NB) nh = NB`（L1117） | `if (selectCnt > K) selectCnt = K`（L160–162） | 否 | 0（同构） |
| ⑨ 空槽填 `(-1,-1)` | 每查询 `for (c = cntq; c < kk; ++c) RadiusPut2(..., -1, -1)`（L1189–1197）；`RadiusScanBlock` 同形（L414–419） | **完全不做**（紧凑流 + `actual_num_neighbors`） | **是** | 我们这步按 `(K−nh)` 个槽 × 2 存；`[模型]` 在 sparse(命中饱和 K) 时 = 0，在 miss 多时才是成本 |
| ⑩ 输出 dtype | `int64` 双平面（契约） | **`int32`** 双平面（host L150–152 `SetOutputDataType(..., ge::DT_INT32)`），且第二趟 `DataMoveFinal` 再搬一次（L182–228） | — | 厂商多一整趟读+写（L199–221）；我们不需要 |
| ⑪ 汇总/游标 | 无（定槽位） | `SetAtomicAdd<int32_t>` 把每核计数累进 **GM workspace**（L176–179），再靠 `addrsPtrY` 前缀和定行（L189–193） | — | **禁用**（workspace=0） |

**净结论**：①③④⑤⑧ 完全同构（我们甚至更省：`LE` 正确、无第二趟搬运）；真正差的是 ⑥⑦ 两格，而它们的判题机价格已被报账钉死为 **c4 的 2.9 %**。

---

## 4. A3 · 它能省多少（c3 / c4 / c5 / c6）

### 4.0 先给"同族地板"这条硬账（所有格子共用）

厂商整个 inner loop 的向量 op 数 = `5 (d2) + 1 (Compare) + 1 (GatherMask) + 2 (Duplicate + CreateVecIndex) = 9` 条 n-lane op。
我们 = `5 + 1 + 1 = 7` 条 n-lane op（L1096–1113），**比厂商少 2 条**。

`[模型]`（假设：128 fp32 lane/cycle、1.8 GHz、40 AIV、m=n=20000 档）：
- 厂商族每查询 ≈ `9 × 16384 / 128 = 1152 cycle` ⇒ 40 核合计 **≈ 320 µs**；我们**已有的判题机读数** **422.002 µs**（不是我测的，是台账给的那一发）⇒ 同族内我们只差 **1.32×**。
- `tbest(c4) = 80.106 µs` ⇒ 反解 `288 cycle/查询` ⇒ `288 × 128 / 16384 = 2.25 条 n-lane op`。**5 条 d2 是不可约的物理量** ⇒ **`tbest` 不可能在这条族里**，它必然靠剪枝/分桶（或我的 lane 假设错）。
- ⚠️ `m(c4)` 未测（AGENTS §0.3：「c4/c5/c6 的 m、k 仍未测」）⇒ 上式的 `m=20000` 是**假设**，`[未证]`；换 `m=40000` 则厂商族 ≈ 640 µs、我们 844 µs，结论（同族 1.3×）不变。

**这一段的用途**：它给出**反证条件** —— 若照此族重写后 c4 读数落进 **300–450 µs**，则我的模型成立、**这条路彻底死**；若读数 **< 150 µs**，则我的 lane 假设为假（硬件有更宽通道/融合），模型作废、必须重新标定。

### 4.1 c3（`D=2 ∧ fp16 ∧ K≥64`，64.311 µs，需 1.74×）

- **语义可等价套用？部分。** 厂商 `COORDINATE_DIM=2`、`GlobalTensor<float>`（L49–50）、`pointsXLocal` 直接当 fp32 向量用（L144）⇒ **没有 fp16 通路**。要套必须自己加 half→float 解压（我们有 `RadiusLoadPoint`/`RadiusHalf2Float` L47/304）。
- **first-K 扫描序**：c3 的 K≥64，**若**命中率 10–20 % 且 `n > ~400`，则每查询命中 ≫ K ⇒ **必然饱和到 K**，此时"压实+截断"在**单 slab** 内等价 ✓；但 c3 的 n 若 >4096 就必须自己加续扫（厂商 L124–127 一次拷完，不可用）。`n(c3)` 与命中率均 `[未证]`。
- `[模型]` 预期：**1.0–1.15×**（只吃 ⑥⑦ 两格；而 c3 我们已有 burst 支）⇒ 抵不上 1.74×。
- **反证条件**：改完 c3 > 55 µs ⇒ 死；或**任一位 outsum 与血统不同** ⇒ 立即停手（契约翻车）。

### 4.2 c4（`D=2 ∧ !fp16 ∧ K≥64`，422.002 µs，需 **4.428×**）

- **语义可等价？形态不可直接用。** `n ∈ [16384,24576)` 远超它 4096 点的 `xBuf`（L60、host L74–76）⇒ 要等价必须把"整批一次拷"改成"NB 分块续扫 + 跨块累计 cnt"，也就是**我们的 L818–1239 已经做的事**。逐条对：
  - 跨块 first-K：它靠 `numOutputPoints` 全局游标（L167）**不做**逐查询 K 截断的跨块语义 ⇒ 必须换成我们的 `cntq/qfl`（L1181）。
  - `ignore_same_index`：它**没有这个属性**（host L197–202 只有 `r` / `max_num_neighbors`）⇒ 必须自己加；且要按**全局号**剔除（我们 L377/403 用 `j == i0+q`）。
  - `(-1,-1)` 填充：它没有 ⇒ 必须自己加（我们 L414–419、L1189–1197）。
- `[模型]` 预期：**1.0–1.06×**（只有 ⑥⑦）⇒ 422 → 400 上下；**离 95.31 µs 差 4 倍以上**。
- **反证条件**：改完 c4 ≥ 400 µs ⇒ ⑥⑦ 的收益已被 burst 支提前吃掉，这条路死；**若 c4 < 150 µs** ⇒ 我对 lane/op 的模型错，须重标定再谈。

### 4.3 c5（`D=3 ∧ fp16 ∧ K≥64`，196.424 µs，需 2.73×）

- **语义可等价？不能直接。** `COORDINATE_DIM = 2` 是**编译期常量**（L12），且只拷两个平面（L126–127）、只算两条分量（L144–150）⇒ D=3 至少要加第三个平面 + 第 3 条 `Adds/Mul/Add`。另外它是 fp32-only。
- 更硬的一点：**并行轴**。c5 单批 ⇒ 厂商 `batchPerCore` 切法（L41–47）只会让 **1 个核**干活。c5 必须保留我们的**按查询切核**。
- `[模型]` 预期：**≈1.0×**（⑥⑦ 是唯一可搬项，且 D=3 的 d2 链它压根没有）。
- **反证条件**：c5 > 180 µs ⇒ 死。

### 4.4 c6（`D=2 ∧ !fp16 ∧ K<64`，187.501 µs，需 **5.074×**）

- **语义可等价？这是四格里最接近可用的一格**（D=2、fp32、n<8192 ⇒ 最多 2 个 slab；K<64 ⇒ 截断语义与它一致）。但 n<8192 仍 > 4096，得自己补第二 slab 的续扫与 cnt 累计。
- 注意我们 c6 有**专用旋钮**：`NB = 512`（L822–823），以及 `RadiusUbDirect`（L3507）"全点 UB 驻留"臂 —— **这正是厂商的形态**（整批驻留 + 查询流式），说明"厂商形态"我们**已经在 c6 上试过**（`v1982`）。
- `[模型]` 预期：**1.0–1.1×** ⇒ 187 → ~170；离 36.96 差 4.6 倍。
- **反证条件**：c6 ≥ 170 µs ⇒ 死；且 c6 每核工作集已贴顶（AGENTS §4(b)），任何"抬每核驻留量"的改法会**先崩在 c6**。

### 4.5 汇总：c3–c6 的"能省多少"

| 格 | 需倍数 | 厂商可搬部分（⑥⑦）`[模型]` | 缺口 |
|---|---|---|---|
| c3 | 1.736× | ~1.0–1.15× | 剩 ≈1.5× 必须来自别处 |
| c4 | 4.428× | ~1.00–1.06× | 剩 ≈4.2× |
| c5 | 2.726× | ≈1.0× | 剩 ≈2.7× |
| c6 | 5.074× | ~1.00–1.10× | 剩 ≈4.6× |

**⇒ 判定：厂商内核在 c3–c6 上的可搬部分合计 < 0.2 均分** —— ① 若乐观吃满 §0 的 8 %：c4 单格 `19.61 → 20.44`（+0.82），÷8 = **+0.10 均分**；② 若按报账 2.9 % 的真实可兑现：c4 单格 `19.61 → 19.90`（+0.29），÷8 = **+0.04 均分**。**它不能作为换族依据。它唯一的价值是：把"同族地板"这个数钉住了 —— 我们离它 1.3×，离 `tbest` 4.4×。**

---

## 5. A4 · "能不能抄"的硬结论

### 5.1 可以直接搬（照抄行号）

| 手法 | 行号 | 搬到哪里 | 风险 |
|---|---|---|---|
| `selectCnt` 写入前截断到 K | L160–162 | 我们 L1117 已有等价；**只用作对照**，不需要新代码 | 无 |
| 掩码 64 lane（256 B）对齐常量 | L15、L116–117 | 当**写死约束**记进文档/自检（我们靠 `al` 隐式满足） | 无 |
| `GatherMask(..., {1,1,0,0}, rsvdCnt)` 的就地压实形态 | L157 | 我们 L1113 已用同形态（父包注释 L340 明写"内层 = 官方 L141–L169"） | 无 |
| `Duplicate(row0, 查询号, n)` 一次造 row0 | L155 | 可替掉我们逐命中的 row0 标量存（`RadiusPut2` 的 `vi` 每命中写一次） | 收益被 burst 支吃掉；`Duplicate` 是 **n lane** 满宽，sparse 时比逐命中更贵 |

### 5.2 必须改（改了才不 WA）

| 点 | 厂商 | 契约 | 改法 |
|---|---|---|---|
| 边界比较 | L152 `CMPMODE::LT` | `d2 <= r*r`（题面） | `LE`（我们 L1106 已 `LE`） |
| 输出 dtype | host L150–152 `DT_INT32` | `int64` | `Cast(int64←int32)`（§0.8 第 1 条已证可用），然后 `DataCopyPad(blockLen = len*8)` |
| 输出布局 | 紧凑拼接 + `actual_num_neighbors`（py L24、L167） | **定槽位** `[i*K,(i+1)*K)` + `(-1,-1)` 填充 | 必须补 fill 段（我们 L1189–1197） |
| first-K 跨块 | **无**（整批 ≤4096 一次拷完，L124–127） | 任何 n | 必须换成 `NB` 分块 + `cntq` 累计 + `qfl` 停扫（我们 L818–1239） |
| `ignore_same_index` | **无此属性**（host L197–202） | 同点集时按**全局号**剔除 `j == i` | 自己加；全局号 = `nbase + sel/DD4`（我们 L1129） |
| `r = 0` | host L52 `r = r*r` ⇒ 阈值 0，`LT` 下无命中、`selectCnt=0`、**不写任何槽** | 整段 `(-1,-1)` | 靠 fill 段实现（我们的做法天然满足） |
| D=3 | `COORDINATE_DIM=2` 编译期常量（L12） | D∈{2,3} | 加第 3 平面（我们 `pointsXLocal[numLocalPoints]` 才第二平面，L126–127） |
| fp16 | 无 | fp16/bf16 用例 | 加解压（我们 L47/L304） |

### 5.3 不能用（为什么）

1. **`usrWorkspace` / `SetAtomicAdd` / 前缀和定行**（L22、L56、L70–74、L176–179、L189–193、host L78–82）
   —— host 明写 `currentWorkspace[0] = systemWorkspaceSize + usrWorkspaceSize`（L82），**非零 workspace**。红线：任何非零 = 固定 ≈1.1 ms 惩罚。**一字节都不能用。**
2. **按 batch 切核的 tiling**（L41–47、host L61–71、L100 `SetBlockDim(usedCoreNum)`）
   —— c3–c6 **全是单批** ⇒ 单批时 `usedCoreNum = batchSize = 1`、`headCoreNum = 1`（host L66–70）⇒ **1 个核干全部、39 核空转**。这是"照抄即灾难"的第一条。
3. **整批一次 `DataCopyPad`（不分块、`BUFFER_NUM=1`）**（L11、L121–127）
   —— 依赖 `numBatchPointsX ≤ 4096`；c4/c5/c6 的 n 都超过它 ⇒ 越界。**必须保留我们的 `NB` 分块。**
4. **`DataMoveFinal` 第二趟搬运**（L182–228）
   —— 我们的定槽位布局不需要，且它读 `numNeighborsCoreGm`（workspace）（L187）。纯负担。
5. **`Duplicate`/`CreateVecIndex` 每查询整段 n lane 造 row0/arange**（L155–156）
   —— 判题数据 sparse、命中饱和 K ⇒ 这 2 条满宽 op 是**纯开销**（`[模型]` n=16384 时 ≈256 cycle/查询），比我们预建表贵。**不建议搬**（且 `CreateVecIndex`+`Muls` 曾是 RE，v640）。
6. **"压实结果直接 `DataCopyPad` 到最终输出行"**（L164–166）
   —— **在我们的 `int64` 定槽位布局上直接照抄会踩 32 B 对齐红线**：目标地址 = `&out[(i*K + cnt)*8]` 的字节偏移随 `cnt` 变化，**不是 32 B 的倍数**；报账已把"`DataCopyPad` 长度够但基址非 32 B 对齐"读死（AGENTS §0.5 第 5 条），而我们自己的写回纪律明写"`q0*kk ≡ 0 (mod 4)` ⇒ 32 B"（L5961–5965）。合法形态只有两条：**(a) 先攒满整行 UB 再一次对齐 DMA（= 我们的 burst 支 L1199–1219，已实现）**，或 **(b) 行首 32 B 对齐 + 变量长度**（= v838 已判负 +8.4 µs 的形态）。⇒ **这条最诱人的"抄"其实已被我们自己的对齐律和 v838 关掉。**

---

## 6. 交付 B（可选）：不做

A 的判定是：唯一"< 60 行且可搬"的候选是 `selectCnt` 截断（L160–162）与 64 对齐常量（L15/L116–117）——**两者我们都已有**（L1117、`al`）。真正有差值的 ⑥⑦ 两格：

- 需要跨 `sk.burst` / 非 burst / 段裁剪（`a0,b0,a1,b1`）/ `ignSame` / `sqrt` 无 —— 共 4 条写回路径全部重写；
- 且**收益上限按报账只有 c4 的 2.9 %**，单发读不出来（c4 ±0.05 之外的信噪比不足，AGENTS 给的是 c1/c2/c7/c8 的重复性，ms 三格更差）；
- 且任何一位 outsum 不同即违约。

⇒ 按"**只有 A 判定某手法可搬且 < 60 行时才做**"，本发**只报不交**，不新建 `ops/radius/v2359-refx/`。

---

## 7. 未证清单 / 我明确不知道的

1. `[未证]` c3–c6 在 v2335 里**实际落哪一臂**（`armWorth` L3500–3503 依赖未知的 `m`；`RadiusQueryCells`/`RadiusUbDirect` 的入口门我没读）。A2 表按"向量扫这一层"写，逐臂差异未分离。
2. `[未证]` 硬件 **lane/cycle**（我用 128 与 64 两档都算了；128 才与我们的 422 µs 自洽）与 **`m(c4)`**（AGENTS §0.3 明写未测）⇒ §4.0 的 320 µs 是**条件式模型**，不是估算。
3. `[未证]` 厂商 UB 峰值 = 我只核了 `InitBuffer` 静态和（132 KB + 1.3 KB），无真机 footprint。
4. `[未证]` `DataCopyPad(blockLen = selectCnt*4)` 在 `selectCnt == 0` 时的行为（L164–166）：它每次查询都发，`selectCnt=0` 时长度 0 —— 厂商测试含 `r=0`（test L102 `[100,100,256,0,30]`）说明它至少"不崩"，但**不证明零长度安全**。
5. `[未证]` 厂商 `maxNumPointsPerIter` 收尾的 `numIters = numOutputPoints/maxNumPointsPerIter + 1`（L191）在 `numOutputPoints % maxNumPointsPerIter == 0` 时多跑一轮的后果（L205 长度 0 拷贝）。与我们的契约无关，仅记录"别照抄这段"。

---

## 8. 给主 agent 的一句话建议

**别把额度押在"抄 mx_driving"上**：它在 c3–c6 只能给 ≈1.0–1.1×，且它最诱人的"向量落盘"已被我们自己的 32 B 对齐律 + burst 支吃掉。
它真正贡献的两条**知识**是：① **同族地板 = 9 条 n-lane op/查询**（我们 7 条，已在地板上）；② `tbest(c4) = 80 µs` 若成立，**在 5 条 d2 不可约的前提下只能靠剪枝/分桶** —— 这条把"换族"从口号变成了**数值上必须**的结论。
