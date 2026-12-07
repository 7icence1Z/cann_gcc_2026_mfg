# sync_22 · 手册增补（来源：22 号文档，ceprei swi_glu.cpp 533–884）

> 编号说明（撞号裁决后终版，2026-11-17）：**K17–K20 = k20**（sync_20.md）、**K23–K27 = k22**
> （本文件）、**K28–K33 = k21**（sync_21.md，裁决记录见 sync_21.md 头注）。k22 起点 K23 无碰撞。
> 依据：`逐行对照_大佬代码/22_ceprei_bulk与branch逐行.md`（ceprei_Tnx swi_glu.cpp）。

## R2 死亡名单新增

| 方向 | 结论 | 证据 |
|---|---|---|
| W 每 tile 重搬（连续 tile 共享同一列块时） | **浪费 ~2/3 的 bulk 路径 MTE2 流量**；16Kx256 profile mte2 从 32.4us 降到 16.8us | ceprei swi_glu.cpp:546-550（v-wp 注释） |
| 把 BulkPrefetch 返回 false 当"错误"去回退重算 | **它是资格闸不是错误**（mTake>128/k>512 超限即 false，调用方直接放弃本 tile）——当错误处理会写出多余的回退路径 | ceprei swi_glu.cpp:570-572、620-622 |
| 两分支共用 A2 槽时无条件复用 | **仅 units==1 可复用**（`branch==1 && u==0 && units==1` 三重条件缺一不可）；units>1 时 branch 0 的 A2 会被覆盖 ⇒ WA | ceprei swi_glu.cpp:828-836 |

## R4 案例库新增

### K23 W 搬运频率按"复用范围"分级（每 half / 每列块 / 每任务）
- 连续 tile 共享列块 ⇒ W 常驻 L1 按列块重搬，A 才双缓冲；同一 profile mte2 32.4us→16.8us（22 号 §二.1，swi_glu.cpp:546-554、757-783）。

### K24 跨 K-half 的 L0 ping-pong 必须用全局 unit 计数器
- `l0slot = gsub & 1U`（gsub 跨 half 累加），写成 `u & 1` 会在半边界同槽挤两次装载 ⇒ 气泡（22 号 §二.3，swi_glu.cpp:659）。

### K25 一个 MTE2 flag 可护同管道上的多条 DataCopy
- BulkPrefetch 连发 A/W1/W2 三条 MTE2，调用方一个 `SetFlag<MTE2_MTE1>(set&1)` 即护全部——MTE2 按序完成（22 号 §二.4，swi_glu.cpp:586-594、623）。

### K26 branch 1 单 K unit 复用 branch 0 已填的 A2 槽
- 安全性来自"两发 Mmad 在同一 M 管道按序执行"；省一次 L1→L0（22 号 §三.5，swi_glu.cpp:828-836）。

### K27 同一个 m 有两个口径：Mmad 用对齐值、Fixpipe 用真实值
- `mp.m=mTotalAl`（fractal 补齐）vs `fp.mSize=mUse`（GM 行真实宽）；取错一个就是越界或脏数据（22 号 §三.6，swi_glu.cpp:695/719）。

## R5 触发器新增

| 看到这个现象 | 立刻想到 | 出处 |
|---|---|---|
| 大 M 小 K 上 Cube 仍慢，MTE2 占比高 | W 是否每 tile 重搬 ⇒ 改"W 常驻、按列块重搬"（参照 32.4→16.8us） | 22 号 §二.1 |
| K 拆半/分段后段与段交界处卡顿 | L0 ping-pong 槽号是否按"每段重置"写 ⇒ 改全局累加计数器 | 22 号 §二.3 |
| 一条 MTE2 流上连发多张面板 | 不必逐条挂旗 ⇒ 一个 SetFlag 护全部（同管道按序完成） | 22 号 §二.4 |
| 双分支/双输出只有一份 A | units==1 时第二分支直接复用 A2，不再装载（依据 M 管道串行性） | 22 号 §三.5 |
| Fixpipe 前写 M_FIX 的 SetFlag/WaitFlag 对 | 换 `fp.unitFlag=3` 硬件消费（catlass copyL0CToGm pattern, case 29/56） | 22 号 §二.9（swi_glu.cpp:866-868） |
| 想给实验引擎加 host 开关 | `tiling.reserved` 取一个 bit 即可，不必新增 tiling key | 22 号 §三.8（swi_glu.cpp:83） |

## R11 分诊表新增

| 你观察到的 | 先敲这条 | 判读 → 动作 |
|---|---|---|
| 大 M k≤256 case 上 bulk 引擎仍慢 | `grep -n "kBulkW1Wp\|BulkPrefetchWWp" <kernel>` | W 每 tile 重搬 ⇒ 上 W 常驻按列块版（`R4-K23`） |
| K 分段接力的引擎在段边界有气泡 | `grep -n "l0slot\|& 1U" <kernel>` | 槽号按段重置 ⇒ 改全局计数器跨段累加（`R4-K24`） |
| Mmad 正常、写 GM 越界/尾部脏数据 | `grep -n "mSize\|mp.m = " <kernel>` | 对齐值/真实值口径混用 ⇒ Mmad 用对齐、Fixpipe 用真实（`R4-K27`） |
