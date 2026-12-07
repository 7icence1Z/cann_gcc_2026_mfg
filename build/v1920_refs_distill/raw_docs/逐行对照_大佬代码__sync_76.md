# sync_76 · 76 号文档（官方赛季剩余族 A：safetybelt×6 + FusedKeypoint×3 + unique_v3 + transducer）手册增补

> 来源：76_官方赛季剩余族A对照注释.md（preliminary safetybelt 6 份 10,256 行 + final FusedDisconnectorKeypointSoftArgmax 3 份 9,420 行 + 官方开源库 unique_v3 2,355 行 / optimized_transducer 1,680 行）。本文仅为增补提案，未改 playbook 原文件。每条格式：条目 | 出处行号 | 一句话。

## R2 死亡名单新增

- R2-S76-1 | sb/GDUT op_kernel:114-117（真机验证） | vgather/vreducev2 系列的 srcOffset 单位是**字节**不是元素：传元素下标 4i+1 抽出的值逐位等于 src[i]（(4i+1)/4==i），表现为"恰好一半结果错"——列抽取下标必须乘 sizeof(元素)。
- R2-S76-2 | sb/GDUT op_host:286-310 + ecjtu host:167-169 | aclnn 生成层 dtype 校验是**整组列匹配**：6 张量（含输出）必须同时命中 OpDef 同一列，错一列 161002 且 kernel 不下发（fp32 全 Pass、fp16 首例挂的唯一变量是组合未声明）——输出 dtype 必须按官方模板列放行 fp16，写回宽度由运行期 desc 决定。
- R2-S76-3 | sb/GDUT 设计点 2（op_kernel:72-77） | kernel 沿用 host 预算的 rowsPerCore，平台裁剪 blockDim 后被裁核负责的行**永远不会被写**（实测 B=4096 时 2032/4096 行未写）——行划分必须按运行期 GetBlockNum() 自洽重算。
- R2-S76-4 | sb/GDUT op_kernel:488-491 | REGISTER_TILING_DEFAULT 是编译期"活的"注册指令：挂在从未实例化的类里也生效，删那个类 14 例全 ERROR——删类前先搜注册宏。
- R2-S76-5 | fk/qunzhongjia op_kernel:649-690 | 跨核 GM 握手必须写数据→DataCacheCleanAndInvalid(CACHELINE_OUT)→写 ready 标志→再刷，读侧同样先刷再读——NPU GM 写在 L2，不刷对端读不到（volatile 也救不了）。
- R2-S76-6 | transducer op_kernel:352-356 | **【与 R2-S77-1（k78 批次 B）重复，两处独立读出同一发现，合并去重保留一份即可】** GetTargetLabel 的 `return GetValue(...); Sync<MTE2_S>();` **Sync 在 return 之后永不执行**，调用处也无补偿——死代码同步不可当真，抄标量读段要自补事件。
- R2-S76-7 | unique_v3 unique_v3.h:568-577 | flagSorted 取负排序后 padding 的 -INF 全变 +INF，写回必须按 validLen 截断——否则 +INF 哨兵污染后续 tile 的排序与去重。
- R2-S76-8 | unique_v3 unique_v3.h:398-434 | MrgSort 配 ifExhaustedSuspension=true 时输出在队列耗尽处提前截断，**GetMrgSortResult 的消耗数≠请求数**——游标必须按消耗数推进并压缩空队列，按请求数推进即错位。

## R4 案例库新增（编号硬分配 K465-K472，最多 8 条）

- K465 | sb/GDUT op_kernel:63-69 + ecjtu op_kernel:23-49 | 【冷启动由指令足迹决定】判题环境每 dtype 组前 1~2 用例为冷启动，实测 aiv_scalar_wait_ib 1.8µs/总 1.85µs；GET_TILING_DATA_WITH_STRUCT 内建 prologue 实测 ~3.0µs 落 aiv_scalar（单次 GM 标量读 0.48µs）——小算子优化主线是减 InitBuffer 次数/同步事件/指令数，并把 tiling 改为一次 DataCopyPad 32B 进 UB 手工解包。
- K466 | sb/GDUT op_host:159-176 | 【bd=5 平台级慢路径】bd<=4 每例首帧 +1.2~2.5µs 尖峰、bd=5 线上-本地恒 +1.39~1.69µs 且与 shape/冷启动无关——扫参结论要按"配置"分组看差值而非均值；本例最终 blockDim 恒取 8（两次线上评测标定）。
- K467 | sb/GDUT op_kernel:51-55 | 【DMA 描述符数量是致命变量】DataCopyPad 每块 34~60ns 固定开销，B=4096 每核 86 行×3 列=258 块 → aiv_mte2 15.8µs（总 21.4µs）——逐元素多块拷贝是反模式，列变换只能在 UB 内用向量指令（Gather/vcpadd/vreducev2）做，描述符必须 O(1)。
- K468 | fk/xdInternet op_host:93-105 + op_kernel common.h:196-205 | 【温度三档预缩放】tau<2^-90 走 mode1（预乘 2^126 防 exp 上溢）、tau>2^90 走 mode2（预乘 2^-64 防 diff*invTau 塌缩）、中间 mode0；exp 下限统一 -104 截断——任意 softmax/softargmax 类算子的温度鲁棒性标准件。
- K469 | fk/gcw op_kernel kpt_p5.h:22-60 | 【输出缓冲当核间 scratch】(E,U,V) 浮点位截断打包进 64bit（借 float 指数+高尾位）直接写 keypoints GM，配 CrossCoreSetFlag 链（S≤6）或 SetAtomicMax/Add DMA 原子（S>6，同一条 DataCopy 切原子属性）——省独立 workspace；约束：编码域 Σu/Σv 归一坐标 ≤127。
- K470 | unique_v3 op_kernel unique_v3.h:369-434 | 【GM 流式多路归并框架】每轮各队列取 min(restLen, BUFFER_LEN[que])（2/3/4 路=4095/2730/2048，65535B DataCopyPad 上限推导），MrgSort 后 GetMrgSortResult 拿真实消耗推进游标，空队列压缩、单队列尾巴 GM2GM 直搬——任何多路有序流合并（排序/归并类算子）可直接套用。
- K471 | unique_v3 op_kernel inverse.h:9-55 + unique.h:23-27 | 【GatherMask 当移位器/前缀和】左移 mask 0xFFFFFFFE（首元素清最低位）实现 elem[i+1] 读取；Hillis-Steele 并行前缀和 offset=1,2,4 前三轮因 32B 对齐用 GatherMask 右移对齐、offset≥8 直接 Add(offset 交叉)——数组移位与扫描的向量原语配方。
- K472 | sb/JLU op_host:105-110 + op_kernel dispatch.h:100-103 | 【常量属性特化 TilingKey】batchKey+16384 编码 ratio==0.8、8224 编码 B32&&ratio==1，kernel 侧 RATIO_KIND 烧成编译期常量省标量读；前提"必须真实命中"且 host 分支表/tiling_key DECL/dispatch 三处同步——attr 字面值特化的完整闭环模板。

## R5 触发器新增（三段式引导）

- R5-S76-1 | 触发词"一半结果错/抽列错位"或"vgather 抽出来的值对不上" ⇒ 查 srcOffset 单位（R2-S76-1），列抽取下标统一乘元素宽度；同类"恰好一半错"还包括 fp16 先抽后转的 pattern 配置错。
- R5-S76-2 | 触发词"fp16 用例直接 161002 / GetWorkspaceSize 失败 / kernel 不下发" ⇒ 查 OpDef dtype 列组（R2-S76-2）：官方模板 fp16 列输出是 fp16，必须整组放行；修复后写回宽度走运行期 desc（outIsF32 模式）。
- R5-S76-3 | 触发词"被裁核后部分行未写 / 多核结果缺尾段" ⇒ 查行划分是否依赖 host blockDim（R2-S76-3），改 GetBlockNum() 自洽划分 + 空闲核早退不写 GM。

## R11 分诊表新增（四段分诊）

- R11-S76-1 | 症状"fp16/混合 dtype 用例整轮判题失败，fp32 却全过" | → R2-S76-2：OpDef 列组对齐官方模板（sb/GDUT c0~c5 六列范式 + InferDataType 保持调用方 dtype）。
- R11-S76-2 | 症状"列抽取/移位后数据半对半错" | → R2-S76-1 + K465：srcOffset 字节化 + tiling 手工 DMA 解包（顺带吃 K467 描述符 O(1) 红利）。
- R11-S76-3 | 症状"launch 后小算子耗时异常高 / 冷启动用例拖均值" | → K465 + K466：减指令足迹（InitBuffer 合并、事件 ID 硬编码）+ blockDim 扫参按配置分组（bd=5 类平台慢路径识别）。
- R11-S76-4 | 症状"极小/极大温度系数下 softmax 全 1 或全 0、分条合并后坐标漂移" | → K468 + K469：tempMode 三档预缩放 + -104 下限；分段合并补 v0 起点加权项（对照 76 文档第三节 16/17 条）。
