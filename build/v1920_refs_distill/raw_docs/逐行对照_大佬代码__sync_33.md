# sync_33 · 33 号文档（snnu 我方 v154 swiglu）手册增补

> 来源：33_snnu_我方v154_逐行.md（snnu swi_glu.cpp v154，2143 行）。本文仅为增补提案，未改 playbook 原文件。每条格式：条目 | 出处行号 | 一句话。

## R2 死亡名单新增

- R2-S33-1 | snnu L31-35/L767-801 | SyncDiffPipe<HardEvent::MTE2_V> 非队列形态判死复判：SetFlag/WaitFlag 未等住 MTE2 排空 ⇒ Cast 读垃圾 ⇒ T6 WA 100%（7.35μs），头号嫌疑 FetchEventID 与 outQueueY_ 队列内部事件冲突——队列路径同步只能靠 DeQue，非队列只能 PIPE_ALL。
- R2-S33-2 | snnu L171-179/L181 | AscendC::Matmul 高阶库在评测 CANN 9.0.0 编译期判死（14 errors：TCubeTiling 缺 enableABShare/enableMixDualMaster/cubeObj、DataCopyPad 无三参重载、CubeFormat/CFG_MDL 不在 AscendC 命名空间）——MIX 路线 v142 三轮探针未破案后 v143 整体退役，本地 2239 行 MIX 内容不应合回。
- R2-S33-3 | snnu L1492-1494 | 批量门控微雕反例：同一优化（v153.2）T7 微赚（16.32 vs 16.90）T8 反亏（39.89 vs 34.00，本地指令账无法解释疑 UB bank/慢路径）——微雕必须按点分派验证，禁全局一刀切。

## R4 案例库新增（编号硬分配 K121-K128，最多 8 条）

- K121 | snnu L281-294 | 【形状定案】路径开关绑死离线双指纹 (M,d) ⇒ 线上真实形状 (256,13)/(354,33)/(4096,256) 永不命中，T8 48.6μs/T9 9.1ms 全是通用路径成绩；改 d 家族单判定后直达路径线上复活——评测形状≠线上形状，指纹判定必须盲雷达定案后改家族制。
- K122 | snnu L1379-1387 | 【对齐双红线】长度非对齐无恙（GateAndStore n=13 线上多年 Pass）但 V 指令操作数地址 r≥1/j≥1 首次非对齐即 507035 Runtime Error——"长度可不对齐、步进地址必须 32B 对齐"是两条独立红线。
- K123 | snnu L1411-1414 | 【行距≥行宽】逐行 DMA 落盘 xraw 行距写死 16 half < 行宽 33 ⇒ 写入互相覆盖 ⇒ T8 WA 52.62%；T7 (13<16) 恰好无恙 ⇒ 单根因解释 T7 Pass/T8 WA 不对称；修复=UpAlign16(dL) 同时满足 32B 对齐与 ≥行宽双约束。
- K124 | snnu L1448-1449 | 【重构丢缓冲生产者】v153 重写函数体弄丢偏置自加载块 ⇒ b1v/b2v 读 UB 垃圾 ⇒ T7/T8 WA 91~96%；重构后必须逐缓冲核对引用清单（每条缓冲都要有生产者）。
- K125 | snnu L1428-1446 | 【WAR 槽轮换】Mul 写 pb→WRS 读 pb→下列 Mul 被迫串行的同槽 WAR 链是 T7 11.3μs/T8 32.8μs 主墙；pb 拆 4 槽 (j&3) 轮换 + W1/W2 拆双循环让两流并行——用 +6KB 缓冲换并行度。
- K126 | snnu L1986-1996 | 【MTE2 dstStride=32B】想用 2D DataCopyPad 补垫 26B/66B 非对齐行宽实测不可行（dstStride 单位是 32B 块不是元素）⇒ 只能逐行 blockCount=1 连发；DESIGN.md §8 红线。
- K127 | snnu L61-63 | 【WRS srcRepStride=行距/8】写成 T8_PW/4=48 时 WRS 按 2 倍行距读 pb ⇒ T8(rb≥2) 必 WA；WholeReduceSum 的 repStride 单位是"块"(8 float)，真机实证规律 行距128→16 / 192→24 / 64→8。
- K128 | snnu L1470-1479 | 【借槽批量化零 UB 增量】批量门控 tA 借 pb 槽 3（主循环已结束槽全空闲）、y16 用 outQueueY_（rb×32 half=512B < CHUNK 2KB）——批量化前先盘点已结束阶段的槽复用，UB 增量可为 0。

## R5 触发器新增

- R5-S33-1 | snnu L283-284 | 触发词"指纹/规格判定永不命中/线上成绩全走通用路径" ⇒ 查路径开关是否绑死离线 (M,d) 双指纹，改 d 家族判定（K121）。
- R5-S33-2 | snnu L1411-1413 | 触发词"逐行 DMA 后 WA/某点 Pass 某点 WA 不对称" ⇒ 查逐行落盘行距是否 < 行宽（K123）。
- R5-S33-3 | snnu L1448-1449 | 触发词"重构后大面积 WA 91%+" ⇒ 逐缓冲核对生产者是否在重构中丢失（K124）。
- R5-S33-4 | snnu L1986-1988 | 触发词"2D DataCopyPad 非对齐行宽/补垫" ⇒ 先查 MTE2 dstStride 32B 粒度红线，改逐行连发（K126）。
- R5-S33-5 | snnu L1492-1494 | 触发词"同一优化两点方向相反/微雕反亏" ⇒ 按点分派两版并存，勿全局回滚（R2-S33-3）。

## R11 分诊表新增

- R11-S33-1 | 症状"线上耗时≈通用路径账" | → K121 形状指纹失活（snnu L281-294 定案流程）。
- R11-S33-2 | 症状"Runtime Error 507035 仅在 r≥1/j≥1" | → K122 地址对齐红线（snnu L1379-1387），与长度无关。
- R11-S33-3 | 症状"逐行搬运路径 WA 且小 d 点 Pass 大 d 点 WA" | → K123 行距<行宽覆盖（snnu L1411-1414）。
- R11-S33-4 | 症状"ReduceSum/WRS 读乘积缓冲越读越错/串行墙" | → K127 WRS repStride 单位块、行距/8（snnu L61-63）+ K125 WAR 槽轮换。
- R11-S33-5 | 症状"MIX/混合核 SyncAll 挂死或 Block Dim 不符" | → R2-S33-2 MIX 判死结论：评测 CANN 下高阶 Matmul 库与 MIX 启动器均不可用，回纯向量（snnu L171-181）。
