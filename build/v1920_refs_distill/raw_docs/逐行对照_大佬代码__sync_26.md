# sync_26 · beizhi 剩余策略家族可迁移发现（供 playbook 手册增补）

> 出处文件缩写：state1=pinv_inverse_state_impl1.h，state2=pinv_inverse_state_impl2.h，scal1=pinv_scalar_impl1.h，scal2=pinv_scalar_impl2.h，pj2=pinv_jacobi_impl2.h，par1=pinv_parallel_inverse_impl1.h，par2=pinv_parallel_inverse_impl2.h，def=pinv_deferred256.h，i199=pinv_inverse199.h，i199_2=pinv_inverse199_impl2.h，com=pinv_common.h，io=pinv_io.h。
> 本文件只做增补清单，不直接改 playbook 原文件（避免并行写冲突）。

## R2 死亡名单新增

- Gather 偏移表 idx 初值 0x7fffffff 是"全活跃"哨兵而非未初始化垃圾，中途误读会按 0x7fffffff·4 偏移越界读 UB 且不报错（def:266、par2:204；清零点 state2:407）。
- Update 的 N==256 快径步距 {1,1,0,33,0,1} 只对 pp==256 且 64 宽四段合法，pp≠256 时 +64/+128/+192 基址越界；必须走 UpdateGeneric 的 {1,1,0,ld/8,0,1}（state1:186-189 vs state2:301）。
- 19000 UB 闸门在 3 处独立实现（def:37、state2:25 双份、i199 impl1:117〔k21 已录〕），改面板策略漏一处即在特定核数/shape 静默 UB 溢出。
- WholeReduceSum 段数>64 必须二级归约，一级直接出是垃圾（io:44-54 PinvTinySum 两级版；state1:49-61 Sum 版只覆盖 pp≤4096 单级安全）。
- 验收阈值 0.25f（快路径试算）与 25.0f（正式放弃线）是两套语义，抄混会把可接受矩阵误杀成 failed（scal1:184 vs state2:283）。
- sensitive 判据 2⁻⁴⁶ 在 state 共享版有 `if constexpr (N==256)` 限定（state2:85-88），inverse199 专版无条件（i199 impl1:411）；从共享版抄到非 256 shape 会丢判据，反向抄会误判。

## R4 案例库新增（编号硬分配 K65-K72）

- K65 幂迭代估谱范数：伪随机测试向量 (j·17+13)%31−15 防与特征向量正交，cache/cacheT 行列双缓存，4 轮 x→y→x 交替经 exchange GM 双槽跨核汇合（state1:242/238/247-250/255-258/212-216）；用途=CheckSpectralBound 的谱范数闸门（state2:328）。
- K66 cube 单元 fp32 refine：residual=inv·A 与 corr=residual·inv 两次 SetTail+IterateAll，对角位 1ULL<<(c%8) 掩码 Adds，FastTranspose16x256 输出免 Gather（par1:28-50/37-41/53-63）；行分档 group≥12→4×48+2×32、≥10→3×64+2×32、否则 4×64，且仅偶数 part 参与 cube（par1:72-110/101）。
- K67 内建裸函数下沉：__ubuf__ 零基址 m=(__ubuf__ float*)0 + 偏移即地址，set_vector_mask 三段式掩码纪律（gather 前 (1<<ac)−1 圈定、后恢复 −1），vcmax Order_t::VALUE_INDEX 一次出值+下标（i199:168/205-207/128）；裸指针槽位与 LocalTensor 版 UB 地图数值完全一致（i199:169-173 ↔ state2:191-204）。
- K68 批量点积流水：一行×kc 列同时算——Mul 3 张量 64 段×ac → WholeReduceSum(ac·segments) → BlockReduceSum 二级 → Muls(−1)+对角位回填 → 8-float 步距 DataCopyPad 散写 GM（par1:171-191）；reduce 次数从 kc 降到 ceil(kc/32)。
- K69 TransDataTo5HD 半转置：16 目标/16 源固定形参，8 行版用 sources[i+8]=sources[i] 伪源占位、16 行版 dst 拆 2×8 列交错（com:42-54/56-68）；仅支持 256 列宽 8/16 行两种规格，步距 256 硬编码。
- K70 延迟 refine 两阶段：第一遍 RefineInverse 只打标 needsRefinement=true 且 outputReady=true，主循环早退；NeedsRefine() 供 ParallelInverse::RefineOnly() 续算（def:21-31、par2:18-22）；savedA 由 RunBlock24/RunBlock94 提前存 GM state 供续算免重读（def:244-252、par2:178-187）。
- K71 CPU 式标量兜底全流水：Householder 双对角（逐列 MaxAbs 预缩放 1/scale）→ Wilkinson QR（tol=eps·anorm、80 轮上限、零对角/下溢回退无位移）→ 一轮 Jacobi polish（|ab|≤2e-7 相对阈值）→ Assemble 逐奇异值置零（scal1:240-243/389/347/274-282/410-414、scal2:63-67）。
- K72 验收阈值族分层：分组 cut2=max(atol²,aa·rtol²)，gAccept=cut2·ii<0.25、gBounded=<25 双档（state2:282-283）；快路径试算 <0.25 更严（scal1:183-184）；谱范数闸门 ap·rtol²·4 与 cut·ip·4<25 成对 4 倍裕度补偿 4 轮幂迭代低估（state2:329-331）；同一物理量四域各一套阈值分工明确。

## R5 触发器新增

- 看到 `class X : private PinvInverseState` → 不变量（ld=pp+8、UB 槽位、Fence/Sync）全在基类，读 state2:161-204 再读子类；private 继承=接口隔离不是数据隐藏。
- 看到 `SetTail(...)+IterateAll(...)+End()` → cube 单元 refine 路径，先查行分档覆盖（par1:69-110）与 FastTranspose16x256 输出（com:56）。
- 看到 `set_vector_mask` / `__ubuf__` → 内建裸函数路径，逐个核对三段式掩码纪律与槽位偏移是否与 InitLocalViews 一致（i199:205-207、state2:191-204）。
- 看到 `1.4210854715202004e-14f` → 2⁻⁴⁶ 敏感度判据，注意 state 版有 N==256 限定（state2:85-88）而专版无（i199 impl1:411）。
- 看到 `NeedsRefine()` / `RefineOnly()` → 延迟 refine 两阶段协议，续算依赖 GM state 里 savedA/residual 偏移公式两处一致（def:21-31、par1:401-403、par2:18-22）。

## R11 分诊表新增

- pinv 策略分诊入口（beizhi）：m==n&&p≤64 → FastInverse 试算（scal1:152-188，验收 0.25f）；小矩阵通用 → PinvScalar 全流水（scal2:102-133）；fp32&&N==199 → PinvInverse199（pj2 分派器 pj.h:18-31）；N==256 → PinvDeferred256 先判定后按需 refine（def:21-44）；其余 → ParallelInverse（par2:245-251）；Gram 预计算形态 → FormGram/GramOutput（pj2:18-80）。
- 判定"两份生成变体"看类不看文件：impl1/impl2 是同类成员函数按声明序的文件切分（state.h:153-155、scal.h:80-82、par.h:126-128、i199.h:254-256）；真正的变体对是 Deferred256 vs ParallelInverse（消元同构、refine 分叉）。
