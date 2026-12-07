# sync_31 · 引擎支持层手册增补（31 号文档产出）

## R2 死亡名单新增

- 禁止把 pv_pipeline_rows(d,a,b,...) 的 d/a/b 当数据流：common.h L946 展开体完全丢弃三实参，只取 pv_pipeline_bind（L945）绑入的三张 GM 张量地址，bind 时刻即固化。
- 禁止给 PvDslPipelineRows 数错实参个数：common.h L946 宏尾部自动追加 fftsAddr，签名（L358）末位不是调用方给的。
- 禁止照 PvDslPipelineRows 语义读 Peer 的 inverse 槽：common.h L934 恒写 0.0，inverse_total 由 TryPeerFullPinv 跨核汇总（pinv_pipeline.h L396）。
- 禁止把 t 当只读 tiling 用于精化：pinv_refinement.h L50-51 InstallRefinePacking 改写 t.inverseTile，退出经 RestoreScratch（L324）恢复，中途读到的都是中间态。
- 禁止照普通头文件找 pinv_wide.h 定义：pinv_rect.h L19 include 在 RectPinv 类体内，Wide/Plus/Times/RootPair 全是成员。
- 禁止把 window==0 读成"窗口大小 0"：common.h L452-458 packet_begin 恒 0 + L540-556 跳过切窗，是全量直写语义（27 号推断本轮证实）。
- 禁止照 compact 的 0.81 阈值套流水/窗口档验收：gate 常量 kGapGateSquared/kDirectConditionLimit/kRefineConditionLimit 数值在 pinv_cube_residual.h（pinv_pipeline.h L236/L402、pinv_window_pipeline.h L292-294 引用），非本层文件可见。
- 禁止把 PvDslAccurate 的 pitch=width+8（common.h L986）按 width 组成部分理解：+8 是对齐余量；同理 head/basis 翻倍条件不对称（L1210-1217 `||` vs `&&`）。

## R4 案例库新增（K105-K112）

- K105 | uint64 寄运双 fp32：PvWide/PvWideWord（common.h L60-63）+ volatile 强制落内存的 TwoSum（L68-71）与 Dekker 6 项积（L77-86，split 常数 4097=2^12+1），无 fp64 硬件上的双浮点完整实现，标量侧经 PvReadPair/PvWritePair 落 8-float 微张量槽（L97-103）。
- K106 | 位置信息 float 槽走私：GetReduceRepeatMaxMinSpr 返回的 bits 用 `*(uint32_t*)&bits` reinterpret 回整数（common.h L38、L832-834；pinv_pipeline.h L64-66），绕开 V 管道归约位置无法直接回标量的 ABI 缺口。
- K107 | 0x5555 偶数 lane 二级归约：两级 WholeReduceMax（full 64/repeat + tail）后 `summary={0x5555&((1<<chunks*2)-1),0}` 只选每段首槽再归约（pinv_pipeline.h L59-63、common.h L347/L816-829），主元搜索压成 3 条归约指令。
- K108 | 延后等待重叠下一面板：`if(first){CrossCoreWaitFlag(0);Wait(1);}` 置于计算之后，pinv_pipeline.h L100 人写注释（window_pipeline.h L135 逐字同款）声明双 flag 各护记录/数据包；DSL 版 common.h L909-912 同构——panel 计算与上一轮同步重叠。
- K109 | 认证式验收三阶梯：Gram 缺陷 eta_v/eta_u<0.25（common.h L1712）→ retained/discarded 奇异值区间分离（L1732-1749）→ Lipschitz error 上界（L1750-1751）；γ 常数=手写符号界（pinv_rect.h L296-300，2^-48 unit 注释 L294-295）的数值代入（2^-43/2^-45/2^-69，common.h L1697-1701）——生成器把符号界编译期数值化。
- K110 | 失败投毒 NaN 兜底：认证全败写 0/0=NaN（pinv_rect.h L395-396 注释"visible to the normal finite-output check"；DSL 版 common.h L1845-1848），把坏结果显式交给框架有限性检查——回退链的终点是可检测的毒而不是垃圾。
- K111 | span 批量化以 profiling 为据：pinv_refinement.h L76-87 注释给出实测（标量读因子列占 1/3 时间），据此设计 span 批读（t.cols 次→t.cols/span 次，L78-83）与 cachedFactors 三路 Brcb（L96-107/L142-149），GM 往返按实测数据消除。
- K112 | kernel 返回值当 tiling 位图：pinv_window_pipeline.h L319 `return accepted|(prepared<<4)`，prepared 五条件门（L294-295）+ 当场 ×power 还原解（L297-308）+ kPrepared 元数据（L310-315），把"要不要精化"从 host 下放 device。

## R5 触发器新增

- 见 `volatile float` 链 → 双浮点补偿运算，勿让编译器优化掉（common.h L68-71/L215-218）。
- 见 4097（或 kSplitFactor）→ fp32 Dekker split 常数 2^12+1，注意与 double 版 134217729 不同（common.h L77/L144、pinv_rect.h L72）。
- 见 8-float 独立 GetWithOffset 张量群（w_a/w_tau/w_c…）→ PvWide 标量的 tensor 物化 ABI，语句式后端无法返回值所致（common.h L1161-1204、注释 L94-95）。
- 见 flag 7/9 成对 + header_issued/pending_ready 状态位 → peer Exchange 协议，set/wait 对称配对防 flag 重用竞争（common.h L774-804、pinv_pipeline.h L253-272）。
- 见 `#include` 出现在 class 体内 → 成员注入宏/类型，先读被包含文件再读类（pinv_rect.h L19）。
- 见 records/meta 偏移 +32/+33/+34 → panel 记录表固定布局（主元号/倒数/power/total/valid），跨调度共享契约（pinv_pipeline.h L103 ↔ common.h L443-451/L913-915）。
- 见 `resident_work` 或 UB 池超大连续区 → 同算法的 UB 驻留物化（GM 往返消除），对照找同名 non-resident 版（common.h L2069 vs L1311-1500）。
- 见 `kGapGateSquared`/`kRefineConditionLimit` → 数值在 pinv_cube_residual.h，读本层文件只见 gate 结构不见数值，先查常量头再谈阈值。

## R11 分诊表新增

- 引擎层绑定分诊：DSL 端 `pv_pipeline_rows/pv_pipeline_peer` → 查翻译单元最近 #define（common.h L946-947 本体 = PvDslPipelineRows/PvDslPipelinePeer；half_pipeline.h L756-759 重绑点，27 号推断本轮证实）。
- `pv_module_accurate/rectangular/resident_*` → PvDslAccurate（common.h L953）/PvDslRectangular（L1137）/ResidentAccurate（L1867）/ResidentRectangular（L2049）；resident 版状态经 int32_t& 引用回传（L2044/L2675），non-resident 写 GM S[job*32]（L1132）。
- 双核 peer 分工 → TryPeerFullPinv workers=groupSize-2，最后 2 槽 role=core-workers∈{0,1}（pinv_pipeline.h L384-387）；DSL 版 role=core-cores（common.h L648）；half 折半公式 `(n+31)/32*16` 保证 16 列组不跨核（L651/L277）。
- 手写行流水 → TryPipelinePinv workers=groupSize-1（1 PivotProducer + N PipelineRows，pinv_pipeline.h L218-222）；窗口档 → TryWindowPipelinePinv（1 WindowPivotProducer + N WindowPipelineRows，pinv_window_pipeline.h L267-274）。
- 矩形精确档 → pinv_rect.h RectPinv：GM 行布局 = B 列 ‖ V 列（注释 L6-7），Solve<false> fp32 → Certify → Solve<true> → Certify → NaN（Process L391-401）。
- 迭代精化 → pinv_refinement.h RefineResident：残差 = I−A·X 行带布局（L69-75），cube 残差分支条件 `t.cols==r8 && owned<=8`（L113），逐行 bound/budget 认证（L295-309）。
