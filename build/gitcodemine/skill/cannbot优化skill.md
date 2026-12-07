cannbot-skills 极限算子优化——五线穿透式深度分析
〇、这个仓库把“极限”变成了三个可计算的判据
不是口号，是写在 Skill 里的数字：

判据	定义	来源
理论 Roofline	theoretical = max(mte2, vector, mte3) + fill_drain/core_balance/launch_floor 修正	ops-theoretical-performance-estimation
MBU/MFU 天花板	memory-bound 且 MBU≥90% → 只剩“减字节”杠杆；compute-bound 且 MFU≥70% → 只剩“减 FLOP”杠杆；mte2_util≥90% 且 wall-MBU 低 → PIPELINE-TRAP（按到顶处理）	ops-profiling/references/cost-model-contract.md
CP4 达标线	cp4_target_time_us = theoretical_time / 0.60（实测对照此线收敛）	理论性能引擎出参
到达路径是一条六段流水线：路线选择 → 设计期建模 → 可信测量 → 瓶颈诊断 → 按型打击 → 正确性守护，每段都有专属 Skill 与硬门禁。

一、第 0 步：路线选择（选错路线，后面全部白做）
1.1 按芯片 × 语言的路线矩阵
目标	首选路线	关键事实
A5/950 (DAV_3510) Matmul 族	Blaze（GemmUniversal 四组件组装）；用户点名张量抽象 → Tensor API；寄存器驻留 Vector → RegBase	DAV_3510 上禁用 MatmulImpl/MatmulApiTiling（A2 的 AscendC 高阶 Matmul API）
A2/A3 (DAV_2201)	AscendC 高阶 Matmul API / Catlass(AtlasA2) / TileLang-910 分支 / Triton	A2 实测不能证明 A3 性能，必须重录证据
A2/A3→A5 迁移	ascendc-cross-gen-migration（L1/L2/L3 决策树 + Stage 0–6 Gate）	L2=RegBase 重写、L3=SIMT、L1=基础适配；分形 ZZ→NZ、subnormal 裁剪必查
Python 快速迭代	PyPTO（A5 独有 S-14 Mix 合图）+ PANKO 自动搜索	全托管贪心爬山，host wrapper 冻结
1.2 硬件预算表（npu-arch，tiling 的“分母”，全部 GetCoreMemSize 运行时获取）
参数	DAV_2201 (910B)	DAV_3510 (950)	陷阱
UB	192KB	248KB/每 AIV（用户可用）	白皮书“512KB/组”是物理合计；两个 AIV 的 UB 物理独立不可共享，禁止按 512KB 规划（ub-budget-guide 唯一权威）
L1	512KB	512KB	Blaze B 槽 6→8 即 576KB 超限——失败模式是“全挂+300ms 超时”而非报错；须构建期容量门禁（实证 459KB/87.6% 可行）
L0A/L0B	64KB×2	64KB×2	A/B 的 pingpong 只能各放 32KB
L0C	128KB	256KB	决定能否 L0C 双缓冲
BT	1KB	4KB	
L2	SKU 相关(192MB@910B2)	112/128MB	l2_capacity 模型 C=128MiB
核	910B2: 24C+48V@1.8GHz	950PR_9589: 32C+64V@1.65GHz	MIX 比例是算子配置项而非平台属性，禁止臆造“950=1:2”
带宽	—	HBM 持续 1.4–1.6TB/s；L2 读 4.5/写 4.95TB/s	MBU 分母必须显式选档（默认 1.6TB/s / 378.47TFLOPS）
二、设计期：预算 → 切分 → 红线 → 理论标定
2.1 Tiling 判定树（ascendc-tiling-design 六类路由，核心公式）
Reduction：先合轴（A/R 标记 → 消 size=1 维 → 合并相邻同 flag 轴）→

A0=1 → AR 模式：UB 装下整行 → AR-FullLoad；否则 ColSplit 跨 chunk 合并
A0>1 → ARA 模式（[R,A0] 块连续，Pattern::Reduce::RA，不需要 Transpose）：FullLoad 或 RowSplit
正交叠加：Welford（流式双统计量）/ 二分累加（sum 精度）/ Group Reduce（aLoopCntTotal > coreNum/2 即退 normal；workspace = coreNum × CeilAlign(outAAlign×2×4B, 256)，恒 FP32）
EleWise：coreNum = ceil(dim0×minDtypeBits/32768)（每核≥4KB）→ blockFormer = ceil(ceil(dim0/coreNum)/512)×512（512 元素对齐）→ ubFormer 按 256B 对齐；FP16/BF16 加减链默认升精度分支（Cast→FP32→Cast，UB 预算加 K 份 FP32 中间）。

Broadcast（DAV_3510 四路选型，选错直接慢甚至 nan）：OneDim 合轴塌一维（前置快路径）→ 广播轴在切分轴之上 → DataCopyPad offset 寻址；tile 内可展开+尾轴对齐/BigNLast(≥dcache/2≈4KB) → UB Broadcast 指令；其余 → NDDMA（loopSrcStride=0 搬运即广播，≤5 维）。核饥饿时循环缩 maxElemNum 以 UB 换并行度。

Sort/TopK：sortBytesPerElem ≈ 34B(fp16)（concat/sort tmp 必须 API 取值，禁手算）→ 工程实测最优 tileSize=4096 → Pattern A(单核)/B(多核一级)/C(两级归并，阈值 tileSize×coreNum)。Pattern C 的 SyncAll 总数 = ceil(log₄(coreNum))+1，K 越小越要截断（currentElements×M ≥ K 后只归并前 K）。

FlashAttention：四层架构（foundation/design/subfamilies/specialization），G→N12 设计节点链，先定基础子族（GQA 默认/MHA/MLA）再叠量化/稀疏 trait；未验证组合（成熟度矩阵标 ?/📋）必须先做可行性验证。

2.2 API 红线（违反即性能塌陷或编译失败）
黑名单：GlobalTensor::SetValue/GetValue、循环内单点 Get/Set（走 PIPE_S，吞吐差数量级）、非 32B 对齐用 DataCopy（必须 DataCopyPad）。硬约束：repeatTimes ≤ 255（传导进 tiling：R_max=min(R,255)）、Compare 256B 对齐（float=64 倍数 + 极值 padding）、Reduce dst≠tmp、DAV_3510 NDDMA 前必须 NdDmaDci()、Kernel 侧禁 std:: 函数/动态内存。归约后广播用 Adds/Muls 或 src1RepStride=0 一次完成。

2.3 理论标定（写 flow.json，不写 Python）
模版 = copy_in / vf(live 声明+on:full|reduced) / copy_out；全载模版在前、行切分（显式重读）兜底，UB 可行性自动路由。建模旋钮：overlap_model（tile 充足用 max_pipe，tile 少退 serial 或开 fill_drain）；core_split_units（核间分核粒度，别拿 UB tile_count 当它——历史误罚 21% 的反模式）；gm_rw_contention（读写共享 HBM，α≈0.3，softmax 小 shape 误差 −18%→+6.5%）；l2_capacity 阶跃模型（C_eff=C/并存流数，rms_norm 双 pass 拐点 64MB，模型 156/179µs vs 实测 158/180）；launch_floor（小 shape 抬到 ~1.6µs，是下限非叠加）。超越函数混合流信任子管线 overlap 模型——手动把 Exp+Sub 时间相加会高估 20–60%。

三、测量期：可信基线的全部硬门禁（不可协商）
collect_perf_application.py 协议：每 case 固定 10 组相邻 warmup→target，target 内 kernel 先求和、10 个和值取中位数；禁止改次数/丢前几轮/择优。身份门禁：源码/二进制 SHA、Device、CANN、频率、runner 完全一致（--identity-manifest）。数据有效性三条件：manifest complete + launch 映射相等 + sample_count=10；spread_over_median > 10% 整份作废重采。

实测工程陷阱（全部来自上板踩坑记录）：单会话 relevant-launch 上限 540 条（720 条 2 成 1 败、840 全败，且 9.0.0 静默导出空 CSV 但 exit 0）；--application 命令 2048 字符硬限；双 CANN 共存机器跨版本同算子耗时差 1.3–1.5×，采集前确认 $ASCEND_HOME_PATH；warmup 用现成 ArgMax/Max（精确 256MiB FP16 tensor），probe 失败才编内置包。MC²/fork 多 rank 算子：禁止 msprof op；前 5 次丢弃、后 5 次取均值、跨 rank 取 max（木桶效应）。

深度诊断：7 组 --aic-metrics 顺序采集 + sample-based 拿逐核 cycle，aicore_time/max_cycles 反推主频；核间均衡达标线 (max−min)/max < 10%。

四、诊断期：Bound 判定与空泡归因（两套工具同构阈值）
4.1 主 Bound 优先级表（第一条命中即停）
优先级	Bound	判定	首选动作
1	MTE2	busy>80%（或最大且>70%）	先分真假：带宽利用<70% = 假 bound → 合并小 DMA（scale_coalescing）；真 bound → 见 4.3
2	CUBE	busy>80%	L0C 累加、B 驻留 L1、BT/FP Buffer、多核 AtomicAdd
3	VEC	PUSHQ>80% / SIMD>0.50	UB 融合、减 Cast、AIC:AIV=1:2、ub_traffic_ratio≥1.0 → 整链 VF RegAPI
4	FIXP	busy>80%	N 轴 tile≥16(fp16)/32(int8)、UnitFlag、fixpipe_ratio>15% = 512B 未对齐直接信号（FA 案例 80%→55%）
5	MTE3	busy>80%	VECOUT 双缓冲、融合下游、攒大 store
6	SCALAR	busy>80% / ratio>30%	load_store_ratio≥0.30+dcache_refill>0 = 寄存器溢出（最高优先级）；缩 TilingData；反压按 CUBE 处理
算子类型预期校验（防误判）：MatMul 应 cube 40–70%；纯搬运 mte2+mte3>50%；Elementwise vec 50–80%——VEC 算子 MTE2>VEC 即异常。

4.2 结构性大坑（先于一切 Bound 规则）
① ai_core_active==1 → 拉满核（950：GetCoreNumAiv()=64/GetCoreNumAic()=32），imbalance 恒 1.0 是伪装；② imbalance_ratio>1.3 修均衡（尾轮不均衡：0<tail_tiles<blockDim/2 时尾轮空转 → BlockScheduler 拆半 tile）；③ tiles/core<2 且管线全闲 → 缩 blockDim/换 shape/缩 baseM/N，此时修 Bound 全部无效；④ 溢出到 GM（dcache_refill>0）。

4.3 优化弹药库按瓶颈类型速查
MTE2（真 bound）：单次搬运 ≥16KB、512B 对齐（910B 实测 512B=100% 带宽 / 256B=90% / 32B=70%）、L2 CacheMode、双缓冲、D_MTE2_UNDERSIZE（<16KB 或 MTE2 事件/tile>20）；量化 matmul 的 Scale 全 K 合并（scaleKL1=K）；A full-load（小侧矩阵驻留 L1，必须上板验证，npusim 大 MAC 量跑不完）；L1 pingpong 已开但 overlap 卡 0.30–0.60 且六条件全中 → SWAT 滑窗调度（改 BlockScheduler 不改数据路径）。

CUBE：分级双缓冲一次只加一级（先 L1 后 L0，全叠一个 edit 撞 EVENT_ID 死锁；A/B 与 MX scale 必须共用同一奇偶偏移）；UnitFlag（MMAD 尾轮 FINAL_ACCUMULATION(3)/其余 NO_FINAL_ACCUMULATION(2)，512B 粒度 MMAD↔FIXPIPE 提前冲刷，常在 SWAT 后浮现）；L1 bank conflict（Half-L1 ping/Half-L1 pong，读写分居不同 256KB bank）；L0C→UB 直连 Fixpipe（enableUB=true，消除 matmul 结果绕 GM 一圈——判定信号：FIXPIPE_L0C_TO_OUT 与 MTE2_OUT_TO_UB 搬同一 payload）；跨核 AIC_CUBE_vs_AIV_VEC==0 → Cube/Vector 交错流水。

Vector（AIV）：整链 VF RegAPI（load 一次→寄存器算完→store 一次，≤32 RegTensor，只转一部分留下最 heavy 的 membase 步骤反而更慢）；Counter 模式（Scalar −30–50%）；UB 融合链（GM 搬运 2n→2 次）；4 累加器展开（归约链填延迟）；二分折叠（尾轴 reduce_sum 串行步 4→2 且精度更好）；VF 碎片化 fold（vf_executions_per_core>8）；SIMD_ExecIPC<1.2 重排独立指令相邻。双缓冲三态：overlap<0.05 且 bufNum==1 → 开 num=2（必须配套预取循环重构 CopyIn(i+1)/Compute(i)/CopyOut(i-1)，只改 num=零收益）；0.30–0.60 → ubFactor 调大/DMA batching/bufNum 加深至 4–8。

SIMT（950）：线程/寄存器预算表（1025–2048 线程=16 寄存器/线程 … 1–256=127）；fast-division magic/shift；DCache 策略（asc_ldcg 一次性/asc_ldca 热点）；分支 warp 对齐；effective_bandwidth 对照逻辑流量查写放大。

SCALAR：9 条编码原则（结构体禁数组下标、Hot Loop 零分支三段式、局部变量、贴近使用点、禁多级解引用、>64B 跨 cacheline、constexpr 承载常量、热循环不构造对象）。

4.4 空泡分析（npusim trace，7 大类/27 子类）
四档过滤：gap<1ps=NORMAL / 1–30ps=STRUCTURAL（drain/barrier/icache）/ 30–500ps=SCALAR·DATA（覆盖率>30% 判 busy）/ >500ps=SYNC·冷启动（>50%）。典型：D_MTE2_WAIT（WAIT_FLAG 明确等 MTE2→双缓冲）、CV_HANDOFF（FIXPIPE 覆盖>30%→加 workspace 份数）、X_TILING_IMBALANCE、周期性模式（各 tile 空泡对齐=系统性可全局消除）。每修一项 kernel_total_clocks 必须下降，没降=诊断错了，回退；优化不叠加时回滚冲突项从干净基底重推（“可回退的独立 revision”管理）。

五、正确性守护：性能工程的结构性嵌入（这是本仓最独特的设计）
冻结基线：性能优化作为独立子图（cannbot 的 perf-optimize.yaml 模板 + perf-coordinator 角色），功能全集来自冻结原用例，禁止动 Golden/阈值；外层 verifier 对最终版本复跑原有全量用例（不只测性能）。
每轮改动过 sync_audit.py（14 条 SYNC 条例，零依赖）：性能改动（去 PipeBarrier/改双缓冲/多核化）正是 SYNC-01/02/03/10/12/14 红线高发区。关键认知：SetFlag≠等前序完成（释放 buffer 复用前须 PipeBarrier）；AtomicAdd 同流水语义不保序（splitK 首份覆盖必须在累加前 → PipeBarrier<PIPE_FIX>）；flag id 与 buffer id 必须同一 ring index；HardEvent::PIPE_ 出现即必错（PipeBarrier 用 PIPE_*、SetFlag 用 HardEvent 方向，31 种合法方向表）。LLM 禁止否决脚本候选（否决漏报不可见不可恢复，实测 LLM 4 次否决全错）——修正策略优先级：333 个真实 PR 案例 > 场景规则 > 同族风格。
精度按 dtype 混合容差表门禁：FP16 rtol/atol=2⁻⁹、BF16=2⁻⁶、FP32=2⁻¹⁰/2⁻¹⁶、FP8-E4M3=2⁻²/2⁻⁴，matched_ratio≥0.99 且 max_abs_error 双卡；优化中降精度每步重验；A5 subnormal 裁剪（Exp/Ln/Sqrt/Div 在 subnormal 丢精度，eps 必须做 dtype 可表示性检查）。
代码检视：KERNEL-10（SetFlag/WaitFlag 四原则）、KERNEL-11（禁 PIPE_ALL 于热循环）把性能友好同步写法固化成条款；RED/TOPK 无条件触发。
六、收敛判据与迭代纪律
每轮：诊断假设 → 单变量修改 → 精度强制重验 → 同身份协议 A/B 计时 → diff 两轮 summary → 回到成本模型看 headroom。
停手条件（verdict 二选一即收敛）：MBU≥90%（减字节是唯一杠杆）/ MFU≥70%（减 FLOP 是唯一杠杆）/ 实测≈CP4 线 / PIPELINE-TRAP。
全仓通用三条纪律：evidence-based（自声明不算 PASS）、失败只否决准确组合（防过度泛化）、单变量归因+失败立即回滚。
七、量化收益速查（全部来自仓库实测记录）
优化	收益
开满核（Matmul 4→20 核）	4.75×
多轴交错归约连续化（burst 病态时）	8.29×（burst 不病态反慢 28%~10×——mte2_ratio≈1.0 是假信号）
向量化二分搜索替代直方图（TopK）	−46%，端到端 23.4→13.2ms（1.79× vs torch.topk）
Catlass 消除整块 C 的 HBM 往返（多级轮转 workspace+AsyncWithCallback）	L2 命中 96–99%，matmul_gelu/swiglu 全部反超 torch
双缓冲（预取循环重构后）	MTE2/VEC overlap 0%→80–90%，吞吐 +20–50%
GatherMask 向量化尾块	4–8×；向量化 Gather/Scatter 5–20×；UB 转置 4–8×
512B vs 32B 对齐（910B）	带宽 +30%
state_resident（online softmax 状态常驻+pingpong）	cycle<0.9 验收线，典型 +15–25%
Counter 模式 / 低延迟归约 / Zone Reuse	Scalar −30–50% / 延迟 −20–40% / UB −30–60%
尾块动态 costLimit	非整除场景 +10–30%
GroupedMatmul 组合拳（AIC:AIV=1:2→workspace 2→4 份→DB）	218.1→128.1µs（41.3%→2.8%）
八、能力边界与已知缺口
理论引擎仅 950 纯 Vector RegBase（不支持 Cube/混合）；cannsim 仅 950 单卡 AI Core；npu-check(memcheck/synccheck) 仅 950 且不支持 PyTorch 场景。
TileLang Developer/Expert+pass_configs 指南仅 910 分支落地，950 显式缺席；Catlass 950 侧依赖 EXAMPLE_ASCEND950 样例清单非成文指南；Blaze 默认只提供 SWAT tiling（普通+MX 两类）。
msprof 与 msprof op 数据不得混用；PROF_GROUP_* 不能直接喂可视化子技能；msprof 聚合无流水气泡数据（气泡列标“不适用”）。
模板纪律：查到 .template 拷贝使用+最小适配，禁止重写、禁止降级高层 API；理论引擎标定常量禁止修改（只动白名单旋钮并记 reason）。
一句话总结
这个仓库的真正价值不是“教你怎么写 Ascend C”，而是把昇腾算子极限优化拆成了一条证据驱动的流水线：npu-arch 给分母、tiling-design 给切分公式、api-best-practices 给硬边界、theoretical-estimation 给 CP4 目标线；ops-profiling 的 10×warmup→target 中位数协议给可信的尺子，Bound 优先级表+27 子类空泡分类给瓶颈坐标，performance-best-practices 按算子族给经过实测标定门槛的弹药；sync-audit 的 14 条条例和混合容差表保证每一步优化不偷走正确性；cannbot 的 executor/verifier 分离编排把这一切固定成流程。六个阶段全部跑满、gap 收敛到 MBU≥90% 或 MFU≥70%，就是这套体系可复现到达的物理极限。

