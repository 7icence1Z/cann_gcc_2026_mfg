# 74 — eigh 族 4 份公开实现逐行对照注释

对象（`_op_index_v2.tsv` grep `^eigh|LinalgEigh`，全部命中、无失效路径）：
- **hit_lasth0pe/code/eigh**（20 代码文件 6,495 行）
- **xdInternet/code/LinalgEigh**（15 代码文件 6,522 行）
- **jnu_op-zxfj/code/eigh**（6 代码文件 2,649 行）
- **xju_aodebiao/code/eigh**（11 代码文件 2,165 行）

合计逐行读取 ≈ **17,831 行**。md5 全文件聚类（53 个 cpp/h）：**53 个 md5 全不同，0 同源副本，4 份独立实现全部逐行读**。

---

## 一、实现方式

### 1.1 hit_lasth0pe：Householder + 三档分治（D&C/STEDC），constexpr 编译期算子

- **调度**：CASE_KEY 0-6 编译期分档（`op_kernel/eigh_case_traits.h:19-39`）：KEY1=N16/B1/Solver0（小档单核 tql）、KEY2=N64/B4/Solver2（中档 8 核协同 D&C）、KEY3=N256/B4/Solver3（大档 STEDC）、KEY4=N15/KEY5=N50/KEY6=N200 为各档第二预设、KEY0=通用 fallback（Solver4 纯标量 tql2）。host 端 `MatchesPresetCase` 匹配预设，否则 `ApplyGeneralPlan`（`op_host/linalg_eigh.cpp:112-129`）。
- **编译期 tiling**：整个 tiling 结构用 constexpr 函数在编译期构造（`op_host/eigh_host_plan.h:94-122 BuildEighTilingPlanImpl`，`CalcStedcBlocks/CalcBlockBound/CalcLeafBound/MakeCorePlanEntry` 全 constexpr），`static_assert(sizeof(LinalgEighTilingData)==1516U)` 锁 ABI（:142）。运行期 kernel 直接 `Plan().cores[GetBlockIdx()]` 读自己的核计划（kernel `linalg_eigh.cpp:197-201`）。
- **小档**（N≤16）：Householder 三对角化 + 累积 Q（`eigh_leaf_small_b.h:98-152 TridiagAndAccumSmall`，vector-lane 整行 16 列旋转 `eigh_leaf_small.h:102-135 RunTqlSweep16`）+ tql2 隐式 QL 迭代（Wilkinson shift `eigh_leaf_small.h:49-67 ComputeWilkinsonShift`，max_iter=40/45、tol 2.0e-6f/2.5e-6f，:234/:377）。
- **中档**（N=50/64，8 核/batch）：每个核把 64×64 全矩阵驻 UB（16KB），各自完整跑一遍 Householder（`eigh_medium_coop_c.h:362 TridiagMedInUB`），然后 4 叶子 → 2 → 1 两级 D&C：叶子各核解 m≤16 的 `SolveLeafPipeV16`（`eigh_medium_coop.h:288`），deflate + Givens + secular 8-lane 并行迭代（`eigh_medium_coop_b.h:16-60 SolveMedRootsBlock8`，22 次迭代上限，tol_step 3.0e-7f），root 结果经 GM workspace 交换（该 workspace 就是 eigenvectors 输出缓冲的尾部：`eigh_medium_coop_c.h:337-340`）。
- **大档**（N=200/256，4 块 STEDC）：跨核流水线 Householder——>128 行部分由 P 个核按行环所有权协同（`eigh_large_tridiag.h:305-350 TridiagLargeCoopAbove128`，`CrossCoreSetFlag/WaitFlag` 双向握手 :336），128 行以下单核 UB 收尾（`eigh_large_tridiag_b.h:187-236 TridiagLargeTail128And64`）；叶子（4 个 block64）并行 `MergeBlock64InUB`（`eigh_large_block64.h:436-493`），最终 4 块合并 + Gu-Eisenstat zhat 重算 + P4 GEMM 式 rank-1 列累积（`eigh_large_stedc_b.h:106-226 EvalLargeP4Gemm`，双缓冲 EVENT_ID0/1 预取 :162-170）。
- **数值防线**：Quake rsqrt 3 次牛顿（`linalg_eigh.cpp:30-42`）；`LdexpF32` 位运算乘 2^k（:56-73）；`GetPow2Scale` 把 anorm 指数钳到 [2^27,2^227] 幂2缩放防上下溢（:80-98）；secular 中 `FinalizeGuEisenstatElem` 用 `ph *= 18446744073709551616.0f` 手工防溢出（`eigh_secular_common_b.h:64-80`）。
- **双输出组织**：eigenvalues/eigenvectors 两个独立 GM 输出；大档把 sym 矩阵、roots、zhat、bnd 全部塞进 eigenvectors 输出缓冲的不同偏移段（`eigh_large_stedc_c.h:438-440`：`gt_sym/gt_meta/gt_anorm/gt_ut_m/gt_roots/gt_zhat/gt_bnd` 全部 `SetGlobalBuffer(cur_vec,…)` 或 `cur_val`），workspace 申请为 0（`op_host/linalg_eigh.cpp:107`）。

### 1.2 xdInternet：Householder + Sturm/PWK 特征值 + 批4逆迭代特征向量，5 层继承链

- **算法主线**：Householder 三对角化（`base_s3.h:340-389 TridiagMediumSmallUpdate`）→ 特征值三选一（`tridiag_s5.h:197-205 ComputeEigenvalues`：多 lane 且 n≥40 用 `SolveTridiagSturm`，否则 PWK 平方根free QR `base_s5.h:335-364 RunPWKLoop`，PWK 超限 `30*n` 次回退 Sturm）→ 逆迭代求特征向量 + Rayleigh 商重算特征值（main `linalg_eigh.cpp:399-432 ComputeInverseVectors`，末段 `ub_eig.SetValue(c0, rq0/nsq0)` 即 Rayleigh 商，:274）→ reflector 反变换。
- **SOLVE_MODE 0-5**（`tiling_key_linalg_eigh.h:20`）：1=小 batch 每 lane 独立（`Process` :1293-1296）、2=中档 UB（≤120）、3=大档 UB（≤256，分 200/256 两子路 :566-567）、4=FAST200 模板别名、0=跨核 coop、**5=Stage96 双 kernel**（main :1610-1616：Stage96 用 10 lane/组、8 活跃核把 256×256 三对角化做到第 96 步存 GM checkpoint，随后 `KernelLinalgEighK96<DT_A,3>` 以 K96_PASS 从 checkpoint 续算——两段 kernel 的接力）。
- **Sturm 实现**：4 测点 SIMD 决策树（`base_s5.h:75-86 SturmStep2` 一次推进两个 d 的双步递推）+ 指数补偿（`RescaleSturm4` p 超 1e12 就 ×2^-64 并把计数塞进 `c>>16` 位段，:94-111）；二分队列 `RunSturmBisectionQueue`（`tridiag_s4.h:195-218`，深度上限 32）+ 活跃行精细化阶段（割线权重 + IQI 三点插值 `TryComputeIQIWeight` :237-258，停滞计数 `DampStagnatedSecantWeight` :259-276）。
- **逆迭代批4**：4 个 (λ,z) lane 一次前代/回代（`invvec_s1.h:139-162 FactorizeBatch4General`，相邻行 pivot 交换 `ComputeBatch4InvPivots` :36-50，`swap_mask` 位记录 + 回代用 `ee_rat=e[i+1]/e[i]` 修正项）；早期停止判据 `min_s1>=4.0e4f && min_p>=6.0e8f` 等（`CheckEarlyStopBatch4` :322-331，s=nsq·gap²、p=s0·s1 两个无量纲量）；gap<1e-4·max 的近重根才做列间正交化 `OrthogonalizeAosColAgainstPrev`（:253-267）。
- **主机 tiling**：`ComputeTilingSmallM1/UbM2M3/CoopM0`（`op_host/linalg_eigh.cpp:69-180`），UB 余量反算 `max_rows_per_lane`（:232-235）；FAST200 触发条件写死 `(solve_mode==3 && n==200 && batch==3 && group_lanes==13)`（:195）。
- **双输出组织**：特征值先由 Sturm/PWK 给出，最终以逆迭代向量的 Rayleigh 商覆盖（`main:274/52`），特征值数组是"逆迭代的副产品"；v_scale 数组缓存每行最终 scale，一次 `ApplyDeferredVecScales` 批量 Muls（:355-362）。

### 1.3 jnu_op-zxfj：分布式 Householder + 四种 Sturm + PCR 逆迭代 + AIC Cube 反变换，双 float 扩展精度

- **算法主线**：按行分布的 Householder（每核拥有 `rows` 行，`EigenIndex(r)=lane+r*team` 循环所有权，main :42）→ Sturm 二分（同一文件里**四个实现**按规模选择：`OriginalCommonGrid` 公共网格 + `BisectTree` 多层探测树 + `BisectVector` 全向量化 + `BisectInertia` PCR 并行惯量计数 `SchurInertia` :812-848）→ 逆迭代（PCR 循环三对角解 `PcrSolve` :1380-1422 + 3~5 次迭代，后期用 Rayleigh 商刷新 shift `RayleighVector` :1330-1353）→ reflector 反变换（`Backtransform` :1279-1298，双 tile 流水 `slot=1-slot`）。
- **扩展精度**：`ExtendedFloat` 双 float 补偿（`eigh_tridiagonal_basis.h:20-55`，Dekker two-product 用 4097.0f 拆高低位 :25-27；除法 `DivideBy` :35-48）；小档（n≤25）干脆整矩阵双 float 稠密运算（`SmallScale/SmallSum/DenseProduct/DenseSum` main :293-395，每步 two-sum/two-product 无 FMA 展开全写出来）。
- **符号规范（四家最重）**：`AlignReferenceSigns` 全程开启（:23）——先做 seam 投影快判（`CaptureCubeOrientation` :1152-1165），含糊列进 `CanonicalCore`：沿 Gershgorin 内界逐层下钻 + `RefineProbe` 逆迭代探针 + **`TridiagonalBasis::QR` 用扩展精度把该向量跑一遍完整 QL 迭代只为判最终符号**（`eigh_tridiagonal_basis.h:159-184`，"含 80% probe 范数即判主"）。
- **残差认证**：`CertifyInverse`（main :1587-1630）逐列算残差/邻列 Gram 相关，集体预算 `total>4e-9f` 超标的列用 `PivotedExtendedEigenvector`（:1829-1862，带 adjacent pivoting 的扩展精度逆迭代，5 次迭代第 3 次起 Rayleigh 刷新）重做。
- **AIC Cube 反变换**：`eigh_cube_backtransform.h` 两个 Cube kernel（`CubeBackProcess` 64-tile / `CubeBackProcess16` 16-tile），Gram Q·Qᵀ（`ComputeGramPanels` :67-82）→ Neumann 多项式 5 级精确有限乘积（`BuildPanelTransform` :44-65，"Five exact finite-product factors, no convergence shortcut"）→ 投影+update 两步 Matmul 完成 Q←Q−Z·(Q·Hᵀ)；AIC/AIV 用 `CrossCoreSetFlag<2,PIPE_MTE3>`(6/7/8/9/10) 五个握手号编排（main `CubeBackHandshake` :1166-1190）。
- **tiling**：`MinimumTeam` 按 UB 容量迭代翻倍（`op_host/linalg_eigh.cpp:43-64`），`ChooseCube` 依 stride≥384 选 CubeMode2（:79-95）；workspace 按 `WorkspacePerMatrix()` 每矩阵独立段（:131-136）。
- **双输出组织**：特征值/特征向量分开 `DataCopyPad`（`Output` :1880-1890，brcb 广播一列后按列写），upper 三角用 Gather 反转行序（`TransposeStagedRows` :1891-1912）。

### 1.4 xju_aodebiao：Householder + 隐式位移 QL（非二分！）+ 逆迭代缺陷校正 + Wide 补偿精度，CRTP 四层

- **算法主线**：Householder 三对角化（`core.h:154-170 Tridiagonalize`，双三角方向统一由 `lower_` 分支）→ **隐式位移 QL 迭代直接出特征值**（`leaf.h:89-111 SolveQL`：先减对角均值 `DiagonalCenter` 中心化，分割找 unreduced 块，按 `|d[lo]|≤|d[hi]|` 选 `QlSweepUp/Down` 两个方向；迭代上限 `total<96U*n_`）→ 逆迭代缺陷校正（`NeedsCorrection` 残差 vs 谱隙 `error>gap*1.0e-6f*Root(norm)` 判定，`kernel.h:105-124`；`DefectCorrect` 用 Wide Rayleigh 商重算 + 2 次残差逆迭代 `RefineResidual` spectral.h:148-162）→ reflector 反变换（resident 全矩阵驻 UB / tiled 32 行分块两版，`core.h:282-322`）。
- **CRTP 架构**：`EighCore → EighLeaf → EighSpectral → KernelLinalgEigh`（kernel.h:22 private 继承），行为差异全部上提为虚表式内联谓词 `UseSmall/UseResident/UseCache/WantsVectors/VectorBegin/End`（kernel.h:49-61），同一份算法体被 4 种运行模式（SMALL/RESIDENT/COOPERATIVE/POOLED）复用；模板参数 2^4=16 组合里 host 只选 5 种（`tiling_key_linalg_eigh.h:24-30`）。
- **Wide 精度**：双 float `Wide`（`wide.h:21-65`），`#pragma clang fp contract(off) reassociate(off)` 只包算术区（:26/:59），除法 `WQuotient` 分超界/正常两路（:46-57）；QL 叶子可整档 Wide 化（`WideSolveQL` leaf.h:76-88）。
- **符号规范**：Cuppen 树下钻（`spectral.h:324-338 ClusterOrientation`：沿分裂点测 `MeasureCluster` 的 projection/boundary，`ClusterCut` 返回 0 下钻/1 回退/2,3 定符号 :310-322）→ 兜底 `RefinedOrientation`（Wide 逆迭代 + `ClusterOrientation`）；注入 `TwistedOrientation`（:445-465）带 `TwistedCut` 的 1/2/3 三态。`MeasureCluster` 注释点破 SLAED2 细节："z is scaled by 1/sqrt(2), while rho is doubled during the positive rank-one cut"（:302-306）。
- **twist 索引**：前向/后向连分式 pivot 取失配最小处 `MinPivotTwist`（spectral.h:390-399），单位向量从 twist 处起爆 `row.SetValue(twist,1.0f)`（:358）——LAPACK dstevx 手法完整移植。
- **tiling**：4 个策略函数 `SelectGroupTeam/SelectPooledTeam`（host:54-84），`resident = n<=128`；workspace 每组一段 `2*n*pitch + 6*512+16`。

### 1.5 同源对照表

| 项 | hit_lasth0pe | xdInternet | jnu_op-zxfj | xju_aodebiao |
|---|---|---|---|---|
| md5 聚类 | 独立（20 文件全唯一） | 独立（15 文件全唯一） | 独立（6 文件全唯一） | 独立（11 文件全唯一） |
| 相互重复文件 | **0** | 0 | 0 | 0 |
| 主题相同但实现各异 | secular D&C | Sturm/PWK+逆迭代 | Sturm×4+PCR 逆迭代 | QL+逆迭代校正 |
| 结论 | **4 份全为独立实现**，仅"Householder→三对角→(特征值)→(特征向量)→反变换"主线同构，无一行级拷贝 |

---

## 二、好在哪里（可学）

1. **编译期 tiling 全量预计算**（hit `eigh_host_plan.h:94-122`）：20 个 constexpr 函数把核划分/块边界/叶子偏移全部折叠进模板常量，运行期 host 只做形状分发，`static_assert(sizeof==1516)` 把 ABI 漂移变成编译错。可学：能 constexpr 的绝不留运行期。
2. **幂2缩放防上下溢**（hit `linalg_eigh.cpp:80-98 GetPow2Scale` + xd `base_s1.h:81-91 ComputePow2Scale` + xju `CenterDiagonal` core.h:113-125）：三家独立用同一招——只取指数位、不乘尾数，scale/1/scale 精确无舍入。可学：对数量级未知的矩阵先做 2^k 归一。
3. **双 float 补偿算术库化**（jnu `eigh_tridiagonal_basis.h:20-55` / xju `wide.h:21-65`）：two-sum/two-product（4097.0f 拆分）+ 带精度预算的除法，配 `#pragma clang fp contract(off)` 精确控制编译器优化范围（xju 只包算术区，jnu 全文件）。可学：把"准 FP64"做成 20 行内联库，成本 ~4×，救活 QL/逆迭代的病态收敛。
4. **符号规范三件套**（四家共识）：① seam 投影快判（jnu :1152-1165 / xju `MeasureCluster` spectral.h:290-307）② 含糊列走扩展精度探针（jnu `TridiagonalBasis::QR`）③ 最大分量 tie-break（hit `ResolveSmallColSignTie` leaf_small_b.h:229-247）。可学：特征向量符号是判题对齐的必答题，必须有一套分级 fallback。
5. **逆迭代早停判据无量纲化**（xd `CheckEarlyStopBatch4` invvec_s1.h:322-331）：用 `nsq·gap²` 与两次乘积 `s0·s1` 的阈值组合（4.0e4/6.0e8 等实测魔数）决定 2 或 3 次迭代，避免固定迭代浪费。可学：迭代次数用"误差×谱隙"的相对量门控。
6. **twist 起爆 + 相邻行 pivoting**（xju `MinPivotTwist` spectral.h:390-399 + `FloatFactors` :109-130；xd `ComputeBatch4InvPivots` 同款 swap）：把 LAPACK dstevx 的"扭转分解"完整移植——单位向量从 pivot 失配最小处起爆，避开病态前代。可学：逆迭代病态的标准解法是 twist 而不是加大迭代数。
7. **用 AIC 补 AIV 的短板**（jnu `eigh_cube_backtransform.h`）：反变换的 Q·Z 矩阵乘交给 Cube 单元（Gram + 5 级 Neumann 多项式精确有限乘积 + 投影/update），AIV 只管向量残差；五个 CrossCore 握手号编排双单元流水。可学：线性代数尾部的 GEMM 别在 vector 单元硬算。
8. **GM 输出缓冲当 workspace 复用**（hit `eigh_medium_coop_c.h:337-340`，把叶子/roots/zhat 全塞进 eigenvectors 输出缓冲；xd coop 模式 `gm_eigvecs` 中转 256 行 :112-118）：省 workspace 申请且最终会被覆盖。可学：**前提是能证明最后完整覆盖**（hit 中档靠 UnpackMedLeavesFromGM→UpdateMedStep2Final 全量重写保证）。
9. **rescale 计数塞进位段**（xd `base_s5.h:94-111`：溢出时 ×2^-64 且 `c += 1<<16`，Sturm 符号计数与指数补偿共用一个 u32）：零额外存储把"符号数 + 2^k 指数"打包。可学：位段复用省一整条数组。
10. **残差自认证**（jnu `CertifyInverse` :1587-1630）：算完不信任，逐列残差 + 邻列 Gram 相关 + 集体预算，超标列降级到扩展精度重做。可学：数值算法的最后一道闸应该是"算完自查"，坏列局部重做比全体重算便宜。

---

## 三、不容易想到的（需要注意）

1. **PIPE_S 屏障当填充指令**（hit `linalg_eigh.cpp:208-211 EIGH_PAD4/16/64/256` 宏，在 `FindTqlSplit16` 未命中、`Km==1`、tie-break 等 30+ 处插不同强度的 padding）：用空转屏障手工平衡两条流水时序——这是真机调出来的暗知识，注释里无一字解释。
2. **tql 的 Wilkinson shift 分段**（hit `eigh_leaf_small.h:49-67`）：`|g|>1e4` 直接取 `r=ag`、`|g|≤1` 用 `RsqrtUnit12` 二次多项式逼近再两步牛顿——shift 的 sqrt 也做了精度/速度分段。
3. **Gu-Eisenstat 恒等式防溢出**（hit `eigh_secular_common_b.h:64-80`）：deflate 后的 z 不直接算 `z²=1+ρΣz²/(d-τ)`，而用 `z_k² = -(num/ρ)·∏(ad_k-ad_j)/(ad_k-ad_oj-τ)` 的连乘式配合 ±2^64 手工缩放——D&C 教科书里一句话，代码里是 40 行位运算。
4. **Sturm 双步递推**（xd `base_s5.h:75-86 SturmStep2`）：一次推进两个对角元（p 与 pp 交错），奇偶 n 都归一到同一循环——比教科书单步快近一倍且奇偶分支消失。
5. **逆迭代的 hash 种子向量**（jnu `SeedInverseVectors` :1632-1659，`(i+1)*747796405+(index+1)*2891336453` 再 xorshift-multiply）：种子必须"invocation-local"——不同 batch/不同核的同一特征值要用不同随机起点，否则相邻列收敛到同一向量后正交化代价爆炸；常数为 murmur 系。
6. **PCR（并行循环消元）解三对角**（jnu `PcrSolve` :1380-1422 + `SchurInertia` :812-848）：消元按 2^k 步长分轮，奇数行一轮内 SIMD 并行——把 O(n) 串行递推变 O(log n) 轮 SIMD，还顺手给出符号计数（inertia）替代 Sturm。
7. **QL 中心化**（xju `SolveQL` leaf.h:95-110）：迭代前整体减 `DiagonalCenter`、算完加回——中心化让 shift 公式 `(d[l+1]-d[l])/2e` 的量级变小，收敛迭代数显著下降；判题上还顺带稳定了 Rayleigh 商。
8. **checkpoint 分段接力**（xd Stage96，main :1610-1616 + `StoreStage96Checkpoint` :1559-1573）：256×256 三对角化单核 UB 装不下中间态，用 8 lane 做前 96 步、把阶梯式 reflector 存 GM，再由第二段 kernel 续算——"两个 kernel 共享一个矩阵"的接力模式。
9. **deflate 的 AM-GM 免费上界**（jnu `Deflated` basis.h:129-136：`e² ≤ eps²·|d_i|·|d_j|` 判据先用 `e ≤ 2.22e-16·(|a|+|b|)` 粗筛）：一比较挡掉绝大多数非 deflate 行，避免无谓的扩展精度乘法。
10. **批4 lane 复用 pivot**（xd `ComputeBatch4InvPivots` invvec_s1.h:36-50：sm==3（两 lane 同时 swap）时 `inv01=1/(p0·p1)` 一次除法出两个逆）：4 个 shifted factorization 的 pivot 相乘共享，除法次数从 4 降到 2。

---

## 四、容易想错的（要避免）

### A 类：这份代码自己写坏的/自己防的（作者踩过或贴着悬崖）

- **A1** workspace 复用 eigenvectors 输出缓冲（hit）必须证明"最后全量覆盖"：中档靠 `UpdateMedStep2Final` 对每列无条件重写兜底（`eigh_medium_coop_c.h:317`），大档靠 `SortAndTransposeLargeStedcToQT`+`FixSignAndWriteBackLarge` 重写；任何一档漏写一个分支（如 `write_out=false` 的 fallback 组）就会把中间态当结果漏给用户——hit 在 fallback 组用 `write_out` 参数显式区分正是补这个洞（`eigh_large_stedc_c.h:414-416`）。
- **A2** Sturm 递推的零 pivot 符号歧义：三家分别用不同微扰——jnu `Adds(p,p,-1e-30f)`（:688）让 +0 变负、xd `InitP0Lane` 把 |p|<1e-20 钳到 -1e-20（base_s5.h:129-131）、xju `pivotFloor` 符号保持（spectral.h:369）。**直接写 `p<=0` 计数而不钳零，在半正定矩阵上会把秩多算 1**（A 类，三家都防了；漏防即错）。
- **A3** 逆迭代收敛列坍缩到同一向量：固定种子向量 + 相邻列 gap<1e-4 才正交化（xd invvec_s1.h:247-252），jnu 则用残差认证兜底（`correlation>3e-5f` 判坏列 :1610）。若只做"迭代后统一 Gram-Schmidt"，N≈200 时是 O(n³) 额外开销。
- **A4** QL/反变换的旋转方向：xju `QlSweepDown` 用 `QueueRotation(i,cosine,-sine)`（leaf.h:170）而 `QlSweepUp` 用 `(cosine,sine)`（:138）——降序 sweep 的 s 必须取反，漏一个负号整列镜像（xju 用 `descending` 参数贯穿 `CarriedRotate` 防了）。
- **A5** 影子行/pivot 行的双缓冲轮换（jnu `pivotRows[(k%2)*2*Stride]` :577、hit `ping_pp=(ui&1)*meta_slot` tridiag.h:325）：跨核广播的"下一行"必须双槽，否则快核在慢核消费前覆盖（jnu 注释原话 "Two workspace rows prevent a fast core from overwriting a row before another core has consumed it"，:642）。
- **A6** upper 三角输入的行序反转：jnu `LoadSmallMatrix` 用 `upper?n-1-i:i` 全量翻转（:397-409）、xju 反变换 `j=lower_?n_-3U-step:step+2U` 双向遍历（core.h:289）——只测 lower 就提交，upper 档必翻车（xju 把 lower_/upper 双路写进每个循环索引，工程量大但避免了 mirror bug）。
- **A7** Rayleigh 商分母为零：xju `DivideOrZero`（core.h:24-27）显式检查 `divisor.h==0 && divisor.l==0` 才返回 0，注释强调"caller retains its zero-norm/failure policy"——直接 `rayleigh/norm` 在零向量上出 NaN 并污染后续所有判据。

### B 类：读者容易踩的坑（读代码时想错的地方）

- **B1** "QL 还是 QR？"：xju 用 **QL**（从低端收敛，对按行存储更友好——row i 与 i+1 相邻连续），hit/xju 的 sweep 里下标从高往低走是 QL 不是笔误；把它当 QR 改方向会破坏收敛性证明。
- **B2** hit 的 `#include "eigh_leaf_small.h"` 在类体内部（kernel cpp:213-226）：那些 .h 不是头文件是"类成员函数片段"，没有 include guard、直接拼进 `KernelLinalgEigh` 私有区——把它们当普通头文件单独编译会满屏语法错。
- **B3** EIGH_PAD 宏不是防御性代码：它们改变真机时序，删掉任何一个 pad 都可能让原本"恰好卡线通过"的档位 precision 翻车（A2 同源的时序问题）；移植时不能当噪音清理。
- **B4** `swap_mask` 里的 swap 是**相邻行交换**（adjacent pivoting），不是全选主元：读 xd `StepElimLane`/xju `FloatFactors` 时把 `sw` 理解成普通 pivoting 会漏掉回代时的 `-e[i+1]/e[i]`（`ee_rat`）修正项——swap 后 sub-diagonal 元素身份互换。
- **B5** xd 的 `ub_eig` 先后存两种东西：Sturm 二分的初值与逆迭代 Rayleigh 商的终值（`main:274` `ub_eig.SetValue(c0, rq0/nsq0)` 覆盖）——读 `ComputeEigenvalues` 处以为就是最终特征值，实际以 Rayleigh 商为准。
- **B6** xju host 写死 `const bool POOLED=false`（op_host/linalg_eigh.cpp:98）：第 5 种模板组合（POOLED）全链路实现完好（pooled.h 111 行 + SelectPooledTeam）但被一行常量禁用——不要以为 tiling_key.h 里 5 个组合都在跑；读 `SetBlockDim(blocks)` 要先确认 COOPERATIVE 分支是否生效。
- **B7** jnu 的 `SyncAll()` 无参 vs `SyncAll<true>()`：分布式三对角化每步两次全量同步（main :268-275 ReduceExtended 循环内），漏掉第二个（Collect 后）会让 ApplyExtendedCorrection 读到未发布的 w/red——数量是 2n 次同步起，"能并行"的第一印象在这里不成立。

---

## 五、横向对比 + 线性代数族总图 + 迁移清单

### 5.1 横向对比表

| 维度 | hit_lasth0pe | xdInternet | jnu_op-zxfj | xju_aodebiao |
|---|---|---|---|---|
| 特征值算法 | D&C secular（中）+ STEDC（大）+ tql2（小/兜底） | Sturm 二分 + PWK QR 双路 | Sturm 二分 ×4 形态 + PCR inertia | 隐式位移 QL 直接收敛 |
| 特征向量 | D&C 内 Z 矩阵旋转 + Gu-Eisenstat | 逆迭代批4 + Rayleigh 覆盖 | PCR 逆迭代 + 双 float 认证 | 逆迭代缺陷校正 + twist 起爆 |
| 三对角化并行 | >128 行跨核环所有权（大） | coop 全核行分 / Stage96 8-lane | 全程按行分布式 | lane0 主导 + 全核分片积 |
| 精度策略 | 幂2缩放 + 手工 2^64 缩放 | Sturm 指数位段 + 幂2缩放 | ExtendedFloat 双 float 全程 | Wide 双 float（QL 可选全程） |
| 符号规范 | 最大分量 tie-break | seam 投影 + fallback | seam + 扩展精度 QR 探针 | Cuppen 树 + twisted 三态 |
| 反变换 | vector 单元 rank-1 累积 | vector 单元 reflector 对 | **AIC Cube**（64/16 tile） | vector 单元 resident/tiled |
| workspace | 0（复用输出缓冲） | mode0 用 GM，余全 UB | 每矩阵独立 GM 段 | 每组 2·n·pitch+3072 |
| UB 特技 | 全矩阵驻 UB（16KB）@中档 | 分区压缩 zone_offset 表 | packed 8×8 tile 物理布局 | resident n≤128 全驻 |

### 5.2 线性代数族总图（eigh ↔ pinv ↔ det ↔ solve/lstsq）

```
线性代数族（谱方法主干）
├─ eigh（本族 4 份）：A → Householder 三对角化 → {D&C secular | Sturm 二分 | QL 迭代} → 特征值 Λ
│                                        └→ {D&C 内旋转 | 逆迭代(+twist)} → 特征向量 V
│    ↓ 复用关系（谁用谁的子程序）
├─ pinv（09/21/26/32/45 号，whu/beizhi 系）：对称半正定时 pinv ≡ V·diag(1/λ⁺)·Vᵀ
│    · pinv 的 Jacobi 系（whu/beizhi 已在 pinv 文档归档）与 eigh 无共享代码，
│      但共享同一套数值防线：幂2缩放（hit GetPow2Scale ≡ pinv 的 amax 归一）、
│      SafePivot/ClampPivot 钳位（jnu 1e-20f ≡ pinv 的 pivot floor）、符号 tie-break。
│    · 本族四家的 adjacent-pivoting shifted LDL（xd ComputeBatch4InvPivots /
│      xju FloatFactors）与 pinv 的 Cholesky 型 LDL 是同一族消元，swap 记录方式可互搬。
├─ det（k73 并行在写）：det(A) = ∏λᵢ —— det 可直接消费本族的特征值输出；
│    jnu 的 PCR inertia（SchurInertia）一次同时给出符号计数（det 的符号）与
│    Sturm 等价的二分判据 → "eigh 的二分内核 = det 的惯性内核"，同一份递推两个用途。
└─ solve/lstsq（62/69 号）：三对角 shifted solve（本族逆迭代核心）
     ≡ 62 号 XDU lu_factorization/triangular_solve 的 tridiagonal 特例；
     xju/xd 的 ForwardPivots/BackwardPivots 连分式 = 69 号 njust Lanen256 前代的双向版。
```

一句话：**eigh 是本族"谱方法供给端"**——它的三对角化器、shifted tridiagonal solve、二分/QR 迭代器三类子程序，分别向 pinv（正交基）、det（惯性/符号）、solve/lstsq（三角求解）输出可复用组件；反向地，eigh 的 tiling 分档、UB 驻留、幂2缩放全部与 62/69 号已归档手法同源。

### 5.3 与我方可迁移清单

1. **幂2缩放函数**（hit :80-98 / xd :81-91，20 行）：任何含迭代/除法的算子先做，零舍入成本。→ 直接进我方 swiglu/pinvy 工程的通用 numeric.h。
2. **双 float Wide/ExtendedFloat 库**（jnu basis.h:20-55，36 行；xju wide.h:21-65，44 行）：precision 卡在 0.999x 的算子的最后手段；jnu 版带 DivideBy 的精度预算更完整，优先抄 jnu。
3. **twist 起爆逆迭代**（xju spectral.h:390-408）：凡是"病态三对角/三角求解 + 特征向量"场景，比加迭代次数便宜一个量级。
4. **编译期 tiling 结构**（hit eigh_host_plan.h）：分档算子的 host 端样板——constexpr plan + static_assert ABI + host 只做形状分发，比运行期 if-else 少一次分支且可整体单测。
5. **残差自认证 + 局部降级重做**（jnu CertifyInverse）：判题 precision 类失分的兜底框架，比整体降精度便宜。
6. **符号规范三级 fallback**（seam 快判 → 扩展精度探针 → tie-break）：四家共识，任何"输出带不定符号"的算子（SVD/特征分解/旋转矩阵）直接套。
7. **AIC Cube 补 GEMM 尾巴**（jnu cube_backtransform）：vector 单元算不动 N² 级回乘时的标准拆法（Gram→多项式→投影三段 Matmul + 5 个握手号），910B/910_93 双平台已验证。
8. **EIGH_PAD 时序填充思路**（hit）：真机卡线档位的微调手段——但必须整组复制并记录对应档位，不可单独移植（B3）。
