# sync_42 · 42 号文档（ceprei/xju host 层逐行）手册增补

> 来源：42_ceprei_xju_host层逐行.md。行号出处：ceprei = ceprei_Tnx/code/swiglu/op_host/swi_glu.cpp（实测 1,631 行）；xju = xju_aodebiao/code/swiglu/op_host/swi_glu.cpp（实测 404 行）。

## R2 死亡名单新增

- 拿 `cube.usedCoreNum` 当 tile 总数 → SDK 给的核数可小于 tile 总数，尾部 tile 既不算 cube 也不做后处理，输出残留脏数据（ceprei:690-692 注释自述旧版 bug）。
- task tail 落在 1..15 → trap Fixpipe/Nd2Nz，报错 507015；一切切分必须 `tail==0 || tail>=16`（ceprei:737、829-832）。
- K 非 64 倍数且拆成偶数个 64 单元 + task 跨 N 切分 → SDK K 单元寻址 bug 产脏数据/507015，复现于 (6,96)/(6,112)/(96,96)/(65,96)；host 用 `cvTaskN=min(n,128)` 整列取数规避（ceprei:1067-1088）。
- key9 的 ProcessRoutePipeline 对部分 tile 配置已知 hang（507046 stream sync timeout），host 只给极小口或回退 key2（ceprei:893-895）。
- 窄 N 形状（n≤128）套宽形状 UB 预算公式（18B/元素）→ chunk 算错，kernel 越界；必须走 16B/元素 + 7168 元素 out stage 的紧预算（ceprei:163-176）。

## R4 案例库新增（K193-K200）

- K193：ceprei host 用 `CeilDiv(m,sM)*CeilDiv(n,sN)` 自算 tile 总数定 blockDim，不信任 `cube.usedCoreNum`——旧版直接拿来用导致尾部 tile 脏数据（ceprei:690-714）。
- K194：ceprei v127/v154/v86 三个方向相反的修法针对同一病根"每核恰好 1 个任务时 AIC/AIV 串行无跨 tile 流水"：v127 拆到每核 ≥2 轮（720-786）、v154 把 16 任务收 8 核让第二任务取数藏第一任务后（875-889）、v86 把 tm 减半（962-977）。
- K195：ceprei v97 关门条款——sN 对齐到 16 本身无机制收益，512x1024 实测 mte1 6.54→9.15（+40%）、整体 +5.4%；只有同时改善 bK（1024x1024 bK 64→128 净赚 11.2%）才接受替换（ceprei:402-409）。
- K196：ceprei `GenerateNarrowCubeTiling` 生成候选后逐字段回读校验 SDK 真的照单全收（singleCoreM/N、baseM/N、baseK），因为 SetFixSplit 固不了 K（ceprei:244-246）。
- K197：ceprei key189/190 收官——放弃"采样式 shape 门"，用六元代价字典序 {area,reads,stores,biasRepeats,totalReads,mmas} 全搜 tn 16..128，注释 "not a sampled shape gate"（ceprei:1471-1551）。
- K198：ceprei workspace 双半平面设计——两个无偏半平面让 dot 舍入发生在 fp32 bias 相加之前；1024 元素对齐 + 1024 元素护栏 + 溢出检查，且注释要求与 kernel planeElements_ 公式"逐字一致"（ceprei:1552-1571）。
- K199：xju 方阵权重转置歧义——K==N 时形状无法区分 [K,N]/[N,K]，而转置方阵 shape 不变结果变；ResolveTransposed 唯一能证明 [K,N] 才回 0，否则一律 [N,K]（xju:161-176）。
- K200：xju N 的最可靠来源是 bias 长度（对任意 batch 前缀和 [1,N] 权重都成立）；InferShape 输出末维必须换 N 并有 W1 反推兜底——反面：ceprei InferShape 直接 `*outputShape = *xShape` 把 N 责任甩给判分环境（xju:142-159、343-357 vs ceprei:1576-1584）。

## R5 触发器新增

- host 里出现 `SetFixSplit` 固定 base → 必须回读 TCubeTiling 校验 baseK/baseM/baseN 真的生效，SetFixSplit 固不了 K（ceprei:244-246）。
- 想拆 tile / 定 blockDim → 先过 16 尾部规则（tail==0||tail>=16，否则 507015）再想数量（ceprei:737）。
- 看到"tiles == 核数"的均衡调度 → 警惕每核 1 任务的串行化陷阱，优先制造每核 ≥2 轮或 2 任务/核（ceprei:720-724、875-877）。
- host 要算 workspace 且 kernel 侧也有一份平面公式 → 两边必须逐字一致 + 对齐 + 护栏 + 溢出检查（ceprei:1552-1571）。
- 权重可能是方阵 → 转置解析不能靠形状，必须有唯一约定并 host/kernel 一致（xju:161-176）。
- 输入形状来自外部 → host 侧做乘法溢出/负维/互配校验（xju:57-112），这是唯一该校验的边界。
- 想本地 A/B 调参 → 用环境变量开关并注释"判分环境不会设置"，与线上隔离（ceprei:45-49、194）。

## R11 分诊表新增

- 症状：输出有残留脏数据、与精度/分核方式 seemingly 无关 → 先查是否拿 `cube.usedCoreNum` 当 tile 总数（ceprei:690-692）。
- 症状：507015 → 查任务 tail 是否落在 1..15（Fixpipe/Nd2Nz 陷阱，ceprei:737、829-832）。
- 症状：507046 stream sync timeout / 卡死 → 查是否踩 key9 ProcessRoutePipeline hang（ceprei:893-895）。
- 症状：K 非 64 倍数且偶数个 64 单元的形状出错 → K 单元寻址 bug，整列取数 cvTaskN=min(n,128) 规避（ceprei:1067-1088）。
- 症状：非方阵权重结果错但方阵对 → host/kernel 转置解析不一致或方阵歧义未约定（xju:161-176）。
- 症状：对齐 sN 后反而变慢 → 对齐无机制收益，查 bK/K 迭代是否同向改善（ceprei:402-409）。
