# sync_32 · whu 收尾小件与 beizhi 入口可迁移发现（供 playbook 手册增补）

> 出处文件缩写：local=whu pinv_local.h，res=whu pinv_cube_residual.h，con=whu pinv_contract.h，wide=whu pinv_wide.h，vprec=whu pinv_vector_precision.h，wtil=whu linalg_pinv_tiling.h，wkey=whu tiling_key_linalg_pinv.h，bent=beizhi linalg_pinv.cpp，bkey=beizhi tiling_key_linalg_pinv.h，btil=beizhi linalg_pinv_tiling.h。
> 血缘实锤：whu 提交版 pinv_local.h 与大爱仙尊 1102/1108 两版 md5 仅差换行符（去 \r 后 diff=0，三者均 545 行）——同一份文件，非重写；与 DSL 生成文件是同项目两条产线（手写件无 12 号三特征）。
> 本文件只做增补清单，不直接改 playbook 原文件（避免并行写冲突）。

## R2 死亡名单新增

- CUBE 混布下 batch 分摊步进必须用 `PinvVectorBlockCount()`=GetBlockNum()×2 而非裸 GetBlockNum，顺手写错就一半核闲置（res:217-223；使用点 local:51、local:458）。
- Load 后必须双等 MTE2_V+MTE2_S、Store 前双等 V_MTE3+S_MTE3、Store 后再等 MTE3_MTE2，workspace 换入换出模式漏任何一对即偶发错值（local:22-33）。
- QuickLocalInverseLegacy 身份区行式（data[i*stride+r8+i]=1）与 Logical 列式（data[pivot*stride+r8+p]=1）布局相反，末端符号处理一个 +1/power 一个 -1/power，抄一半改一半输出即逆的转置（local:230 vs local:342、local:276 vs local:372）。
- kDirectGateSquared=0.81 是 ‖误差‖<0.9·cutoff 的平方形式，与 kGapGateSquared=81（截断 sigma ≤ cutoff/10）配对使用，单独用 0.81 会保留该截断的奇异值导致验收不过（con:24-25）。
- beizhi WIDTH 是档位枚举 {0,1,2,3,15,16,50,64,114,128} 不是列数，WIDTH>64 时阶数=WIDTH-64、WIDTH=0 表示非小矩阵档（bkey:20、bent:257）。
- 两家 tiling 字段同名不同义：whu cols=rank 方向（r8=(rows+7)/8*8），beizhi cols=策略档参数，跨库按字段名迁移必错（wtil:8+local:410 vs btil:23）。
- LARGE 路径失败兜底必须是 PinvJacobi 不是 PinvScalar——矩阵大到 194560B UB 装不下，两棵子树的兜底阶梯不同（bent:326-330 vs bent:311）。
- 矩形 Gram 路径容差要平方变换 atol²/rtol² 且 rtol 下限 1e-6，直接传原始容差会把 Gram 平方条件数当线性算（bent:236-239）。

## R4 案例库新增（编号硬分配 K113-K120，最多 8 条）

- K113 快/慢三级消元阶梯带验收降级：QuickLogical(PAD 40/48/56/64, stride=2·PAD+8 全 constexpr)→Legacy(33-96)→双浮点 Body，统一验收 ‖AX-I‖²·cutoff²<0.81 不过自动降级，快路径是"带证书的试算"不是赌（local:390-407、local:392-395、local:275/371/205）。
- K114 AIC 协处理器服务器协议：GM 控制字命令 0 停机/1 int8 平面乘/2 fp32 校正，写后 DataCacheCleanAndInvalid(SINGLE_CACHE_LINE)+SyncAll+CrossCoreSetFlag<2,PIPE_MTE3>(8)/WaitFlag<2>(10) 双向握手，PinvCubeGuard RAII 析构保停机；三个函数各 ≤25 行可整包照搬（res:14-59、res:61-81、res:202-214）。
- K115 int8 五平面 radix-256 量化 refine：逐层 CAST_RINT 取整减回乘 256 进位，高位向低位进位传播用 Adds(-127)+Maxs(0)+Mins(1) 钳位，5×5 平面按 rowWeight=kInputScale·invScale·1/65536 加权累回双浮点，精度 256^-6≈3.55e-15（res:105-142、res:119-128、res:177-199、con:62-67）。
- K116 跨核 max 两级掩码压缩：各核写 GM 统计区后回读，WholeReduceMax 掩码 0x1010101010101010 每 64 位挑 8 处、0x5555 终选折半，chunks=(cores+7)/8 次归约完成全核 max，GetReduceRepeatMaxMinSpr 直出值+下标，峰值不健康回退旧值（res:82-104，:94-97/:99/:100）。
- K117 行尾元数据槽：行 stride=r8+k8+8，s=r8+k8 槽存 ‖row‖² 缓存、身份 1 存 r8..r8+k8-1，SaveRow 时随行交换自动换位，省独立范数表和交换索引维护；Jacobi 缓存模式切换条件 changed<0.35·cols·(cols-1)（local:53/:162/:499-510、local:517、con:38）。
- K118 位掩码活跃主元集：uint64 available 初值全活跃，每步 &=~(1<<pivot)，WholeReduceMax(active,1,1,1,8) 一次出 max+index；务必抄 Logical 显式掩码版，Legacy 的 ~(u64)0<<p 隐含"p 前全处理过"假设需 SetValue 修补（local:306/:332/:313-314 vs local:239/:256）。
- K119 矩形转 Gram 三件套：FormGram→gt 变换(m=n=p=q=pp、atol²/rtol²、rtol≥1e-6)→ParallelInverse<float> 求 Gram 逆→GramOutput 回乘；workspace gram/inv/scratch 三段在 kernel 现场按 oldSize/fastSize 取 max 后 256 对齐切（bent:217-250、bent:218-225）。
- K120 双 tiling 结构按 key 换绑：REGISTER_TILING_DEFAULT(Cube包)+REGISTER_TILING_FOR_TILINGKEY("LARGE!=1||WIDTH!=2",基础包)，非 cube 路径不背 TCubeTiling 死重；配套 static_assert 钉 ABI（offsetof(base)==0、sizeof==15·4、cube 不重叠）（bent:319-320、wtil:15-20）。

## R5 触发器新增

- 看到 `template<bool WAVE,bool LOCAL>` + static_assert 报错串 → 同一模板声明派生的多实例家族，先查 ASCENDC_TPL_SEL 白名单确认合法组合再读该实例（local:6-8、wkey:15-26）。
- 看到 `CrossCoreWaitFlag<2>(8)` / `CrossCoreSetFlag<2,PIPE_MTE3>(10)` + GM 控制字 → AIV↔AIC 命令字协议，检查 DataCacheCleanAndInvalid 是否成对出现、退出分支是否补 PipeBarrier<PIPE_ALL>（res:14-59、res:21/39/58）。
- 看到 `volatile float` 密集 → Dekker/two-sum 双浮点手写件，禁止去 volatile 或重排语句序（wide:2-13、wide:15-28）。
- 看到 `Muls(x, x, 1.0f / power)` 且 power 由 `while(power<scale) power*=2` 得到 → 2 的幂缩放保护，缩放因子必须回乘在输出（/power），且 scale<0.1 时快路径应拒绝（local:165-167/:75、local:222/:296）。
- 看到 `GetUserWorkspace(workspace)` 后现场算偏移 → workspace 布局是 kernel 私产，host 只保证总量，对照时查 256 对齐和 oldSize/fastSize 取 max（bent:218-225、bent:262）。
- 看到 `REGISTER_TILING_FOR_TILINGKEY("条件串", 结构体)` → 引号内是 host 侧解析字符串不是 C++ 表达式，与 REGISTER_TILING_DEFAULT 成对出现，默认绑扩展包、条件换绑基础包（bent:319-320）。

## R11 分诊表新增

- pinv 策略分诊入口（beizhi 全图，bent:316-340）：LARGE&&WIDTH==3 → p==199 用 SpecializedInverse<199> 否则 WideInPlaceInverse，败→PinvJacobi；LARGE&&WIDTH==2 → PinvDeferred256 先跑，okay&&need 才 ParallelInverse::RefineOnly，!okay→PinvJacobi；LARGE&&WIDTH==0 → m==n 走 SpecializedInverse<199/256/0>，m!=n 走 Gram 三件套（K119）；!LARGE → p==1 走 VectorPinv、WIDTH>64 每 batch 4 核 SmallInverse<order,4>、fp32≤16 走 AlignedTinyInverse、17-64 走 SmallInverse、非 fp32 走 TinyPinv，全败→PinvScalar。
- whu 快路径准入分诊：cols≤64 走 Logical(PAD 按 ≤40/≤48/≤56/≤64 分档+cols%8==0 走 ALIGNED)，33-96 走 Legacy，其余走双浮点 Body；scale≥0.1 才准入快路径（local:390-400、local:222/:296）。
- 判断同一提交内"生成 vs 手写"：查 12 号三特征（1.000000e+00f 字面量/自增后缀变量/下标全展开），全无则手写；同项目两条产线共享同一契约头文件（con）即同源（32 号〇节实测：md5 去换行符 diff=0）。
