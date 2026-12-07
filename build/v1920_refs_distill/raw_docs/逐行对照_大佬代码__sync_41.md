# sync_41 · 41 号（xjtu 16 头文件逐行）手册增补

> 来源：41_xjtu_16头文件逐行.md（xjtu_delicate02 fire，16 头 3044 行 + 入口 cpp 269 行）。
> 行号均指 xjtu op_kernel 下各头文件；R4 编号硬分配 K185-K192，共 8 条。

## R2 死亡名单新增

- R2+1：VA 寄存器跨 noinline 调用不保真——冷修复后必须重装 VA0-3/VA4-7（fire_small_decode.h:156、fire_flat_decode.h:270-271、fire_mask_decode.h:275-276、blocked_pipeline.h:111）；只装一次 VA 就插冷调用会拿到垃圾转置地址。
- R2+2：scatter_vnchwconv 在 repeats==1 时 stride 参数必须传 0（blocked_shuffle.h:66-67、L99-102），传计算值行为未定义——硬件接口隐含约定，签名看不出来。
- R2+3：packed 输入尾部清零不能省——DMA 覆盖 padded 而转置读到 consumed，差值须 Duplicate 0（blocked_init.h:130-133、L50）；漏掉则 padding 行垃圾被乘进输出 plane。
- R2+4：counter mask 的跨阶段携带只限 2201 真机（blocked_transpose.h:85-89、blocked_math.h:139）；CPU debug/其它架构照抄会拿错误 mask 状态——每个修复函数入口的 ResetMask+SetMaskNorm（fire_math.h:90/119/157）是防御不是装饰。
- R2+5：WholeReduceMax 两级归并结果固定在 scratch[0]、tail 段在 scratch[32]（fire_dense_helpers.h:31/52-53）——第二段偏移是 32 不是 64，读错即取中间结果。
- R2+6：HalfEight 的 PrepareNextTile 必须在 ConvertRawHalf 之前（blocked_pipeline.h:157-159）——O 区前半被下一 raw DMA 复用、后半被当前输出占用，挪后即撞区。

## R4 案例库新增

- K185（R4·编译期地址表）：全部转置 VA 上下文预处理期算好放 device 只读段（fire_static_metadata.h:121-189，每表 aligned(512)），运行期一次 DataCopy 进 UB（blocked_init.h:80-86）后 vld_va_reg 向量装载（blocked_init.h:26-40）——核内零地址算术，tiling 包瘦成 32B（fire_candidate_decode_fusion_tiling.h:62-68）。
- K186（R4·软精度数学兜底）：512-bit Big 定点 + 53 位 fma 多项式 + 32 项 2^(j/32) 表实现 exp（fire_math.h:19-67），24 轮长除 RN32 倒数（L71-85），修复结果以位模式直接写回（fire_math.h:108-109）——库级精度自查路线。
- K187（R4·归约发起/收割拆分）：BeginOneStrideMax/FinishOneStrideMax 把归约拆两半（fire_dense_helpers.h:58-68），发起后先做 gather/DMA 再收割——三处使用：fire_small_decode.h:137-143（归约结果还写进输出缓冲一物三用）、fire_flat_decode.h:259/267、blocked_math.h:151。
- K188（R4·守卫分级）：先 GatherMask 数合法 prior 个数（blocked_math.h:213-214），个数满免精确归约（blocked_pipeline.h:219-221）；再 JointRangeBitmapAllLE 位图一次判定"全 stride≤32"（blocked_math.h:20-66，3 static_assert 锁 UB 复用）；最后才是逐元素修复——从廉到贵三级。
- K189（R4·barrier 按 dtype 编译期裁剪）：FireInputFloatCompletionJoins 由输入 dtype 决定完成 join 可否省（blocked_transpose.h:21-25、blocked_pipeline.h:70-76/89-93），FP32 省、Half 保持原时序，非真机强制保守（L118）。
- K190（R4·对齐属性固化实测布局）：noinline 冷函数 aligned(条件?128:4)（blocked_transpose.h:30-31）+ kernel 入口 aligned(128)（fire_candidate_decode_fusion.cpp:266）——实测指令放置用 attribute 写死，注释写明动机。
- K191（R4·单类拆多头的分段定义）：BlockedTransposeDecode 类声明在 blocked_transpose.h:65-172，成员函数定义按 shuffle→init→math→pipeline 四个 include 串联（blocked_transpose.h:174-180）——改一个函数定义只动一个头，类声明不重编。
- K192（R4·tiling key 当预处理期模板选择器）：入口用 TILING_KEY_VAR 位域在预处理期分裂出第二个 kernel（fire_candidate_decode_fusion.cpp:17-24），连 workspace 调用都按 Key 位域宏替换裁掉（cpp:241-259）；prefetch 在读任何运行期参数前发出（cpp:218-225 先 InitSocState+FirePrefetch 后 FireLoadTiling，头侧 blocked_init.h:80-86、fire_small_decode.h:170-176）。

## R5 触发器新增

- R5+1：见到"noinline 冷修复/冷函数"→查其后是否重装 VA 寄存器（触发 R2+1；fire_small_decode.h:156 样例）。
- R5+2：见到 scatter_vnchwconv/vnchwconv 系列调用→查 repeats==1 时 stride/delta 参数是否三元表达式传 0（触发 R2+2）。
- R5+3：见到 DMA 尾部与转置/向量读取范围不一致（padded vs consumed）→查是否 Duplicate 补零（触发 R2+3；blocked_init.h:47-50 样例）。
- R5+4：见到 if constexpr 条件省略 ResetMask/SetMaskNorm 或跨函数携带 counter mask→查是否被 #if __NPU_ARCH__==2201 包裹且 CPU debug 分支保守（触发 R2+4；blocked_transpose.h:85-89 样例）。
- R5+5：见到 WholeReduceMax 两段（full+tail）→查 tail 结果偏移是否 32（触发 R2+5）。
- R5+6：见到 tiling key 位域、模板参数枚举（ASCENDC_TPL_ARGS_DECL）或 device 只读地址表→核对"prefetch 是否先于任何运行期参数读取"（K192 判据）。

## R11 分诊表新增

- R11+1：问题"输出转置地址错乱/转置结果错位"→分诊到 R2+1（冷调用后 VA 失效）与 R2+2（scatter stride 参数）两条先行排查，再看 R2+3（尾清零）。
- R11+2：问题"CPU debug 通过、真机失败（或反之）"且涉及掩码状态→分诊到 R2+4（counter mask 携带的架构条件），对照 blocked_transpose.h:85-89 的 #if 结构。
- R11+3：问题"归约/守卫判定结果错"→分诊到 R2+5（reduce dst 偏移）与 K187（发起/收割两半的事件时序），先核 WaitFlag V_S 位置。
- R11+4：问题"多 tile 流水 MTE 撞区/挂死"→分诊到 R2+6（PrepareNextTile 与 ConvertRawHalf 顺序）与 blocked_pipeline.h:38-61 的 MTE3_V 条件等待链。
