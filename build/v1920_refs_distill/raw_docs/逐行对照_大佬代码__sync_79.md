# sync_79 · 79 号文档（CANN 官方案例库 FA 两案例：26 反向 grad + 27 正向 score）手册增补

> 来源：79_CANN案例_flashattention两案例逐行.md（官方最优实现，27 入口/主 kernel/common/pse 全文逐行 + 26 入口全文/sameAB 关键段/sfmg 全文，实际逐行约 8,300 行，覆盖比例约 14%，核心文件 27 侧 100%、26 侧入口 100%+sameAB 关键函数约 40%，未读部分已在文档末节如实声明）。本文仅为增补提案，未改 playbook 原文件。每条格式：条目 | 出处行号 | 一句话。

## R2 死亡名单新增

- R2-S79-1 | 27 host tiling_general.cpp:1829-1834（注释原文 "drop mask bug workaround"） | 官方 dropmask 库函数在 s2BasicBlock≤32 或尾块≤32 时有已知 bug，官方不修库、靠 tiling 侧跳过候选规避——复用官方 dropmask.h 必须继承这条规避，否则静默错值。
- R2-S79-2 | 27 kernel s1s2_bn2gs1.h:1930 vs :1949 | softmax 的 sum 按 multiCoreInnerIdxMod2 双缓冲、exp 按 taskIdMod2 双缓冲，两套取模对象不同（sum 生命周期跨 1 拍、exp 只活 1 拍）——统一用 taskIdMod2 会踩多核累加数据竞争，且是静默错。
- R2-S79-3 | 27 kernel s1s2_bn2gs1.h:1797-1803 | DataCopyPad 的 rightPadding 跨 32B 块时必须 rightPadding-=blockSize 且 dstStride=1（官方拆分写法）——直接设大 padding 会按 UB 32B 块语义静默写飞。
- R2-S79-4 | 27 kernel s1s2_bn2gs1.h:2425-2440（注释"dataCopyParams.dstStride 类型定义 uint16_t"） | DataCopyParams.dstStride 上限 65535，BSH 大 n2*g 场景输出跨行 stride 会溢出——必须配逐行 DataCopyPad 退化循环兜底。
- R2-S79-5 | 26 sameAB sab.h:2076-2079(27 host)+446-448(26) | 跨核同步标志必须按流水缓冲深度留槽（官方 3 槽×3 组：SYNC_C1_V1/V1_C2/C2_V1={1,2,3}/{4,5,6}/{7,8,9}）——单标志+taskId%2 在三缓冲深度下死锁或错序。
- R2-S79-6 | 26 sameAB sab.h:664-675 | dropout bitMode 依赖 s2%8==0，TND 时须逐 batch 校验 seqS2Len%8，任一 batch 不齐即全算子退 boolMode（GM 预展开，带宽×8）——反向特有约束，漏校验静默走慢路径。
- R2-S79-7 | 27 kernel s1s2_bn2gs1.h:1881-1911 + s749-754 | softmax 全 -inf 无效行必须配 AdjustSoftMaxRes 修正（sum→positiveFloat），且 BAND 整行无效时官方兜底"至少算一个基本块"——跳块与 max/sum 修正缺一不可，只跳块必产 NaN。
- R2-S79-8 | 26 sameAB sab.h:1416-1420 | MLA 场景 d≠value_d 时 dy·Vᵀ 的 offset/stride 四个量（aTensorOffsetCv/bTensorOffsetCv/s1Stride/s2Stride）都要按 value_d 重标定（offset/d*value_d）——漏一个 stride 即越界读。

## R4 案例库新增（编号硬分配 K481-K488，最多 8 条）

- K481 | 27 kernel s1s2_bn2gs1.h:785-968 + :905/:823-828 | 【三缓冲流水状态机+尾刷两拍】extraInfo[3]+taskId%3，同一循环体固定四件事序（发 bmm1(本拍)/处理 vec1(2拍前)/发 bmm2(2拍前)/处理 vec2(1拍前)），循环 limit+=2 空转两拍排空尾巴——"matmul→softmax→matmul"链算子的流水标准件，缓冲深度与尾刷量配套不可拆。
- K482 | 27 kernel s1s2_bn2gs1.h:1591-1598 + common.h:207-228 | 【压缩 mask delta 一行映射】atten_mask 只存 2048×2048 三角+矩形，核内 delta=s1Offset-s2Offset 直接定位（delta<=0 取 Min(-delta,s1Base)，else Min(delta,s2Base)*maskS2），BAND 的 attenMaskOffsetPre 存成员供第二次 mask 复用——O(S²) 存储→O(1) 计算的标准件。
- K483 | 27 kernel s1s2_bn2gs1.h:1679-1730 + :1881-1911 | 【块级 mask 跳算三分法】delta 判定整块全 mask/全不 mask → NO_NEED_COMPUTE_MODE 连 mask 搬入都省；PREFIX 用 intersectionX 三分边界块——causal 上三角近半块可跳，必须配套无效行 max/sum 修正（R2-S79-7）。
- K484 | pse.h:322-365 + :466-487 | 【alibi 核内生成】1024 行压缩 alibi 只存一行基序列，Init 期 CreateVecIndex 生成 [-0..-1023] 写每核 workspace（一次生成全算子复用），任务期 Adds(posShift)→Abs→Muls(-slope)→(Sqrt) 四条指令拼任意 (s1,s2) 块——O(S²) pse 带宽压成 O(S) 存储，位置编码类算子通用。
- K485 | 26 sameAB sab.h:604-611 + :4251-4252 + :3186-3291 | 【AIC_1_2 跨核流水完整范式】AIV: cCubeBlockIdx=idx/2, cSubIdx=idx%2；AIC: cBlockIdx=cubeIdx*2，Cube 输出由名下两 Vector 核 halfLoop 对半分；三组 CrossCore 标志×3 槽 taskId%2 轮换 + ProcessFirstMM 先喂第一块消除冷启动——以 Cube 为主核的 CV 流水可直接抄。
- K486 | 26 sameAB sab.h:1586-1594 + :1664-1687 | 【d 维分段 L0C 累加】D=192 超 L0C 单次能力时 d 按 d/2 分段、mm1.template Iterate<false>(atomicAddFlag=段序!=0) 同一块 L0C 内原子累加，rope 版再加第三发 IterateAll(…,true) 累加进同一 workspace——D>128 矩阵乘链省 GM 往返的标准件。
- K487 | 27 host tiling_general.cpp:1814-1905 | 【host 闭式基本块求解】ub/dtype/(16*X+D*Y+(expNum+2)*alignUnit) 一步出 s1 上界、反解 s2 上界，嵌套环内只做一次贪心择优（s2 相同取更大 s1，s2 变小即 break）——tiling 求解从枚举改闭式+贪心的模板，快且可解释。
- K488 | 27 kernel s1s2_bn2gs1.h:1465-1471 + 26 sab.h:733-740 | 【UB/workspace 复用两式】可选输入 buffer（pseTBuf/maskTBufPong）在未启用时借给 fp32→fp16 Cast 当临时；反向 workspace 里 drop 区与 mm2 区、mul 区与 mm1 区直接同地址别名（不同阶段不同解释）——UB 紧张时省 16-32K 与 workspace 减半的标准手法。

## R5 触发器新增（三段式引导）

- R5-S79-1 | 触发词"softmax 输出 NaN / 全无效行错值"或"mask 跳块后精度挂" ⇒ 查无效行修正（R2-S79-7）：跳块必须配 AdjustSoftMaxRes（sum→positiveFloat、max 比对校正），BAND 整行无效兜底至少一个基本块。
- R2→R5 联动 | 触发词"dropout 结果错 / dropout 慢 8 倍" ⇒ 查 bitMode 前置校验（R2-S79-6）：s2%8==0 才走 bit 模式，TND 逐 batch 校验 seqS2Len%8；同时确认 tiling 侧继承了 dropmask≤32 规避（R2-S79-1）。
- R5-S79-2 | 触发词"跨核流水死锁 / 标志错序 / 尾部任务没人算" ⇒ 查同步槽位与尾刷（R2-S79-5 + K481）：标志槽数=流水缓冲深度（三缓冲 3 槽），循环 limit+=2 排空 in-flight；漏尾刷表现为最后一个块只发不收。

## R11 分诊表新增（四段分诊）

- R11-S79-1 | 症状"多核下 softmax/累加结果偶发错值且复现概率低" | → R2-S79-2 + K485：sum/exp 双缓冲下标分开（multiCore vs taskId），跨核标志按缓冲深度留槽轮换。
- R11-S79-2 | 症状"DataCopy 后 UB 尾部数据错乱 / 大 stride 输出写丢行" | → R2-S79-3 + R2-S79-4：pad 跨 32B 块拆分写法 + dstStride>65535 逐行退化循环，封装内加 assert+fallback。
- R11-S79-3 | 症状"pse/位置编码 GM 带宽成为瓶颈 / S² 量级辅助矩阵存不下" | → K484 + K482：alibi 核内生成（一行基序列+四条向量指令）+ 压缩 mask delta 映射，两招合计把 O(S²) 辅助存储压到 O(S)。
- R11-S79-4 | 症状"D>128 的 matmul 链性能差 / 反向算子 workspace 爆" | → K486 + K488 + 26:s1416-1420：d 维分段 L0C 原子累加 + workspace 地址别名复用 + d≠value_d stride 重标定（specify_for_v 四量公式）。

## 与既有条目的关系

- K481/K485 与 K465（冷启动）、K467（DMA 描述符）互补：K465/K467 管单核指令足迹，K481/K485 管多核流水结构，同一算子优化按"先 K485 定核间结构、再 K465 收单核足迹"顺序应用。
- R2-S79-7 与 76 号 R2-S76-8（unique 排序截断）同属"哨兵/无效值污染下游"类，分诊时可互查。
