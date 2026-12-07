# sync_35 · 手册增补（来源：35 号文档，snnu v189 linalg_pinv.cpp 2551-5088）

> 编号：第三波 K105-K144，本文件按分配占用 **K137-K144（8 条）**。
> 依据：`逐行对照_大佬代码/35_snnu_我方v189_下半逐行.md`（snnu_To_the_distant_horizon pinv v189 下半）。
> 行号均为 v189 文件（linalg_pinv.cpp，共 5088 行）。

## R2 死亡名单新增

| 方向 | 结论 | 证据 |
|---|---|---|
| QR 后 n×n 残差三重游走定精度（res 估计） | 被证伪：v171 重写该分支后"十二个点一微秒没动"证明分支永不执行；res 钉 0.0f 输出逐位不变，~3n² 标量读（50²/64² 点 24.9/42.2us 计算量的几乎全部）白付 | linalg_pinv.cpp:2732-2749（v172 注释）、v124:2462-2471 对照 |
| tiling 结构整包值拷贝进 Kernel 成员（450 B） | 被证伪：GET_TILING_DATA_WITH_STRUCT 已拷一次，成员再拷是纯 scalar 管道工作；15²/16² 点整核 ~8us、~95% 固定开销，改 `tp_ = &tiling` 引用绑定 | linalg_pinv.cpp:2857-2864（v131）、5063；v124:2579/4777 对照 |
| 大 Cod 分块路（129-208 阶 TryBigCodRoute）作为独立路线保留 | 被证伪：v189 入口判定 `if (false && ...)`（:2943）使 bigcod_ok 恒 0，3908-4223 约 315 行整体悬空，全部尺寸实际落 Jacobi | linalg_pinv.cpp:2937-2944、4519-4529 |
| 秩阈值用真实奇异值 | 被证伪（代价上）：`sigma1 = √n·|R00|`（首个 Householder 主元）免费给出 σ₁ 上界，配 2× 安全线即可定秩，不必算谱 | linalg_pinv.cpp:2609-2616 |
| 三角解标量化（逐元素回代） | 被证伪：X·R=I 与 Cholesky 双三角解全部写成整行 Muls/Sub/Add 向量 op，每行一发 | linalg_pinv.cpp:2625-2634、2675-2696 |
| LU 消元逐段 SetValue + 乘子回读缓存 | 被证伪：[V36] 整行乘 + [0,k] 置零 mask 代数等价，n=64 删 ~8064 次标量 op（约 40% 标量工作）+ 乘子直存再删 ~6000 次 | linalg_pinv.cpp:3487-3506 |
| Jacobi 累加千次外积忍受精度损失 | 被证伪：纯向量 op 的 TwoSum（hi/lo 双瓦片，5 条 Sub/Add）即可补偿求和，末尾 hi+lo 合并 | linalg_pinv.cpp:4862-4872、4895-4897 |

## R4 案例库新增（K137-K144）

### K137 σ₁ ≈ √n·|R00| 的免费秩上界
- 首列 Householder 后 |R00| 即首列范数，√n·|R00| 作 σ₁ 上界定 `thr=max(atol, sigma1·rtol)`，秩线再乘 2（35 号 §三.1，linalg_pinv.cpp:2609-2616）。

### K138 亏秩闭式补全：W=C1I·R12 → G=I+W·Wᵀ → Cholesky(G)
- 不迭代：r×r 小 Gram 一次 Cholesky + 双三角解出零空间块，把 n 维补全降维成 r 维（35 号 §二.5，linalg_pinv.cpp:2637-2712）。

### K139 证据驱动死码切除（v172 流程）
- 重写可疑分支内部 → 上板测量零变化 → 判定分支不可达 → 删除上游估计；"先测量、后定罪、再动刀"（35 号 §二.6，linalg_pinv.cpp:2732-2749）。

### K140 多核 Jacobi 的 GM 奇偶双缓冲范数表
- `half_base = my_swap + (sweep&1)·K·stride`，每行 SyncAll 后 DataCopy 广播范数表+本核旋转计数，Compare+Select 按区间合并他核数据；无锁无原子（35 号 §二.10，linalg_pinv.cpp:4373、4463-4496）。

### K141 TryGramRoute 五道验收门由便宜到贵排列
- A·X≈I 预检（worst≤0.5 即收）→ Cholesky 主元门 → 残差 0.5 门 → thRel 相对门 → 逐块 dv≤1 门；早期退出省掉全部后续（35 号 §二.11，linalg_pinv.cpp:3140-3172、3253、3341、3383、3424）。

### K142 "先写后拒"路线契约
- TryDenseRoute 先把结果落 GM 再用返回值报告验收结论，失败由调用方换路覆盖——省一次写回、责任压给调用序（35 号 §三.6/§四.2，linalg_pinv.cpp:3652-3655）。

### K143 备份-试算-回滚模式
- cols≥128 方阵先把 A_pinv 备份进 GM workspace，TryGramRoute 原地覆盖试算，失败从备份回滚——一块 GM 换试错自由（35 号 §二.15，linalg_pinv.cpp:5027-5057）。

### K144 wdiag 增量主元维护（QRCP 思想移植 Cholesky）
- `wdiag -= l列²`（整条向量 Sub），选主元只扫 wdiag 不重算列范数；分块 jb=8/kb=4 前代回代（35 号 §三.10，linalg_pinv.cpp:4024-4025、4053-4137）。

## R5 触发器新增

- 看到 "res/err/gate 类误差估计喂给分支" → 先查该分支历史上是否真被走过（重写测量法），别急着优化分支内部（linalg_pinv.cpp:2732-2749）。
- 看到 8us 级小形状上的固定开销 → 优先排查 tiling/结构体值拷贝（450 B 级即显著），改引用绑定（linalg_pinv.cpp:2857-2864）。
- 看到路线入口布尔量 → grep 它的赋值点是否被 `false &&` 短路，确认不是死路再谈优化（linalg_pinv.cpp:2943）。
- 看到需要定秩/算 σ₁ → 先试 √n·首列主元上界，不直接上幂迭代/SVD（linalg_pinv.cpp:2609-2610）。
- 看到千次以上秩一外积累加 → 套 hi/lo TwoSum，别裸 Add 累加（linalg_pinv.cpp:4862-4872）。
- 看到多核迭代对齐/旋转类算法 → 范数表 GM 双缓冲 + 每轮 SyncAll 广播，别上原子量（linalg_pinv.cpp:4463-4496）。
- 看到残差验收 → 门限按路线成本分档（0.5 / 3·thr / 30.0 / thRel），别一刀切（linalg_pinv.cpp:3906、4280、3383）。
- 看到入口注释描述"尚待优化" → 对照当前代码确认注释是否已滞后（v131 已改、注释仍说"left for a board-verified run"）（linalg_pinv.cpp:5073-5078 vs 2864）。

## R11 分诊表新增

| 症状 | 分诊 | 依据 |
|---|---|---|
| 小形状（≤64²）耗时不随 batch 缩 | 查 tiling 值拷贝与固定开销占比（t=8us+b·n³ 拟合） | linalg_pinv.cpp:2857-2863 |
| 中方阵（65-208）性能异常 | 先确认走的哪条路：bigcod_ok 恒 0（死码），实际全落 Jacobi/BigPinvLU | linalg_pinv.cpp:2937-2944、4519-4529 |
| 亏秩矩阵结果怪异 | 检查 G=I+W·Wᵀ Cholesky 补全路径与 `s≤1e-30` 返回值（返回 1u=失败码） | linalg_pinv.cpp:2657-2674、2663 |
| Dense 路输出被"神秘覆盖" | TryDenseRoute 先写后拒，返回 false 时 GM 已脏，靠后续路线覆盖 | linalg_pinv.cpp:3652-3655 |
| Jacobi 不收敛/精度抖 | norms 存的是平方，γ² 与 tol_sq·αβ 同口径比较；累加是否走 TwoSum | linalg_pinv.cpp:4728、4862-4872 |
| 多核 sweep 卡死 | 每行两次 SyncAll + 收敛后仍需空转 SyncAll 对（4367-4370），节拍错配即死锁 | linalg_pinv.cpp:4463-4471、4366-4370 |
