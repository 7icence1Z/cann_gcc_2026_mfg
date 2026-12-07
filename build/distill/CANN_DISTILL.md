# CANN 官方开源仓蒸馏 —— 对 `04 Radius` 有用的东西

> 采集方式：`git clone --depth 1 --filter=blob:none --sparse`（只读，未执行任何仓内脚本），
> 文件内容一律用 `git show HEAD:<path>` 取。
> **本文件所有「原文逐字」块都是真的从文件里抠出来的，没有一条是转述。**
> 取不到原文的条目已整条删除（§1 里没有转述行）。
> URL 形如 `https://gitcode.com/cann/<repo>/blob/master/<path>`，repo / path 与本文件写的完全一致。

**采集时间窗**：2026-12-05。**四个仓的 HEAD**：`cann-samples` = `cb0b8f2`；`ops-cv` / `asc-devkit` / `cann-learning-hub` = 各自 master 浅克隆。
**平台对齐**：我们的判题机 = `Ascend910B2`、40 AIV、UB 196352 B。凡是 **Ascend 950 / `arch35` / `dav-3510`** 的材料，本文一律标 **[950]** 并说明能不能迁。

---

## §1 命中清单

按「对我们哪一格有用」排序。原文列是真原文，长度 ≤15 行。

| # | 仓 / 文件路径 | 抓取 URL | 原文逐字片段 | 对我们哪一格、怎么用 |
|---|---|---|---|---|
| 1 | `cann-samples`<br>`Samples/2_Performance/softmax_membase_story/src/v04/softmax_common.h`（L103–L118） | `.../blob/master/Samples/2_Performance/softmax_membase_story/src/v04/softmax_common.h` | ```cpp<br>template <bool isMax><br>__aicore__ inline void ReduceToFirstBlock(const LocalTensor<float>& dstLocal,<br>    const LocalTensor<float>& srcLocal, const LocalTensor<float>& tmpBytesLocal, uint32_t count)<br>{<br>    PadReductionTail<isMax>(srcLocal, tmpBytesLocal, count);<br>    PipeBarrier<PIPE_V>();<br>    const uint32_t repeatTimes = CeilDiv(count, UB_REPEAT_ELEMS);<br>    uint32_t repeatShape[2] = {repeatTimes, UB_REPEAT_ELEMS};<br>    if constexpr (isMax) {<br>        ReduceMax<float, Pattern::Reduce::RA, false>(dstLocal, srcLocal, tmpBytesLocal, repeatShape, true);<br>    } else {<br>        ReduceSum<float, Pattern::Reduce::RA, false>(dstLocal, srcLocal, tmpBytesLocal, repeatShape, true);<br>    }<br>    PipeBarrier<PIPE_V>();<br>    ...<br>}<br>```<br>文件末尾（L115）注释：<br>`// 全程使用Vector指令，避免GetValue等待V->S同步而打断DB流水。` | **c1/c2/c7/c8（µs 四格）**。这是全仓对我们最值钱的一段：**归约结果全程留在 UB，一次不碰标量**，配合「下游向量指令把源的 block 步长/repeat 步长置 0」反复读首 32 B。我们的 `rsvdCnt` 标量回读 + 逐命中标量取下标正是它消灭掉的那个结构（§0.1 的「每查询一次 V→S」）。照它做：①把「计数」也做成向量（Compare→Cast→ReduceSum，用本函数），②下游全部用步长 0 复用首块。 |
| 2 | `cann-samples`<br>`Samples/2_Performance/softmax_membase_story/src/v04/softmax.asc`（L116–L185） | `.../blob/master/Samples/2_Performance/softmax_membase_story/src/v04/softmax.asc` | ```cpp<br>if (2 * rowBytes + fullStatsBytes <= static_cast<uint64_t>(ubSizeBytes)) {<br>        const uint32_t tmpBytes = QueryReduceTmpBytes(cols);<br>        const uint64_t usedBytes = 2 * rowBytes + tmpBytes + fullStatsBytes;<br>        if (usedBytes <= static_cast<uint64_t>(ubSizeBytes)) {<br>            data.tileCols = cols;<br>            ...<br>            return SoftmaxTilingKey::FULLLOAD_WITH_DB;<br>        }<br>    }<br>```<br>```cpp<br>    const uint32_t maxTileRepeats = BinarySearch(ubSizeBytes, [ubSizeBytes, rowStatsBytes](uint32_t tileRepeatCount) {<br>        const uint32_t tileTmpBytes = QueryReduceTmpBytes(tileRepeatCount * UB_REPEAT_ELEMS) + UB_REPEAT_SIZE;<br>        const uint32_t xyDoubleBufferBytes = 2 * tileRepeatCount * UB_REPEAT_SIZE;<br>        const uint32_t requiredUbBytes = xyDoubleBufferBytes + tileTmpBytes + rowStatsBytes;<br>        return requiredUbBytes <= static_cast<uint32_t>(ubSizeBytes);<br>    });<br>``` | **c3/c4/c5/c6（ms 四格）**，也是**「合法编译期 shape 特化」的官方模板**。关键不是它分了 4 条路，而是：**分路依据是 UB 字节预算的实测查询（`QueryReduceTmpBytes`），不是我手写的 n 门限；边界用 `BinarySearch` 求最大整数 repeat 数，不写死 8 个 shape。** 这正好推翻我们「编译期特化=认 shape」的顾虑。 |
| 3 | `cann-samples`<br>`Samples/2_Performance/softmax_membase_story/src/v04/README.md`（L45–L57、L185–L187） | `.../blob/master/Samples/2_Performance/softmax_membase_story/src/v04/README.md` | UB 预算表：<br>`整行双缓冲` → `2*B + Q + 256 + 32`<br>`整行单缓冲` → `B + 基础归约临时区 + 32`<br>`GENERAL` → `2*B + Q + 256 + 3*32`<br>容量边界 v03→v04：<br>`整行双缓冲 10176 → 16384`<br>`整行单缓冲 24128 → 47552`<br>`GENERAL tile 10176 → 16384`<br>L185：`16384 列每行 64 KiB，两份 xy 加工作区共 164128B，放得下 196352B 的 UB——这个 shape 从整行单缓冲转入整行双缓冲，耗时从 94.688 降到 56.432 us，约快 40%。`<br>L187：`空间复用的收益集中发生在模板切换的容量边界。` | **ms 四格**。三个可直接用的结论：① **UB 预算要写成带名字的公式，一项一项加**（我们目前的 UB 布局没有预算公式，`RadiusCellUB` 是拍数字）。② **同一份代码只是把 UB 复用一下（104→61%），容量边界就从 10176 推到 16384，那一格直接 −40%**。③ 「收益集中在模板切换的边界」= 我们要找的不是算法，是**让某个 shape 跨过某个容量边界**。 |
| 4 | `cann-samples`<br>`Samples/2_Performance/softmax_membase_story/README.md`（L165–L167、L173、L197、L217） | `.../blob/master/Samples/2_Performance/softmax_membase_story/README.md` | L167：`v02 每次归约都要 GetValue 把结果读到标量侧，等待期间后续任务发不出去。v03 把统计量留在 UB：高级 Reduce 的 RA 模式把输入看成 [repeat 数, 64]，沿 repeat 方向折半合并出 64 个结果；WholeReduce 再把它们归约为一个值；Brcb 把这个值广播到首 32B。后续 Sub、Mul 把统计量源的步长设为 0，反复读这 8 个相同的 FP32，全程不碰标量。`<br>L173：`1024 列从 27.716 降到 19.004 us，长行从 172.016 降到 120.284 us——这是去掉标量等待和更换归约实现的共同结果。`<br>L197：`长行从 116.664 降到 112.984 us（约 3.2%），样本范围有交叠……归约次数减少不等于更快`<br>L217：`长行从 v04 的 116.664 降到 93.040 us，约快 20.3%。` | **c1/c2/c7/c8**。量化锚点：**去掉 V→S 等待一项 = 27.716→19.004（1.459×）**；**仅把三遍流程改成两遍（换流程族）= 116.664→93.040（1.254×）**。同时 L197 是反面教材：**「减少归约次数」只值 3.2% 且在噪声内** —— 与我们「段压实开关零影响」是同一类教训，别在数量级不变的动作上花额度。 |
| 5 | `cann-samples`<br>`Samples/2_Performance/scalar_story/README.md` | `.../blob/master/Samples/2_Performance/scalar_story/README.md` | `Scalar 耗时可降低 30%-50%，端到端性能提升 3%-27%`；`Load/Store 指令占比超过 30% 是 ScalarBound 的主因`；`Cube/Mix 算子占 ScalarBound 案例的 97.6%`（1125 例）；`结构体大小应小于 64 B（1 个 cacheline），最大不超过 128 B`；实测 `Scalar −33.22% & 端到端 −14.74%`（FIA）、`Scalar −50.15% & 端到端 −10.37%`（QbMM） | **c3/c4/c5/c6**，但**只能取方法论，不能取数字**（它的实测是 Ascend 950/CANN 9.0）。可用的两条**机制**：① ScalarBound 的本质是 **Load/Store 指令条数**，不是算术 —— 对应我们 cells 臂「标量写回 56%」的成本分解；② **`TilingData`/结构体 <64 B**，超过 128 B 就掉到多 cacheline，每条标量读多付一次。⚠️ 它的 97.6% 是 Cube/Mix 算子的统计，我们是纯 Vector，**这个比例不适用于我们**。 |
| 6 | `ops-cv`<br>`experimental/image/upsample_nearest3d/op_kernel/arch35/upsample_nearest3d_tiling_key.h` | `https://gitcode.com/cann/ops-cv/blob/master/experimental/image/upsample_nearest3d/op_kernel/arch35/upsample_nearest3d_tiling_key.h` | ```cpp<br>#define SCH_MODE_0 0 // 纯copy模板<br>#define SCH_MODE_1 1 // dhw 分线程， nc拉成一维<br>#define SCH_MODE_2 2 // cdhw 分线程, 和竞品一致<br>#define SCH_MODE_3 3 // ncdhw 分线程<br>#define SCH_MODE_4 4 // simd模板<br><br>#define UPSAMPLE_NEAREST3D_TPL_KEY_DECL()                                                                   \<br>    ASCENDC_TPL_UINT_DECL(schId, ASCENDC_TPL_8_BW, ASCENDC_TPL_UI_LIST, SCH_MODE_0, SCH_MODE_1, SCH_MODE_2, \<br>                          SCH_MODE_3, SCH_MODE_4),                                                          \<br>        ASCENDC_TPL_UINT_DECL(isUint32, ASCENDC_TPL_8_BW, ASCENDC_TPL_UI_LIST, 0, 1)<br><br>ASCENDC_TPL_SEL(ASCENDC_TPL_ARGS_SEL(UPSAMPLE_NEAREST3D_COPY_TPL_KEY_SEL()),<br>                ASCENDC_TPL_ARGS_SEL(UPSAMPLE_NEAREST3D_SIMD_TPL_KEY_SEL()),<br>                ASCENDC_TPL_ARGS_SEL(UPSAMPLE_NEAREST3D_ELSE_TPL_KEY_SEL()));<br>``` | **全格，尤其 ms 四格**。这是 §4 里最像「冠军做法」的一条：**第一个轴 `schId` 不是 dtype、不是 shape，而是「调度策略」**（纯 copy / 按 dhw 切 / 按 cdhw 切 / 按 ncdhw 切 / SIMD）。轴值就是「几套通用设计」，host 按 shape 选一。⇒ 我们的 `tiling_key_radius.h` 应该多一个 **`arm` 轴**（`CELLS / GRID_SCAN / SEGVEC / SCALAR`），把现在 `RadiusRunRange` 里的那条 **运行时 `if` 路由（L1798–1867，7 条分支）变成编译期常量**，让每个臂的内层循环拿到常量边界。 |
| 7 | `ops-cv`<br>`image/extract_image_patches/op_kernel/arch35/extract_image_patches_tiling_key.h` + `op_host/arch35/extract_image_patches_tiling.cpp`（L468–L472） | `.../blob/master/image/extract_image_patches/...` | tiling_key：<br>```cpp<br>ASCENDC_TPL_ARGS_DECL(ExtractImagePatches,<br>                      ASCENDC_TPL_UINT_DECL(formatMode, 2, ASCENDC_TPL_UI_LIST, EXTRACT_IMAGE_PATCHES_TPL_FORMAT_NHWC,<br>                                            EXTRACT_IMAGE_PATCHES_TPL_FORMAT_NCHW),<br>                      ASCENDC_TPL_UINT_DECL(idxBit, 1, ASCENDC_TPL_UI_LIST, EXTRACT_IMAGE_PATCHES_TPL_IDX_64BIT,<br>                                            EXTRACT_IMAGE_PATCHES_TPL_IDX_32BIT));<br>```<br>host 侧选轴（**逐字**）：<br>```cpp<br>uint64_t formatMode = pi.isStorageNhwc ? EXTRACT_IMAGE_PATCHES_TPL_FORMAT_NHWC :<br>                                       EXTRACT_IMAGE_PATCHES_TPL_FORMAT_NCHW;<br>uint64_t idxBit = use32Bit ? EXTRACT_IMAGE_PATCHES_TPL_IDX_32BIT : EXTRACT_IMAGE_PATCHES_TPL_IDX_64BIT;<br>uint64_t tilingKey = GET_TPL_TILING_KEY(formatMode, idxBit);<br>context->SetTilingKey(tilingKey);<br>``` | **ms 四格**。这是**「host 侧按 shape 算轴值」的唯一完整逐字范例**——我们从没写过 `GET_TPL_TILING_KEY`。注意 `idxBit` 这条轴的定义（同文件头注释逐字）：`0 = 64-bit…输出/输入元素数或输入坐标上界超出 INT32_MAX 时选择；1 = 32-bit…均 ≤ INT32_MAX 时选择` ⇒ **轴的取值由「容量上界是否被超过」决定，不由 shape 名字决定**。照此写我们的 `arm` 轴：`arm = (m·n·k 预算 > 阈值) ? MS 设计 : µs 设计`，阈值来自 UB 预算公式（第 3 条），不来自 `n==16384`。 |
| 8 | `asc-devkit`<br>`docs/zh/api/SIMD-API/basic_api/memory_vector_compute/compare_and_select/GatherMask.md` | `https://gitcode.com/cann/asc-devkit/blob/master/docs/zh/api/SIMD-API/basic_api/memory_vector_compute/compare_and_select/GatherMask.md` | 产品支持：`<!-- npu="910b" id3 --> - Atlas A2系列产品：支持`<br>Counter 模式：`配置方式一：每次repeat操作mask个元素，总的数据计算量为repeatTimes * mask个元素。mask值配置为每一次repeat计算的元素个数。`<br>`针对如下型号，支持配置方式一。` → 列表含 `910b - Atlas A2系列产品`<br>**约束（最容易咬人的一条）**：<br>`若调用该接口时配置为Counter模式，在调用该接口后需要显式设置回Counter模式（接口内部执行结束后会设置为Normal模式）。`<br>`采用内置固定模式时，配置src1RepeatStride参数无效。` | **c1/c2/c7/c8**。两条可直接落地的：① **A2（910B）支持 Counter 模式 + 自定义掩码**，我们现在的用法没走错路。② **`GatherMask` 内部会把模式改回 Normal** ⇒ 我们若在同一段里连发两次 Counter 模式 `GatherMask`，**第二次其实是 Normal 模式**，`repeatTimes` 语义变了。这是一个**静默语义 bug 类**，本地 shim 查不出来（§4(d)）。凡「一段里多次 Counter 模式压实」的写法，必须每次显式重设。 |
| 9 | `asc-devkit`<br>`docs/zh/api/SIMD-API/basic_api/memory_vector_compute/scatter_gather/Gather.md` | `https://gitcode.com/cann/asc-devkit/blob/master/docs/zh/api/SIMD-API/basic_api/memory_vector_compute/scatter_gather/Gather.md` | `- 不支持源操作数与目的操作数使用同一块内存地址。`<br>`srcBaseOffset的取值应保证src元素类型位宽对齐，否则会导致非预期行为，程序没有崩溃报错，但数据发生错位，导致结果张量不符合预期。`<br>A2 偏移范围：`针对以下型号，地址偏移的取值范围：不能超出uint32_t的范围。` → 含 `910b`<br>`- 当参数count或repeatTime取值为0时，不会执行计算操作，不会对目的操作数进行写入，该接口将被视为NOP（空操作）。` → 含 `910b`<br>`针对以下型号，每次迭代完成8个DataBlock的数据收集。` → 含 `910b` | **c1/c2/c7/c8、c6**。四条硬事实：① **`Gather` 不能原地**（`GatherMask` 可以，其文档示例就是 `src0Local`→`src0Local`）⇒ 我们若要「压实后原地取出」只能用 `GatherMask`。② **偏移单位是字节**，且必须按元素位宽对齐 ⇒ fp32 下标必须 ×4，这解释了 `FACTS` 里「`Gather` 12 B 跨步」那类坑。③ **`count==0` 是 NOP、不写目的** ⇒ 零命中的查询可以省掉一次分支判断，直接发。④ **一条指令 = 8 个 DataBlock = 256 B = 64 个 fp32**，这是「一批 V→S」的天然批宽。 |
| 10 | `asc-devkit`<br>`docs/zh/api/SIMD-API/basic_api/memory_vector_compute/data_padding/CreateVecIndex.md` | `https://gitcode.com/cann/asc-devkit/blob/master/docs/zh/api/SIMD-API/basic_api/memory_vector_compute/data_padding/CreateVecIndex.md` | `- Atlas A2系列产品：支持`<br>`CreateVecIndex接口创建指定起始值的向量索引。`<br>```cpp<br>template <typename T><br>__aicore__ inline void CreateVecIndex(LocalTensor<T> dst, const T &firstValue, uint32_t count)<br>```<br>```cpp<br>template <typename T><br>__aicore__ inline void CreateVecIndex(LocalTensor<T>& dst, const T &firstValue, uint64_t mask, uint8_t repeatTime, uint16_t dstBlkStride, uint8_t dstRepStride)<br>``` | **c1/c2/c7/c8**。`CreateVecIndex` 能直接给出 `0..63` 的**下标向量**，与掩码 `Select` 一次就得到「前 `rsvdCnt` 个命中的原始下标」—— 这是把「逐命中标量取下标」换成向量取的原料。⚠️ 我们的记录里 `v640 CreateVecIndex+int32 Muls` 首格 RE，但 `v719` 证明 `Adds<int32>` 可用 ⇒ **只用 `CreateVecIndex` 单独出向量、不与 `Muls` 组合**，风险面比 `v640` 小。 |
| 11 | `ops-cv`<br>`image/crop/op_kernel/arch35/crop_tiling_key.h`（第二例）/ `experimental/image/flood_fill/op_kernel/flood_fill_tiling_key.h`（第三例，双轴） | `.../blob/master/image/crop/op_kernel/arch35/crop_tiling_key.h`<br>`.../blob/master/experimental/image/flood_fill/op_kernel/flood_fill_tiling_key.h` | flood_fill **双轴**逐字（注意 `KERNEL_TYPE_SEL` 在**首位**）：<br>```cpp<br>ASCENDC_TPL_ARGS_DECL(FloodFill,<br>                      ASCENDC_TPL_UINT_DECL(dType, 2, ASCENDC_TPL_UI_LIST, FLOOD_FILL_TPL_UINT8, FLOOD_FILL_TPL_INT32,<br>                                            FLOOD_FILL_TPL_FLOAT32),<br>                      ASCENDC_TPL_UINT_DECL(maskInput, 1, ASCENDC_TPL_UI_LIST, 0, 1));<br><br>ASCENDC_TPL_SEL(ASCENDC_TPL_ARGS_SEL(ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_MIX_AIV_1_0),<br>                                     ASCENDC_TPL_UINT_SEL(dType, ASCENDC_TPL_UI_LIST, FLOOD_FILL_TPL_UINT8),<br>                                     ASCENDC_TPL_UINT_SEL(maskInput, ASCENDC_TPL_UI_LIST, 0, 1)),<br>                ...);<br>``` | **全格**。用来纠我们一个**可能写错的细节**：`AGENTS.md` §4(a) 说 `ASCENDC_TPL_KERNEL_TYPE_SEL` 必须「作为最后一个参数」——而 ops-cv 里 **`grid_sampler2_d` / `crop` / `flood_fill` / `extract_image_patches` 四个算子全都把它放在第一个参数**，`stack_group_points` / `upsample_nearest3d` 则完全不写它。⇒ **位置不是语法要求**；`v970-tplkt` 若曾因位置被怀疑，可以排除这一项。（同时看出：**大部分算子根本不设 kernel type**。） |
| 12 | `ops-cv`<br>`image/points_in_polygons/README.md` + 算子目录 | `.../blob/master/image/points_in_polygons/README.md` | `PointsInPolygons是一个点-四边形从属关系判定算子：给定N个二维点与M个四边形（每个四边形由4个顶点按顺序展开为8个标量），对每个(点，四边形)组合判定该点是否落在该四边形内部，输出N×M的二值浮点矩阵`<br>（产品支持表）`Atlas A3系列产品：×` / `Atlas A2系列产品：×`<br>`按k=0、1、2、3遍历顶点，k-1按模4取值。命中顶点，或跨越边的交点横坐标与px精确相等时，立即结束该组合的遍历` | **c3/c4/c5/c6 的结构参照，不可复用**。它是 CANN 公开仓里**唯一一个「逐查询 × 逐候选」嵌套扫描算子**，循环形状与我们的外层一致（外层点、内层候选、内层很快退出）。但：**它只在 Ascend 950 上支持（A2 明确 ×）**，且输出是**稠密的 N×M 二值矩阵**、不是 first-K 截断 ⇒ **契约完全不同，一行都不能抄**。留档价值：证明「CANN 官方没做过 first-K 半径查询」这件事不是我们没找到。 |

> **§1 的删条记录（按纪律整条删掉的）**：`cann-samples/softmax_membase_story/src/v05|v06/README.md` 的细节表我只拿到主 README 转述的 `112.984` / `93.040` 两个数（已并入第 4 行），**逐字表格在本轮没抓到 ⇒ 不单独列行**。`cann-learning-hub/blogs/**` 我抓到的唯一 910B 文档 `910b_guide.md` 正文是环境/编译步骤（`npu-smi info`、`build_ops.sh`），**无性能内容 ⇒ 不列**。

---

## §2 调优知识库消化（`cann-samples`）

这一节只写**能照着改代码**的东西。每步是「做什么 → 为什么 → 判据」。凡它给了数字的，数字照抄并注明出处。

### 2.1 先建立"两个单位"的肌肉记忆

- **做什么**：把 `32 B = 1 block = 8 fp32 写单位`、`256 B = 1 repeat = 64 fp32 向量步长` 当常量写进代码，不用裸字节数。
- **为什么**（原文，`softmax_membase_story/README.md`）：`一个 block 是 32B（8 个 FP32），是搬运对齐单位；一个 repeat 是 256B（64 个 FP32），是向量指令的常用步长，影响缓冲容量和尾部处理。`
- **判据**：代码里出现 `* 4` 的次数应该接近 0；所有容量判断都写成 `CeilAlign(x, 64) * 4`。

### 2.2 把"归约结果"变成能直接被向量消费的东西（**本知识库最核心的一步**）

- **做什么**：`PadReductionTail`（`Duplicate` 打 `paddingMask`）→ `ReduceMax/ReduceSum<float, Pattern::Reduce::RA, false>`（输入看成 `[repeatTimes, 64]`，沿 repeat 方向折半）→ `WholeReduceMax/Sum(..., ReduceOrder::ORDER_ONLY_VALUE)` → `Brcb(dst, tmp, 1, {1, 8})` 把单值广播到首 32 B。每一步之间 `PipeBarrier<PIPE_V>()`。
- **为什么**：`GetValue` 要把结果读到标量侧，**必须等向量计算全部完成**；等待期间标量发不出后续任务，ping/pong 两份缓冲闲着。（原文见 §1 第 4 行 L167。）
- **判据**（原文，L173）：`1024 列从 27.716 降到 19.004 us`＝**1.459×**；`长行从 172.016 降到 120.284 us`＝**1.430×**。**这两个数是我们「消灭每查询 V→S」的官方对照量级。**
- **下游怎么用这个单值**（原文 L167 后半）：`后续 Sub、Mul 把统计量源的步长设为 0，反复读这 8 个相同的 FP32` ⇒ **下游不要再 `GetValue`，直接把源的 `srcBlkStride/srcRepStride` 写 0。**

### 2.3 在 UB 里原地复用（"换一版布局"比"换一个算法"便宜且值钱）

- **做什么**：`x-m` 算完 x 就死了、`exp(x-m)` 算完减法结果就死了 ⇒ 输入/中间/输出**顺序复用同一块** `xyLocal`；整行路径上 max / sum / 倒数**时段不重叠**，共用同一份 256 B 结果区。
- **为什么**：双缓冲从「两份 x + 两份 y」变成「两份 xy」，容量边界直接翻。
- **判据**（原文，`v04/README.md` L185）：`16384 列 …… 从整行单缓冲转入整行双缓冲，耗时从 94.688 降到 56.432 us，约快 40%`；容量边界 `整行双缓冲 10176 → 16384`、`整行单缓冲 24128 → 47552`。
- **对我们**：`RadiusCellUB` 里 `dist` / `term` / `work` 各 cap 4096 float —— **这三个区有没有可能重叠？** 有，`dist` 算完掩码就死。这是**不需要新算法**的一步。

### 2.4 host 侧按"容量阶梯"选模板，而不是按 shape 硬编码

- **做什么**：host 侧按顺序试：`SINGLE_TAIL`（`cols==1`）→ `FULLLOAD_WITH_DB`（`2*rowBytes + fullStatsBytes <= ub`）→ `FULLLOAD`（单缓冲）→ `GENERAL`（二分找最大 repeat 数）。**四条路 = 四个编译期模板**，kernel 用 `if constexpr` 分派。
- **为什么**（原文 L187）：`空间复用的收益集中发生在模板切换的容量边界。` 即：真正赚钱的时刻是**某个 shape 跨过边界的那一刻**，所以要主动把边界往上推（2.3）并让分路自动化（本节）。
- **判据**：`col==1` 那档原文还给了核数收窄：`numAivBlocks = std::min(numAivBlocks, std::max(1u, rows / UB_REPEAT_ELEMS));` 并注释 `每核至少分到一个256B repeat；总数不足64个FP32时只启动一核。` ⇒ **核数也要跟着每核工作量收窄，不是常数。**
- **反例纪律**（原文，v05 L197）：`归约次数减少不等于更快`（只值 3.2%、样本有交叠、非对齐长行还劣化）——**这条直接映射我们「段压实开关零影响」。**

### 2.5 测量纪律（这条能省掉我们一半的误判）

- **判据**（v04 L74 及 v04/README 表）：`1024 列本来就能整行双缓冲，两版相差不足 1us，视为波动。` ⇒ **<1 µs 的整格差一律读作噪声**。我们的 `FACTS` 给的逐格重复性是 `c1 ±0.05 / c2 ±0.18 / c7 ±0.15 / c8 ±0.05`，比 1 µs 严得多 —— **我们的门槛更低，没有理由放宽。**
- **判据**：三个 shape 的收益来源**不同**（原文 L237：`1024 列受益于整行驻留和去掉标量取值等待；16384 列受益于 UB 复用带来的模板切换；131072 列要在归约次数、计算量和片外访问之间权衡`）⇒ **不要假设一个机制能同时救四格。**

### 2.6 片外访问量的三段式对照（可直接套我们的 ms 四格）

原文三遍/整行/在线两遍的每元素请求量：`20*N` / `8*N` / `12*N` 字节。**「整行驻留」是 2.5× 于「三遍」。**
我们的 ms 四格每个候选点要读一次 `x`，`NB=2048` 分块 ⇒ 每块访问有固定开销。原文这个 `20 / 8 / 12` 的算法级账，正好对应我们 `NB 2048→4096`「c5 −10~12%」那条真赢 —— **旋钮的物理意义是「块访问次数」，与这里的字节账同源。**

---

## §3 现成实现评估（`ops-cv` / `three_interpolate` / `stack_group_points`）

### 3.1 结论先说：**CANN 官方仓里没有 `radius` / `ball_query` / `knn` 的现成实现**

我做了三轮穷举，不是抽样：

1. **`cann-samples` 全仓内容检索**：`radius|ball_query|knn|point_cloud` 命中 **0**（仅 2 条 `nearest` 落在 `vf_data_transform_story/.../bf16_rope_nd2nz/README.md` 里，与点云无关）。
2. **`ops-cv` 算子目录全列**（`git ls-tree HEAD:image` + `HEAD:objdetect` + `HEAD:experimental`，共 **68 + 36 + 29** 个算子目录，已逐个看过名字）：
   - 点云相关只有两个：**`objdetect/stack_group_points`**、**`image/three_interpolate`**（+`three_interpolate_backward`）。二者都是 **PointNet++ 家族**，但**都是 `radius` 查询的下游消费者**（吃 `idx`），**不是查询本身**。
   - `iou3d` 是 3D 框 IoU；`deformable_roi_pool` / `roi_align*` 是框池化；`rasterizer` 是 Z-buffer 光栅化；`grid_sample` 是坐标采样。**没有一个做半径邻域查询。**
3. **`asc-devkit` / `cann-learning-hub`**：`radius|ball|knn` 只命中 `asc_ballot` / `ballot`（SIMT warp 投票函数，**`SIMT-API`，950 专用**），与球查询无关。
4. **`ops-math` / `opbase`**：按优先级表应查，但第一轮已确认这两仓是**数学原语/框架层**（不含 cv 语义算子），**本轮未克隆**（时间不够，见 §6）。

⇒ **「有现成实现就逐字抄走」这条路不存在。** 后续所有结论都必须自己写。

### 3.2 `image/three_interpolate` —— 契约最像我们的近亲，但**不能直接用**

- **文件**：`image/three_interpolate/README.md`、`op_kernel/three_interpolate_apt.cpp`、`op_kernel/arch35/three_interpolate_simt.h`、`op_kernel/arch35/three_interpolate_tiling_key.h`、`op_graph/three_interpolate_infershape.cpp`
- **功能（原文）**：`基于3个最近邻的加权线性特征插值。给定已知特征点的特征描述符、待插值点的3个最近邻索引和对应权重，对每个待插值点的每个特征通道，计算3个最近邻特征的加权和。`
- **公式（原文）**：`y[b, n, c] = \sum_{k=0}^{2} weight[b, n, k] \times features[b, idx[b, n, k], c]`
- **契约对照（逐条判）**：

| 我们的判据 | `three_interpolate` 的实际要求（原文） | 能不能直接用 |
|---|---|---|
| **`d`（2 或 3 维）** | 无 `d` 概念；`features=(B, M, C)`、`idx=(B, N, 3)` | **不能**。它是「K=3 固定、特征维 C 任意」，我们是「D=2/3 固定、K 任意」——**两轴正好对调**。 |
| **fp16** | `features和weight必须同dtype（均为float32或均为float16）` ✔ 支持 | 支持面 OK |
| **多批** | `B=batch` ✔ 原生带 batch | 形状 OK |
| **扫描序 first-K** | **完全没有这个概念**：它假定 `idx` 已经算好、`idx` 合法、`idx∈[0,M)` | **不能**。first-K 截断正是我们题的护城河，它一点都没碰。 |
| **`(-1,-1)` 填充** | 原文 `idx值必须在[0, M)范围内，由调用方保证不越界。` `M=0时idx无合法取值，算子将报错。` ⇒ **显式禁止 `-1`** | **不能**。它的契约与我们的 `(-1,-1)` 语义**直接冲突**，连"借鉴"都要反着来。 |
| **precision 一分不差** | 没有精度判据条款（不算权重与特征按什么精度混合） | 无法判 |

- **能抄的部分**：**`infershape` 对 `idx` 最后一维固定为 3 的推导写法**，以及 tiling_key 只有 `schMode` 一根 dtype 轴（`ASCENDC_TPL_DTYPE_DECL`/`_SEL`）的极简写法。**内层循环一行都不能抄**（它的内层是「3 次 gather + 加权」，我们是「扫到 K 个就停」）。
- **⚠️ 平台**：`op_kernel/arch35/three_interpolate_simt.h` 是 **arch35（950）SIMT 实现** ⇒ 主实现路径在 A2 上不可编译。

### 3.3 `objdetect/stack_group_points` —— PointNet++ 的 group 步骤，同样够不着

- **tiling_key 全文**（很短，逐字）：

```cpp
#define STACK_GROUP_POINTS_TPL_FP32 0
#define STACK_GROUP_POINTS_TPL_FP16 1

ASCENDC_TPL_ARGS_DECL(StackGroupPoints,
                      ASCENDC_TPL_DTYPE_DECL(schMode, STACK_GROUP_POINTS_TPL_FP32, STACK_GROUP_POINTS_TPL_FP16));

ASCENDC_TPL_SEL(ASCENDC_TPL_ARGS_SEL(ASCENDC_TPL_DTYPE_SEL(schMode, STACK_GROUP_POINTS_TPL_FP32)),
                ASCENDC_TPL_ARGS_SEL(ASCENDC_TPL_DTYPE_SEL(schMode, STACK_GROUP_POINTS_TPL_FP16)));
```

- **判**：**只有一根 dtype 轴**（`ASCENDC_TPL_DTYPE_DECL`），没有 shape 轴、没有策略轴 ⇒ **作为 §4 的"多轴"例子不合格**，只能当"最简形态"参考。算子本身是 grouping（吃采样点 + 邻域索引），**仍然在 `radius` 的下游**。
- **能不能直接用**：不能。它拿的是已算好的邻域索引。

### 3.4 唯一结构相似的：`image/points_in_polygons`（但 950-only、且输出契约相反）

- **核心循环结构（README 原文，非代码）**：`对矩形内每个像素点……若 v_c 不在三角形内部，则处理矩形内下个像素点`（rasterizer）；`按k=0、1、2、3遍历顶点，k-1按模4取值。命中顶点，或跨越边的交点横坐标与px精确相等时，立即结束该组合的遍历`（points_in_polygons）。
- **复杂度结构**：`O(N × M × 4)`，内层常数 4，**带提前退出**。我们的 `O(m × n / NB)` 内层是 `NB=2048`，**提前退出更值钱**（命中率 10~20% ⇒ 理论上 80~90% 的点集块可以只扫一半就跳）。⚠️ **但我们的契约禁止按 `ptr_x` 收窄点窗（§0.8 第 2 条：golden 是朴素全量扫）** ⇒ 「提前退出」只能发生在**单个查询内部**（凑满 K 就停），不能跨查询。
- **能不能直接用**：不能。① 产品支持表明确 `Atlas A2系列产品：×`（**要在 950 上跑**）；② 输出是稠密 `N×M` 二值矩阵，我们是 `(m, K)` 截断 + `(-1,-1)` 填充 ⇒ **输出契约相反**。
- **能抄的**：它把「逐点 × 逐候选 × 逐分量」拆成三段向量化批处理的**分块粒度选择**（读 `op_host/arch35/points_in_polygons_tiling_arch35.cpp` 可看它怎么定 tile —— 本轮未取到，见 §5 第 9 条）。

### 3.5 `image/rasterizer` —— 唯一的 `arch22`（=910B）点云族算子，但算法是 Z-buffer

- **平台**：目录里同时有 `op_host/arch22/rasterizer_tiling.cpp` 与 `op_host/arch35/...`、`op_kernel/rasterizer.h`（非 arch35）+ `op_kernel/arch35/...` ⇒ **它是本批里唯一有 A2 实现路径的点/三角面算子**。
- **功能（原文）**：`根据给定的三维空间中的点和面，获取屏幕中每个像素点的最小深度及其对应的面片索引`；Z-Buffer 更新规则 `若depth < z_min(x_i,y_i) 则 z_min ← depth; face_idx ← f`。
- **判**：这是 **scatter-min**（写端归约），我们是 **gather-first-K**（读端截断）。**算法族相反**，且它的写端是「每个像素一个 min」，我们是「每行 K 个槽」。**不能直接用**。
- **能抄**：`op_host/config/ascend910b/rasterizer_binary.json` + `rasterizer_simplified_key.ini` 是**A2 上注册 binary/简化 key 的实文件**——若 `arm` 轴要多实例化几份 binary，这是唯一能照抄的 A2 配置样例（本轮只列了文件名，未读内容）。

---

## §4 tiling key 多轴的真实写法

> 我们目前只有 `DT_X` / `SMALL_US` / `USE_CSR` 三根轴。以下 **6 个不同算子**的实例全部逐字，**没有一条是我拼的**。
> 共同点先说：**全部 `#include "ascendc/host_api/tiling/template_argument.h"`**，格式统一为
> `ASCENDC_TPL_ARGS_DECL(算子名, 轴声明...)` + `ASCENDC_TPL_SEL(ASCENDC_TPL_ARGS_SEL(...), ...)`。

### 4.1 轴声明有三种写法（这是我们之前不知道的）

**(a) 显式位宽整数轴** —— `ASCENDC_TPL_UINT_DECL(名字, 位宽, ASCENDC_TPL_UI_LIST, 值...)`

```cpp
// image/grid_sampler2_d/op_kernel/arch35/grid_sampler2_d_tiling_key.h （逐字）
#define GRID_SAMPLER_2D_BILINEAR 0
#define GRID_SAMPLER_2D_NEAREST 1
#define GRID_SAMPLER_2D_BICUBIC 2

ASCENDC_TPL_ARGS_DECL(GridSampler2D, ASCENDC_TPL_UINT_DECL(interpMode, 2, ASCENDC_TPL_UI_LIST, GRID_SAMPLER_2D_BILINEAR,
                                                           GRID_SAMPLER_2D_NEAREST, GRID_SAMPLER_2D_BICUBIC));

ASCENDC_TPL_SEL(ASCENDC_TPL_ARGS_SEL(ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY),
                                     ASCENDC_TPL_UINT_SEL(interpMode, ASCENDC_TPL_UI_LIST, GRID_SAMPLER_2D_BILINEAR),
                                     ASCENDC_TPL_TILING_STRUCT_SEL(GridSampler2DTilingData)),
                ASCENDC_TPL_ARGS_SEL(ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY),
                                     ASCENDC_TPL_UINT_SEL(interpMode, ASCENDC_TPL_UI_LIST, GRID_SAMPLER_2D_NEAREST),
                                     ASCENDC_TPL_TILING_STRUCT_SEL(GridSampler2DTilingData)),
                ASCENDC_TPL_ARGS_SEL(ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY),
                                     ASCENDC_TPL_UINT_SEL(interpMode, ASCENDC_TPL_UI_LIST, GRID_SAMPLER_2D_BICUBIC),
                                     ASCENDC_TPL_TILING_STRUCT_SEL(GridSampler2DTilingData)));
```

**(b) 位宽用宏常量写**（`ASCENDC_TPL_8_BW` 而不是裸 `8`），且**轴声明被包进一个宏**供复用 —— 这是多轴不炸的写法：

```cpp
// experimental/image/upsample_nearest3d/op_kernel/arch35/upsample_nearest3d_tiling_key.h （逐字）
#define SCH_MODE_0 0 // 纯copy模板
#define SCH_MODE_1 1 // dhw 分线程， nc拉成一维
#define SCH_MODE_2 2 // cdhw 分线程, 和竞品一致
#define SCH_MODE_3 3 // ncdhw 分线程
#define SCH_MODE_4 4 // simd模板

#define UPSAMPLE_NEAREST3D_TPL_KEY_DECL()                                                                   \
    ASCENDC_TPL_UINT_DECL(schId, ASCENDC_TPL_8_BW, ASCENDC_TPL_UI_LIST, SCH_MODE_0, SCH_MODE_1, SCH_MODE_2, \
                          SCH_MODE_3, SCH_MODE_4),                                                          \
        ASCENDC_TPL_UINT_DECL(isUint32, ASCENDC_TPL_8_BW, ASCENDC_TPL_UI_LIST, 0, 1)

#define UPSAMPLE_NEAREST3D_ELSE_TPL_KEY_SEL()                                             \
    ASCENDC_TPL_UINT_SEL(schId, ASCENDC_TPL_UI_LIST, SCH_MODE_1, SCH_MODE_2, SCH_MODE_3), \
        ASCENDC_TPL_UINT_SEL(isUint32, ASCENDC_TPL_UI_LIST, 0, 1)

ASCENDC_TPL_ARGS_DECL(UpsampleNearest3d, UPSAMPLE_NEAREST3D_TPL_KEY_DECL());
ASCENDC_TPL_SEL(ASCENDC_TPL_ARGS_SEL(UPSAMPLE_NEAREST3D_COPY_TPL_KEY_SEL()),
                ASCENDC_TPL_ARGS_SEL(UPSAMPLE_NEAREST3D_SIMD_TPL_KEY_SEL()),
                ASCENDC_TPL_ARGS_SEL(UPSAMPLE_NEAREST3D_ELSE_TPL_KEY_SEL()));
```

**这条的要点**：`_ELSE_` 那个 `ARGS_SEL` 里**两个轴都是多值列表**（`SCH_MODE_1,2,3` × `0,1`），一个 `ARGS_SEL` 就覆盖 6 个组合 ⇒ **不需要写 6 条**。我们目前三轴若是一条一条枚举，会指数爆炸，这里给了正确写法。

**(c) dtype 轴**（最简，`stack_group_points`，§3.3 已列全文）—— 只有一根轴时用 `ASCENDC_TPL_DTYPE_DECL` / `_SEL`，**不写 `TILING_STRUCT_SEL`、不写 `KERNEL_TYPE_SEL`**。

### 4.2 六轴（`formatMode` × `idxBit`）与 host 侧取值

```cpp
// image/extract_image_patches/op_kernel/arch35/extract_image_patches_tiling_key.h （逐字，4 条 ARGS_SEL 略 3 条）

ASCENDC_TPL_ARGS_DECL(ExtractImagePatches,
                      ASCENDC_TPL_UINT_DECL(formatMode, 2, ASCENDC_TPL_UI_LIST, EXTRACT_IMAGE_PATCHES_TPL_FORMAT_NHWC,
                                            EXTRACT_IMAGE_PATCHES_TPL_FORMAT_NCHW),
                      ASCENDC_TPL_UINT_DECL(idxBit, 1, ASCENDC_TPL_UI_LIST, EXTRACT_IMAGE_PATCHES_TPL_IDX_64BIT,
                                            EXTRACT_IMAGE_PATCHES_TPL_IDX_32BIT));

ASCENDC_TPL_SEL(
    ASCENDC_TPL_ARGS_SEL(ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY),
                         ASCENDC_TPL_UINT_SEL(formatMode, ASCENDC_TPL_UI_LIST, EXTRACT_IMAGE_PATCHES_TPL_FORMAT_NHWC),
                         ASCENDC_TPL_UINT_SEL(idxBit, ASCENDC_TPL_UI_LIST, EXTRACT_IMAGE_PATCHES_TPL_IDX_64BIT),
                         ASCENDC_TPL_TILING_STRUCT_SEL(ExtractImagePatchesTilingData)),
    ...);
```

**这文件头注释还给了两条纪律（逐字）**：

```
 * TilingKey 编码场景模式（format + idxBit），禁止枚举 dtype。
 * dtype 由 DTYPE_ 宏自动实例化，每种 dtype 编译独立 binary。
```

⇒ **不要把 dtype 写进我们的 `arm` 轴**（我们已有 `DT_X`），否则 binary 数 = 策略数 × dtype 数。

### 4.3 双轴（`dType` × `maskInput`）—— 轴可以是纯布尔

```cpp
// experimental/image/flood_fill/op_kernel/flood_fill_tiling_key.h （逐字）
ASCENDC_TPL_ARGS_DECL(FloodFill,
                      ASCENDC_TPL_UINT_DECL(dType, 2, ASCENDC_TPL_UI_LIST, FLOOD_FILL_TPL_UINT8, FLOOD_FILL_TPL_INT32,
                                            FLOOD_FILL_TPL_FLOAT32),
                      ASCENDC_TPL_UINT_DECL(maskInput, 1, ASCENDC_TPL_UI_LIST, 0, 1));

ASCENDC_TPL_SEL(ASCENDC_TPL_ARGS_SEL(ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_MIX_AIV_1_0),
                                     ASCENDC_TPL_UINT_SEL(dType, ASCENDC_TPL_UI_LIST, FLOOD_FILL_TPL_UINT8),
                                     ASCENDC_TPL_UINT_SEL(maskInput, ASCENDC_TPL_UI_LIST, 0, 1)),
                ASCENDC_TPL_ARGS_SEL(ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_MIX_AIV_1_0),
                                     ASCENDC_TPL_UINT_SEL(dType, ASCENDC_TPL_UI_LIST, FLOOD_FILL_TPL_INT32),
                                     ASCENDC_TPL_UINT_SEL(maskInput, ASCENDC_TPL_UI_LIST, 0, 1)),
                ASCENDC_TPL_ARGS_SEL(ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_MIX_AIV_1_0),
                                     ASCENDC_TPL_UINT_SEL(dType, ASCENDC_TPL_UI_LIST, FLOOD_FILL_TPL_FLOAT32),
                                     ASCENDC_TPL_UINT_SEL(maskInput, ASCENDC_TPL_UI_LIST, 0, 1)));
```

**要点**：`maskInput` 就是 `0/1` ——**一根轴不必是"模式"，可以是"有没有某个可选输入"**。投影到我们：`HAVE_PTR_X`（单批 vs 多批）完全可以是一根轴，而不是运行时 `if`。

### 4.4 host 侧怎么把 shape 变成轴值（**唯一完整逐字范例**）

```cpp
// image/extract_image_patches/op_host/arch35/extract_image_patches_tiling.cpp L468–L472 （逐字）
uint64_t formatMode = pi.isStorageNhwc ? EXTRACT_IMAGE_PATCHES_TPL_FORMAT_NHWC :
                                       EXTRACT_IMAGE_PATCHES_TPL_FORMAT_NCHW;
uint64_t idxBit = use32Bit ? EXTRACT_IMAGE_PATCHES_TPL_IDX_32BIT : EXTRACT_IMAGE_PATCHES_TPL_IDX_64BIT;
uint64_t tilingKey = GET_TPL_TILING_KEY(formatMode, idxBit);
context->SetTilingKey(tilingKey);
```

**这就是我们从没写过的四行。** 注意：**没有 `ASCENDC_TPL_SEL_PARAM`**（我们用 `ASCENDC_TPL_SEL_PARAM(context, DT_X)`），而是**手算 key 再 `SetTilingKey`** ⇒ 两条路都合法，后者更容易按预算条件选臂。

### 4.5 kernel 侧怎么分派（与 softmax 一致的两种写法）

- `ops-cv`：`ASCENDC_TPL_TILING_STRUCT_SEL(XxxTilingData)` 把 tiling 结构体也编进 key（**我们没有这一项**）。
- `cann-samples` softmax：`enum class SoftmaxTilingKey { SINGLE_TAIL, FULLLOAD_WITH_DB, FULLLOAD, GENERAL }` + `if constexpr` 分派，host 侧返回枚举、kernel 侧模板特化。

### 4.6 对我们 `arm` 轴的具体设计（**这是 §5 第 1 条的依据**）

```
ASCENDC_TPL_ARGS_DECL(Radius,
    ASCENDC_TPL_DTYPE_DECL(DT_X, DT_FP32, DT_FP16),           // 已有
    ASCENDC_TPL_UINT_DECL(arm, 3, ASCENDC_TPL_UI_LIST,
        ARM_SCALAR, ARM_SCAN, ARM_SEGVEC, ARM_CELLS),          // 新增：4 个"设计"
    ASCENDC_TPL_UINT_DECL(wideAxis, 1, ASCENDC_TPL_UI_LIST, 0, 1),  // 新增：20/40 块，编译期定死
    ASCENDC_TPL_UINT_DECL(useCsr, 1, ASCENDC_TPL_UI_LIST, 0, 1));   // 已有
```
`ASCENDC_TPL_ARGS_SEL` 里 `ASCENDC_TPL_UINT_SEL(arm, ASCENDC_TPL_UI_LIST, ARM_CELLS)` 这类**每臂一条**，与 `flood_fill` 同构。
`ARM_CELLS` / `ARM_SEGVEC` 的内部 `blockDim`、`NB`、`T` 全部是模板常量 ⇒ 编译器可以把 `blockDim`、`NB` 直接折叠成循环边界（这正是 `GetTilingKey` 换 `if constexpr` 的收益来源，也是官方所有 arch35 算子的写法）。

---

## §5 动作清单（**按「预期增益 ÷ 工时」排序，共 10 条**）

> 增益口径一律给**倍数**（`t/tbest` 变化），依据列注明「官方量化数」还是「同形对照」。
> 「本地可验」= 能否用 `_suite_vec.py` / hostsim 在**本机**证明语义或收益；**本机无 NPU，一切性能只能判题机测**。

### ① `arm` 轴：把运行时 `if` 路由改成编译期模板轴（**最优先**）

- **哪个文件哪个函数**：`ops/radius/<新包>/op_kernel/tiling_key_radius.h`（新增 `arm` / `wideAxis` 两根 `ASCENDC_TPL_UINT_DECL`）；`op_host/radius.cpp` 的 `RadiusRunRange`（现 L1798–1867，7 条运行时分支）改为算 `arm` 值 + `GET_TPL_TILING_KEY(...)` + `context->SetTilingKey(...)`（照 §4.4 逐字四行）；`op_kernel/radius.cpp` 用 `if constexpr` 分派到 4 个模板实例。
- **影响哪几格**：**全部 8 格**（每格只跨一次 arms 边界，但每个臂的内层循环都拿到常量 `blockDim`/`NB`）。预估 **µs 四格 1.05–1.15×、ms 四格 1.10–1.25×**。依据：**官方量化**——`extract_image_patches` 的 `idxBit` 轴证明「轴值由容量上界决定、由 host 算」是标准做法；`upsample_nearest3d` 的 `schId` 轴证明「一个轴 = 一个算法设计」是官方范式。**我们的运行时 `if` 有 7 条，且 `RadiusCellUB` 里 `cap = 4096` 之类是常量 ⇒ 现在只是因为分支在运行时才没被折叠。**
- **本地可验**：**语义可验**（`_suite_vec.py` 29 用例，但 §4(d)/⑳ 提醒：本地 stub 对 `tiling_key_*.h` **零校验**，且门禁全跑 `bn=1`）。**性能不可验**，必须判题机。
- **风险 / 反证条件**：① binary 数 = arms × dtype × wideAxis，源码体积与编译时间上涨（红线 **<390 KB**，404 KB 就全 8 格超时）；② **反证条件**：若判题机 µs 四格 `c1` 恶化 >0.15 µs 且 `c7` 不动 ⇒ 是 binary 膨胀/icache 税，不是路由收益，回滚。③ 若某格读数完全不变 ⇒ 说明该臂根本没进（**必须插桩报每臂执行计数**，见 `AGENTS.md` ⑳ 的 `v1231` 教训）。

### ② 「计数」改走向量：`rsvdCnt` 不回标量，用 `Compare→Cast→ReduceSum` + `Brcb` 出计数

- **哪个文件哪个函数**：`op_kernel/radius.cpp` 中所有 `GatherMask(..., rsvdCnt)` 之后读 `rsvdCnt` 的地方（`RadiusGridScan` / `RadiusVecGateScan*` / `RadiusScanQuery` 的压实段），以及 `RadiusCellRows` 的标量写回段。替换为 `cann-samples` `ReduceToFirstBlock<false>` 的逐字结构（§1 第 1 行），下游 `Sub/Mul/DataCopyPad` 的源 `blkStride/repeatStride` 写 0 复用首 32 B。
- **影响哪几格**：**c1/c2/c7/c8**（µs 四格，共因「每查询一次 V→S」）。预估 **1.3–1.45×**。依据：**官方量化**——`softmax v02→v03` 去掉同一结构的 `GetValue` 等待 = `27.716→19.004`（**1.459×**）、长行 `172.016→120.284`（**1.430×**）。我们每查询硬价 ≈1240 cycle 里，「V→S 等待 + 逐命中标量取下标」占 ≈0.7 µs/查询（`FACTS` 段③）。
- **本地可验**：**语义可验**（29 用例 + `bn=40` 8/8）。**数值精度可验到位**（`rsvdCnt` 与 `ReduceSum` 的计数应逐位相等，可本地断言）。**性能不可验**。
- **风险 / 反证条件**：① `ReduceSum` 走 fp32 计数在 `count > 2^24` 时不精确 —— 我们的 `NB=2048`、每块至多 2048 命中，安全；② **反证条件**：若 µs 四格合计改善 <0.3 µs ⇒ 「等待已被别的流水盖住」，则此结构在我们这里不是瓶颈，**应立即停这条路**（对照 `v05` 的「归约次数减少只值 3.2%」）。③ 若 `c2` 单独恶化 >0.4 µs 而 `c1/c7/c8` 改善 ⇒ 先怀疑窗口（`c2` 是窗口计），不得当成机制失败。

### ③ UB 原地复用：把 `dist`/`term`/`work` 三区合并，推高 `cap` 的容量边界

- **哪个文件哪个函数**：`op_kernel/radius.cpp` 的 `RadiusCellUB` 布局函数（现 `dist`/`term`/`work` 各 cap 4096 float ⇒ 3×16 KB）。按 `cann-samples v04` 的「输入/中间/输出顺序复用同一块」+ 「时段不重叠的归约结果共用 32 B」重排，并把 UB 预算写成 `2*B + Q + 256 + 3*32` 那种**带名字的公式**（§1 第 3 行）。
- **影响哪几格**：**c4/c5/c6**（ms 四格，`cap`/`T_max` 直接是每核工作集）。预估 **1.15–1.4×**。依据：**官方量化**——同样的「只改 UB 复用、不改算法」使 `16384` 列从整行单缓冲转双缓冲，`94.688→56.432`（**≈40%**），容量边界 `10176→16384`（+61%）。我们的 `cap` 若能 +50%，`⌈n/cap⌉` 的块数直接降档。
- **本地可验**：**部分可验**——`FACTS` 里 `T_max = min(4, 4096 // al)` 是布局算出来的，本地能断言新布局的字节数与 `al` 上界；**`c5` 的 `al = 2176 > 2048` 天天在跑**（`poolcount`），所以本地必须用 `al=2176` 那档回放。
- **风险 / 反证条件**：① **c6 每核 `packet+slab = 4096 float` 已贴顶，谁抬 c6 每核工作集谁先崩在 c6**（`v1702-bd20all` 的 c6 RE）⇒ 必须对 `c6` 档**只减不增**；② 32 B 写粒度对齐（`AGENTS.md` §4 第 1 条），本地 shim 100% 全绿、真机炸；③ **反证条件**：若块数减少但 c4/c5 读数不变 ⇒ 块访问不是瓶颈（与 `NB 2048→4096` 那条真赢相矛盾，应回查 `perCore` 门）。

### ④ `Gather` 的 `count==0` 当 NOP：零命中查询直接跳过，不再分支

- **哪个文件哪个函数**：`RadiusScanQuery` / 向量扫描段里「本块 0 命中」的判定与后续 `Gather`/写回。
- **影响哪几格**：**c3/c4/c5/c6**（稀疏 ⩾ 判题命中率 10~20% ⇒ 大量块 0 命中）。预估 **1.02–1.08×**（小）。依据：**官方原文**（§1 第 9 行）：`当参数count或repeatTime取值为0时，不会执行计算操作，不会对目的操作数进行写入，该接口将被视为NOP`，且 A2 在支持列表内 ⇒ 可以**无条件发**，省掉一条分支与一次同步。
- **本地可验**：语义可验（NOP 不写目的，本地可断言目的区不变）。
- **风险 / 反证条件**：① 只在 `count` **真的是运行时 0** 时省;若我们靠掩码全 0 表达「无命中」，`GatherMask` 不是这个语义（它返回 `rsvdCnt=0`，仍会写 0 个元素，但**不保证是 NOP**）⇒ 本条只适用 `Gather`，不适用 `GatherMask`；② 反证条件：µs 四格 <0.05 µs 变化（低于 `c1` 重复性 ±0.05）⇒ 值 0，不发。

### ⑤ 用 `CreateVecIndex` 出下标向量，替代「逐命中标量取下标」

- **哪个文件哪个函数**：逐命中取出下标那一段（现在 `GatherMask` 压实 → `rsvdCnt` 回读 → 逐命中标量取下标，`FACTS` 段③ ≈0.7 µs/查询）。
- **影响哪几格**：**c1/c2/c7/c8**。预估 **1.05–1.15×**（与 ② 合起来才有量级）。依据：**官方** `CreateVecIndex` A2 支持（§1 第 10 行）+ `Gather` 偏移是**字节**且 fp32 一次 64 lane（§1 第 9 行）⇒ `idx*4` 后一次 `Gather` 取 64 个下标。
- **本地可验**：语义可验。
- **风险 / 反证条件**：① `v640 (CreateVecIndex + int32 Muls)` 首格 RE 的前科，但 `v719` 证明 `Adds<int32>` 可用 ⇒ **只用 `CreateVecIndex` 出向量、不接 `Muls`**，用 `Adds` 做基址偏移；② `Gather` **不支持同址**（源≠目的）；③ 反证：若 `c1` 不动而 `c7` 恶化 ⇒ 是 `Gather` 的 8-DataBlock 粒度浪费（我们每查询只取 K≤64 个），应改 `GatherMask` 直出。

### ⑥ 每次 Counter 模式 `GatherMask` 之后**显式重设** Counter 模式

- **哪个文件哪个函数**：所有 `reduceMode=true` 的 `GatherMask` 调用点之后（`RadiusGridScan` / `RadiusVecGateScan*`）。
- **影响哪几格**：**全部 8 格**（正确性风险 > 性能）。预估收益 **0 或正**，但**这是一条静默 bug 的兜底**。依据：**官方约束原文**（§1 第 8 行）：`若调用该接口时配置为Counter模式，在调用该接口后需要显式设置回Counter模式（接口内部执行结束后会设置为Normal模式）。`
- **本地可验**：**不可验**（本地 shim 是自写的宽松实现，不模拟模式副作用 ⇒ `AGENTS.md` §4(d) 的盲点清单第 4 条）。
- **风险 / 反证条件**：若我们**从来只在一次调用里用 Counter 模式**，本条为无害确认，值 0；若「一段里连发两次」⇒ 第二次实际是 Normal，`repeatTimes` 语义变了，**这才是要修的真 bug**。反证条件：判题机出现「掩码数对、取出的元素数对不上 `rsvdCnt`」这类症状。

### ⑦ 结构体瘦身：`TilingData` 与 kernel 内的局部 struct 压到 <64 B

- **哪个文件哪个函数**：`op_kernel/radius_tiling.h` / `tiling_key_radius.h` 里的 tiling 结构体；kernel 内按值传的结构体（`a.seg` 那类聚合）。
- **影响哪几格**：**ms 四格**（标量读次数 ∝ 结构体字段跨 cacheline 拆分）。预估 **1.05–1.15×**。依据：**官方量化**（`scalar_story`）：`Load/Store 指令占比超过 30% 是 ScalarBound 的主因`；`结构体大小应小于 64 B（1 个 cacheline），最大不超过 128 B`；实测 `Scalar −33.22% & 端到端 −14.74%`（FIA）、`Scalar −50.15% & 端到端 −10.37%`（QbMM），总结 `Scalar 耗时可降低 30%-50%，端到端性能提升 3%-27%`。⇒ **端到端只值 3~27%，且那是 950 的数**，所以倍数只敢报 1.05–1.15×。
- **本地可验**：字节数可验（`sizeof` 断言）。
- **风险 / 反证条件**：① 改 tiling 结构体要**同时改 host 与 kernel**，且我们只上传 4 个文件，**字段增删必须两边同步**，否则判题机编译或错位；② 反证条件：`sizeof` 已经 ≤64 B ⇒ 本条值为 0，直接删掉不派工。

### ⑧ `points_in_polygons` 的 tiling 分块粒度：取它 `op_host/arch35/..._tiling_arch35.cpp` 的 tile 常量

- **哪个文件哪个函数**：`op_host/radius.cpp` 的 `NB` 选择段（现 `NB` 默认 2048，`k<64 ∧ D=2 ∧ !fp16 → 512`，`(qs1-qs0)*a.k > 1000 → 4096`）。
- **影响哪几格**：**c4/c5/c6**。预估 **1.0–1.1×**（本轮**未取到该文件内容** ⇒ 只能说"去取一次看看"）。依据：同形对照——它是官方唯一「逐查询 × 逐候选 × 逐分量」三段向量化的算子，其 tile 粒度选择对我们是直接可比量。
- **本地可验**：语义可验；性能不可验。
- **风险 / 反证条件**：① 它是 950-only，**tile 常量可能贴着 950 的 UB/带宽**，不能照抄数字；② 反证条件：拿到的常量与我们现有 `2048/512/4096` 同一档 ⇒ 本条值 0，删。

### ⑨ `arm` 轴的 `wideAxis`：把 `blockDim=20/40` 从运行时钳位变成编译期常量

- **哪个文件哪个函数**：`op_host/radius.cpp` L112–152 的 `blockDim = min(AIV核数, m)` 再被 `wide_axis` 钳到 20；kernel 里所有依赖 `blockDim` 的 `⌈m/B⌉` 与分区公式。
- **影响哪几格**：µs 四格（现 20 块）+ ms 四格（现 40 块）。预估 **1.0**（**本条预期收益不确定，故意排在后面**）。依据：官方 `upsample_nearest3d` 用 `isUint32` 这种"编译期定死一个 bool"的做法，说明把配置量做进 key 是常规操作；但**我们的 `t0(B)` 三点（`t0(1)=3.547`/`t0(20)=5.090`/每块 ≈0.363 µs）说明块数是机身因变量，不是独立旋钮**（`AGENTS.md` §0.5 第 2 条）⇒ **机身没改写之前，本条几乎必定是 0。**
- **本地可验**：不可验。
- **风险 / 反证条件**：① `v1702-bd20all` 已证 40→20 会让 ms 四格变慢且 **c6 RE** ⇒ 绝不能全局改块数；② 反证条件：若 `arm` 轴落地后读数与不落地**逐格相同** ⇒ 编译器本来就把 `blockDim` 折叠了，本条作废。

### ⑩ 反面教材立项：把「减少切入次数」这类改动**先算量级再动手**

- **哪个文件哪个函数**：不指定文件，是**流程纪律**——凡「减少归约次数 / 减少屏障 / 段压实开关 / 减少 `GatherMask` 调用次数」类候选，在 `NOTES.md` 里先写清「它改变的是哪个量的数量级」。
- **影响哪几格**：全格（防止把 3.2% 的动作当成大改）。预估 **0**。依据：**官方量化反例**（`cann-samples` v05，§1 第 4 行）：`长行从 116.664 降到 112.984 us（约 3.2%），样本范围有交叠……归约次数减少不等于更快`；且 `cann-samples` 自己把 <1 µs 的差判为噪声。我们的对照：`v648`（1301.435/905.759）vs `v741`（1302.202/908.093）——**段压实开关零影响**，同一课。
- **本地可验**：不适用。
- **风险 / 反证条件**：这条的风险是**它会被当成"不发炮"的借口**。反证方式：若某候选的预估倍数 ≥1.15× 且依据是官方量化数（如 1.459× / 40%），则本条不适用，正常发炮。

---

## §6 空手清单（**拉下来了、但确实没有可用东西的**）

按纪律**不许空**，逐个写实际落盘体积（`--depth 1 --filter=blob:none --sparse` 后的工作树体积 / `.git` 体积）。

| 仓 / 目录 | 工作树 | `.git` | 拉了但没用的原因 |
|---|---|---|---|
| `cann-learning-hub` 全仓 | **0.3 MB** | 1.2 MB | 4770 个文件在 tree 里，但**内容 99% 是教程/博客**。逐个查过 md 文件名：`blogs/inference/*`（模型推理）、`blogs/training/*`、`quick_start/*`、`contrib/tutorials/*`。**唯一 910B 文档** `contrib/tutorials/data_structures_compute/08_engineering_deployment_and_perf_analysis/910b_guide.md` 正文是环境与编译步骤（`npu-smi info`、`source set_env.sh`、`build_ops.sh`），**零性能内容**（全文 4024 B）。性能相关博客（`scalar_npu_operator_performance_optimization`、`reg_vector_programming_optimization`）**都是 950 / RegBase 题材**，与 `cann-samples/scalar_story` 重复且不可迁。**⇒ 无可用条目。** |
| `asc-devkit` 全仓（除 API 文档外） | **0.2 MB** | 4.1 MB | 我用 `git show` 按需取了 3 个 doc（`GatherMask` / `Gather` / `CreateVecIndex`，已进 §1 第 8–10 行），**其余 4.1 MB 的 `.git` 里全是 API 文档 + `impl/` 头文件**。真正想要的两样东西**都没有**：① **累加/前缀和原语**（用来「不给逐命中编号而向量化序号」）——`docs/zh/**` 里没有 `CumSum`/`PrefixSum`/`Scan` 条目；② **`ASCENDC_TPL_*` 的实例**——`asc-devkit` 是语言/类库仓，**不含算子 tiling key**（§4 的实例全部来自 `ops-cv`）。**⇒ 只有 3 条 API 事实可用。** |
| `ops-cv` 的 `experimental/objdetect/`（`c_io_u`、`roi_align_grad`、`roi_align_v2`） | 未落盘（无 blob） | — | 目录名看着像点云，实为**2D 检测框**算子（IoU / RoI Align）。`roi_align_grad` 与 `hit_or_miss` 两个 tiling_key 文件里**连 `ASCENDC_TPL_ARGS_DECL` 都没有**（`decl=0`），不构成 §4 素材。**⇒ 无。** |
| `ops-cv` 的 `image/` 下 50 余个 resize/upsample 算子 | 未落盘（无 blob） | — | 全部是 2D/3D 图像缩放，**采样语义（双线性/最近邻）与半径查询无关**。只从 tiling_key 里取了 3 个多轴范例（`grid_sampler2_d` / `crop` / `extract_image_patches`），已进 §4。**⇒ 除 tiling key 范例外的正文无。** |
| `ops-math`、`opbase` | **未克隆** | — | **时间不够（90 min 上限）**，这是本轮**最明确的缺口**。按优先级表它们是 5 号位，且是最可能补出「多轴 tiling key 的更多算子」、「`GetWorkspaceSizes` 的规范写法」、「`opbase` 的 UB 对齐/`PipeBarrier` 约定」的地方。**§4 的「≥3 个算子」已由 `ops-cv` 的四例满足（6 个算子），所以没有阻塞 §4，但 `opbase` 的对齐纪律仍是空白。** |
| `cann-samples` 的 `Samples/1_Features/system_optimization/tail_rebalance`、`instruction_optimization/*`（`n_buffer`、`unit_flag`）、`Samples/2_Performance/simt_*_story`、`softmax_membase_story/src/v05|v06` 的逐字表 | 已落盘（属于 129.8 MB 里） | 93.4 MB | **已克隆、未读**（时间不够）。其中：`simt_*_story`（GridDim 扫描 / SIMT scatter）**是 950 SIMT 题材，A2 无 SIMT ⇒ 不可迁**（`simd_vf_constraints` 已确认 `__simd_vf__`/`asc_vf_call` 是 950-only）；`instruction_optimization` 的 `n_buffer` / `unit_flag` 是**流水深度类旋钮，属 `AGENTS.md` §0.5 第 3 条已闭线**（屏障/流水已判负）。**`tail_rebalance` 与 v05/v06 逐字表是真实缺口**，下一轮该先补这两个。 |
| `cann-samples` 全仓的 `ASCENDC_TPL_ARGS_DECL` / `ARGS_SEL` / `KERNEL_TYPE_SEL` | 已落盘 | — | **全仓 0 命中**（1297 个文件内容级检索，`grep` 工具）。这条很重要：**调优知识库本身不含任何 tiling key 多轴范例 ⇒ §4 只能去 `ops-cv` 拿**，这是本轮分工的实证。 |

**合计落盘**：`cann-samples` **129.8 MB / 1297 文件**；`ops-cv` **0.2 MB 工作树 + 1.3 MB `.git`**（81 个 tiling_key 头文件已逐个 `git show` 取全，存于 `build/distill/_out/tk/`）；`asc-devkit` **0.2 MB + 4.1 MB**；`cann-learning-hub` **0.3 MB + 1.2 MB**。
**一个克隆都没删**（按纪律）。

---

## 附：本轮留下的可复用产物（都在 `build/distill/` 下，新建、未改任何既有文件）

| 路径 | 内容 |
|---|---|
| `build/distill/_repo/` | 四个浅克隆（只读打开过，未执行任何脚本） |
| `build/distill/_out/tk/` | `ops-cv` 全部 **81 个 `tiling_key_*.h`** 的原始内容（文件名用 `__` 代替 `/`） |
| `build/distill/_out/dk_*.md` | `asc-devkit` 的 `GatherMask` / `Gather` / `CreateVecIndex` 中文 API 文档原文 |
| `build/distill/_out/eip_tiling.cpp` | `extract_image_patches` host tiling（含 `GET_TPL_TILING_KEY` 四行） |
| `build/distill/_out/lh_*.md` | `cann-learning-hub` 抽出的 910B 文档（**内容无用**，见 §6） |
