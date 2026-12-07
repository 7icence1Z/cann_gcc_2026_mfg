# sync_82 · 82 号文档（CANN 官方案例 matmul 系四案例：34-matmul / 35-matmul-reduce-scatter / 57-sgl-softfp8-matmul / 56-sgl-softfp8-grouped-matmul）手册增补

> 来源：82_CANN案例_matmul系四案例逐行.md（官方开源 MatMulV3 全实现 + MC2 通算融合 + Catlass soft-FP8 单/分组矩阵乘，独立实现 4 案例约 73,400 行，逐行精读 ~11,600 行 + 结构扫描 ~10,800 行）。本文仅为增补提案，未改 playbook 原文件。每条格式：条目 | 出处行号 | 一句话。

## R2 死亡名单新增

- R2-S82-1 | 34-matmul det kernel:1337-1341 + multi_core:68-72 + 35 nd_to_nz:48-52 | CrossCore 语义点上**未参与计算的空核也必须 SetFlag/WaitFlag 对**——核号超限 AIC 退出前仍要 `CrossCoreSetFlag<0x2,PIPE_FIX>(AIC_SYNC_AIV_FLAG)`，闲置 AIV 也要补 flag(3)；任何核缺席 set/wait 挂死全组，小 shape 常不触发。
- R2-S82-2 | 57 catlass cross_core_sync.hpp:18-23,96-116 | 单个 CrossCore flag **连续 set ~15 次而无反向 wait 即系统冻结**（官方注释原文"leading to a system freeze"）——单向多次 set 必须用 CrossCoreFlagWithReverse（每 MAX_REVERSE_DEPTH=15 次强制一次反向 wait）或改双向握手。
- R2-S82-3 | 35 mc2_matmul_compute.h:130-132 | 每次 `GetTensorC` 后官方都补 `SetFlag/WaitFlag<HardEvent::FIX_M>`（注释"增加M等FIX同步"）——高阶 API 的"完成"是指令下发完成不是 FIX 落盘完成，随后任何 GM 读（HCCL/他核）必须加 FIX_M 屏障；18 号迁移时漏此条读半张矩阵。
- R2-S82-4 | 57 catlass arch/resource.hpp:33-38 | 手动事件流的 Resource 构造里先 `pipe.Destroy()`——TPipe 初始化会插内建同步与手动 SetFlag/WaitFlag 冲突；"用 TPipe 的 Buffer 但不用它的队列语义"必须 Destroy，否则事件时序错乱。
- R2-S82-5 | 34 sc_splitk_kernel.h:87-89 vs 111 + base_kernel:132-138 | 同族 kernel 的 Init 早退判定位置不一致（SetAtomicNone 前后各异）且 AIV 判 `GetCurrentBlockIdx`(已除 TaskRation)、AIC 判 `GetBlockIdx`——改早退顺序或换判定函数都会漏核，超限核漏退会污染 shared workspace。
- R2-S82-6 | 57 cast_fp8_to_bf16_with_scale.hpp:372,384-397 | Dequant 的 And/Or 按 mask=128 repeat 执行且 num 必须 `((num+127)/128)*128` 取整——尾块不取整则 And/Or 漏算最后一段（UB 残留上轮值）；且解码自带 1/128 系数，scale 乘法必须配 k256=256.0f（:235）补偿，改 scale 语义不动 k256 全错。

## R4 案例库新增（编号硬分配 K505-K512，共 8 条）

- K505 | 34 mat_mul_base_kernel.h:140-143 + base_block.h:192-203,206-264 | 【多核负载三件套】nTile 蛇形反向遍历（reverse=!reverse）+ 互质错位分核（nIdx 步进用 lcm(mCntUse,nCntUse)）+ 尾块轮转起点（blockIdxStart=index*preCoreNum%usedCoreNum，跨 tile 用 blockIdxEnd 续接）——零 barrier 摊平长尾，我方多核调度直接叠加。
- K506 | 34 det:497-515 | 【编译期冻结 tiling】constexpr MatmulConfig + GetMatmulApiTiling<…> 生成 MatmulApiStaticTiling 作为 MatmulImpl 模板参数（另有 NBuffer33MatmulPolicy 同款）——固定 shape 赛题把 tiling 从运行时结构变模板常量，省 host-kernel 传递与解析。
- K507 | 34 det:449-669,1302-1341 + sc_splitk:183-223 | 【splitK AIC/AIV 双缓冲协议】AIC 写 fp32 partial 到每核双槽 workspace（blockIdx*singleSize*2*4B），AIV 2:1 归约 cast；NotifyEvent<PIPE_FIX>/WaitFlagDevLocal 握手 + `outIndex>1 才等`（前两轮灌流水）+ bias 仅首 k 段 SetBias 其余 ClearBias + IterateAll(c, atomicAddFlag)。
- K508 | 35 full_mesh:59-98,100-130,240-252 + tiling:632-666 | 【MC2 通算融合骨架】Hccl<HCCL_SERVER_TYPE_AICPU> Init→Prepare（一次性注册 ReduceScatter handle，tailCnt 另注册）→per-tile {Compute→全 AIC CrossCore barrier(EVENT_ID_6)→Commit}→结尾批量 Wait→Finalize；workspace=数据段+16MB 通信段，B 矩阵全量不偏移（compute.h:59 注释）。
- K509 | 57 block_mmad_pingpong_with_prologue_fp8_w8a16.hpp:108-119,248-258,384-394,413-420 | 【STAGES=2 全双工握手 + unitFlag 三态】每 stage 一对 flagCopyXFinish/flagPrologueXFinish（AIC 等 prologue 完才搬 L1、搬完放行 AIV 覆写）；unitFlag 0b10/0b11 按 k/m/n 末块组合编码，FIX 写回由 copyL0CToGm(…,0b11) 触发——省显式 M_FIX/FIX_M 一对。
- K510 | 57 cast_fp8_to_bf16_with_scale.hpp:349-399,235-266 + mm_wfp8a16:140-229 | 【soft-fp8 全套】uint8 存 fp8 bit + (128,128) fp32 scale 表；AIV 反量化八连（Cast→Adds+1024→ShiftLeft 7→And 0x4000/0x3FFF→ShiftLeft 1→Or）纯整数流水构造 half 位域；fp32 Muls 按 group 边界 chunk≤64 乘 scale×256；bf16 写 per-AIC workspace 槽，AIC 从槽搬 L1 做 mmad——无 fp8 硬件跑 FP8 量化模型（PR-268 实测 Qwen3-MoE/DeepSeekR1）。
- K511 | 56 gmm_wfp8a16.hpp:167,208,245-247 | 【分组核轮转续接】startCoreIdx=(startCoreIdx+coreLoops)%coreNum——上一组收尾的核正好下一组从头开始，组边界零空转；组 M≤1 tile 时 gmPrologueB.SetL2CacheHint(DISABLE)（weight 只读一次不污染 L2）；g_opSystemRunCfg{L2_OFFSET} 全局系统配置。
- K512 | 34 cvp_base_kernel:215,317,36-82 + l1_full_load:109-132,150-151 | 【Matmul 回调进阶 + L1 常驻】SetUserDefInfo(tiling 指针) 让回调反查 tiling + SetSelfDefineData((tile<<32)|pingpong) 64bit 携带运行期状态 + CopyA/CopyB 回调内 CrossCore 握手；MatmulType<TPosition::TSCM> 把 A/B 常驻 L1，回调 ctx.isFirst 一次性装载（Nd2Nz/连续/NZ 三路）。

## R5 触发器新增（三段式引导）

- R5-S82-1 | 触发词"多核卡死/某核永远等不到 flag/空转核数不对" ⇒ 查空核是否补 flag 对（R2-S82-1），以及单向 flag 是否连续 set 超 15 次无反向 wait（R2-S82-2 → K509 双向握手 / CrossCoreFlagWithReverse）。
- R2 触发词补挂 | 触发词"高阶 Matmul 结果读到一半/HCCL 读到旧数据" ⇒ 查 GetTensorC 后有无 FIX_M 屏障（R2-S82-3）；"手动事件时序莫名错乱" ⇒ 查 Resource 构造有无 pipe.Destroy()（R2-S82-4）。
- R5-S82-2 | 触发词"splitK 结果 bias 偏大/累加次数不对" ⇒ 查 bias 是否仅首 k 段 SetBias 其余 ClearBias + IterateAll 第二参 atomicAdd（K507）；"反量化尾块结果错/数值整体差一系数" ⇒ 查 num 128 取整（R2-S82-6）与 k256 配对。
- R5-S82-3 | 触发词"分组算子组边界核空转/小组性能差" ⇒ 查核轮转续接（K511）与小组关 L2；"fp8 模型在 910B 上想跑" ⇒ 迁移 K510 soft-fp8 全套（注意 K 大时 GM 往返开销）。

## R11 分诊表新增（四段分诊）

- R11-S82-1 | 症状"CrossCore 挂死/单 flag 卡全组" | → R2-S82-1 + R2-S82-2：空核补 flag + 15 次反转护栏（cross_core_sync.hpp:18-116 定案流程）。
- R11-S82-2 | 症状"官方 Matmul 输出被下一级读到旧值/splitK 累加错" | → R2-S82-3 + K507：FIX_M 屏障 + bias/ClearBias/atomicAdd 协议（mc2_matmul_compute.h:130-132 + det:641-642）。
- R11-S82-3 | 症状"要在无 fp8 硬件上跑 FP8 权重/反量化精度或性能不对" | → K510 + R2-S82-6：uint8+scale 表 + 位运算八连 + k256 补偿 + per-AIC workspace 槽（cast_fp8_to_bf16_with_scale.hpp 全文）。
- R11-S82-4 | 症状"多核负载不均/分组边界空转/长尾 tile 拖慢" | → K505 + K511：蛇形遍历 + 互质错位 + 尾块轮转 + 组间核续接（base_kernel.h:140-143 + base_block.h:192-264 + gmm_wfp8a16.hpp:167-208）。
