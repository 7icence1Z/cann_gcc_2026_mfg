# RADCODE —— 四份 AscendC `radius` 实现：搬用手册（或"为什么搬不过来"）

**血统与口径**
- 素材 = 本仓本地 `build/opscomp/`，**没有 clone、没有抓网页**。四份源码：
  `kuaa-gnn/csrc/npu/**`（下称 **K-CSR**）、`kuaa-gnn/aot/radius/**`（**K-AOT**）、
  `gcw-gnn/csrc/npu/**`（**G-TIER**）、`ty-gnn/csrc/npu/**`（**T-SIMT**）。
- 逐字原文另存：`build/radcode/quotes/kuaa-csr.md`、`kuaa-aot.md`、`gcw-tier.md`、`ty-simt.md`。
  本文里凡是行号（`Lxx`）都指那四份原始文件；凡是"我们"的行号都指 `ops/radius/v940-c2vec/`。
- 四份的目标硬件都是 **Ascend 950PR / arch dav-3510 / CANN 9.1.0-beta.3**（T-SIMT L22 明写、
  K-CSR kernel L48-49 明写"950PR, CANN 9.1.0-beta.3"）；我们的判题机是 **910B2（Atlas A2，真机 40 AIV）**。
- **一句话结论（先给结论，后面全是账）**：**四份里没有一条能直接搬进我们的内核。**
  它们的共同结构（一查询一 SIMT 线程、索引用 GM）在我们的提交面上**一半语义错、一半物理不可实现**；
  唯一可搬的是**四条防 WA 的语义护栏**和**一条对 `q-vs` 线的外部证据**。§6 的动作清单里 6 条有 4 条是"别做"。

---

## §0 四句话：四份各自是什么算法族（先落盘再精读）

| 代号 | 文件 | 一句话算法族 |
|---|---|---|
| **K-CSR** | `build/opscomp/kuaa-gnn/csrc/npu/kernel/radius/radius_kernel.cpp` | **SIMT 一查询一线程 + 均匀网格 cell（边长 = `max(r,1e-9)`）+ 稠密 CSR 偏移表 + `3^3` 邻域 + 逐 cell AABB 早拒 + 升序数组 top-K（K≤64 固定栈数组，cell 内按原始下标升序早断）**，索引由 host 用 torch 在 device 上建（`sort`/`bincount`/`cumsum`）。 |
| **K-AOT** | `build/opscomp/kuaa-gnn/aot/radius/op_kernel/radius.cpp` | **标量全量扫，只 `block 0` 干活**：纯功能参考实现（47 行），`GetBlockIdx() != 0` 直接 return，固定槽 + `-1` 填充。 |
| **G-TIER** | `build/opscomp/gcw-gnn/csrc/npu/kernel/radius/radius_kernel.cpp` | **SIMT 双 tier**：Tier1 暴力全扫；Tier2 均匀网格（`invCellSize = 1/r` ⇒ cell 边长 r）+ `[-1,0,1]^d` 三进制邻域枚举 + `keySorted` 有序键数组（空 cell 用 `start<0` 哨兵）+ **两套截断语义并存**（确定性截断 / 蓄水池随机采样）。 |
| **T-SIMT** | `build/opscomp/ty-gnn/csrc/npu/kernel/radius/radius_kernel_simt.cpp` | **纯 SIMT 暴力全扫，无任何索引**：512 线程/核，一查询一线程，`d2 <= r2`、x 升序、收满 K 即 `break`、未满槽全填 `-1`、输出按 `effMaxNum = (K+3)/4*4` 补齐。**契约与我们最接近的一份。** |

### §0 逐字判族依据

K-CSR `radius_kernel.cpp` L36-37、L147-166、L188-191：
```
__simt_vf__ __aicore__ LAUNCH_BOUND(1024) void RadiusKernelSimt(
```
```
            // ORDER-CORRECT + FAST (sorted-array top-K with ascending break):
            // like the max-heap, keep the K smallest in-radius x-indices in a
            // SORTED ASCENDING ARRAY instead of a heap. ...
            const int8_t kOffX[27] = {0, -1, 1, 0, 0, 0, 0, -1, -1, 1, 1,
```
```
                int64_t cellId = (probeX * dim1 + probeY) * dim2 + probeZ;
                int64_t key = batchKey + cellId;
                int64_t start = cell_offsets[key];
                int64_t end = cell_offsets[key + 1];
```
K-CSR host `radius.cpp` L93、L113：
```
    const float cell_size = std::max(static_cast<float>(r), 1e-9f);
```
```
    const int64_t kMaxDenseCells = 4 * 1024 * 1024;  // ~32MB cell_starts
```

K-AOT `op_kernel/radius.cpp` L24-27：
```
    // Only block 0 computes; all other blocks are no-ops. This is correct for
    // the AscendOpTest wrapper (functional evidence); real performance is
    // measured with the ops-gnn production kernel.
    if (GetBlockIdx() != 0) { return; }
```

G-TIER `radius_kernel.cpp` L19-24：
```
// 搜索核（SIMT）：
// 线程映射：每查询点一线程，i = blockIdx * threadNum + threadIdx；
// - Tier1 暴力（useGrid=0）：遍历 i 所在 batch（ptrX[b]..ptrX[b+1]）内全部 x 点；
// - Tier2 网格（useGrid=1）：仅遍历查询点所在 cell 及相邻 3^gridDim 个 cell 内的候选 x 点。
// 命中数 ≤ maxK 时按扫描序写入候选槽位；useReservoir=1 时超限走蓄水池随机采样。
```
G-TIER `radius_tiling.h` L29：
```
    float    invCellSize;      // 1/r（cell 边长 = r）
```

T-SIMT `radius_kernel_simt.cpp` L24-30、L88、L92-100：
```
// function (VF) of `kSimtThreadsPerCore` threads. Each SIMT thread owns one
// query point y[q]; it reads x / y directly from GM through the SIMT DCache,
// computes the Euclidean distance in registers, collects up to
// max_num_neighbors neighbors in ascending x-index order (early exit), and
// writes fixed output slots (identical layout to the scalar kernel so the
// host-side compress path is unchanged).
```
```
            if (d2 <= r2) {
```
```
                if (count == maxNumNeighbors) {
                    break;
                }
            }
        }
        for (uint32_t c = count; c < effMaxNum; c++) {
            out[base + c] = (int64_t)-1;
            out[row1 + base + c] = (int64_t)-1;
        }
```

> ⚠️ **写 §0 时就发现的一个陷阱，先记在这里**：三份网格实现都按 **cell 枚举顺序**访问候选点
> （K-CSR 是 `cell-主序 + cell 内升序`，G-TIER 是 `cellOffsets` 顺序），**只有在 cell 内按下标升序
> 且"收满即 break"两者同时成立时才与 CPU 参考序等价**（K-CSR L196-198 的 break 正是靠这个）。
> 任何"照抄邻域枚举 + 换个截断方式"的移植都会立刻破坏我们题面的 `扫描序 first-K`。

---

## §1 逐份九项

### §1.1 K-CSR（kuaa csrc）

1. **cell/hash 参数**：`cell_size = max(r, 1e-9)`（host L93）；`dims[d] = floor((max_d-min_d)/cell_size)+1`（L96-100）；
   每维上限 `2^20`、总数上限 `2^31`、稠密表上限 `4*1024*1024` cells ≈ 32 MB（L103/L110/L113）；
   邻域严格 `3^3`（`kOffX/Y/Z[27]`，**自身排第一位**）；越界 cell 的 probe 用 `continue` 跳过（不是钳位）；
   每 cell 溢出：**不存在**（CSR + 单查询线程 + `top[64]` 私有栈数组）。
2. **tiling**：**不是 CANN 算子**，是 `torch` 扩展（host 是 `torch::Tensor` 代码，735 行）⇒
   **没有 `ASCENDC_TPL_ARGS_DECL`、没有 `GetWorkspaceSizes`、没有 tiling key（轴数 = 0）**。
   并行度只在 launch 处定：`coreNum = GetCoreNumAiv()`、`Dim3{1024}`；
   每核查询数 = `queriesPerBlock = ceil(m/blockNum)`（**连续区间**，而非 grid-stride，见 §1.1-9 的注释）。
3. **UB 布局**：**没有 UB**。全文零 `TBuf`/`TPipe`/`Que`/`LocalTensor` —— SIMT 线程直访 GM（DCache）。
   中间数据全在 **GM**（torch 分配）：`counts[m]`、`out_row0/out_row1[m*K]`（各 `64K*32*8 = 16 MB`）、
   `reordered_x[n*D]`、`reordered_orig_idx[n]`、`cell_offsets[cells+1]`。距 188 KB：**超出三个数量级**。
4. **first-K/早停**：升序插入数组 top[64]，`if (topLen >= maxNeighbors && idx >= topMax) break;`（L196-198）——
   **正确**（cell 内按原始下标升序 ⇒ 剩下的只会更大），但**K ≤ 64 是硬闸**（host L75：`max_num_neighbors > 64` 直接退回暴力）。
   写回只写 `topLen` 个（L238-241），其余交给 host 按 `counts` 压实。
5. **V→S**：无。`Brcb`/stride-0/`Reduce` RA 一个都没用 —— 每线程的计数、槽位都在寄存器/私有栈里。
6. **SIMT**：`__simt_vf__ __aicore__ LAUNCH_BOUND(1024)`（L37）+ `VF_CALL<RadiusKernelSimt>(Dim3{1024}, ...)`（L275-278）；
   `GetBlockIdx/GetThreadIdx/GetThreadNum/GetBlockNum`（L77-81）；
   线程→查询：`q = qStart + threadIdx; q < qEnd; q += threadNum`（块内连续区间 + 块内跨步）；
   线程→点：`p` 从 `start` 到 `end`，**一线程串行扫一个点**。tiling 结构体经 GM 传入（L46-54 注释：按值聚合不可靠）。
7. **m 分块**：`queriesPerBlock = ceil(m/blockNum)`，块内 `threadNum=1024` 跨步（L87-92）。
8. **实测**：`docs/radius_验收说明.md`（950PR、官方 mean 口径 warmup20/iters100、含 Python host）：
   fp32 `8K/0.8 = 2644 µs`、`16K/0.5 = 3228`、`32K/0.3 = 5125`、`64K/0.2 = 7959`、`64K/0.3 = 9481`；
   fp16 `2941 / 3427 / 5251 / 8636 / 10424`。内部注释带一个数：**"4226 µs kernel with 56 blocks where only 8 did work"**（L70-74）。
9. **写下来的坑**（全部是他们自己写在注释里、可省我们一轮实验的）：
   - grid-stride 只用到前 `m/threadNum` 个块 ⇒ 8/56 核干活（L70-76）；
   - **聚合拷贝初始化被 bisheng SIMT 编译器拒绝**：`const RadiusTilingData t = *reinterpret_cast<__gm__…*>` ⇒
     `no matching constructor`，必须逐字段赋值（L51-54）；
   - 结构体**不能**按值过 `VF_CALL`，只能走 GM（L46-49）；
   - host 侧 CPU 建索引有三次性能灾难：`to(double)` ≈ 1 ms@8K（L83-85）、标量 fill 循环 ≈ 1 ms@8K（L135-136）、
     **cgroup CFS 限流把整进程冻结 ≈ 78 ms**（L338-346）；device 侧 `bincount+cumsum` 0.07 ms vs CPU 0.86 ms（L304-307）；
   - D2H 16 MB ≈ 2 ms + CPU `masked_select` ≈ 5 ms@64K ⇒ 改成 device 压实（L677-686）。

### §1.2 K-AOT（kuaa aot）

1. **cell/hash**：无。纯全量扫。
2. **tiling**：**四份里唯一真正的 CANN `TilingFunc`**，也是唯一**轴数 = 0**但仍合规的：
   `core_num = 24; if (m < core_num) core_num = m>0?m:1; context->SetBlockDim(core_num);`（host L39-43）；
   `size_t* ws = context->GetWorkspaceSizes(1); ws[0] = 0;`（L45-46）。`AddConfig("ascend950")`（L104）。
   每核查询数：`m/core_num`（`core_num ≤ 24` 且 `≤ m`）。
3. **UB 布局**：**0 B**。kernel 里没有任何 `TBuf`，`x/y` 直接从 GM 标量读。
4. **first-K**：`for (i=0; i<n && kept<k; ++i)` + `if (dist2 >= r2) continue;`（**严格 `<`，与我们相反**），
   然后 `for (p=kept; p<k; ++p)` 两行都填 `-1`（**与我们 `(-1,-1)` 一致**）。
5. **V→S**：无（纯标量）。
6. **SIMT**：无。
7. **m 分块**：不分块（单 query 循环），但**只有 block 0 真的算**（L27），所以是"1 核 × m 条查询串行"。
8. **实测**：**没有**。而且 L24-26 明写"性能由 ops-gnn 生产内核测"，**这份不是性能实现**。
9. **坑**：`// NB: do NOT multiply all dims (that yields numel and overruns x/y)`（host L20-21）；
   `// we observed corrupts q>=4 writes when blockDim > m`（host L35-38）；
   `r` 与 `max_num_neighbors` 由 **kernel 从 GM 输入直接读**，tiling 只带形状（L29-31）。

### §1.3 G-TIER（gcw csrc）

1. **cell/hash 参数**：cell 边长 = `r`（tiling `invCellSize = 1/r`，L29）；`nc = floor((mx-mn)/r) + 2`（host L68，
   注释 "+2 安全余量容忍浮点舍入"）；`nc > 2048` 或缺省 `n < 4096` 或 `totalCells > 2^20` 或 `dim > 3` 就**不进网格**（host L44-51、L72）；
   邻域 `3^gridDim`（`gridDim = min(F,3)`）用**三进制进位**枚举，越界 probe `continue`；
   查询点→cell 用 **`rel>=0 ? trunc : trunc(rel-1)`**（向 -∞ 取整）再钳位（L73-85）；
   空 cell 用 **`start < 0` 哨兵**（L112-114），cell 内遍历条件是 `keySorted[j] == globalCell`（L116，**不是** `offsets[cell+1]`）。
2. **tiling**：不是 CANN 算子（torch `PrivateUse1` 扩展）⇒ 轴数 = 0、无 `ASCENDC_TPL`、无 `GetWorkspaceSizes`。
   `coreNum = min(GetCoreNumAiv(), numY)`（L289-300）、`Dim3` 由 `RADIUS_THREADS_PER_BLOCK = 1024`（L18）。
   每核查询数：`1024`（线程数），**且没有 grid-stride**（见 §1.3-9）。
3. **UB 布局**：**0 B**，同 K-CSR（SIMT 直访 GM）。中间件在 GM：`candCol[numY*maxK]`、`counts`、`keySorted[n]`、
   `perm[n]`、`cellOffsets[totalCells+1]`，外加**两个独立 SIMT 核**（`RadiusCellOffsetKernel` 建偏移、`LaunchRadiusCompactKernel` 压缩）。
4. **first-K**：**两套语义并存**，由 `useReservoir` 选：
   `useReservoir=0` ⇒ "确定性截断：命中数达上限即停止扫描"（L149-156，`done=true`）；
   `useReservoir=1` ⇒ 蓄水池（SplitMix32 两次抽取，L125-148），**这正是我们题面明文禁止的那条**。
   比较是 **`dist2 < r2`（严格小于，L124）** ⇒ 边界点会漏。
5. **V→S**：无。
6. **SIMT**：`i = blockIdx*threadNum + threadIdx`（L35-38），**一轮到底、无跨步循环**（L38-40 `if (i>=m) return;`）。
7. **m 分块**：无（见下）。
8. **实测**：**没有任何实测数字**。`docs/zh/radius.md` L112-122 整张表是 `TBD`，`test/test_radius_perf.py` 只有 A100 标杆骨架。
9. **坑（我判为功能性缺陷，不是性能问题）**：线程映射是**单轮**的，
   一轮能覆盖的查询数 = `blockNum × 1024`；950PR 上 `GetCoreNumAiv()` 若为 56 ⇒ 上限 57344 < 判题 `m`（64K 档）。
   **超出部分的查询永远不会被任何线程处理。** K-CSR 的 L70-76 恰好把这件事当成必修坑写下来了，G-TIER 没改。
   ⇒ 它的 64K 档读数（如果哪天补上）不能信。

### §1.4 T-SIMT（ty csrc，契约最接近）

1. **cell/hash**：**完全没有索引**。纯全量扫。
2. **tiling**：不是 CANN 算子（torch 扩展）；`RadiusTilingData{xSize,ySize,itemLength,max_num_neighbors,effMaxNum,ignore_same_index,ptrXLen,ptrYLen,float r}`；
   `coreNum = GetCoreNumAiv()`，`Dim3(kSimtThreadsPerCore=512)`（L36、L178）；
   每核查询数：`q = coreId*threadNum + threadIdx; q < ySize; q += coreNum*threadNum`（**有** grid-stride，L45-46）。
3. **UB 布局**：**0 B**。但有一条与我们直接相关的容量约束：host L30 `kMaxItemLength = 256`
   （"the kernel caches y in a fixed-size register array"）⇒ **D > 256 直接不接**。
4. **first-K**：x 升序、`d2 <= r2`（**与我们一致**）、`count == maxNumNeighbors` 即 `break`（L92-94）、
   未满槽 `for (c=count; c<effMaxNum; c++)` 两行填 `-1`（L97-100）、**空 batch 段先写满 `-1` 再 `continue`**（L128-137）。
   这是我们四份里唯一能逐条对上的契约实现。
5. **V→S**：无。
6. **SIMT**：见上；`itemLength == 3` 走**寄存器缓存 y0/y1/y2 的快路**（L74-76），其余走通用循环（L147-150，"correctness only"）。
7. **m 分块**：grid-stride（L45-46）。
8. **实测**（`Radius算子README.md` L97-110，950PR，`torch.rand(N,3)` uniform、`x==y` 自搜索、`max_num_neighbors=32`）：
   fp32 `0.673 / 0.588 / 1.103 / 2.874 / 1.241 ms`（对应 8K/0.8、16K/0.5、32K/0.3、64K/0.2、64K/0.3）；
   fp16 `0.572 / 0.609 / 1.263 / 3.014 / 1.281 ms`。自报"A100 标杆的 0.045~0.318×"。
9. **坑**：`effMaxNum` 补齐到 4 的倍数（host L59-64，注释 "32 bytes … 32-byte aligned and DMA-safe (cache line rule)"）；
   host 侧压缩用 `ne(-1)` + `nonzero` + `index_select`（L113-117）。

---

## §2 逐字片段（每条都带文件 + 行号）

全部原文已落盘 `build/radcode/quotes/*.md`，此处只挂指针，避免重复：

| 主题 | 文件 | 位置 | 内容一句 |
|---|---|---|---|
| 建表（点→cell、排序键、CSR 偏移） | `quotes/kuaa-csr.md` | Q2 | `key = (batch*cellcount+cell)*n + original_index` 后 `torch::sort`；`bincount+cumsum` 造 `cell_offsets` |
| cell 参数（`h`、`dims`、四条容量闸） | `quotes/kuaa-csr.md` | Q2 | `cell_size = max(r,1e-9)`；`dims = floor(span/cell)+1`；`4M cells ≈ 32MB` 上限 |
| 27 邻域 + AABB 早拒 + CSR 取范围 | `quotes/kuaa-csr.md` | Q3 | `kOffX/Y/Z[27]`；`bd2 > r2 ⇒ continue`；`start=offsets[key]; end=offsets[key+1]` |
| 升序数组 top-K + 升序 break + 写回 | `quotes/kuaa-csr.md` | Q4 | `top[64]`；`if (topLen>=K && idx>=topMax) break;` |
| `3^d` 三进制邻域 + 空 cell 哨兵 | `quotes/gcw-tier.md` | Q3 | `delta = (remain%3)-1`；`keyDelta += delta*stride`；`start<0 ⇒ continue` |
| 两种截断语义并存的逐字证据 | `quotes/gcw-tier.md` | Q4 | `useReservoir` 0/1 两分支全文 |
| 契约最接近的扫描体（`<=` / break / `-1` 填充） | `quotes/ty-simt.md` | Q2/Q4 | 逐字 20 行 |
| 32 B 槽宽对齐 | `quotes/ty-simt.md` | Q5 | `effMaxNum = (maxNum+3)/4*4` |
| SIMT 编译器坑（聚合初始化、结构体过 VF_CALL） | `quotes/kuaa-csr.md` | Q5 | 逐字 |
| 唯一真 CANN tiling（`SetBlockDim` + `ws=0`） | `quotes/kuaa-aot.md` | 全文 | 逐字 |

---

## §3 tiling 横向对照

| 人 | 轴数（`ASCENDC_TPL` 轴） | 轴 | blockDim 公式 | workspace | 特化判据 | 每核查询数 |
|---|---|---|---|---|---|---|
| **K-CSR** | **0**（不是 CANN 算子，host 是 torch 扩展） | — | `coreNum = GetCoreNumAiv()`；`Dim3{1024}` | 无 `GetWorkspaceSizes`；中间件想要 **~32 MB GM** | host 侧闸：`feature_dim != 3 ∨ n<8 ∨ m<8 ∨ K>64` ⇒ 退回暴力 | `ceil(m/blockNum)` 连续区间，块内 `q += 1024` |
| **K-AOT** | **0**（真 CANN，但无模板轴） | — | `core_num = 24`，且 `min(core_num, m)`；`SetBlockDim(core_num)` | **`ws[0] = 0`（唯一合规的一份）** | 无（`AddConfig("ascend950")` 只声明平台） | `m/core_num`，**但只有 block 0 算 ⇒ 实际 = m** |
| **G-TIER** | **0** | — | `coreNum = min(GetCoreNumAiv(), numY)`；`Dim3` 隐式 1024 | 无；GM：`candCol[m*K] + counts + keySorted[n] + perm[n] + cellOffsets[cells+1]` | `dim>3 ∨ n<4096 ∨ totalCells>2^20 ∨ nc>2048` ⇒ Tier1 | `1024` 线程/核，**单轮无跨步**（缺陷，§1.3-9） |
| **T-SIMT** | **0** | — | `coreNum = GetCoreNumAiv()`；`Dim3(512)` | 无；GM：`out[2*m*effMaxNum]` | `itemLength==3` 走快路；`itemLength>256` 拒绝 | grid-stride `q += coreNum*512` |

**这张表的结论**：
1. **四份的轴数都是 0。** 我们手上的 `tiling_key_radius.h`（`ASCENDC_TPL_ARGS_DECL`/`ASCENDC_TPL_SEL`）在这里**没有对照物**——
   关于"多轴特化怎么写"这份素材**一个字都提供不了**（唯一沾边的是 K-AOT：`AddConfig("ascend950")`）。
2. **`workspace` 三比一。** 只有 K-AOT（功能参考，不算性能）是 `ws=0`；三份性能实现全部要 GM scratch，
   其中 K-CSR 要到 **~32 MB 量级**。我们的红线是 `ws[0]=0` 且非零 workspace 有**固定 ≈1.1 ms 罚**（`v1691-wsprobe2`）
   ⇒ **三份性能实现全部在我们的提交面上非法**。这一条比任何"它们更慢"的论证都硬。
3. **`blockDim` 公式没有一条能抄**：我们的 `blockDim = min(AIV, m)` 再被 `wide_axis` 钳到 20/40，
   是「核启动税 vs 单核工作量」的计价交点；它们用的是 SIMT 线程数（1024/512）×核数，**计价维度不同**。

---

## §4 UB 布局纵向表（含"离我们 c6 4096-float 天花板有多远"）

| 人 | TBuf/TPipe/Que 数 | UB 字节数（合计） | 离 188 KB | 与 c6 的 `4096 float/核` 天花板的关系 |
|---|---|---|---|---|
| K-CSR | **0** | **0 B** | — | 完全无关：它没有 UB 概念 |
| K-AOT | **0** | **0 B** | — | 同上 |
| G-TIER | **0** | **0 B** | — | 同上 |
| T-SIMT | **0** | **0 B** | — | 同上 |

**诚实回答题面那一问**：**四份里没有一份有 UB 布局**，所以"每个 TBuf 多少字节、合计多少、离 188 KB 多远"
在这份素材上是**空集**，不是我没读到。它们把"中间数据"全部放 GM（torch 分配的 `workspace`），
用 SIMT 线程的 DCache 去访问 —— 这正是它们能"整点建表"的原因，也正是我们不能照抄的原因。

**但"离 188 KB 多远"这个问题可以换算成它们真正需要的容量**，这才是对我们的有用形式：

| 需要一个"点侧 cell 索引"的量 | 公式 | c4（`n∈[16384,24576)`） | c5（`n∈[57344,65536)`） | c6（`n<8192`） |
|---|---|---|---|---|
| 稠密 `cell_offsets`（K-CSR 式，8 B/cell），`h=r` 均匀数据下 `cells ≈ n` | `8n` | **131–197 KB** | **459–525 KB** ❌ | **≤66 KB** ✅ |
| 同上换 4 B 偏移 | `4n` | 66–98 KB ✅ | 229–262 KB ❌ | ≤33 KB ✅ |
| 再叠一张 4 B 重排下标表（`perm[n]`） | `4n` | +66–98 KB ⇒ **合计 132–197 KB ⚠️ 贴顶** | ❌ | ≤66 KB ✅ |
| G-TIER 的 `keySorted[n] + perm[n]`（8 B + 8 B） | `16n` | 262–393 KB ❌ | ❌ | ≤131 KB ⚠️ |

⇒ **c5 在任何"整点建表"方案下都放不进 188 KB**（除非把 `h` 放大到 `2r` 以上，而那样邻域 cell 数从 27 涨到 125，
每查询的 cell 循环开销反过来吃掉收益）。**c4 贴顶、c6 宽松** —— 与我们自己 §0.2/§0.3 的容量账一致，
但它们四份里**一个都没有**在 UB 上做这件事（所以它们没有这个约束，也就没有可搬的实现）。

**另一个必须换算的量：候选数**（这才是网格族真正的账）
- `h = r` 时，`3³ = 27` 个 cell 覆盖的立方体体积 = `(3r)³ = 27r³`，而球只有 `4.19r³` ⇒ **过扫 6.4×**；
- `h = r/2` 时过扫降到 `(2.5r)³/4.19r³ = 3.7×`，但 cell 数 ×8、每查询 cell 循环 125 次；
- 我们判题密度 10–20%（`AGENTS.md` §0.0），`K=64` ⇒ 前缀扫描收到 64 个命中只需扫 `64/0.10~0.20 = 320~640` 个点；
  而 `h=r` 的网格要**枚举 0.1~0.2×n = 1600~13000 个候选**（c5 乃至 1.3 万）。
- 乘以价 `0.156 cycle/lane`：前缀 ≈ 50–100 cycle vs 网格 250–2000 cycle ⇒ **网格族在我们的密度下必输 2.5–20×**。

---

## §5 契约差异清单（每条都判"搬过来会不会语义错"）

我们的契约（`ops/radius/CONTRACT.md` + 题面 L242–L312）：x **升序扫描序 first-K**、`dist² <= r²`、
未填槽 `(-1,-1)`、`out` int64、`workspace[0]=0`、`ignore_same_index` 只在**同一点集**时剔除、禁跨 batch、空 batch `ptr` 相邻相等。

| # | 差异 | 逐字依据 | **这个差异会不会让搬过来的东西语义错？** |
|---|---|---|---|
| D1 | **截断语义**：G-TIER 可选"蓄水池随机采样"；其确定性分支是"收满即停"；K-CSR 是"K 个最小下标" | G-TIER L125-148 / L149-156；K-CSR L142-156 | **会，且是致命的。** 随机采样直接违反题面；"K 个最小下标"在**均匀数据 + 全量扫**下恰好等于"扫描序前 K 个"，**但一旦配上"cell 顺序枚举"就不等价**（虽然 K-CSR 靠 cell 内升序把等价性救回来了）。⇒ 搬算法必须搬**整套**（排序键 = `(cell, 原始下标)` + cell 内升序 break），不能只搬邻域枚举。 |
| D2 | **比较符**：G-TIER 与 K-AOT 是严格 `<`，K-CSR 与 T-SIMT 是 `<=` | G-TIER L124；K-AOT L37；K-CSR L207；T-SIMT L88 | **会。** 我们的判题数据是 **0.5 格点**（`ab2dt.cloud`），`r = 0.5` 时两点相距 0.5 ⇒ `dist² == r²` **有真实测度**，`<` 会成片漏边。⇒ 只许抄 `<=` 的那两份。 |
| D3 | **按 `ptr_x`/`ptr_y` 收窄点窗**：三份都做（每查询只扫本 batch 的 x 段） | K-CSR L108-113；G-TIER L163；T-SIMT L126-127 | **会，而且是我们最危险的一条。** `AGENTS.md` §0.8 ②：**判题 golden 是朴素全量扫、根本不读 `ptr_x`/`ptr_y`** ⇒ 我们的正确做法是"每个查询扫**全部** n 点"，收窄点窗 **WA**（c2/c8 是多批格）。这四份的收窄在官方 golden（读 `ptr`）下是对的，**在我们的 golden 下是错的**。 |
| D4 | **输出布局**：四份全是"固定槽 `[2, m*effMaxNum]` 然后 host 压实成 `[2, E]`" | T-SIMT host L113-117；K-CSR L242；G-TIER L99 | **不会错，但不可用。** 我们的 `out` 就是 `[2, m*k]`，**不能压实**、不能 D2H、不能用 torch。可搬的只有"内核侧直接写固定槽 + 未满槽填 `-1`"这个形状——我们本来就这么做。 |
| D5 | **槽宽补齐**：`effMaxNum = (K+3)/4*4`（32 B 对齐），行宽被**改宽** | T-SIMT host L59-64 | **会。** 我们的行宽必须严格 = `k`（`[2, m*k]`，`k` 未必是 4 的倍数）。抄"补齐"会改输出 shape；**只能抄它的动机**（32 B 写粒度），做法必须是"内部行缓冲补齐 + `DataCopyPad` 只写 `k*8` 字节"。 |
| D6 | **`ignore_same_index`**：四份都在**全局号**上比较（`idx == q` / `j == q` / `xj == i`） | K-CSR L215；T-SIMT L81；G-TIER L124 | **不会错**（与我们 `v202` 全局号口径一致），前提是"x 与 y 是同一点集"。三种网格实现里 K-CSR 比较的是**重排后的原始号** `reordered_orig_idx[p]`，这点容易被抄错。 |
| D7 | **`r == 0`** 与 **空 batch**：只有 T-SIMT 显式处理"空 batch 段先写满 `-1`"；四份都**没有** `r==0` 的特判 | T-SIMT L128-137 | **会。** `r=0` 时球退化为一个点，`dist² <= 0` 只有 `x==y` 命中，四份的代码在这里**语义正确但没测过**；我们不缺代码缺的是**用例**。⇒ 抄不到东西，但提醒我们这两条必须各有独立用例。 |
| D8 | **int64 输出**：四份都是 int64（`int64_t*`/`at::kLong`） | 各 kernel 签名 | **不会错。** 一致。 |
| D9 | **fp16/bf16**：四份都**先把元素转 fp32 再算距离**，输出 int64 | K-CSR `RadiusToFloat`；T-SIMT `(float)x[...]` | **不会错**，且与我们"输入精度允许 fp32 内部算"的做法一致（`v535-fp32max` 类读数）。 |
| D10 | **`workspace`**：三份性能实现要 GM scratch（最大 ~32 MB） | §3/§4 | **会（直接非法）。** 非零 workspace = 固定 ≈1.1 ms 罚 + 红线。⇒ 三份代码在我们这里**一跑就废**。 |

---

## §6 动作清单（6 条，全部带"改哪个函数 → 影响哪几格 → 估计乘数 → 依据 → 能否本地验 → 反证条件"）

> 记账口径：`score = 100/(1 + ln(t/tbest)/ln1.5)`，`ln1.5 = 0.405465`。
> **凡是我写"0 变动"，意思是没有文件改动、只有笔记/用例改动。**

### A1（最重要，而且是"不做"）**不立项 SIMT 一查询一线程；把四份当作 `q-vs` 线的外部证据登记**
- **改哪**：无代码。`ops/radius/v940-c2vec/op_kernel/radius.cpp` **不动**；
  只在 `2_roxy/overnight_*/…` 或下一发 `NOTES.md` 里登记一条证据 + 反证条件。
- **影响格**：全部 8 格（这是"不做"的决策，等于把 1~3 发炮的额度省下来）。
- **估计乘数**：**1.00×（不搬）**。理由分三层，每层独立成立：
  1. **合法性**：`__simt_vf__`/`VF_CALL`/`Simt::` 在 Atlas A2 上**是否可用本身未决**且我方证据互相打架——
     `build/cb01/extintel/REPORT.md` L95/L146 判"❌ 不支持（N1）"；
     `build/cb01/cliff/REPORT.md` L151-155 说"910B 不支持 SIMT"那条来源是 AI 伪造 API 的文章、标 `[UNVERIFIED]`，
     但同段结论仍是"**别为 SIMT 单独立项**"。
     ⇒ 唯一干净的裁决法是**一发编译探针**（只验能否编译，不看性能）；**在那发之前，任何基于 SIMT 的设计都是 `[UNVERIFIED]`**。
  2. **物理**：即使能编译，三份性能实现都要 **GM scratch**（K-CSR 最大 ~32 MB）⇒ 撞 `workspace=0` 红线（D10）。
  3. **算术**：SIMT 的全部价值 = **把 64 lane 变成 ~1024 lane（16×）**，不是算法。
     T-SIMT 的每查询全程价 = `2.874 ms / 65536 = 43.9 ns ≈ 57 cycle@1.3GHz`，我们 `F ≈ 1400 cycle/查询`。
     57 vs 1400 的 24× 差距**只可能**由"1024 线程/核 vs 64 lane/核 = 16×" + "零 V→S"共同解释。
     ⇒ **这条路的等价物在我们这里叫 `q-vs`（query-tile 向量化），不叫 SIMT。**
     `cliff` 的 Q=8 估算是 `1358 → 473 cycle/查询`（c4 `585.7 → 225~260 µs`，`+1.6~2.2` 均分）。
  - ⚠️ 跨硬件数字**禁止进任何算式**（extintel §2.5 同规矩）：它们 950PR、我们 910B2；它们的 `m = n = 65536`，
    我们的 c5 `m ≈ 5.1e3`。
- **本地可验**：证据登记本身不需要验；**"能不能编译"本机不能验**（`_devlab.py ping` 恒坏、无 NPU/CANN）。
- **反证条件（出现即我错，值得花额度）**：① 一发编译探针能过，且 ② 在判题拓扑（`bn=40`）上 c4 < 430 µs
  （现 ≈ 585 µs，即 >1.36×），③ 且**不需要任何 GM scratch**（即索引全部活在 188 KB UB 里）。

### A2 **不立项"点侧均匀网格 + 27 邻域"整族；把它写进"已闭"并附外部实测反证**
- **改哪**：无代码。建议在 `2_roxy/CONTRADICTION_AUDIT_*.md` 的续篇里把 §0.2② 从"仍然开着"降级。
- **影响格**：c4（`n∈[16384,24576)`）、c5、c6 —— 即容量上唯一还有点余量的三格。
- **估计乘数**：**≤1.0×（预期变慢 2.5–20×）**。推导（全算术，无跨硬件数字）：
  `h=r` ⇒ 27 cell 覆盖 `27r³`，球 `4.19r³` ⇒ **过扫 6.4×**；判题密度 10–20%、`K=64`
  ⇒ 前缀扫描只需 `64/0.15 ≈ 430` 个点，网格要枚举 `0.15n = 2.5K~10K` 个候选（c5 更多）。
  按我们的价 `0.156 cycle/lane`：**前缀 67 cycle vs 网格 390–1560 cycle**。
  只有当命中密度掉到 `K/n`（< 0.1%）量级时网格才反过来赢 —— 那不是判题数据。
- **依据（外部实测，同族自证）**：同一批社区提交里，**纯暴力 SIMT（T-SIMT）在 64K/0.2 上是 2.874 ms，
  而"网格 + SIMT"（K-CSR）是 7.959 ms ⇒ 网格输 2.77×**（T-SIMT README L107 vs kuaa 验收 L-64K 行）。
  这是**它们自己机器上的读数**，只能当"方向证据"，禁止进算式。
- **本地可验**：**可以**，且不用 NPU——把 `n`、`r`、判题密度代进上面的过扫公式即可；
  另可用 `v735` 的既有判题读数（cells 臂 vs grid 臂 `2.05×/2.90×`）作同向旁证。
- **反证条件**：在 `r ∈ {0.1, 0.126, 2.0}` **三密度**上，grid 臂在 c4/c5/c6 中任一格给出 ≥1.15× —— 
  出现即说明密度口径与我的假设不同（那就先复测密度，别改内核）。

### A3 **必须搬：4 条语义护栏，进 `CONTRACT.md` + `_suite_vec.py`**
- **改哪**：`ops/radius/CONTRACT.md`（文档）+ `build/_suite_vec.py` 的用例集（**新增用例，不改现有 29 条**）。
- **影响格**：潜在 WA 防护，覆盖 c2/c8（多批、`ptr` 收窄陷阱）、c5/c6（`r` 边界）、全格（`r=0`）。
- **估计乘数**：**1.00×（性能不变，防的是 WA 归零）**。四条：
  1. `<` vs `<=`（D2）：`0.5` 格点 + `r=0.5` ⇒ 边界有真实测度；
  2. **不许按 `ptr_x` 收窄点窗**（D3）—— 这是四份实现与我们 golden 的**唯一"它们对、我们错"**方向的差异，最容易被误抄；
  3. 槽宽补齐不许改输出行宽（D5）；
  4. `r=0` 与空 batch 段（D7）。
- **依据**：G-TIER L124 / K-AOT L37 / T-SIMT L88（比较符三种写法）；`AGENTS.md` §0.8 ②（golden 不读 `ptr`）；T-SIMT host L59-64、L128-137。
- **本地可验**：**能**，`python -B build\_suite_vec.py` 加 4 条用例（`<`边界、多批收窄、`k%4≠0`、`r=0`）。
- **反证条件**：这四条里任一条**在现有 29 条用例里已经被覆盖且通过** ⇒ 那条是多余工作，删掉。

### A4 **不立项"row0 广播写 / 空槽预填"**（我本来想从 K-CSR 的 `row0[q*K+p] ≡ q` 抄这个，查完台账发现已闭）
- **改哪**：无。`RadiusCellRows`/写端相关函数不动。
- **影响格**：c1/c7（8 槽行写真实执行 69/75、71/71）、c3（只有 1 次，0.014%）、c2/c4/c5/c6（结构性 0 次）。
- **估计乘数**：**1.00×**。理由：① `v372` 起"命中先攒 UB 再分段落盘"= burst sink **本身就在跑**；
  ② `v649-outprefill` / `v650-coldprefill` 判过，"空槽预填"与"写端标量 GM 存"**都不是 ms 瓶颈**；
  ③ `v838` 的 `D1+D2`（预填 + 常量长度向量写）已判负 `+8.4 µs`；
  ④ 判题机上逐命中 2 次标量存只值 **39.3 cycle/查询 = c4 的 2.9%**。
  K-CSR L677-681 的 `row0` 洞察是对的，但它省的是**host 侧 D2H 16 MB**——我们没有 D2H。
  （`Duplicate<int64_t>` 还**不可用**，要 `Duplicate<int32>`+`Cast`，见 §0.8①。）
- **本地可验**：不需要（台账已闭）。
- **反证条件**：若某发在 `bn=40` 插桩证明"行写执行次数"从 69/75 提高到 ≥ 90%，且 c1 掉 ≥0.5 µs ⇒ 此判定作废。

### A5 **不立项"点侧重排 + 4 B 下标表"的 c5 变体；只保留 c4/c6 的容量账**
- **改哪**：无代码。把 §4 的容量表登记进 `REORDER_SPEC`。
- **影响格**：c5 **出局**；c4 贴顶（132–197 KB ⚠️）；c6 宽松（≤66 KB ✅）。
- **估计乘数**：**1.00×（c5 不可能）**。推导：`h=r` 均匀数据下 `cells ≈ n`；`c5 n ≥ 57344`
  ⇒ 8 B/cell = **459–525 KB**、4 B/cell = **229–262 KB**，都 > 188 KB；再叠 4 B 重排下标表只会更糟。
  放大 `h` 到 `2r` 能把 cell 数降 8×，但邻域从 27 变 125 —— A2 的过扫账重算一遍就知道更差。
- **依据**：K-CSR host L113（"4M cells ≈ 32 MB" 是靠 GM 养的）；G-TIER tiling L29（`invCellSize = 1/r`）。
- **可本地验**：**能**（纯容量算术）。
- **反证条件**：若 c5 的 `n` 实测 < 32768（`8n < 262 KB` 仍不够，需 < 23552）或判题机 UB 实际 > 188 KB ⇒ 重算。

### A6 **可搬的一件真东西：`(cell, 原始下标)` 排序键 + "空 cell = 下一非空 cell 的 start"**
- **改哪**：**将来**若做 A5 的 c4/c6 变体，表结构定死为：
  ① 排序键 `key = (batch*cellcount + cell)*n + original_index`（K-CSR host L133-136 逐字）；
  ② 偏移用 `bincount + cumsum` 语义（空 cell 的 `start == end`，**不需要 -1 字段**；K-CSR host L304-313）。
  **现在不改代码**。
- **影响格**：c4、c6（若将来立项）；c5 出局（A5）。
- **估计乘数**：**建表本身 1.00×**；它的价值是"让 A5 的方案在**不违背 first-K** 的前提下可写"。
  排序键选 `(cell, 下标)` 而不是 `(cell, 距离)` ⇒ cell 内天然升序 ⇒ `idx >= top[K-1]` 早断合法
  （K-CSR L147-156 的论证）。选错成 `(cell, dist)` 就必须全扫 cell，收益归零甚至变负。
- **依据**：K-CSR host L133-136、L304-313、kernel L196-198。
- **可本地验**：**能**（语义可用 `_suite_vec.py` 对拍；性能不能）。
- **反证条件**：若 c4 的建表一次性成本 > 该格 `tbest` 的 20%（c4 `tbest ≈ 107 µs` ⇒ >21 µs）⇒ 不值得。

**六条总结**：A1/A2/A4/A5 = **撤销类**（省下 1~3 发炮额度，并把三条线正式关掉）；A3 = **防 WA**（0 成本）；
A6 = **唯一的正向设计约束**，而且**现在就别实现**（等 `q-vs` 有结论，因为两者都要改同一条 `RadiusRunRange` 路由，
不该在一个包里改两件事）。

---

## §7 被证伪 / 注释掉 / 自证有缺陷的路

| # | 路 | 谁的路 | 状态与依据 |
|---|---|---|---|
| R1 | **grid-stride 线程映射**（`q = globalTid`） | 我们曾经的怀疑；K-CSR 原实现 | **已证伪（他们自己的读数）**：K-CSR L70-76 "56 blocks where only 8 did work，4226 µs kernel"。**注意 G-TIER 至今仍是这个形态**（L35-40，单轮无跨步）⇒ 它在 `m > blockNum×1024` 时**丢查询**。 |
| R2 | **按 `ptr` 收窄点窗** | 四份全做 | **在我们这里是错的**（`AGENTS.md` §0.8 ②，golden 不读 `ptr`）。它们对，我们错向相反。 |
| R3 | **蓄水池随机截断** | G-TIER `useReservoir=1` | **题面禁止**（我们的契约是扫描序 first-K，且要和 golden 逐位一致）。 |
| R4 | **cell 级 AABB 早拒** | K-CSR L179-187 | **`h=r` 时数学上恒不触发**：邻近角 cell 的近角距离 = `0.5r·√3 = 0.866r < r` ⇒ `bd2 <= r²` 永远成立 ⇒ 这段代码是**纯开销**。与我们"块级 AABB 跳过率恒 0.000"同源。 |
| R5 | **host 侧 CPU 建索引** | K-CSR 早期版本 | **已证伪（他们自己的读数）**：cgroup CFS 冻结 ≈78 ms（L338-346）、CPU sort 8 ms vs device 0.07 ms（L304-307）、`to(double)` 1 ms、标量 fill 1 ms。⇒ 我们连 host 建表的机会都没有（提交面只有 tiling）。 |
| R6 | **`top[64]` 固定栈数组** | K-CSR | **`K > 64` 直接关网格**（host L75）。我们 c3/c4/c5 是 `K ≥ 64`（§0.3 普查）⇒ 这份实现的网格路径**对这三格根本不适用**。 |
| R7 | **聚合初始化 tiling 结构体 / 按值过 `VF_CALL`** | K-CSR L46-54 | **bisheng SIMT 编译器拒绝**（`no matching constructor`），只能逐字段 + 走 GM。 |
| R8 | **`effMaxNum` 补宽到 4 的倍数** | T-SIMT host L59-64 | 动机对（32 B 写粒度），**做法不能抄**（会改输出行宽）。 |
| R9 | **"K 个最小下标"版 top-K 需要 K 次有序插入** | K-CSR L219-234 | 在 SIMT 上免费（寄存器 + 单线程）；在我们这里是**标量循环 × K** ⇒ 抄过来必慢。 |
| R10 | **G-TIER 的 `keySorted[j] == globalCell` 循环条件** | G-TIER L116 | 不用 `offsets[cell+1]` 而用"键相等"来定 cell 尾 ⇒ 每点多一次 8 B 键比较；只用 `offsets` 能省掉。抄的时候别抄这个。 |

---

## §8 我没能确认的三件事（诚实边界，不冒充结论）

1. **SIMT 在 910B2 上到底能不能编译**。本仓三处证据互相冲突（extintel N1 ❌ / cliff `[UNVERIFIED]` 但结论"别立项" /
   `refs/ascendc-ub/pmu_formulator.h` L305 有 `aiv_vec_simt_vf_ratio` 这个 PMU 指标名）。
   裁决成本 = **1 发编译探针**，本机做不了。**在裁决之前，§6-A1 的"不立项"是我基于"合法性 + workspace + 算术"三条独立理由的合取判断，
   不是基于"肯定不支持"。**
2. **G-TIER 在 `m > blockNum×1024` 时是否真的丢查询**。我读的是 L35-40 全文（`i = blockIdx*threadNum + threadIdx; if (i>=m) return;`
   且函数内**没有**外层跨步循环）。若 `GetCoreNumAiv()` 返回值恰好使 `blockNum×1024 ≥ m`（950PR 需 ≥64 核）则无缺陷。
   我**没有**那台机器的核数，所以只标"疑似缺陷"，不当结论。
3. **它们的实测与我们的判题读数不可比**。四份只有 T-SIMT（5 档）和 K-CSR（10 档）给了数字，G-TIER 全 `TBD`，K-AOT 明说不测。
   跨硬件（950PR/A2）、跨 `m`（它们 `m=n`，我们 c5 `m≈5.1e3`）、跨口径（含 Python host）。
   ⇒ 我在 §6 里**只用它们的**相对**比较（grid vs brute 的 2.77×），一个绝对值都没进算式。**

---

## §9 一页速查

- 四份 = SIMT × 3（K-CSR / G-TIER / T-SIMT）+ 标量参考 × 1（K-AOT）；**"grid/hash cell" 三份里两份有，K-AOT 没有**。
- **UB 元数据：四份全是 0 B**（没有一份用 TBuf）；能搬的 UB 结构 = 零。
- **workspace：三份性能实现全非法**（GM scratch，最大 ~32 MB）；唯一合规的 K-AOT 是功能参考、只 block 0 干活。
- **契约：只有 T-SIMT 逐条对得上**（`<=`、x 升序、break、`-1` 填槽、int64）；但它**没有索引**、
  且它靠 1024 线程/核拿到 57 cycle/查询 —— 那个机制在我们的 A2 + `ws=0` 下**不存在**。
- **唯一可操作的正向结论**：这四份是 `q-vs`（query-tile 向量化）的**存在性证据**，
  不是可搬的代码。真正的动作是 A3 的 4 条护栏 + A2/A5 的两条闭线。
