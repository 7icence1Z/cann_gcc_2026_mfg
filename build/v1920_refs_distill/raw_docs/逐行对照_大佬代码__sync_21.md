# sync_21 · beizhi impl1 三文件手册增补（k21 产出，2026-11-17）

> 出处：`21_beizhi_impl1逐行.md`；源文件 pinv_tiny.h / pinv_jacobi_impl1.h / pinv_inverse199_impl1.h（beizhi/code/pinv/op_kernel/）。
> K 编号说明（2026-11-17 撞号裁决）：本文件初稿曾占 K17-K22（当时 sync_20 未落盘）；后 sync_20.md 落盘实占 **K17-K20**、sync_22.md 实占 **K23-K27**，本文件 6 案全部重编号为 **K28-K33**。最终占用：K17-K20=k20，K23-K27=k22，K28-K33=k21。
> R2/R4/R5/R11 的 playbook 本体未直接修改，本文件为增补清单。

## R2 死亡名单新增

- 「主元搜索必须先把活跃行 compact 再 reduce」不必要——WholeReduceMax 直接吃 64bit mask，位图摘除一行即可（tiny:160-161, 185）。
- 「fp32 向量点积精度不够就得换数据类型/上硬件 fp64」不必要——Dekker split(4097=2¹²+1) + 乘法余量 4 项回收 + 向量 TwoSum 归约，全 fp32 指令堆出 fp64 级精度（jacobi:195-227）。
- 「消除主元列要按行循环做 AXPY」不必要——一条 MulAddDst 带 repeat/stride 完成整块 rank-1 更新，64 列上限拆 4 象限（tiny:193；inverse199:29-32, 238-241）。
- 「标量域没有 Sqrt 就没法算单个平方根」不必要——单元素走 S_V→向量 Sqrt→V_S 借向量管道（jacobi:36-43）。
- 「Jacobi 旋转的 tan 公式照 Golub-Van Loan 直写就行」会溢出——|tau|>1e8 必须分岔 tt=0.5/tau，否则 1+tau² 溢 fp32（jacobi:104-109）。
- 「块消元迭代内的 Brcb scratch 复用要靠加屏障保序」不必加——多槽轮转（16/8/2 槽）+ 奇偶双缓冲即可，WAW 由空间换（tiny:190；inverse199:181-182, 224）。
- 「mask reduce 的 max 结果还要再扫一遍找下标」不必要——GetReduceMaxMinCount 的 indexBits 通道捎带下标，union 位重解释还原（tiny:165-174）。

## R4 案例库新增（K28 起）

- **K28** 非整 8 尾块输出压缩：预置 pattern 位图（~0ULL>>(64-N)）+ GatherMask 一步剔掉 padding 列，零 GM 往返（tiny:283-286, 332-337）。
- **K29** 动态范围失控的 2^k 预缩放：从范数浮点位图抠指数折半重组 2^(−exp/2)，精确无舍入；N≤16 时改用 2^±24 界限拦截（tiny:232-242, 228-230）。
- **K30** fp32 堆 fp64 点积：Dekker split + TwoProd 余量回收 + 向量 TwoSum 对半归约 + volatile 标量尾，约 40 条向量指令/次（jacobi:183-228；volatile 防 fast2sum 被折叠 :174）。
- **K31** 循环内 Brcb scratch 多槽轮转：((j+9)&15)·8 / (c0&7)·80 / 奇偶双缓冲，UB 换掉跨迭代 WAW 屏障（tiny:190；inverse199:181-182, 224）。
- **K32** 软流水藏 Gather：Gather 下一主元行插在 q0/q1 与 q2/q3 两次 MulAddDst 之间，延迟被消化（inverse199:152-160）。
- **K33** GM exchange 奇偶槽面板分发：owner 发布面板到 exchange[slot]，slot 按面板序号奇偶，Sync 次数从每列降到每面板（inverse199:267, 194, 257, 270）。

## R5 触发器新增

- 看到 N%8≠0（如 199）且要按行输出 ⇒ 查 K28（GatherMask+pattern 压缩，tiny:332-337）。
- 看到消元/归约的数值动态范围跨 2^±24 或测试点大小端结果都坏 ⇒ 查 K29（指数预缩放，tiny:232-242）。
- 看到精度卡在 1e-3~1e-6 且瓶颈在点积/累加 ⇒ 查 K30（补偿点积，jacobi:183-228）；注意我的 v189 refine 是 M 饥饿 GEMM，精度侧尚无补偿累加。
- 看到循环里 Brcb/Broadcast→MulAddDst 依赖链每轮都要 PIPE_V ⇒ 查 K31（槽位轮转）与 K32（软流水插 Gather）。
- 看到多核协作的分块结果要互相消费 ⇒ 查 K33（奇偶槽双缓冲 + 每面板一次 Sync）。
- 看到主元搜索代码在"reduce 后逐元素比对找下标" ⇒ 换 indexBits 通道（tiny:165-174）。
- 想给小矩阵快路径做入口隔离 ⇒ noinline + aligned(128) 函数包装（tiny:429-436）。

## R11 分诊表新增

- 症状：消元结果随矩阵尺度整体偏差（大小矩阵一好一坏）→ 特征：阈值/判据是绝对量 → 处置：改相对量判据（收敛 |ab|≤2e-7·√(aa·bb) jacobi:102；验收 max(atol,‖A‖·rtol)·‖A⁻‖<5 tiny:98-99）。
- 症状：大 N 消元中 NaN/Inf 扩散 → 特征：退化列 tau=0/0 → 处置：补 aa/bb≤0 与 aa+bb<tiny 的退化跳过分支（jacobi:100-101），tan 加 1e8 溢出闸（:104-109）。
- 症状：多核列分块的验收结果与单核不一致 → 特征：各核各判局部范数 → 处置：列块范数加总后统一判（‖·‖²_F 跨块可加，tiny:409-421）。
- 症状：小矩阵批处理慢 → 特征：GM 往返/逐元素主元 → 处置：全 UB 驻留单次算完（tiny:61-103）+ 位图主元搜索（tiny:160-161）。
- 症状：搬 beizhi 代码后性能反而差 → 特征：它的 Pair 内 ~8 次 PIPE_ALL/旋转（jacobi:84-93, 118, 132），屏障账本百 μs 级 → 处置：先按 R2 把 Fence 窄化成管道专属屏障再谈收益。
