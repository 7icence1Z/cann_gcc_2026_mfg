# sync_59 · gcd 与 gatherv3 族逐行产出的手册增补（不直接改 playbook 原文件）

> 来源：59 号（gcd 族 10 份：2024冠军赛 0xCCCCCCCC/EZ9999/HUST_VectorDB1/LPC9033/NPU-IIL-繁星/Nobi小兔/ikuyo/nanan/汪汪立大功/重生之我在昇腾摸鱼，约 4,169 行；gatherv3 族 10 份中旺仔小Mantle 三份 md5 全同按 1 份计，独立 9 份路径，约 5,794 行）。每条一行，行号均为各队本地行号。

## R2 死亡名单新增

- EZ9999 双零除零 UB：gcd.cpp L469-470 `z=y; while((T)(x%y)!=0)`——gcd(0,0) 直接 x%0 未定义；全族其余 9 份 `while(b!=0)` 结构天然规避，唯独这份中招。
- 重生之我在昇腾摸鱼 float 往返污染 int32：L66-69 int32→float Cast 求 Abs/Max（丢 24 位以下尾数），L76-77 CAST_RINT 回 int32——大数（>2^24）abs 即错；L74 循环上界 `max/2` 在 float 域求，max 舍小则减法轮数不足，大数 WA 双重来源。
- nanan 未初始化成员：kernel L20-22 三处 `smallBlockLength*this->times` 当 GM 尺寸，times（L118 声明）kernel 与 host（306 行无 set_times）均未赋值——栈垃圾当边界，靠 SetGlobalBuffer 不强校验侥幸未爆。
- 彳亍口巴 InitBuffer 吃垃圾：KernelGatherV3_32 L29 `InitBuffer(..., interval*processDataLenght)` 时 processDataLenght（L86 声明）未赋值（L41 才在 Process 赋）——UB 分配尺寸取决于栈垃圾，同源三份一起错。
- 旺仔小Mantle 5D float 空分支：L680 前后 dataType==0 && dimension==5 直接 `return;`——输出一字节不写，静默假通过，比崩溃危险。
- ikuyo 末维广播特判被删：active 版 L243-244 直接 `x2Local(i)` 循环到 calcLength，而 x2 buffer 只搬 dim2[last] 个元素（L191）；注释掉的旧版 L208 有 `dim2[last]==1 ? x2Gm(0) : x2Gm(i)` 特判——重构删注释时把特判删掉，dim2 末维=1 读 UB 垃圾。
- 汪汪立大功 尾块零守卫缺失：L90-106 主 tile 循环外固定再跑 tailTileLen 的 AllocTensor/CopyOut，tailTileLen==0（整除时 host L78 取模为 0）时 0 长度 DataCopyPad 依赖硬件容忍；同文件 L109-120 CopyIn 写了从未调用（死代码）。
- Tangefly 实参笔误：L72 空转占位分支 `CopyOut(xOffset, tileOffset, 0)` 把 xOffset 当输出基址（应为 yOffset）——长度 0 无害但复制粘贴痕迹，改结构即爆。
- LPC9033 字节当元素：L64-66 `SetGlobalBuffer(..., sizeX1*sizeof(T))` 尺寸字段翻倍授权，标量访问不触发校验未爆；nanan 广播 CopyOut L180 写对齐长度 lastDimLengthAlign 越进下一行区间靠行序重写掩盖——乱序/多核即数据污染。
- gatherv3 越界语义三派互不兼容：昇腾算子开发 L99-101 `(uint64_t)gatherIdx>=axisDim` continue 跳过留输出洞；彳亍口巴/天雷滚滚/太二/Tangefly/旺仔 完全不查（OOB 读）；U 只防负数不防上界——attr `negative_index_support` 8 份全声明、真实现仅 2 份（经常帮助跷家人 L55 / U L219）。

## R4 案例库新增（K329-K336，编号硬分配）

- K329 [0xCCCCCCCC] pre[65] 约数位掩码表嵌入 Stein 短路：`if(a<=64&&b<=64) a=64-ScalarCountLeadingZero(pre[a]&pre[b])`（gcd.cpp L98-101），表 L4 与 50 号 lcm HustAga 同源同构；配 `shift=ScalarGetSFFValue<1>(a|b)` 一步提公共 2 幂（L94）+ 循环 `b>>=ctz(b)`（L97）+ 末尾 `a<<shift`（L107）——标量 Stein 的 ctz/clz 全用 NPU 标量指令白嫖，0 值显式分支 L87-92（Stein 的 ctz(0) 无定义所以必须）。触发词：gcd/Stein/ctz/查表短路。
- K330 [LPC9033] 向量减法 gcd + 固定轮 + 位图补漏三件套：向量 abs `Not+Adds(1)+Max`（L128-133 int16 / L180-185 int32）→ REP=50 轮 `Min/Max/Sub/CompareScalar(b==0)/Select` 冻结已收敛 lane（L135-142）→ 收尾 uint8 位图每 8 lane 一字节只对未完成 lane 标量 gcd_2 兜底（L157-167）；README L24 明说 50 是统计分析实测值，L32-34 自认 Stein 向量化条件多更复杂——gcd 向量化的现实答案是减法不是取模/Stein。触发词：向量 gcd/减法收敛/位图补漏/固定轮。
- K331 [LPC9033] denormal 位型判等：int32 张量 ReinterpretCast<float> 后 CompareScalar——int 0 位型=float +0、int 1 位型=float 最小 denormal（L201-205 `int32_t tmp=1; float* tmp_h=(float*)&tmp`），denormal 相等⟺位型逐位相等，白嫖 float 比较指令做整数 0/1 判等（L191/L203）。触发词：位型穿透/整数判等/借道浮点。
- K332 [重生之我在昇腾摸鱼] 减法轮数上界公式：三级归约 WholeReduceMax(…,64,125,…)+ReduceMax 求全局 max（L71-73），`loop=max/2`（L74），每轮两组 {Max,Min,Sub}（L81-86）——(a,b)→(min,max−min) 两轮至少压半 max；**反面**：上界在 float 域算，int32 大数被舍小导致轮数不足（K329 族外反例），int64 版本直接不可用此法。触发词：减法轮数/归约上界/max/2。
- K333 [彳亍口巴] host 三档 tiling key 分诊 + 多行聚合单条写：host L32-43 按 `interval==1 → key3 标量 / (interval*bytes)%32==0 → key1 批量 / else → key2 逐行pad` 分诊；key1 CopyIn 循环 DataCopy 把 tileDataLenght 行聚进连续 UB 大块（L59-66）再一次 DataCopy 整块写出（L67-71）——gather 类"N 散段→1 连续"写出提效标准件；key2 L101 interval_32 对齐过读 + CopyOut DataCopyExtParams 精确写的配对（L128-138）。触发词：gather 分诊/多行聚合/对齐过读。
- K334 [U] kernel 内对齐决策分派 + 负索引归一：`(slice_size*sizeof(T))%32==0` 一行三元开关选分块 DataCopy 或逐元素 SetValue/GetValue（L227-249）；负 axis/batch_dims host 不管 kernel 归一（L183-184），负索引 `index_val+=dim`（L219）；host 把 rank 塞在 x_ndarray[0]、真实维度从 [1] 起，stride 表数组开 [20]（L193-205）——kernel 自持广播全表的反范式设计（对比 K333 的 host 折算）。触发词：对齐开关/负索引/rank 打包。
- K335 [昇腾算子开发] TBuf+手工流水线栅栏模板：不用队列，`DataCopy → SetFlag/WaitFlag<HardEvent::MTE2_MTE3> → PipeBarrier<PIPE_MTE2> → DataCopy → SetFlag/WaitFlag<MTE3_MTE2>`（满块 L117-122 flag1 / 残块 L128-133 flag0）；越界索引 `(uint64_t)gatherIdx>=axisDim` continue 跳过（L99-101，cast 使负数变大数一并滤）但输出留洞——栅栏模板可抄，越界语义要对齐评测再抄。触发词：手工栅栏/MTE2_MTE3/越界跳过。
- K336 [旺仔小Mantle] 310b 标量→MTE3 竞态 dummy-GetValue workaround：写 GM 前先 `temp.GetValue(0)` 强迫标量流水同步，注释原话"bug有可能是这个cann版本的，可能是流同步的问题"出现 18 处（L115/L144/L224/L253/L289/L318/L397/L426/L465/L494/L549/L559/L599/L610/L721/L732/L773/L785）——310b 实机踩坑的土法证据，EZ9999 L97-103 的 TQueSync<PIPE_S,PIPE_MTE3> 是同问题的正规解。触发词：310b/流同步/dummy 读/MTE3 竞态。

## R5 触发器新增

- 见到 gcd/lcm 类整数互素算子 → 想到 pre[65] 约数位掩码表是 gcd 的本命优化（50 号 lcm 3 用 1 废 + 59 号 0xCCCCCCCC 嵌 Stein）→ 下次先抄表再写循环，小数值一次 AND+CLZ 收工，别手写几十轮减法。
- 见到"gcd 向量化"需求 → 想到 NPU 无向量取模、向量 Stein 缺 per-lane ctz（LPC9033 README 自认）→ 下次向量主路径用减法（K330 固定轮+位图补漏）或接受标量欧几里得（取模指令在标量域是现成的），别试图向量化 a%b。
- 见到 Stein 算法写 NPU 版 → 想到 ctz/clz 有标量指令 ScalarGetSFFValue/ScalarCountLeadingZero、`ctz(a|b)` 一步提公共 2 幂（K329）→ 下次移位归约不手写循环；0 值必须显式分支（ctz(0) 无定义），欧几里得路径反而不用特判。
- 见到减法 gcd 轮数 → 想到两轮 (Max,Min,Sub) 至少压半 max，上界 max/2（K332），但上界计算不能过 float（int32 大数舍错）→ 下次上界在 int 域求或干脆固定轮+补漏（K330）。
- 见到 int 张量要判 0/1 → 想到 ReinterpretCast<float> 后 denormal 相等⟺位型相等（K331）→ 下次整数按位判等借 float CompareScalar，不用标量逐元素。
- 见到 gather 类算子写出 → 想到对齐约束吃在"读"、正确性保在"写"：CopyIn 对齐过读 + CopyOut DataCopyExtParams 精确写（K333）；多行可聚合进一块 UB 再单条写出 → 下次禁逐行散写 GM。
- 见到 slice 对齐性未知 → 想到 `slice_size*sizeof(T)%32` 一行开关分派 DMA/标量双路径（K334，彳亍口巴放 host、U 放 kernel 两种落位）→ 下次按分诊位置成本二选一。
- 见到 310b 标量算完紧接 DataCopy 写 GM → 想到流同步竞态，dummy GetValue 或 TQueSync<PIPE_S,PIPE_MTE3>（K336）→ 下次新平台先跑一个"标量→立即 MTE3"压力用例再定模板。
- 见到 SetBlockDim>1 的 gather → 想到全族 8 份 host 全部 SetBlockDim(1)（随机访存多核切分收益存疑）→ 下次想多核必须连 kernel offset 体系一起改，别只改 host。
- 见到注释掉的旧分支 → 想到 ikuyo L208 型"重构删特判"事故 → 下次删注释代码前先 diff 出其中独有的守卫逻辑（特判/边界检查），确认 active 版已覆盖再删。

## R11 分诊表新增

| 症状 | 先查 | 判读 | 动作 |
|---|---|---|---|
| gcd 大数（>2^24）用例 WA | 是否 int32→float 往返（Cast/Cast CAST_RINT） | float 丢 24 位尾数（重生 L66-77） | abs/上界全在 int 域做，或换 K330 减法位图方案 |
| gcd(0,0) 输入崩溃/未定义 | 欧几里得循环写法是否 `while(x%y!=0)` | EZ9999 L470 型双零除零 | 换 `while(b!=0)` 结构（9/10 队做法），Stein 路径另加显式 0 分支 |
| gcd 小数值用例慢 | 是否纯减法无查表短路 | 缺 pre[65] 短路（K329） | 嵌 `64-clz(pre[a]&pre[b])`，520B 表换几十轮迭代 |
| gcd 向量版极端对（斐波那契/黄金比）WA | 固定轮 REP 是否够、上界是否 float 求的 | 轮数不足（重生 K332 反例） | 加大 REP+位图补漏（K330），上界改 int 域 |
| gatherv3 输出部分区域是旧值/垃圾 | 越界索引是否 continue 跳过 | 昇腾算子开发 L99 型留洞 | 与评测语义对齐：clamp 0 或写默认值，禁裸跳过 |
| gatherv3 负索引用例 WA | attr 声明了但 kernel 是否实现 | 声明率 8/8、实现率 2/8 | 抄经常帮助跷家人 L55 / U L219 的 `index+=dim` |
| gatherv3 非对齐 slice 数据错乱 | 是否裸 DataCopy 非齐长度 | 缺对齐分派 | 抄 K333 三档分诊或 K334 kernel 内开关 |
| 310b 标量计算结果写 GM 缺失/旧值 | 是否缺标量→MTE3 同步 | 流水竞态（K336） | dummy GetValue 或 TQueSync<PIPE_S,PIPE_MTE3>（EZ9999 L97-103 正规解） |
| UB 分配尺寸随机性错误/换核数即爆 | InitBuffer 是否用了未赋值成员 | 彳亍口巴 L29 / nanan L20 型 | 把成员初始化提到 InitBuffer 之前，audit 全部 `this->` 字段 |
| 0 长度尾块 DMA 行为异常 | 尾块是否有 `if(tailLen)` 守卫 | 汪汪 L90 型裸跑 | 包 if 或复用 Tangefly L66-69 resTileNum 参数化模板 |
| gather 性能=单核且想提速 | host 是否 SetBlockDim(1)、kernel offset 体系是否配套 | 全族单核惯例 | 按 batch 段切同时改 host+kernel，勿只改 host |
