# sync_43（k43 · host 层收尾）—— R2/R4/R5/R11 增补，未改 playbook 原文件

来源：43_各队host层收尾逐行.md（17 份 host cpp + xjtu plan 头，5,670 行）。R4 编号按任务硬分配 **K201-K208**。

## R2 死亡名单新增

- 【F·框架行为】workspace 报"刚好够"⇒ 框架判不足给 kernel 传 nullptr（Task Duration=0）：必须按**最大核数**预留 +16MB 余量（NJPJI det host:81-89，n=256 边界实测；同 s-pinv host:175-179 系统保留区在前）。
- 【F·框架行为】MIX kernel 的入口包装已做 usrWorkspace=workspace+RESERVED_WORKSPACE(16MB) 偏移：kernel 内拿到的 workspace 实参已是用户区首址，**不要再偏移**（MARS host:91-98）。
- 【F·框架行为】aclnn dtype 校验是**整组列匹配**非笛卡尔积：任一张量（含输出）的 dtype 组合未整列声明 ⇒ 161002、kernel 不下发（GDUT sb host:287-309 六列、NJPJI fire host:105-108、xjtu sb host:488-491 八列）。
- 【F·框架行为】评测 opbuild 不能依赖 include kernel 侧私有头：跨文件常量只能复制（GDUT fire host:25-32 "Judge opbuild must not depend on an additional copied helper header"）。
- 【R4-G 类】ASCENDC_TPL_SEL_PARAM 的参数**顺序必须与 tiling_key 头 ARGS_SEL 一致**，错序⇒选错 kernel 实例且无报错（MARS host:80-84）。
- 【R4-G 类】InferShape 形参必须逐字对模板：误写 TilingContext*（应为 InferShapeContext*）⇒ 函数指针赋值类型不匹配、评测实报编译错（s-swiglu host:158-159 v128.3 事故）。
- 【R4-G 类】"bd=5 专属 +1.5µs 漂移"存在：个别 blockDim 档位本身是慢路径，与 shape/冷启动无关——解法是**从配置空间删档**而非调参（GDUT sb host:172-175，46.52→41.30µs −11.2%）。
- 【R4-G 类】__has_include 三路探测 matmul_tiling.h：miss 态不引用任何 Matmul 符号，评测 g++（无 lib/ 子目录）才能编译过（s-swiglu host:26-39）。

## R4 案例库新增（K201-K208）

- **K201【host 资格派模板】**whu pinv host:49-86——UB 预算逐项累加（inverseBytes 公式）反推 inverseTile 逐次减半 + stride 双候选 capacity 比较 + resident 判定（cores=min(AIC,(cols+1)/2) 每核 2 列）。教训：kernel 收到的 tile 必然装得下，不存在"UB 爆了跑一半"。
- **K202【核数=任务数】**NJPJI fire/treeline host:36-58——先定 wantBlocks 再反推 tileLen（8 对齐、上限封顶），保证 blockDim 跑满核；反例注在 :35："tileLen 下限 64 会让小 numCand 只用 8 核"。
- **K203【九点路由表】**seu host:91-118——`(m,d)→(key,blocks,workspace)` 一行一条硬编码；TilingData 仅 8 字节 reserved（维度走模板实参 :130-133）；per-key 核型（38/39/40=MIX_AIC_1_2 其余 AIV_ONLY :141-187）＝K184 MIX 复活三件套完整实证；SWIGLU_HOST_MODEL_ONLY 令 host 模型可 CPU 独立调测（:121/:327）。
- **K204【纯函数规划器】**xjtu fire_host_plan.h:36-156——分派四步全 inline 纯函数（partition/select/complete/make_plan），2 字 packet 位域打包（packedUnits|extraUnits<<16|blocks<<22|dense<<28|batchOne<<29，幂 2 batch 塞 shift<<30）；host cpp 只剩 40 行壳，可 CPU 单测。
- **K205【tileClass 数字编码】**xjtu sb host:147-325——shape 族编码成 0-255 整数类号，18 个 Plan 阶段链式改写，最终 8 维 TPL key（:417）；floatMetadata 族直接 memcpy 8 float 进 raw tiling data（:419-423）。价值：一个整数承载"族+变体+子变体"三级信息；反面：无映射表注释可维护性最差。
- **K206【五级内存资格+枚举 key 直调】**SZKT host:23-133——PlanGateResident/PlanSplitK/PlanFixedCube/PlanFullK/PlanRemainingShapes 五层，每层 L1/UB/L0A/L0B/L0C 逐项资格判定；`context->SetTilingKey()` 直调 API（非 TPL 宏）；(8192,256,10 组,13 板) 精确匹配 ⇒ RESIDENT_STATIC 常量传播分支（:125-131）。
- **K207【workspace 同式镜像】**s-pinv host:182-215——Cube scratch 公式与 kernel CICubeWsFloats 逐字同式并注释在两侧（perBlk=3nP²+2nP·cw3+6nP·pbmax3+48）；v106 漏 12 slab 越界事故全文记录（:205-208）。教训：host/kernel 公式对必须显式声明"同式"并写测试。
- **K208【消融诊断开关】**MARS host:9-13/:73-78——SWIGLU_ABLATE_MM 使 useCube=2 只跑 Matmul 跳 epilogue，"判题 ~100% WA 但用时列有效"，把总耗时拆成 Matmul+KFC vs epilogue 两段；与 s-swiglu v146-v149 大信号探针（06 号）同源，是 host 层合法 profiler。

## R5 触发器新增

- 触发"写 host 前先查五级内存"：凡 kernel 用 Cube/大 tile ⇒ host 必须按 L0A/L0B/L0C/L1/UB 逐项资格判定（whu:117-118 / cuhksz:117-118 / SZKT:53-54 三份同款模板），否则 UB 溢出只在真机暴露。
- 触发"workspace 公式双侧镜像"：凡 workspace 尺寸依赖 tile/rows ⇒ host 与 kernel 必须同式并注释互指（s-pinv:182-184）；改任一侧 grep 另一侧。
- 触发"核数=任务数"：凡 SetBlockDim 前先算真实并行任务数（NJPJI:36 / s-fire:62 / cuhksz:225 blocks= tasks<cores?tasks:cores），多余核的启动调度可能计入 device 时长（s-swiglu:101-103 M==1 单核标定）。
- 触发"特化必须带泛化回退"：凡加魔法 key/路由表 ⇒ 必须有 miss 分支（nju:31-37 回 2、shu:46 variant 29、xjtu:297-303 归零）；fail-hard（seu:111-117）仅当评测 shape 全集确证时可用。
- 触发"dtype 整组列校验"：凡 fp16 输入首例 161002 ⇒ 检查 OpDef DataType 列是否整组对齐（GDUT:287-309 / NJPJI fire:105-108），解法是多声明列而不是改 tiling。
- 触发"bd 个别档位慢"：凡 bd 调参收益怪异（增核反而快）⇒ 按核数分组看"线上−本地"漂移，找出专属慢档并删除（GDUT:172-175）。

## R11 分诊表新增

- host 报 GRAPH_FAILED 但 kernel 逻辑没问题 ⇒ 先查 OpDef dtype 列组（161002 整组匹配）与 InferShape 签名，再查路由表 fail-hard（seu 式）。
- kernel 收到 nullptr workspace / Task Duration=0 ⇒ workspace 报少：按最大核数+系统区+16MB 余量重报（NJPJI:86-89）；并检查是否漏报用户区（s-pinv:180-181 aux 区）。
- UB 溢出/真机随机 WA 而 host 无资源判定 ⇒ 套 K201 模板给 host 加五级资格门，tile 尺寸反推而非直给。
- 换硬件后特化档全失效 ⇒ 排查魔法 key 白名单里绑定的 available 核数假设（nju:73/:89/:97）与本地核数 cap（cuhksz:528-529 AIC≤20/AIV≤40）。
- 想上 MIX 但 SetBlockDim 语义纠结 ⇒ 抄 seu:141-187 per-key KERNEL_TYPE 声明 + MARS:22-23"blockDim=AIC 数、cube 并行度上限用 AIC 数"。
