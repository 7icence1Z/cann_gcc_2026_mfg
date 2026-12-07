# 32 · whu 收尾小件与 beizhi 入口逐行

> 读的范围（共 1,478 行，全部 Read 原文）：
> whu：`pinv_local.h` 545 行（全文）、`pinv_cube_residual.h` 223 行（全文）、`pinv_contract.h` 187 行（全文）、
> `pinv_wide.h` 39 行、`pinv_vector_precision.h` 31 行、`linalg_pinv_tiling.h` 20 行、`tiling_key_linalg_pinv.h` 26 行。
> beizhi：`linalg_pinv.cpp` 340 行（全文）、`tiling_key_linalg_pinv.h` 38 行、`linalg_pinv_tiling.h` 29 行。
> 前置依赖：12 号（whu DSL 生成特征）、09 号（四份对照）、26 号（beizhi 全部策略类）。

---

## 〇、先回答指定的血缘问题：pinv_local.h 是谁的手笔

**结论：whu 提交版 pinv_local.h 与"大爱仙尊"两份历史包里的同名文件是同一份文件，只差换行符；不是重写。**

证据（md5 实测）：
- `大爱仙尊pinv_20261102_submission/code/op_kernel/pinv_local.h`：`1e5d0812016c39ac24964279425df8a6`
- `大爱仙尊pinv_20261108/op_kernel/pinv_local.h`：`1e5d0812016c39ac24964279425df8a6`（与 1102 逐字节相同）
- `whu_hyosungsink/code/pinv/op_kernel/pinv_local.h`：`4c7ecec495cfabb858b145bf6725bde9`

三者都是 545 行；diff 显示 1,545c1,545 全行不同，但 `tr -d '\r'` 后再 diff **输出 0 行**——
差异纯粹是 CRLF/LF 换行符，内容逐字节一致。⇒ 同一份文件的三处拷贝。

再判断它和 12 号分析的"生成式 DSL"家族的关系（同源但不同产线）：
- 12 号给的三条生成特征（`1.000000e+00f` 字面量、自增后缀变量名、下标全展开成整数算术）在 pinv_local.h **一条都没有**。
- 反而是手写特征密集：`static_assert(LOCAL && !WAVE, "LocalPinv requires the serial local template")`（pinv_local.h:8）
  带人话报错串；`Row()/ReadRow()/SaveRow()` 这类语义化成员（:34-42）；常量注释
  `kSplitFactor = 4097.0f; // 2^12+1 splits an FP32 significand`（pinv_contract.h:19）。
- 但共享同一套 `pinv::` 常量命名空间（pinv_contract.h），`kDirectGateSquared=0.81f`（:24）、
  `kJacobiSweeps = 40`（:31）等与 DSL 侧同一份头文件。⇒ **同一个项目里的手写产线**，DSL 是生成产线，两者并行存在。

---

## 一、实现方式

### 1.1 pinv_local.h：串行"驻留式"Jacobi + 快速消元双保险（545 行）

- `template <bool WAVE, bool LOCAL>` + `static_assert(LOCAL && !WAVE, ...)`（:6-8）：这个类**只**允许在
  LOCAL=1/WAVE=0 的模板实例里编译。WAVE 参数在这里是死参数，但保留签名与兄弟类一致——同一模板声明
  （tiling_key_linalg_pinv.h:6-13 定义 COMPACT/TAIL/WAVE/LOCAL/GROUP/PIPELINE/WINDOW/CUBE 八个 bool 位）派生出一组类，
  每个类用 static_assert 圈死自己合法的组合。**反面**：8 个 bool 位理论 256 组合，靠 ASCENDC_TPL_SEL 白名单
  （tiling_key_linalg_pinv.h:15-26，恰 10 个变体）约束，白名单外的组合是编译期查不到的（host 选型决定），错一个位就落进错误内核。

- 同步原语压缩成两个字母：`VS()`=SetFlag+WaitFlag(HardEvent::V_S)、`SV()`=S_V（:20-21）。
  全文用 `VS(); x.GetValue(...)` 的节奏手工排布 V→S→V 往返。

- `Load`（:22-26）做完 MTE2 后**连等两个事件**：MTE2_V 和 MTE2_S——因为后续既可能跑向量指令（Abs/Muls）
  也可能跑标量 GetValue。**反面**：只等 MTE2_V 是常见错法，随后 `GetValue` 读到旧值的 bug 难复现。

- 行存取双形态：`ReadRow/SaveRow` 按 `t.local` 分岔——local 时行常驻 UB 直接 DataCopy，否则换入/换出 GM workspace（:35-42）。
  `Row(i)` 就是 `matrix[i * stride]`（:34）。同一份代码覆盖两种内存布局，靠 tiling 字段切换。

- `Dot`（:43-48）：`r8 <= 64` 用 `WholeReduceSum` 一级，否则 `ReduceSum` 二级。r8=(rows+7)/8*8 是行宽 8 对齐。

- `CacheNorms`（:49-58）：parallel 时按 `GetBlockIdx()` 起步、`PinvVectorBlockCount()` 步进分摊列；范数写在行尾附加槽
  `x.SetValue(s, a)`（s = r8 + k8，行数据后接的单位区）。**这是"给每行数据追加 k8 个元数据槽"的行内记账法**，
  后续 Jacobi 内环就不用重算 ‖x‖²（:499-500 cached 分支只算 h=Dot(x,y)，a、d 直接取槽）。

- 快速消元三胞胎（核心资产）：
  1. `QuickLocalInverseLegacy`（:213-283，cols 33-96）：[A|I] 增广一次载入 UB
     （DataCopyPad 二维参数 `dstBurstStride=(stride-r8)/8` 跳到行尾身份区，:218-219），原地 Gauss-Jordan；
     每步用 `Gather(norms, matrix, indices, p*sizeof(float), t.cols)` 把第 p 列抽出来（:235），
     `WholeReduceMax` 带 64 位活跃掩码 `limit & (~uint64_t(0) << p)` 一次拿到最大值+下标
     （:238-240，cols≤64 时下标在 `red.ReinterpretCast<uint32_t>().GetValue(1)`，:247）；
     消元用 `Brcb` 把负系数广播 + `MulAddDst` 秩-1 更新一次打完 8 段（:258-264，掩码 64 列分块循环）。
     收尾：身份区平方和 `Mul(lowMatrix, matrix[r8+col], matrix[r8+col], ...)`（:268-271）得 inverseTotal，
     验收 `inverseTotal * cutoff * cutoff < pinv::kDirectGateSquared`（0.81，:275）。
  2. `QuickLocalInverseLogicalGeometry<PAD, ALIGNED, PACKED>`（:284-384，cols 40-64）：
     constexpr `r8 = PAD, stride = 2*PAD + 8`（:286），PAD 按 40/48/56/64 分档（:390-395）——
     **模板常量化步距**而不是运行时变量，让 MulAddDst 的 repeat stride 全部编译期确定。
     ALIGNED=cols%8==0 走 PACKED 紧排因子（Brcb 步距 {1,8}，:349-352），否则 {2,16} 交错排。
     活跃位从 `available` 掩码维护（:306,332 `available &= ~(uint64_t(1) << pivot)`）。
     `TILING_KEY_VAR & PINV_KEY_TAIL` 时用 `GetReduceReduceMaxMinSpr` 直出 max+index（:318-330），免标量读回。
     身份区按**列式**放：`data[pivot * stride + r8 + p] = 1.0f`（:342，行=pivot 存单位阵第 p 列），
     消元系数自带负号（`Muls(..., -1.0f / divisor, ...)` :345-348），末端整体 `Muls(matrix, matrix, -1.0f / power, count)`
     （:372）翻号，再用 `pivotOrder/pivotRow` 两个历史数组 + Gather 把列序换回原序（:373-377）。
  3. `LocalInverseBody`（:153-212）：上面两个都不合格时的**双精度（double-float）兜底**：
     幂缩放 `while (power < scale) power *= 2.0f`（:165-167），(h,l) 双浮点增广消元，因子按
     `t.inverseTile` 行打包进 `batchCalc[8]` 批量误差补偿（:187-199 调 BatchEliminate），
     验收同 :201-205。行交换用三条 DataCopy 经 bx/by 暂存（:179-183）。

- `LocalInverse`（:401-407）：先快后慢——QuickLocalInverse 失败再跑 LocalInverseBody，共享暂存张量。

- 主流程 `Process`（:457-544）：batch 按 `GetBlockIdx()`, `PinvVectorBlockCount()` 跨核分摊（:458）；
  先试 LocalInverse 直接出结果（:460）；否则一维 Jacobi：列装截时用 DataCopyPad 二维参数以
  `(t.n - 1) * 4` 的 srcStride 抽 A 的**列**当行（:465-466，m≥n 分支——这就是 Gram 思想的行内实现）；
  全零早退（:475-479）；Jacobi 判弃阈值 `discard = max(atol², rtol²·total) * kJacobiDiscardMargin(1e-8)`，
  再被下限 `total * kJacobiRoundoffFloor(1e-14)` 托底（:485-490）；
  旋转角经典公式 `z = sign(τ)/( |τ| + √(1+τ²) )`（:502-505）避免 τ 大时 c 失真；
  改动率低于 35% 时 `CacheNorms()` 切换缓存模式（:517，kJacobiNormCacheRatio=0.35）；
  谱截断 `kept` 计数 + `norms` 直接写 1/(a·scale) 或 0（:523-529）；
  特殊触发 `t.rows <= 32 && kept == t.cols && scale < 0.001f` 走 `AccurateFull`（:530）。

- `AccurateFull`（:64-123）：小矩阵且缩放极小（scale<0.001，即数值危险的病态阵）时，
  用双浮点重建 Gram（:77-85 每个元素 Times 累加），全主元 Gauss-Jordan（:86-110），输出 (h+l)/power（:119）。
  用**精度换正确性**的一档：普通 Jacobi 在 scale≈1e-4 时相对误差会爆，这里直接上 106-bit。

- `Init`（:409-456）的 UB 预算全手工：单块 `mem` 大小
  `(t.local ? cols*stride : 0) + 4*bufferStride + 4*r8 + 8*t.rows + k8 + 32` floats（:413），
  `bufferStride` parallel 时 64 对齐否则用 t.stride（:412）；条件缓冲区按需 InitBuffer：
  vectorPrecision 8*s 仅当 parallel||localInverse（:421-425）；inverseLow 行数
  `lowRows = t.cols > 32 && t.cols <= 96 ? k8 : t.cols`（:427）——正好匹配 Quick(33-64 用 k8 行身份区) vs Body(≤32 用 cols 行) 两种布局；
  batchPrecision `12 * inverseTile * stride`（:432-433）；parallelElimination 的 resident 双缓冲
  在 `WAVE && t.singleResident` 时砍成单份（:440-444）；precision 4*k8²（gh/gl/ih/il 四张 k8×k8）
  仅 rows≤32（:450-453）。

### 1.2 pinv_cube_residual.h：AIC 当"协处理器服务器"（223 行）

- 条件编译把 matmul 头只在 `TILING_KEY_VAR & PINV_KEY_CUBE` 时引入（:5-8），并定义 `ASCENDC_CUBE_ONLY`。

- `PinvCubeService`（:14-59）：AIC 侧死循环当服务器：
  `CrossCoreWaitFlag<2>(8)` → `DataCacheCleanAndInvalid<int32_t, CacheLine::SINGLE_CACHE_LINE, DcciDst::CACHELINE_OUT>`
  刷 GM 控制字 → 读命令（:18-21）。命令 0 退出（:21）、命令 1 跑 **int8×int8→int32 matmul**
  （5 个 digit 平面各 n×n，CFG_MDL，:22-39）、命令 2 跑 **fp32 correction matmul 且 `SetHF32(false)`**（:40-57）。
  每条命令现场 `TPipe pipe; ... pipe.Destroy()`（:27,39）。
  **反面**：每次迭代建/毁 TPipe + Matmul 对象，开销不小——换来的是服务循环不用预分配两套 cube 流水线。

- 通信协议：`control.SetValue(0, cmd)` + `DataCacheCleanAndInvalid` + `SyncAll` +
  `CrossCoreSetFlag<2,PIPE_MTE3>(8)` / `CrossCoreWaitFlag<2>(10)` 握手（:61-73,74-81）。
  标志位 8=AIV→AIC 派工、10=AIC→AIV 完工（:58,69）。

- `PinvCubePeakScale`（:82-104）：跨核取 |inverse| 全局 max 做幂缩放——各核把 max 写 GM 统计区
  `statistics[36+core*8]`（:89），回读后两级 `WholeReduceMax` 压缩：先按 chunks
  掩码 `0x1010101010101010` 每 8 挑 1（:94-95），再掩码 `0x5555 & ((1<<(chunks*2))-1)` 终选（:96-97），
  `GetReduceRepeatMaxMinSpr<float>(peak, bits)` 直出值+下标（:99）。peak 不健康（>1e20 或 ≤0）回退
  调用方旧值（:100）。缩放仍用 2 的幂二分（:101-102）。

- `PinvCubeQuantize<RIGHT>`（:105-142）：把 fp32 张量量化成 **5 层 radix-256 的 digit 平面**：
  每层 `Cast(integers, values, CAST_RINT)` 取整、减回取 `values = values - rounded` 再 ×256 进下一位（:113-118）；
  然后从高位往低位做**进位传播**：`carry = clamp(rounded - 127, 0, 1)`，低位 `+= carry`（:119-128）。
  int8 落盘两种布局：RIGHT（inverse 侧）按核分块 digit-major（:133-135），左布局按平面整体存。
  返回量化残差平方和（:138-141）供误差界使用。
  5 平面 × radix 256 ⇒ 精度 256^-6 ≈ 3.55e-15（kCubeResidualUnit，pinv_contract.h:64）。

- `PinvCubeBuildResidual`（:144-200）：主消元残差重建。A 左布局量化（kCubeInputScale=8.0 平衡入位，:154）、
  inverse 右布局量化（:160-161），误差统计经 GM 双向汇总（:162-176），
  然后 5×5=25 对平面按权重 `rowWeight = kCubeInputScale * inverseScale * kCubeLeadingWeight(1/65536)`
  累加进 (high, low) 双浮点（:179-199），每对内部做 FourStep 误差补偿（:190-194 的 av/bv/err/alt 拆分）。

- `PinvCubeGuard<ENABLE>`（:202-214）：RAII，析构时发命令 0 停服。异常路径也能保证 AIC 收到停机令。

- `PinvVectorBlockCount()`（:217-223）：CUBE 混布时返回 `GetBlockNum() * 2`——**成对混布内核里 AIV 用两个逻辑块/物理块**，
  所有的 batch 分摊步进都要用这个函数而不是裸 GetBlockNum。注释明说 "Cube services always call AscendC::GetBlockNum directly"（:216）。

### 1.3 pinv_contract.h：契约层（187 行）

- 8 个 tiling key 位常量 256..32768（:4-11），与模板声明序对齐（注释 :3）。
- 数值常量全部带出处注释：`kSplitFactor=4097`（2^12+1）、`kUnitRoundoff=2^-24`、`kTripleRoundoff=2^-72`、
  `kWideRoundoff=2^-48`、`kScaleLimit=2^127`、`kDirectGateSquared=0.81`（"Conservative 0.9 inverse-norm cutoff"）、
  `kGapGateSquared=81.0`（"discarded sigma is at most cutoff/10"）（:19-29）。
  Jacobi 侧 12 个常数：sweeps=40、rectRobustSweeps=120、正交判据 1e-12、判弃裕度 1e-8、
  roundoff 下限 1e-14、缓存切换比例 0.35、大 τ 阈值 1e8（:31-48）。
- workspace 元数据分区表（:53-68）+ **三个 static_assert 守分区边界**（:105-107）：
  `kPrepared + kPeerStride <= kGroupStatus` 等——分区重叠在编译期爆。
- cube 侧 5 平面 radix-256 常数（:62-68）与 `CubeStorageBytes` 公式（:85-90，注释写明组成）。
- `RectAxis` 分档梯 ≤512（:91-93）、`RectWidth/RectWorkspaceFloats/RectLocalFloats`（:94-102）——rect 路径的 workspace 公式集中在契约层，kernel/host 共用。
- `pinv_dsl::WorkFloats`（:118-123）：rect 与 peer 两方案取 max，128 对齐。
- `WindowSupported`（:134-149）：窗口路径的硬容量闸门，最关键的数字是
  `producer<=49088 && worker<=49088`（:148）——**49088 floats 的 UB 预算上限**，超一格整个路径禁用。
- `BlockGridCompatible/BlockLaunch`（:167-186，host-only `#if !defined(__NPU_ARCH__)`）：
  按 `tiles = batch*(n/64)*(n/128)` 反推目标核数 `target`，要求被 `balance=batch%2?batch:batch/2` 整除——**核数再平衡**。

### 1.4 pinv_wide.h + pinv_vector_precision.h：双浮点算术件（70 行）

- `Wide { float h, l; }`。`Plus` 是标准 Knuth two-sum（:2-13，全部 `volatile` 修饰防编译器重结合）。
- `Times` 是 Dekker split 乘法：`kSplitFactor(4097=2^12+1)` 切高位/低位，9 次乘加覆盖
  ah*bh、ah*bl、al*bh、al*bl、h*bl、l*bh 六个交叉项（:15-28）。
- `Divide`：商 q = a.h/b.h，残差 `Minus(a, Times(b, {q,0}))` 再补一阶（:29-33）——**Newton 一步校正的单精度实现**。
- `Entry/SaveEntry`（:34-39）：把 (h,l) 双张量访问封装成 Wide 值。
- `VectorEliminate`（pinv_vector_precision.h:1-22）：单行双浮点消元，误差展开与 BatchEliminate 同构，
  8 个 `calc[i]` 槽（pinv_local.h:424 分配）当 scratch。
- `VectorNormalize`（:23-31）：两步走——先 `1/divisor.h` 粗商，`VectorEliminate` 修正后
  `x = u + x*reciprocal` 收尾，`y` 槽存低半部。

### 1.5 whu linalg_pinv_tiling.h：ABI 钉死（20 行）

- `LinalgPinvTilingData`：13 uint32 + 2 float（:7-10），注释："WINDOW templates carry the window width in local until the fallback restores zero"（:6）——字段复用暗示。
- Cube 包 = base + 两个 TCubeTiling（cube 主消元、correction 精算）（:13）。
- 四个 static_assert 钉 ABI：standard_layout ×2、`offsetof(base)==0`（"CANN 基础包就是扩展包第一个对象"注释 :15）、
  `sizeof(base)==15*4`（:19）、cube 偏移不与 base 重叠（:20）。

### 1.6 whu tiling_key_linalg_pinv.h：模板白名单（26 行）

- `ASCENDC_TPL_ARGS_DECL` 声明 1 个 dtype + 9 个 bool 模板位（COMPACT/TAIL/WAVE/LOCAL/GROUP/PIPELINE/WINDOW/CUBE/RECT，:3-14）。
- `ASCENDC_TPL_SEL` 恰好 **10 个合法变体**（:15-26），每个变体枚举所有位的取值 + 内核类型：
  ① MIX_AIV_1_0（wave，TAIL 0）、② AIV_ONLY（local，TAIL 0）、③ AIV_ONLY（local+TAIL）、
  ④ AIV_ONLY（COMPACT 1，TAIL 0/1）、⑤ MIX_AIV_1_0（GROUP+PIPELINE，WINDOW 0）、
  ⑥ MIX_AIV_1_0（GROUP+PIPELINE+WINDOW）、⑦ MIX_AIC_1_2（GROUP+PIPELINE+WINDOW+CUBE）、
  ⑧ MIX_AIC_1_2（GROUP+PIPELINE+CUBE，WINDOW 0，TAIL 0/1）、⑨ AIV_ONLY（RECT 1）、
  ⑩ MIX_AIC_1_2（WAVE 1+GROUP+PIPELINE+CUBE）。**TAIL 位只在 local/COMPACT 变体里开放**（③④），
  印证 pinv_local.h:323 的 `TILING_KEY_VAR & PINV_KEY_TAIL` 分支只在 local 快路径出现。

### 1.7 beizhi linalg_pinv.cpp：入口与选择树（340 行）

入口内核（:316-340）先按模板参数分流，**两个 tiling 结构体按 key 换绑**：

```cpp
REGISTER_TILING_DEFAULT(LinalgPinvCubeTilingData);                                    // :319
REGISTER_TILING_FOR_TILINGKEY("LARGE != 1 || WIDTH != 2", LinalgPinvTilingData);      // :320
```
（LARGE=1 且 WIDTH=2 的 cube 路径用带 TCubeTiling 的扩展包，其余用基础包——与 whu :15-18 同一招。）

**beizhi 七策略选择树**（行号均为 linalg_pinv.cpp）：

```
linalg_pinv<DT_A, LARGE, WIDTH> (:316)
│
├─ LARGE && WIDTH==3（宽方阵，MIX_AIV_1_0，fp32）
│   ├─ t.p == 199 → SpecializedInverse<DT_A,199>   (:324, PinvInverse199<T,199,true>)
│   ├─ 否则      → WideInPlaceInverse<DT_A>        (:325, = PinvInverse199<T,199,false>)
│   └─ 失败      → PinvJacobi<DT_A>.Run()          (:326-330，终极兜底)
│
├─ LARGE && WIDTH==2（AIC_1_2，cube 参战）
│   ├─ AIC: SetHF32Mode(false)+SetHF32TransMode(false)      (:158-161)
│   ├─ AIV: PrepareDeferred256 → PinvDeferred256.Run()      (:164-166, 143-152)
│   │        返回 (okay, need=NeedsRefine())
│   ├─ okay && need → ParallelInverse.RefineOnly() 只补 refine (:170-176)
│   └─ !okay       → PinvJacobi.Run()               (:185-191)
│
└─ 其余 → linalg_pinvBlock2 (:289-314)
    ├─ LARGE（WIDTH==0：矩形或大方阵，MIX_AIV_1_0）
    │   ├─ m == n → linalg_pinvBlock2Block4Block6 (:194-208)
    │   │   ├─ fp32: p==199 → SpecializedInverse<199> (:200-201)
    │   │   │        p==256 → SpecializedInverse<256> (:202-203)
    │   │   │        其余   → SpecializedInverse<0>   (:204-205)
    │   │   ├─ bf16:      → SpecializedInverse<0>     (:206-207)
    │   │   └─ 失败 → PinvJacobi.Run()                (:297-301)
    │   └─ m != n → 矩形 Gram 路径 (:217-250)
    │       ├─ workspace 布局: oldSize/fastSize 取 max 后 256 对齐，gram/inv/scratch 三段 GM (:218-225)
    │       ├─ PinvJacobi.FormGram(gram)              (:226-230)
    │       ├─ gt 变换: m=n=p=q=pp；atol², rtol²；rtol 下限 1e-6  (:231-239)
    │       ├─ ParallelInverse<float>.Run() 在 Gram 上求逆 (:240-244)
    │       └─ ok → PinvJacobi.GramOutput(inv) 回乘组装 (:245-249)；否则 PinvJacobi 全跑
    │
    └─ !LARGE（AIV_ONLY，WIDTH ∈ {0,1,15,16,50,64,114,128}）
        ├─ WIDTH<=1 && t.p==1 → VectorPinv（向量特例）(:303-308, 117-130)
        │   ├─ q==1: 标量 1/x，阈值 max(atol, |x|·rtol)，低于置 0  (:79-89)
        │   └─ q>1:  1/‖x‖² 缩放；两级 WholeReduceSum（64 段一级 + 汇总二级，:94-100）
        │             scale = (norm>atol² && rtol<1) ? 1/norm : 0   (:102)
        │             fp32 直出 / bf16 CAST_RINT 后出               (:104-112)
        ├─ linalg_pinvBlock2Block5 (:253-287) 小中矩阵梯子:
        │   ├─ WIDTH > 64（order=WIDTH-64，即 50/64 阶增广）:
        │   │   ├─ GetBlockIdx() >= t.batch*4 → SyncAll 后直接 true (:258-261)
        │   │   ├─ 每 4 核一组 SmallInverse<DT_A,order,4>           (:263)
        │   │   └─ 失败且组内 0 号核 → CachedFallback 单 batch      (:263-268)
        │   ├─ fp32 && WIDTH<=16 → AlignedTinyInverse（对齐 tiny）  (:273-275)
        │   ├─ fp32 && 17..64   → SmallInverse                      (:276-278)
        │   └─ 非 fp32 && WIDTH>0 → TinyPinv                        (:280-285)
        └─ 全败 → CachedFallback<DT_A,false> = PinvScalar 全 batch  (:311)
```

七个策略类在树中的位置（对照 26 号的类清单）：VectorPinv(内联函数族)、TinyPinv、AlignedTinyInverse、
SmallInverse、SpecializedInverse(199/256/0 三态分派器)、PinvDeferred256+ParallelInverse(cube 双子)、
PinvScalar(CachedFallback)。PinvJacobi 是 LARGE 三条路共用的最终兜底，不算独立策略位。

关键细节：
- `VectorPinvBlock3Block7/8/9`（:27-69）：把 fp32/bf16 两态的载入/取标量/回写劈成三个小函数，
  `if constexpr (sizeof(T)==4)` 分岔——bf16 多一次 `Cast` 和一对 V/S 同步。
- `VectorPinv` 的 UB 是裸 `LocalTensor<float> mem(TPosition::VECCALC, 0, 2048)` 手工切片：
  a=0、sq=512、red=1024、scratch=1088、raw=1536（:123-128），不 InitBuffer——p==1 的向量场景预算固定 2048 floats。
- `CachedFallback` 带 `__attribute__((noinline))`（:133），`PrepareDeferred256` 再加 `aligned(128)`（:144）
  ——入口大函数被劈成独立栈帧，避免主内核函数体过大导致寄存器分配恶化（也可能是为了让热路径 I-Cache 命中）。
- `REGIST_MATMUL_OBJ(fast.Pipe(), systemWs, mm, &cubeTiling)`（:169）：cube tiling 从 host 直通 Matmul 对象。

### 1.8 beizhi tiling_key_linalg_pinv.h + linalg_pinv_tiling.h（67 行）

- 模板参数：`DT_A ∈ {FLOAT, BF16}`、`LARGE bool`、`WIDTH uint ∈ {0,1,2,3,15,16,50,64,114,128}`（:18-21）。
- 5 个白名单变体（:22-38）：
  ① AIV_ONLY：LARGE=0，WIDTH∈{0,1,3,15,16,50,64}，任意 dtype；
  ② MIX_AIV_1_0：LARGE=0，WIDTH∈{114,128}，仅 fp32；
  ③ MIX_AIV_1_0：LARGE=1，WIDTH=0（rect/大路径 AIV 主力）；
  ④ MIX_AIC_1_2：LARGE=1，WIDTH=2（cube 参战）；
  ⑤ MIX_AIV_1_0：LARGE=1，WIDTH=3（宽方阵）。
  WIDTH 语义 = 矩阵"档位宽"（≤1 向量、15/16、50、64 单核、114/128 四核组、LARGE 时 0=Gram 矩形、2=cube 256、3=宽 199）。
- `LinalgPinvTilingData`：`m,n,p,q,pp,qp,batch,cached` + `atol,rtol` + `group,groups,cols`（:20-24）——
  13 个字段与 whu 版字段名完全不同（whu 是 rows/cols/stride/local/...），**两家的 tiling ABI 各自独立设计**。
- Cube 包 = base + 一个 TCubeTiling（:26-29），比 whu 少一个（whu 有 cube+correction 两个）。

---

## 二、好在哪里

1. **快/慢三级消元阶梯**（pinv_local.h:397-407）：`QuickLocalInverseLogical(PAD 40/48/56/64) → QuickLocalInverseLegacy(33-96) → LocalInverseBody(双浮点)`。快路径用整型档位步距吃满向量吞吐，慢路径才付双浮点的 3-4 倍代价。验收闸门统一（:275, :371, :205 都是 `inverseTotal * cutoff² < 0.81`），不合格自动降级，**快路径不是赌，是带验收证书的试算**。
2. **模板常量化步距**（pinv_local.h:286, 392-395）：`stride = 2*PAD+8` 全 constexpr，MulAddDst/Brcb 的 6 个 stride 参数编译期定死，省掉运行时步距换算和寄存器压力。PAD 分档让 40-64 列每档都贴着最紧的 UB 布局。
3. **`GetReduceRepeatMaxMinSpr` 直出 max+index**（pinv_local.h:320-321, 324-325；pinv_cube_residual.h:99）：主元选择不读归约结果标量、不 `ReinterpretCast` 取下标，一条内建拿双值。Legacy 路径（:247）还在用 `red.ReinterpretCast<uint32_t>().GetValue(1)` 老办法，Logical 路径升级了——**同一文件里能看到新旧两代写法**。
4. **AIC 当协处理器服务器**（pinv_cube_residual.h:14-59）：命令字协议（0 停机/1 int8 平面乘/2 fp32 校正）+ GM 控制字 + `DataCacheCleanAndInvalid` 单缓存行刷——AIV/AIC 通信不用队列，一个 int32 控制字 + 两个 cross-core flag 搞定双向握手（:61-81）。`PinvCubeGuard` RAII（:202-214）保证异常也停机。
5. **int8 五平面 radix-256 量化**（pinv_cube_residual.h:105-142）：用 cube 单元最擅长的 int8 matmul 干 fp32 精度的活，5×5 平面加权累回双浮点（:177-199）。cube 不做 fp32 高精度，就**把精度问题翻译成 int8 的进制问题**。进位传播（:119-128）保证 digit 合法。
6. **跨核 max 的两级压缩魔法掩码**（pinv_cube_residual.h:94-97）：`0x1010101010101010` 每 64 位挑 8 处、`0x5555` 二级折半，`chunks=(cores+7)/8` 次 `WholeReduceMax` 就完成全核归约，不用任何标量循环。
7. **契约层集中 + static_assert 守边界**（pinv_contract.h:105-107；linalg_pinv_tiling.h:16-20）：workspace 分区重叠、tiling ABI 变更全部编译期爆。`offsetof(LinalgPinvCubeTilingData, base)==0` 把"CANN 基础包是扩展包前缀"这个隐含约定钉成显式断言。
8. **beizhi 入口的瀑布式降级**（linalg_pinv.cpp:289-314）：每个策略只负责自己的舒适区，失败就 `return false` 往下掉，最终 PinvScalar 全流水兜底。**入口 340 行读完整个算子的策略地图**，没有一行业务逻辑——全是分派。
9. **矩形转 Gram 的容差变换**（linalg_pinv.cpp:236-239）：`gt.atol = t.atol*t.atol; gt.rtol = t.rtol*t.rtol; if (gt.rtol < 1e-6f) gt.rtol = 1e-6f;`——Gram 平方了条件数，容差也平方对应，且给 rtol 设下限防 Gram 后过严。三行解决一个理论坑。
10. **延迟 refine 的三态协议**（linalg_pinv.cpp:143-176）：PrepareDeferred256 返回 `(okay, need)` 二元组，`okay && need` 才补 refine（:171）——okay=false 直接放弃（省 refine 钱），okay=true 且 need=false 直接出结果（省 refine 钱），只有"算出来了但欠精度"才进 cube。**把 refine 从必付成本变成条件支付**。
11. **双 tiling 结构按 key 换绑**（linalg_pinv.cpp:319-320）：非 cube 路径不背 TCubeTiling 的死重，`REGISTER_TILING_FOR_TILINGKEY` 让同一算子两套 ABI 共存。
12. **核数再平衡**（pinv_contract.h:175-185）：按 tiles 总量反推 `target` 核数且被 `balance=batch 或 batch/2` 整除，避免 batch 在核间不均；失败条件一票否决回退原核数。

---

## 三、不容易想到的

1. **"给每行数据追加元数据槽"的行内记账**（pinv_local.h:53, 162, 499-510）：`s = r8 + k8`，行的 0..r8-1 是数据、r8..r8+k8-1 是身份区（Jacobi 里存 1）、s 槽存 ‖row‖² 缓存。范数缓存、身份标记、数据三者共用一个 stride，`CacheNorms` 的结果跟着行交换自动换位（SaveRow 时槽一起走），**省掉一整张范数表和交换时的索引维护**。
2. **身份区列式存储 + 末端取负**（pinv_local.h:342, 345-348, 372）：QuickLocalInverseLogical 把单位阵按**列**存在 A 下方（行=pivot 存第 p 列），消元系数直接带 -1/divisor，消完一次性 `Muls(-1/power)`——比 Legacy 版（显式 `1/data[p*stride+p]` 缩放行 + norms 取负广播，:254-258）少两次全量运算。代价是结尾要 `pivotOrder/pivotRow` 两个数组 + Gather 换回列序（:373-377）——**用一次 Gather 换掉每步的行缩放**。
3. **PACKED 因子紧排**（pinv_local.h:349-352）：ALIGNED 时 Brcb 步距 {1,8}（因子逐元素紧排），非对齐时 {2,16}（隔一个放），对应 MulAddDst 的 dstStride 同步变化。同一份消元逻辑吃两种布局，全靠模板参数翻译步距。
4. **`available` 位掩码替代 `limit << p`**（pinv_local.h:306, 332）：Logical 版每步 `available &= ~(1<<pivot)` 精确清掉已选主元——Legacy 版的 `~uint64_t(0) << p`（:239）隐含假设"p 之前全处理过"，但行交换会打乱这个假设（所以 Legacy 要 `norms.SetValue(pivot, norms.GetValue(p))` 修补，:256）。掩码法天然免修补。
5. **mtime 两态同步成对出现**（pinv_local.h:22-26, 28-33）：Load 后 MTE2_V+MTE2_S 双等、Store 前 V_MTE3+S_MTE3 双等、Store 后还等 MTE3_MTE2（把 GM 写完再放行下一轮 MTE2，防 workspace 换入换出竞争）。**三对同步是 workspace 模式下 DataCopyPad 正确性的全部**，漏一对都是偶发错值。
6. **命令字协议里 `PipeBarrier<PIPE_ALL>()` 的位置**（pinv_cube_residual.h:21, 39, 58）：退出分支在 return 前补全屏障，干活分支在完成后补——保证 AIC 的 FIX/MTE 侧访存全部落盘才置完工标志。这种屏障位置没有编译器帮你查。
7. **量化进位传播的钳位写法**（pinv_cube_residual.h:121-123）：`Adds(carry, rounded, -127)` → `Maxs 0` → `Mins 1`——不写 if，三向量化指令完成"本 digit 是否溢出 127"的判断。radix 256 配 CAST_RINT，digit 区间 [-127,128)，进位只在 128 时发生，所以钳位值恰好是 1。
8. **`GetUserWorkspace` + 手工 GM 布局**（linalg_pinv.cpp:218-225）：矩形路径的 gram/inv/scratch 三段地址在 kernel 里现场算（oldSize/fastSize 取 max 后 256 对齐），host 只保证 workspace 总量够。**workspace 布局是 kernel 的私产**，host 与 kernel 的耦合面只剩一个总大小。
9. **`GetBlockIdx() >= t.batch*4 → SyncAll 后 return true`**（linalg_pinv.cpp:258-261）：多余核不闲着也不捣乱——只参加 SyncAll。**SyncAll 是全体核的约定，旁观者也要到场**。
10. **`__attribute__((noinline, aligned(128)))`**（linalg_pinv.cpp:133, 144）：入口函数里真正干活的路径劈成独立函数。aligned(128) 让函数入口对齐 I-Cache 行——这类"编译属性当性能工具"的用法在教科书里没有。
11. **`scale >= 0.1f` 才走快路径**（pinv_local.h:222, 296）：矩阵最大元太小（<0.1）直接放弃快路径——快路径的固定缩放（1/power，2 的幂）在极端小值时相对误差放大，宁可去慢路径。**快路径的准入条件本身就是数值分析结论**。
12. **rtol<1 才缩放**（linalg_pinv.cpp:102）：`scale = (norm > atol² && rtol < 1.0f) ? 1/norm : 0`——rtol≥1 意味着用户说"误差可以比信号还大"，此时全零输出是合法解。**一行防御了语义边界**。

---

## 四、容易想错的

1. **`PinvVectorBlockCount()` ≠ `GetBlockNum()`**（pinv_cube_residual.h:217-223）：CUBE 混布时前者是后者 ×2（AIV 双逻辑块）。全项目所有 batch 分摊循环（pinv_local.h:51, 458）都用它；谁顺手写个 `GetBlockNum()` 就只有一半核干活。这是混布内核最阴的坑——同一个符号两种语义，靠编译期 TILING_KEY_VAR 切换。
2. **QuickLocalInverseLegacy 与 Logical 的身份区布局不同**：Legacy 行式（矩阵行尾接单位阵行，:230 `data[i*stride + r8 + i] = 1.0f`），Logical **列式**（:342）。抄一半改一半，消元方向就反了，输出是逆的转置。末端的符号处理也不同（Legacy 正 1/power 缩放 :276，Logical -1/power 取负 :372）。
3. **`Muls(Row(p), Row(p), 1.0f / data[p*stride+p], s)` 的 s**（pinv_local.h:254）：缩放的是整行（含身份区），s=r8+k8 而不是 r8——只缩数据区会让身份区的 1 也在被消的列上失衡。
4. **0.81 不是相对误差阈值**：`kDirectGateSquared = 0.81` 是 `‖A·X-I‖_F² · cutoff² < 0.81` 即 **‖误差‖_F < 0.9·cutoff** 的平方形式（pinv_contract.h:24 注释 "Conservative 0.9 inverse-norm cutoff"）。误当成"误差 19% 以内"会调错闸门。
5. **`kGapGateSquared = 81` 与 0.81 配对**（pinv_contract.h:25）：截断的奇异值上界是 cutoff/10，两条闸门相乘保证截断项对逆的污染有界。只用 0.81 不查 81，会把该截断的奇异值全保留，快路径验收反而过不了。
6. **beizhi 的 WIDTH 不是列数**（tiling_key_linalg_pinv.h:20）：它是档位枚举 {0,1,2,3,15,16,50,64,114,128}；WIDTH>64 时阶数是 `WIDTH-64`（linalg_pinv.cpp:257），WIDTH==0 表示"非小矩阵档"。按"列数≤WIDTH"理解会全错。
7. **`REGISTER_TILING_FOR_TILINGKEY` 的条件串是 host 语法**（linalg_pinv.cpp:320）：`"LARGE != 1 || WIDTH != 2"` 引号内是 host 侧表达式字符串，不是 C++ 表达式——写成 `!(LARGE && WIDTH == 2)` 可能不被识别（依赖框架解析）。
8. **`SpecializedInverse<DT_A, 0>` 不是"0 阶"**（linalg_pinv.cpp:205）：N=0 = StaticShape=false 的通用版（26 号结论），p==199/256 才是编译期定阶专版。专版省 tiling 传递，通用版保底。
9. **`SpecializedInverse<199>` 失败后必须 PinvJacobi 而不是 PinvScalar**（linalg_pinv.cpp:326-330）：LARGE 路径的矩阵大到 PinvScalar 的单核全流水 UB 装不下（194560B 上限，26 号 scal2:80），兜底阶梯在 LARGE 和 !LARGE 两棵子树里是**不同的**（Jacobi vs Scalar）。
10. **矩形路径的 ParallelInverse 吃的是 float**（linalg_pinv.cpp:241）：即便 DT_A 是 bf16，Gram 求逆也强制 `ParallelInverse<float>`——Gram 在 FormGram 时已累成 fp32（:226-230 用 PinvJacobi 的成员）。bf16 输入在 Gram 之后全走 fp32 精度，这是"先升精度再求解"的范式。
11. **`VectorPinv` 的 rtol 语义是平方域**（linalg_pinv.cpp:102）：比较的是 `norm`（=‖x‖²，sq 累加的平方和）与 `t.atol * t.atol`——atol/rtol 在这里都是平方域阈值，直接拿来当线性域比会差一个平方。
12. **whu 的 `t.cols`/`t.rows` 与 beizhi 的 `t.cols` 含义不同**：whu 里 cols=rank 方向（Jacobi 作用域），rows=m 对齐值（linalg_pinv_tiling.h:8 与 pinv_local.h:410 `r8=(t.rows+7)/8*8`）；beizhi 里 cols 是策略档参数（linalg_pinv_tiling.h:23）。两家的 tiling 结构体字段**同名不同义**（都有 cols），跨库对照时按字段名迁移必错。
13. **命令字必须 `DataCacheCleanAndInvalid` 而非普通写**（pinv_cube_residual.h:19, 67, 78, 169）：AIV 写 GM 控制字若不刷缓存行，AIC 读到的可能是旧值——`CacheLine::SINGLE_CACHE_LINE` 精确刷一行而不是全量 FlushCache，性能与正确性的平衡点。

---

## 五、与我方对照

1. **多策略瀑布 + 验收降级**：beizhi 的七策略树（每级 `return false` 下掉）和 whu 的快/慢三级消元（Quick→Legacy→Body，:397-407），共同点是**每级都有验收证书**（beizhi 靠 state 基类 AssessBatch，26 号 state2:283；whu 靠 0.81 闸门）。我方 pinv v154 目前是"tiling 期一次定型"：host 按形状选定路径，kernel 内不做降级。**差距在运行时自适应**——病态 batch 落进快路径时我们没有"试算不合格再换路"的机制。可迁移：给快路径加一个 `inverseTotal * cutoff² < 阈值` 的出口检查，失败改走全精度路径。
2. **行内元数据槽**（whu :53, s 槽存范数）：我方 Jacobi 的范数是独立张量。行尾槽方案省一次交换同步和一张表，代价是 stride 变大 8 对齐。小改动，值得抄。
3. **AIC 服务器协议**（whu cube_residual）：我方尚未用 AIC 参战 pinv；whu 的命令字 + 单缓存行刷 + RAII 停机是一套可以直接照搬的 AIV↔AIC 最小协议（3 个函数：Service/Correct/Stop，各 ≤25 行）。比我方想象的"cube 通信"简单得多。
4. **int8 多平面量化借 cube 算高精度**：我方 cube 只在 fp32 refine 用（若已实现）。whu 证明 int8×int8 累 int32 也能扛 refine（5 平面 radix 256 ≈ 256^-6 ≈ 3.55e-15，pinv_contract.h:64）——当 fp32 cube 吞吐被 HF32 禁用卡住时，这是备胎。
5. **`GetReduceRepeatMaxMinSpr`**：我方主元选择还在 `red.GetValue(0)` + `ReinterpretCast.GetValue(1)`。whu Legacy :247 也是老写法，Logical :320-325 已升级。这个内建是官方 API（不是黑魔法），直接换。
6. **位掩码活跃集**（whu :239, 306-313, 332；12 号 pv_mask_clear 同款）：我方主元循环用标量逐列比较。掩码 + WholeReduceMax 一次出，64 列内的收益明显。注意 whu 两版教训：Legacy 的 `<<p` 假设有坑（:256 要修补），要抄就抄 Logical 的显式 available 掩码。
7. **入口函数的"纯分派"纪律**（beizhi linalg_pinv.cpp 全文 340 行无业务逻辑）：我方入口有散落的形状判断和 workspace 计算。beizhi 连 workspace 布局都推给策略函数自己算（:218-225）。入口越薄，加策略越不动老代码。
8. **tiling ABI 静态断言**（whu linalg_pinv_tiling.h:16-20）：我方 tiling 结构无任何 static_assert。加上 `offsetof`/`sizeof` 断言是零成本保险。
9. **不抄的部分**：whu LogicalGeometry 的列式身份区 + 末端取负 + Gather 还原（:342-377）是为省两次全量运算做的极致优化，逻辑复杂度显著高于 Legacy；我方若引进快路径，建议从 Legacy 版（:213-283）抄起，等验过精度再考虑升级。beizhi 的 VectorPinv 2048 裸 UB（:123）绕过 InitBuffer 是 p==1 特例的专有设计，通用化会踩 TPipe 生命周期。
10. **两家的共同哲学**：whu 的"契约层 + 白名单模板 + 断言钉 ABI"和 beizhi 的"状态基类 + 纯分派入口 + 瀑布降级"，都是在**把数值正确性做成可验证的证书**（阈值、断言、验收函数），而不是靠测试覆盖。我方 v154 的数值路径缺的正是这层"证书化"。

---

## 附：核对记录

- 10 个文件全部单次 Read 原文读入（545+223+187+39+31+20+26+340+38+29 = 1,478 行），无抽样。
- 血缘验证：md5sum 三份 pinv_local.h（1e5d08... ×2、4c7ecec...），diff 去 \r 后 0 行。
- 本文档行号在写作时对照原文逐一核对；实测数字（0.81/81/4097/0.35/40/49088/2048/12*inverseTile 等）均抄自原文行。
- 12 号"生成特征三证据"引用自该文档 :21-26。
