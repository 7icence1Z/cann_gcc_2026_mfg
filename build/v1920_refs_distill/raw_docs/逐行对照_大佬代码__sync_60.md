# sync_60 · groupnorm/RLSE 族逐行产出的手册增补（不直接改 playbook 原文件）

> 来源：60 号（groupnorm 6 份 + reducelogsumexp 6 份 + reduce_log_sum_exp 3 份，核心源码约 9,000 行）。每条一行，行号均为各队本地行号。

## R2 死亡名单新增

- 旺仔小Mantle/ReduceLogSumExp 空 kernel：op_kernel L30-37 Process 只有 `if(dataType==1&&dimension==3&&axes==-2){}` 空体，Init 分 7 块 Buffer 全死配置；host（117 行）配置齐全但 kernel 无计算——host 配枪 kernel 没弹的提交级反面。
- Tangefly/ReduceLogSumExp 末轴空实现：host L155/L163 对 axis==末轴设 tiling key 2/3，kernel L314-318 对应分支空体——末轴归约静默不产出，且 L132-192 的 tiling 计算整段白做。
- 天雷滚滚/GroupNorm bf16 四维死路径：entry group_norm.cpp L57-60 key203 的 Process203() 调用被注释——bf16 4 维输入 Init 完空跑。
- U/ReduceLogSumExp 假分核：host L94 自适应 SetBlockDim，但 ThreeDim/FourDim 八个特化类零 GetBlockIdx 偏移——多核重复全算+重复写同值；只有我 host L27（SetBlockDim(8)）、白兰队 host L55（SetBlockDim(8)）同病；超人的小手子/天雷滚滚 host SetBlockDim(1) 反而自洽。
- U/ReduceLogSumExp padding 无效公式：L156 `tileLength % 16 ? 16 : 0`（应 16-x%16），x%16=k 时得 x+16 仍不对齐；L230 的 %8 版同病——补齐完全无效。
- 只有我/ReduceLogSumExp 半精度自相矛盾：末轴路径 L74 `Exp(temp,temp)` 在 half 域（x>11.09 溢出）无 max-shift，同文件高轴 L138-169 有完整 max-shift——精度处理两分支打架。
- 超人的小手子/GroupNorm 属性断头：L79/L132/L307/L354/L509/L566 `eps=1e-5` 硬编码覆盖 tiling 传参；affine 参数收下全文件零实现（无 weight/beta 输入）——affine 用例必错。
- 354 死码与调试残留：host L51-53 `if(false)`（"why crash??"根因未查，key200/KernelJustCopy L1539-1608 整条死）；host L98/L144/L193/L261 四处 printf + 白兰队 host L46-50 std::cout + 白兰队 kernel L17 printf 入热路径；Nyquispei L624-627 标量逐元素求和（全库最慢）；逻格创新 L99-102 RoundUp 实现=CeilDiv 命名反义；把题做队 host L207 幽灵成员 `_tilingContext` 被空宏吞掉。

## R4 案例库新增（K337-K344，编号硬分配）

- K337 [354] 在线 (m,s) 合并链全向量化：SumExpInner 每条线 `Max(maxVal,x,maxVal)→Sub→Cast/Exp→Sub(旧max-新max)→Cast/Exp→FusedMulAdd(res, 缩放因子, 新段)`（op_kernel L113-129 half / L130-143 fp32），收尾 Log 只 Ln+Add(max)——RLSE 流式合并零标量往返标准件，progress==0 用 res=1/maxVal=首块 max 自洽初始化（L162-168）。触发词：logsumexp/max-shift/FusedMulAdd/在线合并。
- K338 [354] 窄行 repeat-stride 与 mask 打包双档：stride≤repEleNum 且 iters≤cnt=repEleNum/stride 时 `Max(maxVal,src,maxVal,origStride,iters,{1,1,1,0,stride/blkEleNum,0})` repeatTimes=行数一指令横扫（L775-783 Inner2）；iters>cnt 时 GenMask 造 uint64 掩码把 cnt 行塞一个 repeat，repCnt≤255 外层再分段（L815-887+L928-966 Inner3，"需确保repCnt不能超过255"L934）——stride 参数单位是块元素数（stride/blkEleNum），写元素数越界。触发词：窄行归约/repeat-stride/GenMask。
- K339 [354] 末轴归约 SetVectorMask+Block 两级：`SetVectorMask(mask[1],mask[0])→BlockReduceMax→Brcb 广播→Sub/Exp→BlockReduceSum→ResetMask()`（L1311-1324 key100）；宽行走 Block 先逐行压块 max 再 WholeReduceMax 跨行折的两级树 BR（L1356-1383）；pad 段先填 padVal=-65504/-INFINITY、Exp 后填 0 的双填法（L1392-1418 RR）——掩码是全局状态必须 ResetMask（L1338 作者留 TODO）。触发词：末轴归约/BlockReduce/SetVectorMask。
- K340 [354] 跨轴批量 DMA+输出摞批+GatherMask 压缩三件套：`DataCopyExtParams{iters, origStride*esz, 0,0,0}` 一次搬 iters 行+右补（L315-326）；输出按 curItersOut 落 yLocal[curItersOut*stride] 满 itersOut 才 EnQue（L408-417）；尾块非对齐用 GatherMask 按掩码抽成连续再 DataCopyPad（L1477-1512，"不对齐，尾块数据处理复杂，转换为连续"L1481）。触发词：跨轴 DMA/输出摞批/GatherMask。
- K341 [354 host] keep_dims 唯一完整实现 + 七路资格树 + UB 精确记账：InferShape 按 keep_dims AppendDim(1)/SetDimNum(rank-1)（host L272-302）；shapeSizeZ 七路树 key1-6/100-103（L75-264）；UB 记账 `tileLenMax=ubSize/aivNum/esz` 再 half/12 fp32/8（L82-86）、itersMax 扣除式（L117）——host 读 axes（L34）解锁全部资格判定。触发词：keep_dims/资格树/UB 记账。
- K342 [彳亍口巴] host DMA 对齐资格链 + 整块装载 lane 折叠：`interval<=15872 && (interval*bytes)%32==0` 才设 key3（host L27-47），kernel KernelReduceLogSumExp2 一次 DataCopy 连续块（kernel L317-321）+ `for(i=1;i<rows;i++) Add(tmp2,tmp2,tmp2[i*interval],interval)` lane 折叠（L245-248）——对齐性由 host 保证、kernel 各类只管一种形态。触发词：资格链/整块装载/lane 折叠。
- K343 [把题做队 groupnorm] 编译期 tilingKey 模板 + 恒零快路 + 二维 DataCopyPad 全 UB 两趟：`template<typename T,int32_t tilingKey>`（group_norm.h L16）；dimSize==1 直接 Duplicate(0) 写出不读输入（L32-46）；key2 一次 `DataCopyPad{rows,cols*esz,(dimSize-cols)*esz,0,0}`（L177）搬进 UB 后 WholeReduceSumImpl（dst 按 [i*8] 双槽 result[0]/[8] 复用 L71-74）→Adds→Mul²→ReduceSum→Sqrt→Muls(1/std)（L194-238）——x 读一次完成 mean+var+归一化；核间前核多摊 1 组（host L78-80）、coreNum=min(batchSize,AIV) 缩核（L196）、numChannels==C 与 C%numGroups 校验（L127-135）。触发词：编译期特化/恒零快路/双槽复用。
- K344 [超人的小手子/天雷滚滚] TBuf+手排 SetFlag 流水 + E[x²]-E[x]² 单趟矩：5×TBuf 流转无 TQue，`MTE2_V→V_MTE3→MTE3_MTE2` 三对 SetFlag/WaitFlag 手排（超人的小手子 L81-106）；`ReduceSum→Div→mean→Mul(x,x)→ReduceSum→var=(sum2-len*mean²)/len`（L83-90）一次读入完成两矩，大组退两趟 GM（compute2/4/6）；归一化 Sqrt+Div 两指令替代 Rsqrt（L100-101）——全族零 Welford 零 Rsqrt，替代标准件=标量 1/sqrt+向量 Muls。触发词：手排流水/单趟矩/Sqrt+Div。

## R5 触发器新增（三段式引导）

- 见到 logsumexp/softmax 类 max-shift 归约 → 想到 (m,s) 合并可用 FusedMulAdd 一条指令完成"旧和缩放+新段累加"（K337）→ 下次照 354 L113-143 抄，禁每 tile GetValue/SetValue 标量往返。
- 见到窄行（<256B）多行归约 → 想到 repeat-stride（iters≤cnt）与 GenMask 打包（iters>cnt）两档，stride 单位是块元素数、repCnt≤255（K338）→ 下次按 `repEleNum/stride` 分档套 354 Inner2/Inner3，别逐行循环。
- 见到末轴（行内）归约 → 想到 SetVectorMask+BlockReduceMax/Sum 两级树替代手工 lane 重映射（K339）→ 下次先试 BR 结构，免 2 的幂约束；SetVectorMask 后必须 ResetMask。
- 见到标量结果写回 → 想到 DataCopy 32B 最小粒度三解：DataCopyPad（正路）/SetValue 直写（彳亍口巴 L47）/写满最小粒度靠覆盖（赌运气，最后输出越界）→ 下次用 DataCopyPad 或 SetValue，禁覆盖写。
- 见到 keep_dims/输出 shape 需求 → 想到 TilingFunc 里 `GetInputTensor(1)->GetData<int32_t>()` 可读 axes（354 L34 等 5 家在册）→ 下次 InferShape 照 354 L272-302 抄；若框架读不到再退 kernel 读。
- 见到 SetBlockDim>1 → 想到必须 grep GetBlockIdx 对账偏移（60 号 4 份假分核在册）→ 下次多核审计零偏移即降 SetBlockDim(1) 或补 blockIdx 切分。
- 见到 groupnorm/行归一化类 → 想到 (N,C,H,W)→(N*numGroups, 组内元素数) 折叠后就是"行归约+广播缩放"，RSQRT 替代=标量 1/sqrt+向量 Muls，矩公式两派（单趟 E[x²]-E[x]² 快 / Three-Pass 稳）→ 下次按数据病态度选派，半精度一律 Cast fp32 中转。
- 见到 pad 补齐表达式 → 想到 `x % a ? a : 0` 是错写（U L156/L230），正写 `a - x % a` → 下次写完用 x%a=k(k≠0) 代一笔自检。

## R11 分诊表新增（症状→命令→判读→动作）

- 症状：fp16 输入归约结果 inf / 溢出 → 命令：grep `Exp(` 查各分支输入张量 dtype，trace Cast 链 → 判读：Exp 在 half 域做（只有我 L74、U L321/L378、Nyquispei L395 在册），half Exp 溢出边界 11.09，且累加和域超 65504 同爆 → 动作：Cast fp32 升位或上 max-shift（K337），两道门都查（Exp 域+累加和域）。
- 症状：末轴/特定 shape 静默无输出 → 命令：全表配对 `grep -n "TILING_KEY_IS\|SetTilingKey"` host/kernel 两侧 → 判读：host 设了 key 而 kernel 分支空体（Tangefly L314-318、天雷滚滚 L57-60、旺仔整文件）→ 动作：空体即删或接线，禁留"host 配了 kernel 没接"断链。
- 症状：多核运行性能=单核 → 命令：`grep -c GetBlockIdx` kernel 全文件计数 → 判读：SetBlockDim>1 但零偏移（U/只有我/白兰队 3 家在册），重复全算+同值覆写不报错 → 动作：补 blockIdx 切分或降回 SetBlockDim(1)；host 可加 min(任务数, AIV) 缩核（K343 把题做队 L196）。
- 症状：非对齐长度搬运后 UB 段仍有旧值/对齐失败 → 命令：检查所有补齐表达式 `x % a ? a : 0` 并用 k≠0 代入自检 → 判读：padding 公式错写（U L156/L230 型）或 DataCopy 最小 32B 粒度未处理 → 动作：正写 `a - x % a`；UB 内尾段用 Copy(dst[对齐],src[对齐],余数,1,{1,1,8,8})（354 CopyLen L102-112）。
- 症状：keep_dims/0 维输出 shape 与题面不符 → 命令：diff InferShape 输出 shape 与 kernel 实写区域 → 判读：InferShape 复制输入 shape（15 份里 14 份如此）而 kernel 另行决定写区（Tangefly 两处不一致在册）→ 动作：照 354 host L272-302 在 InferShape 读 axes 按 keep_dims 造 shape。
- 症状：改 eps/affine 属性不生效 → 命令：grep 硬编码字面量 `1e-5\|eps =` 与 attr 引用计数 → 判读：kernel 硬编码覆盖（超人的小手子 L79 等 6 处）或属性收下零实现（affine 全族仅校验无实现）→ 动作：删硬编码改读 tiling；affine 未实现先在 host 拒用例（把题做队 L127-135 校验式）。
- 症状：编译错指向不存在的成员/变量但在提交版"编译通过" → 命令：临时展开调试宏为真 printf 全量重编译 → 判读：空宏 `{}` 吞掉实参掩盖语法/成员错（把题做队 `_tilingContext`）→ 动作：展开宏编译验证或删调用点，禁依赖空宏的"编译通过"。
- 症状：窄行归约带宽利用率低、每行一次小 DMA → 命令：按 `repEleNum/stride` 计算 cnt 分档 → 判读：未用 repeat-stride/mask 打包/跨行批量 DMA 三件套 → 动作：iters≤cnt 套 K338 Inner2、否则套 Inner3 mask 打包；装载侧套 K340 的 DataCopyExtParams{iters, 行宽} 批量搬。
