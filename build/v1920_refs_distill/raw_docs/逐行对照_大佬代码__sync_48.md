# sync_48（k48 · radius + poisson 实证增补）

来源：48_我方radius与poisson逐行.md（radius cand 813 行 + agent 393 行；poisson work/code kernel.h 419 行 + tiling.cpp 216 行；经验总结 2,898 行对照 30 条）。

## R2 死亡名单新增

- SyncAll() 小 workspace：4 次提交全 TLE（cpu_timeout），本平台多流调度下核间永久等待（poisson 经验总结 §9.1；tiling.cpp:188 注释留痕）
- 16MB 系统 workspace：SyncAll 能跑通但 launch 开销 ×300，time 4.1→1346（tiling.cpp:24-25 注释）
- AscendC::AtomicAdd(__gm__ T*,T)：设备端无实现，链接 undefined symbol；68 个官方算子零使用，须改 SetAtomicAdd+DataCopy（经验总结 §9.3）
- KERNEL_TYPE_AIV_ONLY：split 平台 MIX 下 1 block=1AIC+2AIV，AIV_ONLY 并行度减半（经验总结 §9.5）
- fp16 全程 half 计算：e^x−t·x 相消放大，sum/mean 输出 1 元素零容错必 WA（经验总结 §9.6）
- SetScheduleMode(1)：1D shape 被当 batch 展开，耗时 ×300（tiling.cpp:188-189 注释）
- GetCoreNumAic()*2 兜底核数：blockDim 超实际 AIV 数 → 部分 block 永不调度 → TLE（tiling.cpp:46 注释）
- UB 预算压 85% + 块 4096：TLE，预算保持 8/10（经验总结 §7.3、实验 6）
- 攒批 DMA（多 tile 一道 barrier）：打断 TQue 流水，官方实测 fp32 +160%（经验总结 §9.8）

## R4 案例库新增

- K241【Cast<float,float> 设备端无实现→fp32 全 0+abort 507057】修法：fp32 直接别名复用输入队列张量，fp16 才真 Cast（poisson kernel.h:233-239；经验总结 §5.1）
- K242【CompareScalar/Select count 非 64 倍数→尾部取未初始化 UB，tail 44 全 0】修法：计算按 cntA=(cur+63)/64*64，写回/累加按真实 cnt（poisson kernel.h:403,279-283）
- K243【UB→GM 4 字节 DataCopyPad→设备崩】C220 DMA 最小粒度 32B；标量输出改 outputGMY.SetValue(0,...)（poisson kernel.h:307,365）
- K244【按路径精简缓冲→bufE 未分配时写到随机位置，归约+full=false 全错】修法：bufD 恒分配当万能临时块（Select 目标/workspace 暂存），且全路径回归矩阵验证（poisson kernel.h:126,270,315；tiling_data.h:22-23）
- K245【host/kernel 共享计算规则】C++11 constexpr 函数单 return 限制编译报错，用宏 PNL_CALC_BUF_NUM 两端共享（poisson tiling_data.h:20-23）
- K246【两次 UB→GM DataCopyPad 之间必须 PipeBarrier<PIPE_ALL>】否则先发的被后发的覆盖/丢弃（radius cand kernel.cpp:437 注释原话）
- K247【向量写↔标量读双向都要事件】写后读 SyncVS（V_S），读后覆写（WAR）SyncSV（S_V）（radius cand kernel.cpp:641；poisson kernel.h:174-179,297）
- K248【tiling 下发字段不可全信】kernel 侧用 outE 复核 k、ptr 末位自纠 N/M、xSz 复核 d，k 只信属性；字段防 0 兜底保证必产出（radius cand kernel.cpp:76-149，:128 注释"outE 在 tiling 阶段不可靠"）

## R5 触发器新增（看到 X → 立刻想到 Y → 下次 AI 该怎么做）

- 看到代码里出现 SyncAll() → 立刻想到本平台多流调度必死锁 → 立刻删掉，改单核兜底或"原子到达计数"（最后到达者汇总），并先做"只调 SyncAll 后 return"的最小探针再上业务
- 看到 workspace 申请 ≥16MB → 立刻想到 launch 管理开销 ×300 → 保持 2KB 级 + 每核 32B 槽位；跨核同步换 SetAtomicAdd
- 看到 Cast<同型,同型> → 立刻想到设备端无实现（全 0+abort）→ 直接 LocalTensor 别名复用，fp16 才 Cast
- 看到 CompareScalar/Select/Reduce 的 count 可能非 64 倍数 → 立刻想到 repeat 尾部未初始化 UB → count 对齐 64 计算 + 真实长度写回，两套长度贯穿全 kernel
- 看到 UB→GM 写 ≤4 字节的 DataCopyPad → 立刻想到 32B 最小粒度不可靠 → 改 SetValue 标量写（归约仅 1 次，代价可忽略）
- 看到 GetCoreNumAic() 或任何核数兜底逻辑 → 立刻想到 blockDim 超限 TLE → 只信 GetCoreNumAiv()，宁可少用核
- 看到 fp16 输入想全程 half 计算 → 立刻想到相消放大 + 归约零容错 → 一律升 fp32 计算，无捷径
- 看到按路径精简 UB 缓冲 → 立刻想到某路径会引用未分配块 → 给每个路径列出 buffer 依赖表，或设恒分配的万能临时块
- 看到注释与代码行为不一致（radius cand:708 索引口径、poisson tiling.cpp:25 票号字样）→ 立刻想到注释滞后于调试迭代 → 以代码为准，回核 git 历史后在文档标注矛盾点
- 看到候选/提交版代码含 SetValue 魔数探针（radius cand:425 的 12345）→ 立刻想到调试残留 → 提交前 grep 全文魔数

## R11 分诊表新增（症状 → 命令 → 判读）

- 症状：输出全 0 + ACL 507057 → `grep -n "Cast<" op_kernel/*.h` → 命中同型 Cast 即根因，改别名复用
- 症状：尾部若干元素全 0 → `grep -n "cntA\|(cur + 63)\|align64" op_kernel/*.h` → 计算/写回未分离长度即根因；再查 DataCopyExtParams.blockLen 单位（Byte vs 32B block）
- 症状：cpu_timeout / TLE → `grep -n "SyncAll\|SetScheduleMode\|AtomicAdd(\|AIC\*2\|GetCoreNumAic" op_host/ op_kernel/` → 任一命中即平台级死路，删改而非调参
- 症状：链接 undefined symbol AtomicAdd → `nm -D --defined-only <lib> | grep AtomicAdd` 全库找符号 → 设备端无实现，改 SetAtomicAdd<T>()+DataCopy+SetAtomicNone
- 症状：本地 PASS 上板 WA → 查 reduction=sum/mean 用例（输出 1 元素零容错）→ 检查是否 fp16 域相消运算 / 累加器非 fp32 / mean 除错分母
- 症状：Pass 但 time ×300 → `grep -n "WS_SYS_SIZE\|16 \* 1024\|SetScheduleMode" op_host/*.cpp` → workspace 16MB 或 batchmode 命中即主因，降回 2KB
- 症状：Pass 但分数不动 → 对照提交归因表：单指令级改动（±0.3 内）= 噪声，只看 50 例聚合 score；先同码三测建噪声基线再谈优化
