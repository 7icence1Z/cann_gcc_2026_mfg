# sync_70(2026-11-17 · 子代理 k71 · 我方历史版本残角)

> 对象:70_我方历史版本残角逐行.md(swiglu 3 独立版本 + pinv 探路包/route_J + HANDOFF/memory 核对)。
> 未直接修改 playbook 原文件,以下为增补清单。

## R2 死亡名单(增补 8 条)

1. 每通道 2 道 `PipeBarrier<PIPE_V>`(swiglu fallback/v96 系)——v96 L12-15 实测反解 T5=131/T3=355/T8=425/T2=413 cycle,"85%~97% 的时间是纯停顿";v102 双方向真机实证删除(fallback↔v102 diff,注释 v102 L288-291)。
2. GM slot 投票 + CI_SYNCCAP 自旋轮询(pinv route_J L647-679)——探路包 L2095-2098 军规"DS 标量写 GM 跨核不可见";v124 [V19]/[V20] 整体判删。
3. Frobenius norm 死值计算(pinv route_J L249-263)——v124 [V20]/[V45]:gq 全文件无人读,"O(n^2) pass + cross-lane FinalSum 每发白付"(v124 L659-675)。
4. `sing=1; break` 全丢弃(pinv route_J L347)——v124 [V18] 改零乘子列 uc=1 继续走,"exactly the pseudo-inverse convention"(v124 L424-439)。
5. ENTIRE_DATA_CACHE 全 flush 滥用(pinv route_J L438-441/L503-540 等 9 处)——v124 [V10]/[V21]:"5 full flushes per panel become 3 … 80 -> 48 for 256^2"。
6. UB 账目相加不取 max(pinv 探路包 L2080-2092)——256² 上 107520+transBuf 32768+sweep 66KB > 192KB ⇒ trap 507035;叠加字节/float 单位 4× 错。
7. `if (false && …)` 关死开关家族新增 2 处(探路包 L1994 大点 COD;route_J L575 闸强开残留)——与 v124 L2658 同族。
8. MTE2_V 非队列硬事件对(swiglu memory MEMORY.md v137)——"T6 WA 100%(7.35μs)…嫌疑=FetchEventID 事件 ID 与队列内部事件冲突,本工程不再试"(注意与 fire HANDOFF L39 的死锁结论同向,但与 S_V 4 处真机先例不同向——边界条件,不是普适)。

## R4 案例库(新增 K417-K424 共 8 条)

- **K417 屏障单价反解法**(swiglu v96 L12-15):用线上总耗时减去真实运算量(cycle)反解单次屏障成本,得出"85%~97% 纯停顿"——性能优化先建 cycle 标尺再动手。
- **K418 官方 Scalar 原则 7.4/7.5**(swiglu v102 L256-259):成员变量经 this+偏移访问因别名分析无法证明不被改,每次重 Load;提局部常量"官方实测该项单独降 Scalar 耗时 15%"。
- **K419 预取数=队深-1**(swiglu v96 L221-222):"否则 AllocTensor 会在'队列已满且无人 DeQue'时永久阻塞"——TQue 深度与预取数的硬约束。
- **K420 v93.1 整行偏置漏搬**(swiglu v102 L497-500):fp16 域门控分支拿到的是分块循环内逐块搬的旧偏置 → 未初始化 UB → T3 99% WA;"行分块路径把整行一次搬齐"。
- **K421 workspace 指针语义**(pinv 探路包 L1940-1944):框架传入已跳过系统保留区,"严禁再加 sys 偏移(v2~v17 全部 507035 的真凶)";64B 对齐后直接用。
- **K422 跨核 GM 标志不可用**(pinv 探路包 L2095-2098):DS 写 GM 跨核不可见=军规,自旋 2e6 次≈数十秒硬挂;协议改"成功核直接 return、失败核独立回退,无耦合"。
- **K423 UB 账目 max 法则**(pinv 探路包 L2080-2092):互斥使用的区取 max 而非相加;申报单位必须与数组元素类型一致(float 数×4 才是字节)。
- **K424 闸风险不对称账本**(pinv route_J L559-574):开闸决策要写全四项——失败代价("even a full WA there costs about 0.2 point")、收益("+2.3 to +3.5")、安全依据("singular values >= 1e-2*sigma1 ⇒ κ<=100")、回滚条件("!! If T3/T9 ever report a non-zero error, revert")。

## R5 触发器(三段式引导,增补 5 条)

1. 【症状】核内某路径耗时远超算术账 → 【方向】先算屏障/排空次数×单价(参考 K417 标尺),别先怀疑算法 → 【查】grep PipeBarrier/SyncDiffPipe/PIPE_ALL 计数,乘反解单价。
2. 【症状】Init 后成员常量读得频繁、Scalar 占比高 → 【方向】别名分析压死寄存器提升(K418)→ 【查】函数头是否提局部常量副本(this+偏移访问链)。
3. 【症状】多核协作点硬挂数十秒、单核正常 → 【方向】跨核 GM 标志/轮询不可用(K422)→ 【查】有无 DS 写 GM + 他核轮询;有 = 改"成功核直接 return"协议。
4. 【症状】提交即 507035 且只挂部分用例 → 【方向】UB 账目超限(挂死=用例级,其余正常计分,K421/K423)→ 【查】InitBuffer 总和、互斥区是否相加、单位是否 float/字节混算。
5. 【症状】某低权重用例精度踩线拖累整体 → 【方向】闸/分流赌注不对称分析(K424)→ 【查】该点分数占比、开闸收益、安全依据、回滚条件四项是否齐。

## R11 分诊(四段式,增补 5 行)

| 症状 | 命令 | 判读 | 动作 |
|---|---|---|---|
| 屏障密集路径耗时高 | `grep -c "PipeBarrier<PIPE_V>" swi_glu.cpp` | 每通道 ≥2 道 = 疑 K417 | 对照 v102 L288-291 证据链分方向删;块路径共享槽的真 RAW 留 |
| TQue 预取路径偶发挂死 | 查 AllocTensor/DeQue 计数关系 | 预取数 ≠ 队深-1 = K419 | 预取改 K=wDepth-1(v96 L222 / v102 L449) |
| 多核/多 batch 挂死 | grep CrossCoreSetFlag + GM 轮询 | GM slot 投票 = K422 死路 | 改 perBatch 直接 return + 门拒清场(探路包 L2098/L2118-2121) |
| 提交 507035 部分用例 | `grep InitBuffer` 全列 + 手算字节 | 总和 >192KB 或单位混算 = K423 | 互斥区取 max;快路区只在真跑该形状时扩(探路包 L2089-2092) |
| 低权重点精度踩线 | 查该点分数占比与全总分比 | 权重 <1% 而开闸收益 >2 分 = K424 候选 | 四项账本齐再动;留回滚开关,勿 `if(false)` 残留进交付 |
