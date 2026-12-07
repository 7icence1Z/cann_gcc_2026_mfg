# 43 · 各队 op_host 层收尾逐行（k43）

> 范围：此前 01/04/05/06/09/33/34/35 号读的多是 op_kernel 与 tiling 头，**各队 host cpp 基本未逐行读过**。本文逐行读完 17 份 host 文件共 **5,670 行**（含 xjtu fire_host_plan.h 156 行）：
> snnu(swiglu 203/pinv 366/fire 216) · whu(pinv 346/fire 211) · nju(fire 324) · GDUT(fire 228/safetybelt 343) · NJPJI(det 134/fire 128/splineconv 209/treeline 136) · xjtu(fire 133+plan.h 156/safetybelt 497) · cuhksz(swiglu 613) · seu_fumei(swiglu 327) · shu(swiglu 193) · beizhi(pinv 219) · SZKT(swiglu 245) · GNU(125) · MARS(162)。
> 已读段标注：无——以上 cpp 均为首次逐行（09 号仅引用 beizhi host 的 tiling 段 :79-89 结论，本文以源码行号为准）。

---

## 一、实现方式（每队一小节 + shape→key 映射表）

### 1. snnu（我方）swiglu host（203 行）

- `:49-57 ISqrt` 整数二分平方根从 `len_w1` 反推 d（W1 是 [d,d] 方阵），**避免浮点 sqrt 的整数误差**与 kernel 指纹精确匹配。
- `:84-87` mTotal = len_x / dimD；`:96` 全结构体 `volatile char` 逐字节清零（G.CPP.01，防 mmRaw 残留使 Cube 协议误命中）。
- `:104 SetBlockDim((mTotal==1u)?1u:num_cores_aiv)` —— **M==1 四点单核发射**（v148 标定：39 核空退仍计时长）。
- `:28-39` `__has_include` 三路探测 `matmul_tiling.h`，miss 态不引用任何 Matmul 符号保证评测 g++ 编译过。
- `:117-152` T9 规格（d==8192 && m==8）：MatmulApiTiling 生成 TCubeTiling，`:140-141` **按字节拷进 tiling->mmRaw**；失败 ⇒ mmBaseM 保持 0 ⇒ kernel 自动回退 v127 向量路径。
- shape→key 映射：**无 key 维度**（`ASCENDC_TPL_SEL_PARAM(context, DT_INPUT_X)` 仅 1 维 :90），分派全靠运行时 tiling 字段 + kernel 侧布尔。workspace：默认 0，T9 分支 32MB（:145）。

### 2. snnu（我方）pinv host（366 行）

- `:80-90` rtol 缺省推导三态：rtol<0 且 atol==0 ⇒ `max(m,n)*eps`；atol>0 ⇒ rtol=0。
- `:85-98` v53 多核 sweep：`cols>128 && cores>=batch` 才启用，`k_per_batch` 双重封顶（8 上限 :90——**K>=11 SyncAll 挂死 507035 实锤**；AIC 24 个再封顶 :94-97）。
- `:111-133` 方阵分档：n>208 ⇒ 1 block（v169 决定性实验：batch==1 时多余 block 全程空跑只加 HBM 流量）；128<n≤208 ⇒ 13 块 16 列切片（v106）；≤128 ⇒ 1。
- `:161-173` workspace 精确公式：G/V/YR/norms 四区按 `aligned_rows/aligned_cols` 逐项累加再 512B 对齐；multi 态 batch 维共享 + norms 交换槽 `(aligned_cols+8)`。
- `:186-215` Cube scratch 与 kernel `CICubeWsFloats` **同式镜像**（perBlk = 3nP²+2nP·cw3+6nP·pbmax3+48），v106 注释：旧公式漏 12 个 slab 会写越界。
- `:242-297` 两个 MatmulApiTiling：mmTiling（trailing-update，v118 切片模式 N=416→224 省 46% GEMM；v138 K=面板宽 32/16；baseM 64 使利用率 58%→78% :266-270）、mmTiling2（回代方阵）。
- shape→key：1 维（DT_A :308）。core 数全档规则化，无魔法数（除 13/20/24/208）。

### 3. snnu（我方）fire host（216 行）

- `:29-66 SelectBlockDim` **复刻 kernel 的 gb/upb/ng 三连**（SMALL_CAND_H=1024/BIG_CAND_H=196608/CHUNK_MID=256/CHUNK_BIG=560 逐字一致，:36 注释"事故⑦的教训"），含 dtype 相关的 32B 对齐门控（:57-58 `tailC*6*elemBytes %32`）。
- `:42-46` 小档标量路径封顶 8 核（§9.4 实测 1.56µs@8 核）。
- shape→key：1 维（DT_RAW_PRED :93）。

### 4. whu pinv host（346 行）

- **10 维 TPL key**（:315 `DT_A,COMPACT,TAIL,WAVE,LOCAL,GROUP,PIPELINE,WINDOW,CUBE,RECT`）——全库最宽。
- `:18` 入参校验即拒：m/n>512、hermitian=true 直接 GRAPH_FAILED。
- `:49-56` **UB 预算模拟**：`inverseBytes` 逐项累加（2·cols·stride+4·stride+4·r8+8·rows+k8+32+8·(r8+k8)，rows≤32 加 4·k8·k8），`inverseTile` 从 8 逐次减半直到塞得下（:53）。
- `:57-72` stride 双候选：narrowStride（64 对齐+尾 padding）vs 128 对齐，用 `capacity()` lambda 算两种步长下的 tile 数，**谁的任务轮数少选谁**（:69-70）。
- `:74-86` resident 判定：`cores = min(GetCoreNumAic(), (cols+1)/2)` —— **每核认领 2 列**；residentBytes = 2·owned·stride；residentCapacity>0 才驻留。
- `:87-122` batch>1 分组两轮搜索（groupCount 从 batch 递减找整除、owned≤64 闸门）；`:123-150` panelLaunch 三候选 pitch 比较；`:201-217` GROUP 且 r8%64≠0 时 target=（3·AIC+AIV)/4 重排核数。
- `:219-244` PIPELINE/WINDOW 资格：producerBytes/workerBytes 两端 UB 模型（:221-225），window 变体用 `(cols*3/8+15)/16*16` 窗宽再验（:231-242）。
- `:245-268` CUBE 分支：INT8 Matmul（mt.SetAType DT_INT8 :250-251，**量化中心 GEMM**），双 TCubeTiling（cube+correction）存进扩展结构 `ext->base=saved`。
- `:303-310` **200² 硬编码终点**：cols==200 && batch·13≤AIV ⇒ `t->stride=456; SetBlockDim((batch*13+1)/2); WAVE=1`。
- shape→key：10 维组合即 key；workspace `:177` local?0:batch·(cols·stride·(parallel?2:1)+metadata)。

### 5. whu fire host（211 行）

- **PATH 0-66 档位机**（:30-153）：`total≤128→0/3、≤65536→2、否则 1`，fp16+8 对齐→5，大档按 8/16 组 span 落 12/13/21/31/32/33，batch==4 整 256 tile→34/35，幂 2（`(c&(c-1))==0` :120）/2 幂-1（`(c-1)&(c-2)==0` :124）→36-43，末尾 51/52/53/54/65/66。
- 每档自带核数上限与 SetBlockDim（:160 `PATH==54?cores*4:(51?cores*2:cores)`）。
- `:155-159` PATH 33/34 把核数编码成 log2 移位量塞进 segments。
- shape→key：2 维（DT,PATH :162）。

### 6. nju fire host（324 行）

- **魔法 key 白名单直通**：`CompleteDevelopmentReuse`（:25-37）——requested 命中 `0xc300/0xc380/0xb300/0xb500/0xb501/0xb280/0x7b2e/0x7b34/0xb240` 之一原样返回，否则写通用 header 返回 2（泛化路径）。
- `TrySmallTiling :70-85`：(4,4097)→0xb280@20 核；(1,32)→0x7b36/0x7b2e；(2,33)→0x7b38/0x7b34。`TryLargeFloatTiling :86-94`：(8,32768/32769,fp32)→0xb500/0xb501@43 核。`TryLargeHalfTiling :95-102`：(8,32769,fp16) 47 核→0xb603、43 核→0xb601。
- `FramePlan :124-148`：schedule.geometry = activeLanes|(batch/groups)<<16 位域；reuse 编码 `0x4000/0x2000/0xa000/0xe000/0xc000|frame`（frame 为 128 对齐帧宽）；:140 `0xa000|(batches<<4)|(frame/128)` 整帧压缩编码。
- `:153-191` 三组 Adjust* 按 (batches,n,available,cores) 精确匹配后改写 reuse；`:187-190` 非已知帧族强制回落 2。
- `:268-274 ValidateInputs`：用 `uint32_max/6` 上界**放行安全非对齐 size** 而不是拒绝。
- shape→key：2 维（DT,compiledReuse :57）；核数全部白名单内硬编码（43/47/20/8/32…）。

### 7. GDUT fire host（228 行）

- `:27-32` R13-D 判据常量（FCF_ROUTE_MIN_CANDIDATES=512/MIN_PER_CORE=512）**复制进 host 而非 include kernel 头**（注释：judge opbuild 不能依赖额外拷贝的头）。
- `:43-49 CoreRoute` 四开关：blockFactor/usedCoreNum/usePad/scalarOnly/batchSplit。`:145-149` blockFactor=ceil(total/cores) 起步。
- `:91-110 SelectScalarRoute`：fp32 且非 pad 且 blockFactor<16 且多核 ⇒ scalarOnly；每核 15 个（scalarPerCore）重算预算。
- `:112-127 SelectBatchRoute`：cores%batch==0 且 blockFactor∈[16,512) ⇒ batchSplit。
- `:166` key 4 维（dtype,usePad,scalarOnly,batchSplit）；`:179-181` **唯一用 IMPL_OP_OPTILING 宏**注册 Tiling/TilingParse 的队。
- shape→key：无 shape 特化（纯规则）。

### 8. GDUT safetybelt host（343 行）

- **`:163-176 blockDim 恒取 8`**——四步标定注释全文在 host（最贵教训）：
  - ① MIN_ROWS_PER_CORE=1 ⇒ B=256 时 43 块 5.12µs → 4 块 2.54µs；
  - ② 甜区策略 → 线上 12 例 46.52µs；
  - ③ 本机扫描 **bd≤4 命中慢路径**（B=256 bd=4 3.71µs vs B=320 bd=5 2.55µs），bd≤4 每例首帧 +1.2~2.5µs 尖峰，钳到 8 后 46.52→41.30µs（**−11.2%**）；
  - ④ **bd=5 专属漂移 +1.39~+1.69µs**（与 shape、冷启动都无关）⇒ 直接把 bd=5 从配置空间删除。
- `:286-309` **dtype 6 列组合防 161002**：aclnn 校验是"整组列匹配"，fp16 首例被拒的唯一变量是 dtype 组合没被声明 ⇒ c0-c5 六列全声明，输出宽度由运行期 desc（outIsF32）驱动。
- `:263-277 InferDataType 刻意空实现`："输出宽度必须由调用方给什么决定，不能由本函数单方面裁定"。
- shape→key：1 维（DT_PERSON_BOXES :230）。

### 9. NJPJI det host（134 行）

- `:11 MAT_BUDGET=176*1024` 行 tile 预算；`:45-53 tileRows=MAT_BUDGET/rowBytes`，上限 128（主元归约缓冲 1024 长，rows*8 不能超）。
- `:79-89` **workspace 按 BLOCK_MAX(40)×n×stride 预留 + 16MB 余量**——注释实锤两个事故：按 2 核报 528KB 时框架给 nullptr（n>216 streaming 直接返回 0）；报得刚好够（n=256 边界）也被判不足传空指针。**"框架实际启动核数可能大于 SetBlockDim 值"**。
- shape→key：1 维（DT_A :66）。

### 10. NJPJI fire / treeline host（128/136 行）

- **"先定目标核数再反推 tileLen"**（fire :36-58、treeline :40-61 同构）：`tilesPerBatch=ceil(wantBlocks/batch)` → `tl=ceil(numCand/tilesPerBatch)` 再 8 对齐、TILE_MAX 封顶 → totalTiles 再 min(cores)。注释：**原来 tileLen 下限 64 会让小 numCand 只用 8 核**。
- fire `:105-108` **DataType 列组合非笛卡尔积**：必须 (fp32,fp32,fp32) 与 (fp16,fp32,fp16) 整列声明，否则 fp16 用例 161002。
- shape→key：1 维。

### 11. NJPJI splineconv host（209 行）

- `:43-66` 5 个 attr 全解析（dim/ks/open/degree/aggr 字符串首字母判 mean）。
- `:84-103 tileNodes 双重上限`：先 UB 预算（`UB_BUDGET−(2·wBytes+edgeBytes+4096)` ÷ numCout），再**核数反推** `capByNodes=ceil(numNodes/wantBlocks)`（:94 注释同款"忽略核数"教训）。
- shape→key：1 维（DT_X）。

### 12. xjtu fire host（133 行）+ fire_host_plan.h（156 行）

- **host=薄壳，决策全在纯函数规划器**：`fire_partition_sizes`(:36) → `fire_select_partition`(:64) → `fire_complete_partition`(:95) → `fire_make_plan`(:128)，全部 `inline` 无平台依赖（可 CPU 单测）。
- 四象限分派（plan.h :69-93）：compactSingleTile(totalRows≤8192) / 巨型(totalRows≥cores·1664·3) / batchOne / 中档；TILE 档 32/64/128/512/528/640/896/1024/1640/1664（:32-35 fire_mid_tile）。
- **2 字 packet 位域打包**（host cpp :52-80 WriteFirePacket）：TILE>1024 时 control 低 6 位让位给 bounded batch（`(batch-1)<<16`）；小中档把 packedUnits/extraUnits/blocks/dense/batchOne 重打包 + 幂 2 batch 的 shift 塞 :30（plan.h :147-152 `shift=(batch>1)+(batch>2)+(batch>4)`）。
- `SelectFireMode`（host cpp :31-51）：dense 完整 tile 且单 owner ⇒ MODE=2（"no dynamic header fields"）；非对齐输出 batch stride 证伪 dual-output 域（:46-48 `(n*20)&31`）。
- shape→key：3 维（DT,TILE,MODE :98）——**TILE 和 MODE 都进 key**。

### 13. xjtu safetybelt host（497 行）

- `GeometryTilingPlan` 类：3 个 PlanningGroup 共 18 个 Plan 阶段（:54-82），每阶段一个结构决策；`:469-474` TilingFunc 仅校验+委托。
- **tileClass 数字编码 shape 族**（:147 初始类、此后 10+ 个阶段改写）：32/64/512 tile 基类 3-20、identity 族 26-35、folded 99-154、smallHalf 155-179、short 211-241、特化终点 248/250/251/255。**stage 间传递靠这些整数常量**，如 `:160 tileClass=99+(workers-2)*8+(batch%64-1)`。
- TPL key **8 维**（:417 `dtype,outdtype,thresholdKind,tileClass,addressPlan,broadcastPlan,floatMetadataPlan,repeatAddressPlan`）——全库最宽的语义 key。
- `:416-427 Serialize`：floatMetadataPlan 族把 `{waistRatio,1.0f,0...}` **8 float 元数据直接 memcpy 进 raw tiling data**（绕过 TilingData 结构体）。
- `:327-414 PlanRepeatAddress` 三组 TryRepeatResource（优先级链）产 repeatAddressPlan 13-68。
- `:297-303` 非 nativeSignature 全归零回泛化：`tileClass=0; SetBlockDim(genericWorkers)`。
- OpDef dtype **8 列**（:488-491），比 GDUT 的 6 列更全。

### 14. cuhksz swiglu host（613 行）

- **useCube 0-15 状态机**：0=Vector/1=Cube 库/2=资源校验过/3,4,5,7,9=Tiny/GEMV 族/6,8,10-13,15=Cube 链/14=K16 向量 packed。每档都有一组 `Can*/Select*` 谓词。
- **五级内存资格判定**（与 SZKT 并列最全）：`ReadCubeMemory`(:64-72) 查 L0_A/L0_B/L0_C/L1/UB 五项；每档资格式形如 `:117-118 abytes≤l0a && bbytes≤l0b && 4·area≤l0c && abytes+2·bbytes≤l1 && 10·area+4·tileN+4096≤ub`。
- `:526-529` **本地 B4 核数 cap**：AIC>20⇒20、AIV>40⇒40（注释"Local B4 core-count control"）。
- `:222-240 DistributeTiles`：任务数不足核数取任务数；useCube==2 且整除 tileN 再验 L1 可开 6 档（链式升级）。
- `:153-197 SelectLibraryTiling`：MatmulApiTiling GetTiling 失败两级回退（RetryMatmulTile tileM=alignedRows→64），仍败 ⇒ useCube=0 回 Vector（"库 tiling 被拒仍是合法 Vector 执行"）。
- `:434-467` KernelSelector{active,dimTag} 把 **activeBlocks 与静态 dim 编进 key**（`SelectBaseKey/SelectCubeKey/SpecializeVectorKey`），`:513` TPL 4 维（DT,CUBE_MODE,ACTIVE_BLOCKS,STATIC_D）。
- shape→key 映射（主要档位）：
  | 条件（host 行号） | 结果 |
  |---|---|
  | d>64 或 (d==64&&rows≥8&&work≥1MB) :75 | useCube=1 起步 |
  | rows≥96 且 tasks96x128≥2·aic :85-88 | tileM=96,tileN=128 |
  | rows≥128 && d%128==0 且 8·newChain≤9·oldChain :94-106 | tileM=128,tileN=128 |
  | rows≥16 && d∈[8,64] && work≥2048 :140-147 | useCube=2,tile 32×16（小 Cube）|
  | alignedDim==16 && rows≥8 :204-210 | useCube=14（K16 packed）|
  | d==13,directR32,rows 13-32 :459-464 | rowTags[5]={2,3,4,64,5} 查表 key |
  | d==256,tile 64×64,tasks==2·blocks :310-314 | staticTwoJob（tag 6/4）|
  | tile 128×128,d==128,rows==256·blocks :317-320 | staticK128TwoJob |
  | dim==32/64 && rows<4 :397-403 | staticResident |

### 15. seu_fumei swiglu host（327 行）

- **九点路由表**（`Route` :91-118）：`(m,d)→(key,blocks,userBytes)` 硬编码 9 条，**miss 即 GRAPH_FAILED**（不支持泛化 shape）。
- **TilingData 只有 8 字节**（`:130-133 alignas(8){uint64_t reserved}`，注释"Static kernels receive dimensions through template selection, not tiling loads"）——**维度全走模板实参**。
- **per-key 核型声明**（:141-187）：key 32-36/44=AIV_ONLY，**38/39/40=MIX_AIC_1_2**——K184"MIX 复活三件套"的完整实证范本（per-key KERNEL_TYPE + ASCENDC_TPL_KERNEL_TYPE_SEL）。
- `:88-89` 注释直白：**"Fixed evaluation target: Ascend 910B4, 20 AIC / 40 AIV"**。
- `SWIGLU_HOST_MODEL_ONLY` 编译开关（:121/:327）：路由表+shape 解析可**脱离 CANN 头在 CPU 调测**。
- shape→key 映射表（:100-110 原文）：(1,4)→33@8核 / (2,64)→36@8 / (512,256)→38@16+1MB / (1,32)→34@8 / (4096,128)→39@16+4MB / (1,1)→32@8 / (21,13)→35@8 / (85,33)→44@34+36KB / (8192,256)→40@20+8MB。
- key→workspace 硬绑定在同一条 Route 记录里。

### 16. shu swiglu host（193 行）

- 同款**九点路由表**（:32-42）：(m,d)→(variant,workers,workspaceBytes)，miss ⇒ `{m,d,29,0,0}` **泛化回退 variant 29**（与 seu 的 fail-hard 不同）。
- `:151-154` blockDim：totalElements≤4096 ⇒ 1，否则 **AIC 数**；dispatch.workers 非零则覆盖。
- **C7/C8 特化在 host 生成查表数据**：`FillC7Tiling`(:65-75) 生成 16×16 weight_indices（13×13 内 n·13+k，外圈全 169 哨兵，×2 是 half 字节步长）；`FillC8Transpose`(:77-99) 生成 **VA 地址表**（`(address>>5)&0x1fff` 13-bit×4 槽打包进 uint64——29 号发现的 kernel 侧 vnchwconv VA 表的 host 侧源头，字面地址 14944/58080/2112/4416/7264）；`FillC8Masks`(:101-121) 生成 144 word 权重掩码 + u/v 双分离掩码（80 lane 奇偶拆分）。
- shape→key 映射：同九点（variant 33→53/38→50/44→55 等），泛化 29。
- workspace：38→786432、39→2097152、40→8519680+sys（:158-159）。

### 17. beizhi pinv host（219 行）

- `:36 cached = p*(qp+pp)<=32768` —— 32768 即 19000 量级的 UB 预算门，**cached/LARGE 二分**。
- `:47-63 ConfigureGroups`：minGroup 自增直到 `(2pp+minGroup·8−1)/(minGroup·8)·8·(pp+8)>19000`；g 从 1 找最大整除因子；`group≤2pp/8` 上限；**199/200/256 三处 shape 特判**（:58-59 p==256&&方阵&&group>16⇒16；:61-62 pp==200 反推 group）。
- `:65-84 ConfigureCube`：`group%2` 先减一；singleM 按 group 分档 16+→32、12+→48、否则 64；MatmulApiTiling singleM×256×256；结果写 `LinalgPinvCubeTilingData.extended->cube`。
- `:126-135 SelectKernelWidth`：WIDTH=group==4 时 +64；LARGE && p==256 ⇒ WIDTH=2（Cube）；p==199/200 ⇒ WIDTH=3。
- `:101-114 SetWorkspace` oldSize/fastSize 双公式取 max，q≤64 小题 group==4 时仅 batch·128+256。
- `:161-162 SetDataSize` 按 WIDTH==2 切换 tiling 结构体大小——**动态 tiling 载荷长度**。
- shape→key：3 维（DT_A,LARGE,WIDTH :160）。

### 18. SZKT swiglu host（245 行）

- **唯一用 `context->SetTilingKey()` 直调 API** 而非 ASCENDC_TPL_SEL_PARAM 的队（:71/:98/:127/:130/:140/:146/:151/:155 等，枚举 SWIGLU_SPLIT_K/CUBE256/CUBE128/RESIDENT_STATIC/FULL_K/ROWS33/SCALAR/ROW4/ROW32/ROW64/ROWS13_STATIC/ROWS13_DYNAMIC/ROW_DYNAMIC）。
- 五层分派：`PlanSplitK`(:65-80，d>L1 baseK 或大 D 小 M 或 m%BM==1) → `PlanFixedCube`(:82-105，(512,256)→8 核 / (4096,128)→16 核，五级内存资格) → `PlanRemainingShapes`(:135-162，(85,33)→17 核 / d∈{1,4,32}/(2,64)→8 核 / d==13→STATIC/DYNAMIC / m≤aiv→ROW_DYNAMIC) → `PlanFullK`(:107-133)。
- `PlanGateResident`(:23-63)：d∈{128,256} 且 rows%BM==0；groups=min(aic/columns,totalPanels)；五级内存判 `panels·xTile+weight≤l1 && ubBytes+1024≤ub && 2·xTile≤l0a && weight≤l0b && cBytes≤l0c`。
- `:125-131` **(8192,256,groups=10,panels=13) 精确匹配 ⇒ SWIGLU_RESIDENT_STATIC**（"静态驻留计划保留常量传播；其他 shape 同一实现动态计划"）。
- shape→key：枚举 key 即映射（上面 13 个枚举）。

### 19. GNU / MARS host（125/162 行，复核）

- 两份同构：d 推导兼容"展平输入"（`dBias≠dLast 且 total%dBias==0 ⇒ d=dBias`，GNU :44 / MARS :52）。
- 决策全在 `swiglu_tiling::SwiGluFillTiling`（swi_glu_tiling_search.h，**与 CPU 调测工程共用同一份实现**，GNU :7）；GNU 版只传 coreAiv，MARS 版多 coreAic（MIX 并行度上限=AIC 数 :22-23）。
- MARS 独有：`SWIGLU_ABLATE_MM` 消融开关（:9-13/:73-78）——useCube=2 只跑 Matmul 跳 epilogue，"判题 ~100% WA 但用时列有效"，把总耗时拆成 Matmul+KFC vs epilogue；`RESERVED_WORKSPACE=16MB` 实测注释（:93-96，socVersion 0x899 返回 0x1000000；**kernel 入口包装已做 usrWorkspace=workspace+RESERVED 偏移，不要再偏**）；user 区 512B 对齐（:101-102）。
- MARS key：**2 维（cubeKey,DT）且顺序与 tiling_key_swi_glu.h 的 ARGS_SEL 一致**（:80-84）；GNU key：1 维（DT）。workspace：sys+useCube?wsBytes:0（仍按框架约定申报 sys 部分避免运行时检查失败 :97-98）。

---

## 二、好在哪里

1. **UB/资源预算在 host 算清再下发**（whu :49-56、cuhksz :117-118/:139-150、SZKT :53-54）：五级内存（L0A/L0B/L0C/L1/UB）逐项资格判定，kernel 收到的 tile 尺寸必然装得下。我方 host 完全没有这层。
2. **workspace 与 kernel 侧"同式镜像"**（snnu pinv :183-184 注释原文"必须与 kernel 侧 CICubeWsOff/CICubeWsFloats **同式**，否则 GM 越界"；v106 漏 12 slab 事故记录在 :205-208）——把"host/kernel 公式漂移"变成显式维护项。
3. **核数=任务数，绝不空转**：NJPJI fire/treeline 的"先定核数再反推 tile"（fire :34-35 注释）与 snnu fire SelectBlockDim 的 `units<blockDim ⇒ blockDim=units`（:62-64）同源；snnu pinv v169（:113-121）用"决定性实验"证明 batch==1 时 1 block 更快。
4. **泛化回退兜底**：nju `CompleteDevelopmentReuse` 白名单外回 2、shu variant 29、xjtu `:297-303` 非 nativeSignature 全归零——特化路由失败永远有一条通用路径（seu 的 fail-hard 是反面）。
5. **路由表三件套**（seu/shu）：`(m,d)→(key,blocks,workspace)` 一行一条，**key、核数、workspace 绑定在一条记录里**，评审与改参成本极低；seu 还把 host 模型做成 `SWIGLU_HOST_MODEL_ONLY` 可 CPU 独立编译调测。
6. **纯函数规划器**（xjtu fire_host_plan.h）：分派决策 4 步全 `inline` 纯函数、无平台依赖，host cpp 只剩 40 行壳——可单测、可复用、可读性最高。
7. **框架行为的实测注释**（NJPJI det :81-85、MARS :93-98、GDUT :287-309）：workspace 报少了框架给 nullptr（Task Duration=0 的表象在 snnu pinv :175-179 也有记录）、RESERVED_WORKSPACE 16MB 的来源与"不要再偏移"、161002 的整组列匹配语义——**这三条都是只有真机踩过才有的知识**。
8. **消融诊断开关**（MARS SWIGLU_ABLATE_MM）：用"必然 WA 但报时长"拆解耗时归属，与 06 号 v146-v149 探针手法同源，是 host 层合法的 profiler。
9. **动态 tiling 载荷长度**（beizhi :161-162、nju :35/:66/:207、xjtu :78）：`GetRawTilingData()->SetDataSize(sizeof(具体结构体))`——按选中的 kernel 实例裁剪传输量，而非恒发最大结构。
10. **host 生成查表数据**（shu FillC7/FillC8）：gather 索引表、VA 地址表（13-bit×4 槽）、u/v 分离掩码全部 host 算好进 tiling——kernel 零计算直接用，把"地址算术"从热路径移到 host。

---

## 三、不容易想到的

1. **框架可能启动比 SetBlockDim 更多的核**（NJPJI det :81-83）：workspace 必须按"最大核数"预留，按实际核数报会拿 nullptr——直觉完全相反。
2. **activeBlocks 编进 tiling key**（cuhksz :511-513 ACTIVE_BLOCKS/STATIC_D 两维）：把"启动几核"变成编译期模板实参，kernel 侧零运行时开销。
3. **核型 per-key 声明**（seu :141-187）：同一算子里 9 个 key 中 3 个 MIX_AIC_1_2、6 个 AIV_ONLY——ASCENDC_TPL_KERNEL_TYPE_SEL 是 per-key 的，不是 per-op 的（K184 复活三件套的完整样本）。
4. **TilingData 可以是空的**（seu :130-133）：8 字节 reserved，维度走模板——tiling 传输不是必须的，前提是 kernel 全静态特化。
5. **别 include kernel 头，复制常量**（GDUT :25-26 注释"Judge opbuild must not depend on an additional copied helper header"）：评测构建器的 include 路径不可假设。
6. **InferDataType 可以故意空着**（GDUT :263-277）：让输出宽度跟随调用方真实 desc，防止"强制 f32 ⇒ fp16 输出被判 161002 kernel 不下发"。
7. **bd=5 这种"配置空间里的个别档位"可能专属慢**（GDUT :172-175）：+1.5µs 与 shape、冷启动均无关，解法是删档位而非调参——"配置空间本身要收敛"。
8. **200² 的 stride=456/13 块在 host 硬编码**（whu :303-310）：打满实测后把"搜索结果"固化为终态分支，避免每次在线搜索的波动。
9. **输出 dtype 是运行期事实**（GDUT :140-157 outIsF32、xjtu :134 outdtype 进 key）：题面与官方模板冲突时，两套都声明、运行期读 desc 决定写回宽度。
10. **workspace 里"系统保留区在前"**（snnu pinv :175-179、MARS :91-98）：currentWorkspace[0] = sysWorkspaceSize + 用户区，省略则用户数据覆盖运行库内存、Task Duration=0；MARS 进一步指出 kernel 入口包装已做偏移，**kernel 里拿到的已是用户区首址**。
11. **矩阵幂 2 / 2 幂−1 的判定用来挑特化 kernel**（whu fire :120-125）：`(c&(c-1))==0`、`((c-1)&(c-2))==0` 是零成本的 shape 族指纹。
12. **key 参数顺序必须与 tiling_key 头的 ARGS_SEL 一致**（MARS :80-82 注释）——顺序错了框架选错实例，无报错。

---

## 四、容易想错的（反面）

1. **seu fail-hard 无泛化路径**（:111-117）：九点之外任何 shape 直接 GRAPH_FAILED——线上若出现未备案 shape 即 0 分；shu 的 variant 29 回退、nju 的白名单+2 回退才是安全形态。
2. **cuhksz AIC cap 20 / AIV cap 40 硬编码**（:528-529）：换更大芯片 cap 不变，白吃富余核；注释自认"Local B4 control"。
3. **nju 白名单绑定 available 核数**（:73 `actualAvailable>=20U`、:89 `>=43U`、:97 `>=47U`）：0xb280 等魔法 key 的成立条件包含"评测机恰好 40+ AIV"，换硬件全数落回泛化档——特化与硬件假设耦合无提示。
4. **snnu swiglu :96 全结构体 volatile 逐字节清零**：正确但慢（GetTiling 每次全量循环），大结构体（含 mmRaw 数组）时是 host 侧纯开销；各队等价做法是 `*t = {}`（whu :280 `*ext=LinalgPinvCubeTilingData{}`）。
5. **snnu swiglu v128.3 事故**（:158-159）：InferShape 参数误写成 TilingContext* ⇒ 函数指针赋值类型不匹配，评测实报 159 行——**签名必须逐字对模板**。
6. **shu 泛化回退 blockDim 用 AIC 数**（:151-152）：variant 29 的 kernel 若是纯 Vector 实现，按 AIC(20) 而非 AIV(40) 启动，一半核闲置；且 workers=0 不覆盖（:154）。
7. **whu pinv 入参校验过严**（:18 m/n>512 直接拒、:26 hermitian=true 拒）：正确性没问题但放弃了大矩阵与 hermitian 分数（评测范围未公布时赌 512 上限）。
8. **GDUT fire :135 blockDim==0 防御守卫标注"永不触发"**：G.EXP.22 式死守卫——SelectBlockDim 已保证 ≥1，这行是给审计看的注释性代码（无害但说明防御体系是"文档驱动"而非逻辑必要）。
9. **SZKT :94-95 l1Bytes=196608/131072 魔数**：与五级查询并存——资格判定一半用查询值（l0a/l0b/l0c）、一半用硬编码需求值，两套口径混在一起，改 tile 尺寸要同步改两处。
10. **NJPJI 系文件几乎不校验空指针**（det :25-27 直接解引用 tensor_A；splineconv :24-26 同）：与其余各队 `if (nullptr) return GRAPH_FAILED` 的防御密度形成反差——评测环境张量必有值，但约束不可见。
11. **beizhi :58-62 的 199/200/256 特判散在 group 推导里**：`pp==200 && (m==199||m==200)` 这种"评测 shape 指纹"写死在通用函数中，泛化读者无法分辨哪句是规则哪句是特判（对照：whu 的 200² 特判集中在独立分支 :303-310 并有实验注释）。
12. **xjtu safetybelt 的 18 阶段布尔门电路**（:146-325）：每个 stage 由 5-8 个条件的与/或组合改写 tileClass，无注释、无形状→类别的可读映射表——正确性靠穷举验证，可维护性最差（对照 GeometryTilingPlan 自称"preserves the original ordering"实为纯序列化）。

---

## 五、与我方对照（host 决策模式横向对比表）

我方 host 事实：swiglu host 仅 1 维 key（DT_INPUT_X，swiglu host :90），**无 shape 维度**——分派靠 kernel 运行时布尔（t3Align_/t8Band_ 等）；核数策略仅两条规则（M==1 单核 :104 / 其余满 AIV）；workspace 仅 0 或 32MB 两档（:110/:145）；pinv host 规则化核数（v53/v106/v138/v164）+同式 workspace 公式，是 13 队中最接近"通用规则派"的，但**缺资源资格判定**（UB/L0/L1 从不查询核给 kernel 的 tile 是否装得下——仅 pinv :146-152 查 UB 容量做兜底默认）。

| 队/算子 | shape 特化方式 | 核数策略 | workspace 策略 | key 机制与维度 |
|---|---|---|---|---|
| snnu swiglu（我方） | 运行时解析（ISqrt）无预分派 | M==1 单核，否则满 AIV（:104） | 0 / T9 32MB 两档 | TPL 1 维（DT） |
| snnu pinv（我方） | 规则门控 cols>128、方阵分档 208/128 | k_per_batch 封顶 8+AIC24；13 块切片 | 同式镜像公式+系统区（:161-181） | TPL 1 维（DT） |
| snnu fire（我方） | 复刻 kernel nUnits 三连 | units<cores⇒units，小档 8 | 0 | TPL 1 维（DT） |
| whu pinv | 10 维组合+UB 模拟反推 tile | min(AIC,(cols+1)/2) 双列 owner；200² 硬编码 13 块 | 分档精确公式；local 档 0 | TPL 10 维 |
| whu fire | PATH 0-66 档位机（含幂 2 指纹） | 每档独立上限（8/16/32/48） | 0 | TPL 2 维（DT,PATH） |
| nju fire | 魔法 key 白名单+FramePlan 位域 | 白名单内硬编码（43/47/20/32） | 0（:59） | TPL 2 维（DT,hex） |
| GDUT fire | 无特化（规则派） | blockFactor 均分+scalar 15/个 | 0（:168） | TPL 4 维 |
| GDUT safetybelt | 无特化 | **恒 8 核**（四步标定 :163-176） | 0 | TPL 1 维 + dtype 6 列 |
| NJPJI det | tileRows=预算/行字节 | min(矩阵数,40) | **按最大核数**+16MB（:86-89） | TPL 1 维 |
| NJPJI fire/treeline | 先定核数反推 tile | 满核、BLOCK_MAX 64/40 封顶 | 0 | TPL 1 维 |
| NJPJI splineconv | tileNodes 双重上限 | ≤64 核 | 0 | TPL 1 维 |
| xjtu fire | 纯函数规划器四象限 | launchBlocks 8 对齐 | 0 | TPL 3 维（DT,TILE,MODE） |
| xjtu safetybelt | tileClass 0-255 数字编码 | 8 核基线+各特化段重设 | 0 | **TPL 8 维** |
| cuhksz swiglu | useCube 0-15 状态机+五级资格 | AIC cap20/AIV cap40，blocks=任务数 | sys+8·blocks·tileM·tileN（:489-492） | TPL 4 维（含 ACTIVE_BLOCKS） |
| seu swiglu | 九点路由表 fail-hard | 路由表硬编码 8/16/20/34 | 路由表硬绑定（0/36KB/1/4/8MB） | TPL 2 维+per-key 核型（MIX_AIC_1_2） |
| shu swiglu | 九点路由表+泛化 29 | 表内 workers，泛化=AIC 数 | 表内硬绑定 | TPL 2 维（DT,VARIANT） |
| beizhi pinv | cached 门+199/200/256 特判 | groups·group（≤2pp/8），p256 方阵⇒16 | old/fast 双公式 max（:101-114） | TPL 3 维（DT,LARGE,WIDTH） |
| SZKT swiglu | 13 枚举 key 分层规划 | FIXED(8/16)/17/满 AIC | sys+每核双缓冲区（:118） | SetTilingKey 直调（非 TPL） |
| GNU swiglu | 搜索函数（CPU 共用） | FillTiling 内定 | 0 | TPL 1 维 |
| MARS swiglu | 搜索函数+AIC 并行度 | blockDim=FillTiling 定 | sys+512B 对齐用户区 | TPL 2 维（cubeKey,DT，顺序敏感） |

**结论（对 R11 的增量）**：host 层存在四个门派——①规则派（GDUT/NJPJI/snnu 系）：代码最少但核数/分档上限靠拍；②资格派（whu/cuhksz/SZKT）：五级内存模拟反推 tile，最重但最稳；③路由派（seu/shu/nju/beizhi）：九点表+白名单，见效快、泛化风险各不同（shu 回退/seu fail-hard）；④规划器派（xjtu）：纯函数+位域打包，可测性最好。**我方两条 host（swiglu 203 行/pinv 366 行）在规则派里还缺"资源资格判定"与"workspace 同式镜像"两条纪律**——v143★形状定案证明线上形状值得特化，下一步应把"T9 式规格分支"从 1 个扩成显式路由表，同时给 kernel 侧 tile 加 host 资格门（对照 cuhksz :117-118 模板）。
