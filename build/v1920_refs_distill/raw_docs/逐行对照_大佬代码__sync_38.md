# sync_38 · shu/seu 全文精读手册增补（38 号文档配套，勿直接改 playbook）

来源：38_shu_seu全文逐行.md（shu_op-woyidingyaoyingya + seu_fumei_Q10 全文，行号以两队 swi_glu.cpp 为准）

## R2 死亡名单新增
- [R2] half 域 Reciprocal 替代 Div：多一次舍入 1 ulp≈4.9e-4，fp16 域禁用（shu :301-302 注释明示；两队除 d=8 小 case 外全用 Div）
- [R2] "native-half Exp/Div candidate; precision pending" 大 case 直上：shu 三次留痕（:474/:548/:678）至交卷未转正，未过逐点验证不许上大 case
- [R2] unitFlag=3 单端声明：Mmad/Fixpipe 必须成对，漏一端收尾处挂死（seu :1516-1518 "unpaired SetFlags hang the block" 为实证）
- [R2] 探针结论跨形状推广不验：seu DROP_V_BARRIER（:110-113）靠三档全探+RAW 论证支撑，抄结论不抄探针必翻车
- [R2] 收尾不排空：流水线死亡集中在 drain 段（seu :1511-1518 对账、shu :950-954 收尾等事件+ReleaseEventID）

## R4 案例库新增（K161-K168）
- [K161] shu comb90b 标量→向量 UB 中转：d=1 标量算完 z1/z2 写回 UB 让向量单元算同一 fp32 表达式，省两次标量/向量往返（shu :1084-1093）
- [K162] shu 输入取负符号抵消：x 预取负使 pair=[-U,-V]，gate 链两处负号相消省取负指令（shu :382-387）；同族：C5 consumer bias 预取负+反向 Sub（shu :1317,:1324）
- [K163] bias 融进 Mmad：seu `Mmad(c,a,w,bias,mm)` 第四参+BIAS allocator（seu :825-832,:865）；shu `cmatrixSource=true`+C2 half→float bias 表（shu :883,:938）——省向量 Add 且 FP32 域加法
- [K164] 裸指令极限形态：shu vreducev2 按位掩码压缩 + scatter_vnchwconv_b16 直喂 VA0..VA3 寄存器做转置（shu :702-719,:756-757）
- [K165] unitFlag=3 双端成对握手替代 M_FIX/FIX_M 整段等待：seu :864+:874 成对、:861-863 原理注释；复用距离信号按真实复用点发（seu :915-918 "two tasks later"）
- [K166] T 编号优化日志体系：每条优化一个 T 号+一句话结论，结论可引用可回滚（seu :1253 T170、:1363 T171、:1538-1576 T120×8 处引用 T113 的 RAW 顺序实证）
- [K167] 尾巴优先排空：32 行尾 tile 先做，其 epilogue 藏进第一个 128 行主任务而非暴露在末尾（seu :1363-1365,:1591-1592 T171）
- [K168] host 预生成索引表进 tiling：C8 weight_main_mask[144]/split_mask_u[112] 等（shu tiling.h:24-34, sizeof==1600），kernel 只消费零索引计算（shu :702,:756,:1258,:1205）；对照 seu UB 现搭索引（seu :1033-1035）两种取舍
- [附] Gather 会扫到 K-padding：raw 缓冲须留到最后 padded 行而非 align(N*D)，"16-column band needs 544, not 528 halfs"（seu :980-982,:1102-1103）——高危 API 语义，建议进 R5

## R5 触发器新增
- 触发器：需要"每步 fp16 舍入"→ 先检查能否用 Div 直链少舍一次（禁 Reciprocal，shu :301-302）
- 触发器：出现 Mmad→Fixpipe→Mmad 等待环 → 查 unitFlag=3 双端成对用法（seu :864/:874），并预排收尾对账段（seu :1511-1518）
- 触发器：想删 PIPE_V 栏栅 → 必须先有本形状 RAW 顺序探针证据，禁跨形状推广（seu :110-113 流程）
- 触发器：标量路径出现两次标量↔向量往返 → 用 comb90b 式 UB 中转（shu :1084-1093）
- 触发器：优化结论散记 → 改 T 编号+一句话结论格式（seu :1253 起），散记变资产
- 触发器：Gather/GatherMask 索引驱动访问 → 缓冲按"最后 padded 行"预留，非 align(N*D)（seu :1102-1103）

## R11 分诊表新增
- d=1 单元素 → 全标量短路（seu :225-245）或 comb90b（shu :1084-1093），不用向量管线
- 小 D 单行（D=1/4/32）→ 模板静态化 FixedStaticRow，constexpr 开关（WHOLE_BLOCK_ROW/DROP_V_BARRIER，seu :106-113）
- 大 M×D（≥512×256）→ Cube+Fixpipe F322F16 半精度交接+workspace（seu :732/:1464；shu :890/:558）
- 非整 16 K（d=13/26/33）→ Gather 外积+GatherMask/掩码打包（seu :1040/:1068；shu :1258/:1205/:702）；索引表 host 预生成或 UB 现搭二选一
- 通用兜底 shape → 冻结的已过 OJ 标量源做 fallback key（shu :86-88,:1348）；学 shu 保险丝，勿学 seu 无 else 裸奔（seu :1683-1688）
