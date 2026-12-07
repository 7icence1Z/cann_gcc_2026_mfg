# sync_75 · 75 号文档（ffn 族 2 份官方实现）手册增补

> 来源：75_ffn族2份对照注释.md（官方/_cann_ref/ops-transformer/ffn 10,435 行 + ffn_worker_batching 9,750 行）。本文仅为增补提案，未改 playbook 原文件。每条格式：条目 | 出处行号 | 一句话。

## R2 死亡名单新增

- R2-S75-1 | ffn_worker_batching_apt.cpp:113-118 | 共享轮询游标回写前缺跨核屏障：起步偏晚的核读到已 +1 的 polling_index ⇒ 实测 A=512/M=4 时 micro_batch_ids 出现 0 与 1 各半、y 取错 micro batch——"各核各自读上下文 + 0 号核回写"结构必须先 SyncAll 再回写。
- R2-S75-2 | ffn_wb_a5_group_list.h:34-35 | GM 逐行 SetValue + 末尾一次 SINGLE_CACHE_LINE 刷回 ⇒ 只有首条 cache line（4 行）落盘——跨核连续写禁用标量 SetValue 攒批，必须 UB 拼块整段 DataCopyPad。
- R2-S75-3 | ffn_wb_a5_group_list.h:24-29 | SIMT 按 expert_id 散射写 UB 在专家数 >2048 时越界且静默生效（SIMT __ubuf__ 访问域硬限低 8KB）⇒ 曾表现为溢出到栈上的 totalValid 被清零、硬件不报异常——分组计数禁用 SIMT 散射，改向量游程编码。
- R2-S75-4 | ffn_wb_scan_token_info.h:94-99 | core0 清零 workspace 未 DataCacheCleanAndInvalid ⇒ 其他核 atomic-add 读到复用脏页基值 ⇒ actual_token_num 偶发变负/减半（高频非确定，长跑才暴露）——多核清零与单核写同等需要刷 cache。

## R4 案例库新增（编号硬分配 K457-K464，最多 8 条）

- K457 | ffn_kernel.h:303-351 + 设计文档§3.1 | 【分核只做 m/n 轴】K 轴分核需额外累加或 DDR atomic，官方早期实现实测性能不达预期已否决并写入文档——同类融合算子不要再试 K 轴分核；device 端 KernelTiling 目标函数是"最小化单核计算量"三级 tie-break（单核量→核数→singleM+singleN），并跳过 (maxNLoops/2)+1~maxNLoops-1 已知劣区间。
- K458 | ffn_tiling.cpp:1950-1972 + ffn.cpp:111-115 | 【单 matmul 复用】mm1/mm2 的 baseM/baseN/baseK 全相等时 TilingKey +2000，kernel 用同一 Matmul 对象配 `mm1Tiling->isBias ? mm1Tiling : mm2Tiling`——两段 GEMM 参数一致时不该留两份实例；INT8 小 token 且 stepN=2 再 +1 特例位。
- K459 | ffn_quant.h:837-895 + 设计文档§2.2 | 【fp32 deqScale→uint64 的 Gather 重排】CreateVecIndex→ShiftRight(1)→Muls(4) 造字节索引 + bit mask 0x5555555555555555 只开偶 lane，一次 Gather 把 float 塞进 uint64 低 32 位，配 SetQuantVector 随路反量化——反量化 scale 类型转换的标准件。
- K460 | ffn_wb_a5_gather.h:304-372 | 【fp32 倒数除法必须带余数修正】倒数乘法整除处 floor 掉一档，实测 BS*K=189 时 a 偏 -1、bs 偏 +BS、k 因两处偏移抵消"看起来正确"——corr=min(max(rem-n+1,0),1)-min(max(-rem,0),1) 纯算术修正；gatherIdx 超 2^24 精度守卫回退标量整数除法。
- K461 | ffn_wb_a5_sort.h:83-104/193-204/554-571 | 【repeat 起点回退填充】count 非 64 倍数时尾块 Duplicate 不能从 keys[count] 发起：不保证 32B 对齐（"VEC access UB not aligned"硬件异常）且掩码 bit0 与 Compare64 末 repeat 的 lane0 映射不确定——退到 count/64*64 的 repeat 首地址 + 位掩码只填尾部，Sort32/GatherMask/CompareScalar 三处同构适用。
- K462 | ffn_wb_a5_prepare.h:30-101 + apt.cpp:126-127 | 【异步握手快照协议】异步接收的读入/清理只认本次 DMA 观察到的 flag 快照（readyWs），禁止回查生产者实时 flag（判定后到达的 session 会被不同核纳入不同集合）；发布屏障必须 SyncAll，pipe.Reset 只回收核内 UB 不能替代跨核屏障。
- K463 | ffn_worker_batching_tiling_arch35.cpp:539-541 + ffn_wb_a5_gather.h:73-79 | 【UB 预算逐项扣除】同一 TPipe 上多块 InitBuffer 共用预算时，固定 32B 余量逐项都扣（少扣一项 ⇒ 分配越界 ⇒ 输出压到输入，"归并结果头部被覆盖"）；host 与 kernel 两侧各留镜像公式并做最小 UB 校验；段计数上万时只缓存 ≤128 槽按需换块。
- K464 | ffn_wb_scan_token_info.h:141 + ffn_wb_a5_context.h:40 | 【手写偏移淘汰令】A2 的 valLocal[528]/pollIdxGm.SetValue(52) 手写字节偏移在 A5 全部换成 __builtin_offsetof(ScheduleContext, field)（权威契约头编译期推导），文件头明文标注 A2 写法"待淘汰"——跨算子 1024B 契约解析禁手写魔数偏移；workspace 布局同理改 host 下发（apt.cpp:33）。

## R5 触发器新增（三段式引导）

- R5-S75-1 | 触发词"轮询/回写共享游标后偶发错位"或"起步偏晚的核读到新值" ⇒ 查共享 GM 变量读写是否夹 SyncAll（K462/apt.cpp:113-118），回写一律 UB→DataCopyPad 且不重查实时数据（快照协议）。
- R5-S75-2 | 触发词"只落盘部分行/只有首行生效"或"GatherMask/Sort 尾块 VEC access UB not aligned" ⇒ 查标量 SetValue 攒批（K462 对应 R2-S75-2）与尾块填充起点是否 32B 对齐（K461），统一改 repeat 起点回退 + 位掩码。
- R5-S75-3 | 触发词"长跑下 atomic 计数偶发变负/减半（高频非确定）" ⇒ 查清零核是否漏 DataCacheCleanAndInvalid（R2-S75-4），workspace 复用页必须刷全局可见。

## R11 分诊表新增（四段分诊）

- R11-S75-1 | 症状"multi_batch_ids/y 各半错位、RECV 数据错批" | → R2-S75-1 + K462：回写前 SyncAll + 快照协议（apt.cpp:113-118 定案流程）。
- R11-S75-2 | 症状"输出行部分丢失/尾块硬件异常 50xxxx" | → R2-S75-2 + K461：整段搬运改写 + repeat 起点回退填充（ffn_wb_a5_group_list.h / ffn_wb_a5_sort.h）。
- R11-S75-3 | 症状"计数器静默清零/栈变量被踩且不报错" | → R2-S75-3 + K464：SIMT 越界域检查 + 手写偏移/魔数审查（ffn_wb_a5_group_list.h:24-29）。
- R11-S75-4 | 症状"fp32 模拟整数除法部分结果错且方向不一" | → K460：CorrectQuotient 余数修正 + 2^24 精度守卫回退（ffn_wb_a5_gather.h:348-372）。
