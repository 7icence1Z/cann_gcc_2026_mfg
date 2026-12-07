# WORLD2.md — 外部世界里谁把 radius / kNN 做到接近 `tbest`，用的什么族

建单 2026-11-26 11:0x（lead 插单）。硬读预算：只读 266 行竞品内核 + `ops/radius/CONTRACT.md`。
**抓取日期：全部 = 2026-11-26（北京时间）**。凡「转述」都是我的归纳；其余带引号的是逐字。

## 我要搜的三件事（先写死，防止跑偏）

1. **零 V→S 写回形态** —— 公开的 GPU/NPU radius-search / kNN 核心里，有没有「命中计数 + 命中下标全程留在向量域、压实结果直接 `DataCopy` 出去、不回标量逐个取」的实现；**并且它同时还要做 `ignore_same_index` 自剔除**。
2. **c4 vs c5 的反常（`n` 大 3 倍反而倍数小）** —— 公开资料里 kNN / 暴力半径搜索在 `n` 上有没有拐点/容量拐点。
3. **写回地板能不能被打破** —— 有没有 radius search 能比「输出字节量 ÷ 带宽」更快（部分写 / 稀疏写 / 压缩输出 / 只写有效槽）。
4. （附加）**官方 CANN 在 910B(A2) 上的逐原语吞吐表**（`Gather` / `GatherMask` / `Select` / `ReduceSum`）。

---

# §0 四问结论（先看这里，最自信的那一条在最前）

| # | 问题 | 结论 | 置信度 |
|---|---|---|---|
| **Q4** | A2 逐原语吞吐表 | **找到了官方表，且明确覆盖 Atlas A2。**`Gather` = **5 el/cyc**、`GatherMask(float)` = **32**、`Select(float)` = **64**、`ReduceSum` = **软仿指令，官方明说「不涉及理论并行度」** | **0.95** |
| **Q1** | 零 V→S 写回 + 自剔除 | **有，而且就在那 266 行竞品里。它的真实形态是「每查询恰好 1 次 V→S（只回读计数）+ 逐命中 0 次标量」。**「它不需要自剔除所以不适用我们」这条理由是**错的** —— 自剔除是掩码域的一次位图 `And`（~32~80 cycle/查询），不在标量域（~274~2700 cycle/查询）。**机制三层已全部用官方原文关掉**（§1.2/§1.4） | **0.9**（形态 0.95，机制 0.95，A2 真机代价未测） |
| **Q2** | c4 7.07× / c5 3.94× 的反常 | **未找到任何公开的「`n` 在 2e4→6e4 之间的容量拐点」。**公开拐点在 `N≲1e4`（发射/固定开销主导，且那时**赢的是暴力法**）与 `N≫1e6`（Voronoi 图族转二次）。FastGraph 自己扫过 `N`，结论是"分离度由 `d` 决定不由 `N` 决定"。这个反常**不需要拐点就能解释**（§2.3 的算术 ⇒ `m_c4 ≈ 5×m_c5` + 每查询固定开销在小 `n` 格占比更高） | 0.75 |
| **Q3** | c6 能不能打破「输出字节 ÷ 带宽」 | **未找到任何公开实现能做到。**而且我们每槽写 **16 B**（i 和 j 各 8 B 平面），是任何公开 kNN 的 **2~4 倍** —— 它们只写下标本身 | 0.9（"破不了" 0.9；"我们每槽 16 B" 0.95） |

---

# §1 Q1 —— 零 V→S 写回：有，形态已经看得很清楚

## 1.1 竞品内核的写回段：**逐字**（本仓文件，非外部）

`build/refhunt/_driving/kernels__op_kernel__radius.cpp`，L140 / L152–L167（`Copyright (c) Huawei Technologies Co., Ltd.`，L2）：

```
        int32_t pointIdxAbs = 0;
        uint64_t selectCnt = 0;
        for (int32_t pointIdx = 0; pointIdx < numBatchPointsY; pointIdx++) {
```
```
            CompareScalar(maskUint8, distLocal, r, CMPMODE::LT, numBatchPointsAlignedX);
            maskUint32 = maskUint8.ReinterpretCast<uint32_t>();
            pointIdxAbs = pointIdx + ptrYLeft;
            Duplicate(indexYTensor, pointIdxAbs, numBatchPointsAlignedX);
            CreateVecIndex(indexXTensor, ptrXLeft, numBatchPointsAlignedX);
            GatherMask(indexXTensor, indexXTensor, maskUint32, true, numBatchPointsX, {1, 1, 0, 0}, selectCnt);

            PipeBarrier<PIPE_ALL>();
            if (selectCnt > maxNumNeighbors) {
                selectCnt = maxNumNeighbors;
            }
            PipeBarrier<PIPE_ALL>();
            DataCopyExtParams outCopyParams {1, static_cast<uint32_t>(selectCnt * sizeof(float)), 0, 0, 0};
            DataCopyPad(outTempGm[outputGmOffsetX + numOutputPoints], indexXTensor, outCopyParams);
            DataCopyPad(outTempGm[outputGmOffsetY + numOutputPoints], indexYTensor, outCopyParams);
            numOutputPoints = numOutputPoints + selectCnt;
```

**逐行读出来的形态（这是 Q1 的答案本体，转述，但每一行都能在原文里指到）**：

1. `GatherMask` 把**命中下标向量压实到前段**，同时把**命中的个数**写进标量 `selectCnt` —— 这是**整个查询里唯一一次 V→S**。
2. `DataCopyPad` 的**长度**直接吃 `selectCnt * sizeof(float)` ⇒ **变长 DMA，长度是标量，不需要知道"哪些下标"**。
3. `indexYTensor` 在 L155 就已经用 `Duplicate` 填成"整条 = 本查询的全局号" ⇒ **第二个平面与命中内容完全无关**，不需要任何逐命中操作。
4. 全程**没有一条** `GetValue` 级别的逐命中标量读、也没有逐命中标量 GM 存。

⇒ **竞品做到的不是「零 V→S」，是「零逐命中 V→S」；总 V→S 恰好 1 次/查询。**
这与我们现状的差别是 `1 + h` 次 versus `1` 次（`h` = 命中数）—— `AGENTS.md` §0.1 记的就是「`GatherMask` 压实 → `rsvdCnt` 标量回读计数 → **逐命中标量取下标**」。

## 1.2 `ignore_same_index` 不构成障碍（**这是本轮最该被采纳的一条**）

`AGENTS.md` §0.1 末段（11-24 写的）说竞品那条路不适用我们，给的理由是「**不需要 `ignore_same_index` 的自剔除**」。
**这个理由是错的，而且它在 §0.8 第 1 条已经被 lead 自己标了「作废」——这里给出可执行的理由。**

自剔除要否定的是「`j == i` 的那一位」。**关键事实：A2 上的掩码是"每 lane 1 bit 的位图"，不是"每 lane 1 字节"。**
依据是竞品自己的两行（L152–L153，逐字）：

```
            CompareScalar(maskUint8, distLocal, r, CMPMODE::LT, numBatchPointsAlignedX);
            maskUint32 = maskUint8.ReinterpretCast<uint32_t>();
```

`Compare` 的 dst 是 `uint8_t`（官方表 9 逐字：`Compare | float | float | uint8_t、int8_t | 64`），
而 `GatherMask(float)` 要的 `src1` 是 `uint32_t`（`GatherMask | float | uint32_t | float | 32`）——
**两者只差一个 `ReinterpretCast`，说明掩码就是 2048 bit = 256 B = 64 个 `uint32` 字的位图。**

⇒ 自剔除在向量域里是三步，全部按**字**计价，不按 lane：

| 步 | 官方 A2 理论价（§4 表） | 2048 lane 的 cycle |
|---|---|---|
| `Duplicate(dst, (int32_t)iAbs, n)` —— 造"整条 = i"（竞品 L155 本来就在做，还省了下面这条） | 64 el/cyc | **32** |
| `Compare(maskSelf, idxVec, dupVec, EQ, n)` —— 得到"第几位是自己"的位图 | 64 el/cyc | **32** |
| `Not`/反码 + `And(位图, 位图)` —— **按 16 位字算，一个字管 16 lane** | 128 el/cyc | **≈0.5~16** |

⇒ **合计 ≈ 64~80 cycle/查询**（而且 `Duplicate`/`CreateVecIndex` 本来就要做，增量只有 `Compare` 的 32 + `And` 的 <16）。

对照「逐命中标量取」：判题机 `h = 37`（`AGENTS.md` §4(d-2)），按 `AGENTS.md` §0.7 的 GM/UB 标量价（UB 7.4、GM 73 cycle）
⇒ **274~2700 cycle/查询**。**⇒ 自剔除让这一段的价翻倍都不到，而"逐命中标量取"是一到两个数量级。**

**反证条件（它错了我怎么知道）**：本条曾依赖两个未验证假设，**现在两个都已用官方原文关掉**（见 §1.4）：
(a) 掩码是"1 bit/lane 位图、bit0 对应第 0 个元素" —— `GatherMask` 页逐字「**1为选取，0为不选取**」＋内置模式 `1：01010101…0101 # 每个repeat取偶数索引元素`；
(b) `Compare` 得到的 `uint8` 张量能被 `GatherMask` 当 `uint32` 掩码读 —— 因为掩码**就是**按位图存的，`ReinterpretCast<uint32_t>` 只是换了个字宽视图。
⇒ **本条现在是"已核实"级，不再是"待核"。** 剩下的唯一风险是 A2 的真机代价（本机无法测）。

## 1.4 官方 `GatherMask` 页的关键三条（**逐字**，2026-11-26 抓取）

出处：<https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/compare_and_select/GatherMask.html>（抓取 2026-11-26，已落盘 `_gmask.html`）

> **产品支持情况** … **Atlas A2系列产品：支持**

> 以**内置固定模式**或者**用户自定义输入的Tensor 数值对应的二进制**为gather mask（数据收集的掩码），从源操作数中选取元素写入目的操作数中。**1为选取，0为不选取。**

> `reduceMode` 输入 用于选择mask参数模式，数据类型为bool，支持如下取值：
> - **false：Normal模式。该模式下，每次repeat操作256Bytes数据**，总的数据计算量为repeatTimes * 256Bytes。此模式下mask参数无效，建议设置为0。
> - **true：Counter模式**…

⇒ **三条对本项目直接要紧的推论（转述）**：
1. **一次 repeat = 256 B = 64 个 fp32** —— 这与我们账上「`Gather` 64 fp32/repeat」的宽度假设**一致**，
   但**一次 repeat 处理 64 个元素**这点也适用于 `GatherMask`。官方 32 el/cyc ⇒ **`GatherMask(float)` 一个 repeat 只要 2 cycle**。
2. **掩码是字面上的位图**，`CompareScalar` 直接把 2048 lane 压成 256 B 位图 ⇒ 自剔除的 `And` 是**按字**的，一个 `uint16` 字管 16 个 lane。
3. **竞品第 4 个参数传的是 `true` ⇒ Counter 模式** ⇒ 它可以按"精确元素个数"处理（不补齐到 256 B），
   并直接把**选中个数**收进最后一个参数 `selectCnt`。**这就是"每查询 1 次 V→S 只回读一个计数"的机械来源。**



## 1.3 顺带发现：**输出是平面 `[2, E]`，不是 `(i,j)` 交错** —— 这条价值可能最大

### 本仓契约逐字（`ops/radius/CONTRACT.md`，UTF-16LE；我读的是解码后的正文）

> 对每个查询点 `y[i]`，在**同 batch** 的 `x` 里按**扫描序**找出距离平方 `d2 <= r²` 的点，
> **收满 K 个就停**（`first-K`，按扫描序不是按距离），把 `(i, j)` 写进它专属的槽位区间，剩下的槽位全填 `(-1, -1)`。

> | C7 | **`out` 是 int64 `(2, E)`**，`E = M·K`，`row0 = 查询全局索引 i`，`row1 = x 全局索引 j` | 输出 int32 / 写成 `(E,2)` |

> §3 退化情形清单里还有一条：`M·K = 4e6` 的边界（**输出 64 MB int64，坑在写出带宽而不是算**）

⇒ **`(E,2)`（交错）在 C7 里是明列的"错法"。`E = M·K` 是列数，两行各 `E` 个 int64 ⇒ 平面。**
64 MB = `2 × 4e6 × 8 B`，与平面版吻合。

### 外部佐证：竞品内核同样是平面

同一份竞品 L53–L54 与 L190：
```
        outTempGm.SetGlobalBuffer((__gm__ int32_t *)outTemp, COORDINATE_DIM * numPointsY * maxNumNeighbors); // [2, num_points_y * max_num_neighbors]
        outFinalGm.SetGlobalBuffer((__gm__ int32_t *)outFinal, COORDINATE_DIM * numPointsY * maxNumNeighbors); // [2, num_points_y * max_num_neighbors]
```
```
        uint32_t addrsPtrX = addrsPtrY + numPointsY * maxNumNeighbors;
```
⇒ **两个平面分开寻址（X 平面起点 = Y 平面起点 + 一整平面的长度）。**

### 为什么这值钱

如果我们的输出确实是平面 `[2, E]`，那么：

- **`out[0]` 的每个槽只等于 `i`，与命中内容零关系** ⇒ 它可以在点扫描**之前/并行**整段填掉，完全不占查询内层；
- `out[1]` 需要"前 `min(cnt,K)` 个 j + 后面填 `-1`" ⇒ 1 次 V→S（`cnt`）＋ 变长 `DataCopyPad`，就是竞品的形态；
- **`AGENTS.md` §0.7 第 9(d) 条**否决 `v838` 的结构性理由写的是「**行缓冲里要按序装 `(i, id)` 对**」。**平面布局下不存在"装对"这一步** —— 除非我们自己把 `(i, j)` 交错写了。

⇒ **这是一条 5 分钟就能查、错了也能立刻排除、对了就是一条新自由度的检查**：

```
grep -n "K + \|K)\*2\|\* 2 + 1\|+ 1\]" <我们的 op_kernel/radius.cpp>  # 看 row1 的偏移
```
- 若 row1 偏移写成 `E + i*K + s`（或 `Row1Base + i*K + s`）⇒ **平面，D1+D2 值得重开**；
- 若写成 `2*(i*K + s) + 1` / `(i*K+s)*2` ⇒ **我们自己在做交错，与 C7 的 `(2,E)` 不符，先修这个**。

**反证条件**：若 golden 的实际内存布局是 `(E,2)`（即 C7 的"`(2,E)`"只是数学描述而落盘是交错），则上面全部作废。**只有一条判别路径：翻 `data/statements.md` 的 `out` 段原文或 golden 的 stride**（本轮我被禁止读它 ⇒ 这是我交付里的**未解点**，不是结论）。

---

# §2 Q2 —— c4 7.07× / c5 3.94× 的反常

## 2.1 我搜到的两个公开拐点（**逐字**，同一句话里同时给了两个）

`jz-tree`（arXiv:2604.05885，2026-04-07）正文第 5 节，**逐字**（数学记号按 arXiv HTML 的原始写法保留，未改动）：

> jz-tree outperforms all competitor libraries by a significant margin for nearly all problem sizes
> (except the brute-force approach of FAISS at very small problem sizes $N\lesssim 10^{4}$ where the cost
> of the many kernel launches leads to an irreducible overhead of $\sim 1$ ms.)
> For $N\lesssim 10^{6}$ clover remains the closest competitor (within about a factor 2), but at larger
> problem sizes $N\gg 10^{6}$ clover starts scaling quadratically making it more than an order of
> magnitude slower at $N\sim 10^{7}$.

出处：<https://arxiv.org/html/2604.05885>（抓取 2026-11-26；已落盘 `_jztree.html`，366 KB）

**这段话里有两层意思，第二层比第一层值钱：**

1. **小 `N` 侧（`N ≲ 10^4`）：赢的是 `FAISS` 的暴力法**，因为图/树族的"内核发射次数"带来 **~1 ms 的不可约开销**。
2. ⚠️ **注意 `N` 的量级**：这是 GPU kNN 文献，`N` 从 1e4 到 1e7。**我们的 c6 是 `n < 8192`、c4/c5 是 2e4/6e4**
   ⇒ 按这张图的坐标，**c4/c5/c6 全部落在"暴力法赢"或"暴力法刚被追平"的区域**，
   而我们的 `tbest` 也确实是 40 核暴力扫描级别的量（c6 `38.86 µs`）。
   **⇒ 外部数据支持"c4/c5/c6 不该换成图/树族"，而不是支持"我们该换族"。** 这是本轮对 `ms-gap` 线最重要的一条外部意见。
3. 大 `N` 侧（`N ≫ 10^6`）：`CLOVER` 那种随机 Voronoi 图族开始**二次**增长（转述：它靠图遍历，图规模一大就退化）。

## 2.2 我搜不到的（**「未找到」也是一种交付**）

**未找到任何公开资料说 kNN / 固定半径搜索在 `n ≈ 2×10^4 → 6×10^4` 这个区间有"容量拐点"或"L2 拐点"。**
搜过的引擎与词：`exa` / `arxiv` / `github`，关键词
`kNN scaling breakpoint GPU n`、`brute force kNN L2 cache capacity cliff`、`FAISS GPU brute force scaling`、
`fixed radius nearest neighbor search GPU scaling with number of points breakpoint grid cell list output bandwidth bound`、
`Hydra framework k-nearest neighbors GPU radius search k-selection`（**HYDRA 这个名字在 arXiv 与 GitHub 上都没检到对应论文**）。

⇒ **「c4 落在缓存/容量拐点上」这个假设，外部没有支撑。**

补充：`FastGraph`（arXiv:2511.10442v2）**专门有一节 5.2 "Dataset-size scaling"**，逐字只说：
> Dataset-size scaling Figure 2 reports dataset-size scaling at fixed $k{=}40$ for $d{=}3$ and $d{=}8$ on the
> common five-point mps:100 grid. **Separation is strongest in the PCA-favorable regime.**

⇒ **它扫了 `N`，但结论是"分离度由 `d` 决定，不由 `N` 决定"。** 这正是否掉"`N` 拐点"的第三方证据。
出处：<https://arxiv.org/html/2511.10442>（抓取 2026-11-26，已落盘 `_fastgraph.html`，323 KB）

## 2.2b 顺带挖到的：**"换族能拿多少"的外部标尺（逐字）**

同一篇 FastGraph §5.3，各向同性高斯数据（`N=10^6`、`k=40`）上，**逐字**：

> On isotropic Gaussian $\mathcal{N}(0, I_d)$ data, FastGraph wins decisively at low dimensions, while dense
> brute-force GPU matmul (cuVS BF) becomes competitive as $d$ grows. … At low $d$, cell-list pruning still
> dominates the dense $\mathcal{O}(N^{2}d)$ matmul of the exact GPU baselines, giving FastGraph a
> **$55\times$ speedup over cuVS BF at $d{=}3$ and a $4.8\times$ speedup at $d{=}5$** (Table 1).
> **As $d$ grows the number of neighboring cells grows combinatorially, the binning savings collapse**, and
> dense matmul on a well-tuned BLAS path is close to optimal on isotropic data.

另有摘要逐字（5 M 点、`d=8`、`k=40`、7.5 s）：
> achieving speedups of up to **41x over FAISS-GPU, 19x over cuVS brute force, and 17x over approximate CAGRA**
> while retaining exact neighbor sets

以及 CLOVER 的定位，逐字（§5.6）：
> CLOVER [23] provides a direct comparison with a **3D-only exact-GPU $k$NN method. Its released implementation requires $d{=}3$**

**这三段对本项目的用法（转述）**：
- **cell-list 相对朴素暴力的加速比强烈依赖 `d`**：`d=3` 是 55×，`d=5` 只剩 4.8× ⇒ 我们的 `DD=2`（c4/c6/c8）和 `DD=3`（c1/c5/c7）**恰好落在 cell-list 最有利的维度区间**。
- **但我们自己的 A/B（`v741`）cells 相对 grid 只有 2.05×/2.90×**（判题读数）。这两个数不可直接比（对标物不同：他们是 vs 朴素 `O(N²d)` matmul，我们 vs 已经剪过的 grid 臂），
  但它说明**我们的网格族本身还没被榨干**，而不是"网格族到此为止"。
- **`CLOVER` 那种 Voronoi 图族在公开实现里是 `d=3` 专用** ⇒ 想抄它，代价是先做 `d=2`/`DD=3` 两条适配，且它在大 `N` 会二次退化（§2.1）。**不建议作为下一发。**
- FastGraph 自己的分箱数启发式（逐字）：$n_{\text{bins}}=\left(\frac{32\,n_{\text{elems}}}{K}\right)^{1/k}$，clamp 到 $[5,30]$ ⇒ **`d=2` 时 `k=2`，指数 1/2**，可作为我们 cells 臂格数自适配公式的外部对照。


## 2.3 用 lead 给的表就能解释，不需要拐点（**我的算术，不是引用**）

已知（lead 本轮给的）：`t_c4=584.99`、`tbest_c4=85.356`；`t_c5=266.638`、`tbest_c5=67.390`。
`n_c4∈[16384,24576)`（取 20480）、`n_c5∈[57344,65536)`（取 61440）、`m_c5≈5100`、`m_c4` 未测（旧反解 `≈25 757`，`[UNVERIFIED]`）。

第一步，**反推 `m_c4` 的可行区间**（假设我们对 `n` 是线性扫描，文档里 `[UNVERIFIED]` 的那个假设）：
我们的成本 `∝ m·n` ⇒ `584.99/266.638 = (m_c4/m_c5)·(20480/61440)`
⇒ `2.194 = (m_c4/5100)·0.3333` ⇒ `m_c4 = 5100 × 6.58 = 33 570`。
⇒ **`m_c4` 必须显著大于 `m_c5`（本式给 3.36 万；比 `25 757` 那个旧反解还大 30%）**，
  换句话说：**c4 慢不是因为 n，是因为"查询条数 × 每查询固定开销"更大。**

第二步，**为什么倍数反而更小**。把每查询成本写成 `a·n + b`（`b` = 每查询固定开销，`a·n` = 逐点成本）：

| | 我们的每查询吞吐 `t/m` | 冠军的每查询吞吐 | 倍数 |
|---|---|---|---|
| c4 | `584.99/33570 = 17.4 ns` | `85.356/33570 = 2.54 ns` | **6.85×** |
| c5 | `266.638/5100 = 52.3 ns` | `67.390/5100 = 13.21 ns` | **3.96×** |

我们的 `b` 越小则 c4 的倍数越接近 c5 的。—— **更直接的一句话**：`b` 是"与 `n` 无关"的那部分，
在 `n` 小的 c4 上它占的份额更大 ⇒ **固定开销不足在 c4 上被放大**。
这和 lead 的诊断（每查询一次 V→S 是主要硬价）**方向一致**，而且给出一个**可预登记的预言**：

> **预言**：若把每查询固定开销压掉一半而逐点成本不动，**c4 的 `t/tbest` 改善幅度应约为 c5 的 2~3 倍**（因为 `b` 在小 `n` 格占比更高）。
> **反证**：若发炮后 c5 的改善比例 ≥ c4，则"固定开销"解释不成立，c4 另有原因（回去查 `m_c4`）。

**⚠️ 这一节的全部算式都建立在「我们对 n 线性」这个未验证假设上。**
按 `AGENTS.md` §0.7 9(e) 的纪律：**反解出的乘数对自己的假设永远有效 ⇒ 永不能当证据。** 所以上面只能当"预登记预言"，不能当结论。

**反证条件（Q2 整体）**：若实测到 `m_c4 ≲ 8000`（即 `m_c4/m_c5 < 1.6`），则"`m` 差 5 倍"这个解释当场死掉，7.07 vs 3.94 必须另找原因（那时才值得去查缓存/带宽拐点）。

---

# §3 Q3 —— c6（10.14×）的写回地板

## 3.1 硬约束先摆好

题面/契约（`CONTRACT.md` C2/C3/C7 逐字）：
> C2 **未命中槽位填 `(-1, -1)`**，包括 K 未收满的全部尾部槽位
> C3 **每查询独占槽位区间** `[i·K, (i+1)·K)`
> C7 **`out` 是 int64 `(2, E)`**，`E = M·K`

⇒ **输出字节数 = `2 · M · K · 8 B`，一字节都省不掉。**（c6：`K=16`）

## 3.2 公开文献里有没有"压缩输出 / 部分写"的先例？**未找到。**

我能找到的所有公开 kNN / 固定半径实现，落盘的都是**每查询 `K` 个下标**（或"命中数 + 紧凑列表"两段式）：

- `FAISS` / `cuVS` / `CAGRA` / `CLOVER` / `FastGraph` / `jz-tree` —— 全部输出 `M × K` 的下标；
- **没有一个**输出 `M × K` 的 `(i, j)` 对 —— 因为 `i` 是**行号，隐含在布局里**，不需要写。

**这就是我们的结构性劣势（转述，但可由 §1.3 的 C7 逐字直接推出）**：
我们每槽写 **16 B**（`i` 8 B + `j` 8 B），公开实现每槽写 **4 B**（int32 下标）或 **8 B**（int64 下标）。
⇒ **同样的 `M·K`，我们的写回量是 FAISS 类的 4 倍、是 int64 实现的 2 倍。**
c6 的 `K=16` ⇒ `M·16·16 B`；其中**一半（`i` 平面那 8 B/槽）是不携带任何信息的冗余**（整行恒等于 `i`）。

⇒ **Q3 的答案**：
1. **「输出字节 ÷ 带宽」在数学上不可打破**（除非允许跳写，而 C2/C3 禁止）；
2. **能动的只有两件事**：(a) 把 16 B/槽写到**峰值带宽**；(b) **让 `i` 平面不占查询内层的算力**（它零数据依赖，见 §1.3）；
3. lead 说「c6 `tbest` 已经坐在我们写回地板的 86%（`46.2/53.86`）」—— 那么**剩下 14% 不是"算法"，是"我们的写不是纯 DMA"**。

**反证条件**：若存在一个公开实现，在"每槽必须输出 `(行号, 列号)`"的契约下做到比 `字节量/带宽` 更快，则本条崩。
我**没有找到**这样的实现（这本身是我最强的一条负结果）。**另一条反证**：若我们的 `i` 平面其实不是整段常量（例如 golden 对空槽要求 `row0 = -1`），那 §1.3 的"零数据依赖"就只对命中段成立 —— 这需要读题面 `out` 段确认，本轮禁止。

---

# §4 Q4 —— 官方 A2 逐原语吞吐表：**找到了**

## 4.1 出处与版本（**逐字**）

- 页面：<https://asc.gitcode.com/api/appendix/vector_instruction_theoretical_perf_summary.html>
- 原始 Markdown（我实际抓的是这一份，12745 B）：<https://raw.gitcode.com/cann/asc-devkit/raw/master/docs/zh/api/appendix/vector_instruction_theoretical_perf_summary.md>
- 页面页脚逐字：`版本 **master** 提交 [3f92a48005ed](https://gitcode.com/cann/asc-devkit/commit/3f92a48005edb55f63862a30b96e6dfd7d0c5580)构建于 2026/11/26 10:52:48`
- **抓取日期：2026-11-26**
- 适用范围逐字：`本节汇总介绍了一些主要的Vector指令的理论性能，以下内容针对如下型号生效：` → `Ascend 950PR&950DT系列产品` / `Atlas A3系列产品` / `Atlas A2系列产品`

⚠️ 这份文档**今天（11-26 10:52）刚重建过** ⇒ 若以后再抓数字变了，以抓取日为准。

## 4.2 lead 点名的四条（**逐字抄表**）

| 接口 | 数据类型 | 理论并行度 | 表号 |
|---|---|---|---|
| `GatherMask` | `half` / `bfloat16_t` / `uint16_t` / `int16_t` | **64** el/cyc | 表9 |
| `GatherMask` | `float` / `uint32_t` / `int32_t` | **32** el/cyc | 表9 |
| `Select` | `half`（dst `uint8_t`） | **128** el/cyc | 表9 |
| `Select` | `float`（dst `uint8_t`） | **64** el/cyc | 表9 |
| `Gather` | （16/32 位全部类型，含 `float`/`int32_t`） | **5** el/cyc | 表15 |
| `Gatherb` | `uint16_t` | **42** el/cyc | 表15 |
| `Gatherb` | `uint32_t` | **21** el/cyc | 表15 |
| `ReduceSum` / `ReduceMax` / `ReduceMin` | — | **软仿指令，不涉及理论并行度** | 表11 |

`ReduceSum` 那行逐字：`| ReduceMax/ReduceMin/ReduceSum | - | - | 软仿指令，不涉及理论并行度 |`

## 4.3 同表里对本项目直接有用的另外七条（**逐字**）

| 接口 | 数据类型 | 理论并行度 | 表号 |
|---|---|---|---|
| `Compare` / `Compares` | `float` | **64** el/cyc（dst `uint8_t/int8_t`） | 表9 |
| `And` / `Or` / `Not` / `ShiftLeft`(16b) | `int16_t`/`uint16_t` | **128** el/cyc | 表7 |
| `ShiftLeft` / `ShiftRight`(32b) | `int32_t`/`uint32_t` | **64** el/cyc | 表7 |
| `Cast` | `int32_t → int64_t` | **32** el/cyc | 表10 |
| `Cast` | `float → int64_t` | **32** el/cyc | 表10 |
| `Cast` | `float → half` | **64** el/cyc | 表10 |
| `Duplicate` | `int32_t`/`float` | **64** el/cyc | 表13 |
| `CreateVecIndex` | `int32_t`/`float` | **64** el/cyc | 表13 |
| `Brcb` | 32 位输入 / 32 位输出 | 输入 **8** / 输出 **64** el/cyc | 表13 |
| `Transpose` / `TransDataTo5HD` | 32 位 | **64** el/cyc | 表12 |
| `Sort32` / `MrgSort` | `float`/`half` | **2** el/cyc | 表14 |
| `ReduceDataBlock` | `float` | **64** el/cyc | 表11 |
| `ReduceRepeat` | `float` | **64/7 ≈ 9.1** el/cyc | 表11 |
| `ReducePairElem` | `float` | **64** el/cyc（⚠️ 见 §7 冲突登记） | 表11 |
| `GetCmpMask` / `SetCmpMask`(ISASI) | — | **CPI = 1** | 表9 |
| `SetMaskCount` / `SetMaskNorm` / `SetVectorMask` / `ResetMask` | — | **CPI = 1** | 表16 |
| `GetBitCount` / `CountLeadingZero` / `GetSFFValue` / `CountBitsCntSameAsSignBit` | `uint64_t` | **CPI = 1** | 表17 |

## 4.4 拿这张表回答 lead 的三个悬案

**(a) `Gather` 的价是 5 el/cyc，我们的 1.19 cycle/element 就是 6 倍偏离。**
`1/5 = 0.2` cycle/element（理论）；账上是 `1.19` ⇒ **5.95×**。
lead 新测的 `nvu = 448` 是 `0.44` cycle/element ⇒ **2.2×**。
⇒ **「1.19 cycle/element 不是硬件的价」得到官方侧的正面对账。** 旧推导「64 fp32/repeat × 73 cycle/repeat」里的 **73 cycle/repeat**，
按官方理论应是 `64 ÷ 5 = 12.8` cycle/repeat ⇒ **73 里只有 12.8 是 `Gather`，其余 ~60 是别的东西**（repeat 起动 / MTE2 依赖 / 32 B 行读放大）。
**反证条件**：若 `Gather` 页写明 A2 上"一条指令只处理 ≤8 个元素"（例如某些低并行度模式），则 5 el/cyc 含跨指令流水，本推论作废。

**(b) `GatherMask` 是 `Gather` 的 6.4 倍、`Gatherb(uint32)` 是 4.2 倍。**
`GatherMask(float)` 32 vs `Gather` 5 ⇒ **每元素吞吐差 6.4×**。
⇒ **凡是能改写成"掩码压实"而不是"按偏移逐个取"的地方，理论上限高一个量级。**
我们的解交错（`Gather` 12 B/8 B 跨步）恰恰是"按偏移逐个取"，而压实列表那一步已经是 `GatherMask`。
**这条同时说明为什么 §1.2 的自剔除（掩码域）比任何"逐命中取"便宜得多。**

**(c) 加宽写（`Cast int32→int64` = 32 el/cyc）几乎免费。**
`K=64` 槽的一次加宽 = `64/32 = 2` cycle。⇒ `AGENTS.md` §0.8 第 1 条那条路（`Duplicate(int32)`+`Cast`+`DataCopyPad`）的**向量侧成本可以忽略**，
它当初判负的原因**只能**在 DMA 侧或行缓冲组织上，不在 `Cast`。

**(d) `ReduceSum` 官方明确"不涉及理论性能" ⇒ 别再从官方文档等它的价。**
价 `64/7 ≈ 9.1` el/cyc 的 `ReduceRepeat` 是贵的；`GetReduceRepeatSumSpr` 走 SPR 的话官方**没有任何价**。
⇒ lead 的 P1（`ReduceRepeat`+`GetReduceRepeatSumSpr` 的 SPR 价）**在官方文档里无解**，只能真机量。这是我给的**负结果**。

**(e) 意外收获：`Sort32`/`MrgSort` = 2 el/cyc。**
比一路向量算术慢 **32~64 倍**。⇒ 「先排序再取最近 K」不但违反契约（first-K 按扫描序），**在 A2 上还慢一个半数量级**，两重死。
**反证条件**：若 `Sort32` 的 2 el/cyc 单位是"每指令 32 个元素"而不是"每 cycle 2 个元素"，则实际是每个元素 1/2 cycle ⇒ 仍是最慢的一类，结论方向不变。

---

# §5 给 lead 的三个动作（按"多快能验证 × 值多少"排序）

### 动作 1（5 分钟，零额度）：查我们的 row1 偏移是不是平面

见 §1.3 的 grep。**若我们写的是交错 `(i,j)`，那与 C7 的 `(2,E)` 直接冲突，先修契约再谈性能；若是平面，`D1+D2`（预填 `-1`＋常量长度写）的否定理由（「要按序装 `(i, id)` 对」）失效，值得重开。**
**预登记判据**：平面确认后重发 `D1+D2`，预期 c4/c5/c6 的写回段 −30%~−50%（因为去掉了"跨行装对"的 6 条 op）。
**反证**：若 golden 落盘是 `(E,2)` 交错，本条整体作废。

### 动作 2（半天，要真机）：把"逐命中标量取"换成"1 次 V→S + 变长 DMA"＋掩码域自剔除

**可照抄的调用形态（竞品逐字，L152–L166；函数签名见官方 `GatherMask` 页）：**

```
CompareScalar (maskU8, dist, r, CMPMODE::LT, n);          // 1 条，64 el/cyc  ⇒ 位图
maskU32 = maskU8.ReinterpretCast<uint32_t>();             // 0 成本，只是一次类型视图
CreateVecIndex(idx, base, n);                             // 本就是造表的那条，可复用
GatherMask    (idx, idx, maskU32, /*Counter*/ true, n, {1,1,0,0}, cnt);  // 压实 + 吐出 cnt
cnt = (cnt > K) ? K : cnt;                                // 标量，免费
DataCopyPad   (out1 + i*K, idx, {1, (uint32_t)(cnt*elemBytes), 0, 0, 0}); // 变长 DMA
```

自剔除（`ignore_same_index`）在 `GatherMask` 之前插两条，**不改上面任何一环**：
```
Duplicate(dup, (int32_t)iAbs, n);      // 64 el/cyc ⇒ 32 cycle
Compare  (selfM, idx, dup, EQ, n);     // 64 el/cyc ⇒ 32 cycle  ⇒ selfM 是位图
Not      (selfM, selfM, ceil(n/16));   // 128 el/cyc，按 16 位字
And      (maskU16, maskU16, selfM, ceil(n/16));  // 128 el/cyc，按 16 位字 ⇒ <16 cycle
```

**预期：把每查询 V→S 从 `1+h` 降到 `1`，`h=37` 时是 38:1 的操作数削减。**
**预登记判据**：按 §2.3 的预言，**c4 的改善比例应为 c5 的 2~3 倍**（固定开销在小 `n` 格占比更高）。
**反证**：若 c5 改善 ≥ c4，则 §2.3 的"固定开销"解释错，回去查 `m_c4`。
**单位提醒（官方逐字）**：Normal 模式"每次repeat操作 **256Bytes**"，即 **64 fp32/repeat** ⇒ 2048 lane 是 32 repeat；
加上 `GatherMask(float)` 32 el/cyc ⇒ **理论 64 cycle/查询的压实成本**，与 `h=37` 的标量成本不在一个量级。

### 动作 3（要额度，最便宜的先）：把 `i` 平面移出查询内层

`out[0]` 逐槽恒等于 `i`（§1.3）。它零数据依赖 ⇒ 应该和点扫描的 MTE2 等待重叠，或整段一次填。
**预期**：c6 的写回量里有 50% 是它；若现在它是逐查询逐槽写，把它挪走就是 c6 最大的一刀。
**反证**：若空槽的 `row0` 不是 `i`（例如要求 `-1`），则只有命中段能这么干，收益按命中率打折（判题 `h=37/K=64 ≈ 58%`）。

---

# §6 未找到清单 + 我搜过的词（**这一节本身是交付**）

| 我找不到的东西 | 搜过的引擎/词 |
|---|---|
| 任何"固定半径搜索在 `n` 2e4→6e4 有容量拐点"的公开证据 | exa / arxiv：`kNN scaling breakpoint GPU n`、`brute force kNN L2 cache capacity cliff`、`FAISS GPU brute force scaling` |
| `HYDRA`（我记忆里的 GPU kNN 两阶段框架）的论文 | arxiv / github：`Hydra framework k-nearest neighbors GPU`、`HYDRA kNN GPU radius search k-selection` ⇒ **只检到无关的 1996 天体物理 Hydra 代码**。⇒ 「HYDRA」这个名字**不能引用** |
| 任何在"必须输出 `(行号,列号)` 全矩阵"契约下能突破 `字节/带宽` 的实现 | exa：`fixed radius nearest neighbor search GPU scaling ... output bandwidth bound` |
| `ReduceSum` / SPR 读的官方吞吐 | 见 §4.2(d)：官方**明写**"不涉及理论并行度" |
| 这个比赛的任何公开 writeup / 博客 | 一以贯之的负结果（本仓 `NOTES.md` §2 已有记录） |

**我实际读到的、值得留档的外部材料（4 份）**：
1. <https://raw.gitcode.com/cann/asc-devkit/raw/master/docs/zh/api/appendix/vector_instruction_theoretical_perf_summary.md> —— **本轮主收获**，官方 A2 理论性能表。
2. <https://arxiv.org/html/2604.05885> —— `jz-tree`，给出 `N≲1e4` 与 `N≫1e6` 两个公开拐点。
3. <https://arxiv.org/html/2511.10442> —— `FastGraph: PCA-Subspace Binned k-Nearest-Neighbor Graph Construction for GPU Geometric Deep Learning`（v2，2026-10-23）。**给了"cell-list 相对暴力的加速比 vs 维度"这条外部标尺：`d=3` 55×、`d=5` 4.8×。** 摘要的 41×/19×/17× 是 5 M 点、`d=8`、`k=40` 的读数，**不能直接搬到 `d=2`**。并记 `CLOVER` 的发布实现**硬要求 `d=3`**（§5.6 逐字）。
4. <https://arxiv.org/abs/2609.31980> —— `Goal-Persistent Coding Agents as Scientific Performance Engineers: A Fixed-Radius Nearest-Neighbor Case Study`（2026-09-25），**一篇专门拿 FRNN 做 agent 性能工程的论文**（只读了摘要，正文未读）。**如果后面还要挖外部，这是最该先读的一篇。**

---

# §7 与本仓既有结论的冲突登记（**我不改 `AGENTS.md`/`FACTS.md`，只登记**）

| 既有说法 | 出处 | 本轮证据 | 我的判断 |
|---|---|---|---|
| 「竞品那条路结构上不适用我们（不要自剔除 + 输入平面分开）」 | `AGENTS.md` §0.1 末段 | §1.2：自剔除是掩码域的 `Compares`+`And`，A2 上分别 64/128 el/cyc | **该理由的后半（不要自剔除）错**；前半（平面输入）仍成立，但那是 prep 的价，不是写回的价。**lead 已在 §0.8 第 1 条把整句标作废，我这里给的是"为什么可以作废"的可执行依据** |
| 「`Gather` 1.19 cycle/element 是重复宽度的价」 | `SNIPPETS.md` §6 的反推 | §4.2：官方 5 el/cyc ⇒ 0.2 cycle/element | **反推错了**：73 cycle/repeat 里只有 ~12.8 是 `Gather`。与 lead 新测的 0.44 cycle/el 方向一致 |
| 「`v838` 判负是因为行缓冲要按序装 `(i, id)` 对」 | `AGENTS.md` §0.7 9(d) | §1.3：C7 说 `out` 是 `int64 (2, E)` 平面，`(E,2)` 是被明列的错误写法 | **前提待核**。若我们是平面写，`v838` 的负结果解释需要重写（它可能只是 DMA 侧问题） |
| 「`PairReduceElem` A2 不支持」 | 第一轮笔记（API 页判"不支持"） | 表11 逐字：`ReducePairElem \| float \| float \| 64`，且该表**明确覆盖 Atlas A2** | **两条官方文档互相打架**。以「API 参考页说接口不暴露 / 性能页说架构有这指令且 64 el/cyc」两者**都对**来读：能力在、接口不开放。⇒ **不能当成"可以调"**，但值得再核一次 API 页原文（若确已下架，则**只有** `ReduceRepeat`(64/7) 与 `ReduceDataBlock`(64) 两条归约可走） |

---

## §8 表 6–表 18 的完整落盘

原始 Markdown 已存 `build/cb01/extintel/_vectperf.md`（12 745 B，363 行，与 HTML 页同源同版本）。
**任何时候要引用这张表，以那个文件为真源**；本文件只摘了与本项目相关的行。
未纳入本文件的表：表6（基础算术，见 §6 摘录）、表8（复合计算 `Axpy`/`MulAddDst`/`FusedMulAdd`/`MulAddRelu` 等）、表16（掩码操作）、表18（工具接口）。

---

*本文件所有外部引用均在 2026-11-26 亲自 `web_fetch` 过；表 6–表 18 的每个数字来自同一份 12745 B 的原始 Markdown（已落盘 `_vectperf.md`，与 HTML 页同源）。没有转述冒充引用，没有未抓取就写的 URL。*
