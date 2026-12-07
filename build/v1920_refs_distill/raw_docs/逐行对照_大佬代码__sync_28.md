# sync_28 · 手册增补（来源：28 号文档，ceprei swi_glu.cpp 3954–6890、7135–7641）

> 编号：R4 案例库本文件硬分配 **K81-K88**（k28 专用段，如与并发改动冲突，合并时以先落盘者为准顺延改号）。
> 依据：`逐行对照_大佬代码/28_ceprei_TinyLean至ResourceFullK逐行.md`（ceprei_Tnx swi_glu.cpp TinyLean/八个 MIX 类/调度口）。

## R2 死亡名单新增

| 方向 | 结论 | 证据 |
|---|---|---|
| 八类 MIX 共用 epilogue 直接抄八份 | 被证伪（维护面）：六份 pack=false 死代码每份 ~21 行 + 死变量 + 整段死模板跟着活代码漂移 | swi_glu.cpp:5020-5041 等六处、:5997 cachedCol_ 死变量、:6339-6426 死模板 |
| 无 workspace 的 Vector 分支让 runtime 自推任务类型 | 被证伪：v38 实测 auto inference 推成 mix_aic，每条 key 必须 KERNEL_TASK_TYPE 显式钉死 | swi_glu.cpp:7345-7346 |
| 闲核也读全量 tiling | 被证伪：整包拷贝实测占 case5 墙钟 4.7µs/24 块；改位压缩 leanSlots + 闲核一次 32 位读早退 | swi_glu.cpp:7553-7569、4556-4579、7404-7408 |
| 纯 Vector 路也初始化系统 workspace | 被证伪：SetSysWorkspaceForce 换成按 key 白名单的函数，纯 Vector key 零开销 | swi_glu.cpp:7626-7641 |
| AIV 换引擎后自行决定舍入 | 被证伪：m*d>512 必须保留 fp32→half→fp32 round-trip 复刻 Cube 路半点边界，否则逐位对不上 | swi_glu.cpp:6815-6816、6875-6879 |
| Fixpipe nSize 写真实列数 nUse | 被证伪（配整流读时）：nSize=对齐宽 na 让平面成一整条流，pad 列由 AIV compact index 剔除 | swi_glu.cpp:4693-4700 |
| 累加器复用场景也省 M_FIX 对 | 被证伪：unitFlag 链只在"中段/尾段"模式成立；c 单块复用两 branch 时必须显式 FIX_M 握手 | swi_glu.cpp:5776-5777、6053-6054、6072-6073 |

## R4 案例库新增（K81-K88）

### K81 outPending_ 最小挂起握手（无 TPipe 双向保护）
- 一个 bool + EVENT_ID4 一对旗表达"上一块 MTE3/V 未走完"：Set 双旗挂起（MTE3_V 护 out 复用、V_MTE2 护 x staging 复用），下一块 RunBlock 按需各等一次；收尾统一清账（28 号 §一.2，swi_glu.cpp:4252-4263、4168-4169、4093-4097）。

### K82 bias 加法三档递进（对齐 Add / 整行 repeat / Gather 兜底）
- directBias：N|first 8 对齐时直接 Add 进 cachedBias 偏移（:4199、4219-4222）；fullRowBias：N%8==0 且整行时 repStride=N/8 一条 repeat Add 广播全 rows，省标量填表+S_V+两条 Gather（:4200-4203、4236-4240）；仅非对齐尾巴才走 Gather（:4241-4248）。

### K83 一条 Cast 吃 b1+b2 + CB2 从 CB1 偏移
- ob2_=ceil16(N) 保证 b2 32B 对齐，Cast 计数 ob2_+N 覆盖中间死 lane；CB2() = CB1_OFF + ob2_*sizeof(float) 的零存储视图（swi_glu.cpp:4071-4075、4152、4780-4786）。

### K84 Fixpipe ndNum=2 一发拆双平面
- 合并 Mmad（mp.n=2*na，W1|W2 在 NZ 布局并排 dstNzC0Stride=2*na、W2 落 wp[na*16]）后，Fixpipe ndNum=2、srcNdStride=ma*na*4/1024（**单位 1KB**）、dstNdStride=planeElements_ 一发落 z1/z2；远距布局（SmallRows :5785-5787）与交错布局（Concat offset*2 :6597-6598、6670-6672）各自自洽不可混用。

### K85 unitFlag 链 + 小 tile PIPE_M 补栅栏的分工
- Mmad 中段 0b10/尾段 0b11，Fixpipe fp.unitFlag=3 直接消费尾旗替代 M_FIX 对（catlass copyL0CToGm case 29/56）；但 (m/16)*(n/16)<10 的小 tile 在非尾段 Mmad 后补 PipeBarrier<PIPE_M>，阈值 10 为实测经验值（swi_glu.cpp:4965-4970、4982-4983、5769-5770）。

### K86 单输出路径 UB 手工布局 + cache 预取先行
- RunSingletonSwiGlu：5 指针先各发 DataCachePreload 再进标量链；z1@0/z2@8/act@16 手工 32B 对齐；S_V 一对握手让向量单元接管标量表达式，省两次标量/向量往返（comb90b）（swi_glu.cpp:3956-3999）。

### K87 leanSlots 位压缩 tiling（闲核一次 32 位读）
- uint32 位域装 totalOutputs(13b)/n(6b)/vecChunkElements(7b) 各 +1 编码，N==K 强制；leanIdx=GetBlockIdx()&7U、槽距 512B；static_assert offsetof(leanSlots)%8==0；闲核在 DMA/TPipe 前退出（swi_glu.cpp:4556-4580、7263-7286）。

### K88 Counter 掩码一次配置四连 SiLU
- SetMaskCount + SetVectorMask<float,COUNTER>(count) 后 Muls/Exp/Adds/Div 用 MASK_PLACEHOLDER 共享 count 域，收尾 SetMaskNorm+ResetMask 必须成对（swi_glu.cpp:4795-4804、5072-5081、6163-6172）。

## R5 触发器新增

| 看到这个现象 | 立刻想到 | 出处 |
|---|---|---|
| 小输出 case 每核在付 TPipe/队列的钱 | 固定偏移 UB 直构 + 手挂事件 + outPending_ 最小握手，拆掉 TPipe | swi_glu.cpp:4101-4119、4252-4263 |
| 每个输出都在跑逐元素 Gather 加 bias | 先查 N/first 对齐性：8 对齐直接 Add、整行 repeat Add，Gather 只留给非对齐尾巴 | swi_glu.cpp:4199-4248 |
| 两平面要两次 Fixpipe | W1|W2 并排 + mp.n=2*na 一发 Mmad + Fixpipe ndNum=2 拆平面（注意 srcNdStride 单位 1KB） | swi_glu.cpp:5724-5788、6622-6677 |
| plane1 比 plane0 晚启动 | W2 的旗推迟到第二个 B2 装载前才等，plane0 提前一条 DMA | swi_glu.cpp:4664-4667、4707 |
| 同列 tile 反复搬 bias | 按 col 记忆跳过 DMA+Cast（biasColumn_） | swi_glu.cpp:6102-6105、6145-6148 |
| MIX_AIC_1_2 下 tile 号对不上 | AIV core/=2 归一化到 AIC 域，子核分行先 16 对齐再切 | swi_glu.cpp:5933-5936、5989-5995 |
| 索引类 API（CreateVecIndex）在 2201 上行为异常 | 8 标量种子 + 倍增 Adds 自造序列；行索引用 Q24 倒数 Muls+ShiftRight(24)，并写死适用域 | swi_glu.cpp:4750-4765 |
| AIV 路与 Cube 参考逐位差半点 | m*d>512 时补一次 fp32→half→fp32 round-trip 复刻 Cube 舍入历史 | swi_glu.cpp:6815-6816、6875-6879 |
| 换 runtime 后 Vector 分支被派成 mix_aic | KERNEL_TASK_TYPE 显式钉死，别信 auto inference（v38 实测翻车） | swi_glu.cpp:7345-7346 |
| 小 tile Mmad 连发死机/乱序 | (m/16)*(n/16)<10 时补 PipeBarrier<PIPE_M>；累加器复用补显式 FIX_M | swi_glu.cpp:4969-4970、6053-6054 |

## R11 分诊表新增

| 你观察到的 | 先敲这条 | 判读 → 动作 |
|---|---|---|
| 小形状路径 TPipe/队列开销可见 | `grep -n "TPosition::VECCALC, [0-9]" <kernel>` | 有固定偏移直构 ⇒ 学 TinyLean 拆 TPipe；无则先做 K87 位压缩 tiling + 闲核早退（:4556-4580） |
| bias 加法占向量时间大头 | `grep -n "Gather\|cachedBias\|fullRowBias" <kernel>` | 全走 Gather ⇒ 补三档递进（`R4-K82`，:4199-4248） |
| Cube 路两次 Fixpipe 两次 Mmad | `grep -n "ndNum = 2\|2U \* na" <kernel>` | 未合并 ⇒ W1\|W2 并排一发 Mmad + ndNum=2（`R4-K84`，:5724-5788） |
| epilogue 出现 pack/索引死代码多份拷贝 | `grep -n "constexpr bool pack" <kernel>` | 多份 pack=false ⇒ 抽 if constexpr 或独立函数，别复制八份（反面，:5020-5041 等六处） |
| 静默错位/半点偏差只在 AIV 路 | `grep -n "roundDot\|ShiftRight" <kernel>` | 缺 round-trip ⇒ m*d>512 补 half 边界（:6815-6816） |
| workspace plane1 读到错位数据 | `grep -n "workspaceOffset_\|planeElements_" <kernel>` | 远距/交错布局混用 ⇒ Seq=远距、Concat/BigRow=offset*2 交错，二者 Fixpipe 参数配套不可互换（:6234 vs :6597-6598） |
| 闲核也拖慢整体 | `grep -n "GetBlockIdx() >=" <kernel>` | 早退不在 TPipe/整包拷贝前 ⇒ 把 AIV key 早退全部前移（v124/comb89，:7404-7408、7553-7569） |
