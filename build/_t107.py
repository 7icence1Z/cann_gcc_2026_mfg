# -*- coding: utf-8 -*-
"""追加 §19：µs 四格的 V->S 前提被证伪 + 四个 µs 格贴地判定（战略级）。"""
import io, hashlib

P = r'build\OVERNIGHT_1204_STATUS.md'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r' not in t
print('BEFORE bytes=%d lines=%d md5=%s' % (len(t.encode('utf-8')), t.count('\n') + 1,
                                          hashlib.md5(t.encode('utf-8')).hexdigest()))

SEC = u"""

---

## §19 ★★★ `AGENTS §0.1` 的"每查询一次 V→S"前提被证伪 —— µs 四格贴地（2026-12-04 11:1x，`us4append` 只读审计）

### 19.1 取证方式
委派 `us4append` 做**先证后建**的只读审计（问四件事：每查询几次 V→S、能否降到批级、`VEC_QB` 是什么、`GridScan` 三层循环）。
它**拒绝建包**并交回否定报告 [`handoff/gpt/US4_VS_BATCH_NEGATIVE_1204.md`](handoff/gpt/US4_VS_BATCH_NEGATIVE_1204.md)。
**这是本项目第一次由一个 agent 用代码行号把一条"权威结论"整条推翻** —— 之前那条结论写在我们自己的交接文件里，被引用了至少五次。

### 19.2 逐格实测（行号全部指向 `ops/radius/v2335-us4-fma/op_kernel/radius.cpp`）

| 格 | 走哪条臂 | **每查询 V→S** | 出处 |
|---|---|---|---|
| c1 | `RadiusSmallDirect<3,false>` | **0** | L2691 `selv` 只作引用左值、永不读；L2901 尾段被 `kk & 7 != 0` 门住，c1 的 k=32 使 `kk8 == kk` ⇒ 不执行 |
| c8 | `RadiusSmallDirect<2,true>` | **0**（或每块 1 次，若 `kk & 7 != 0`） | 同上；L2886–2889 的 `sv0`/`sv1` 同样弃读 |
| c7 | `RadiusGridScan<3,true>` | **1** | L1540 `WaitFlag<V_S>` → **L1543 `int64_t nh = (int64_t)selv4[t];`** |
| c2 | `RadiusGridScan<2,false>`（经 SegVec） | **1** | 同上；段末 L1627–1628 的 `V_S` 是每段一次，与查询数无关 |

**⇒ `AGENTS §0.1` 原文「差距在"每查询一次 V→S"这个结构，不在算术、不在启动」对 c1/c8 直接不成立（它们是 0），对 c7/c2 成立但只值 1 次。**

### 19.3 为什么即使删掉也救不了 —— 算术判决

`−5 %`（`AGENTS §0.6` 口径下单发可见的最小真改进）在四格上分别要删掉多少：

| 格 | 实测 µs | 机身 = `t − t0(20)` | `−5 %` 需删 | 占机身 |
|---|---|---|---|---|
| c1 | 7.170 | **0.699** | 0.359 | **51 %** |
| c2 | 6.683 | **0.212** | 0.334 | **158 %（不可能）** |
| c7 | 7.177 | **0.706** | 0.359 | **51 %** |
| c8 | 6.917 | **0.446** | 0.346 | **78 %** |

- **c2 是数学上不可能的**：整个机身只有 0.212 µs，小于 −5 % 所需的 0.334 µs ⇒ **c2 无论怎么优化机身，都吃不到 +0.5 均分里的那一份。**
- `t0(20) = 5.090` 本身已 **> c2/c8 的 `tbest`（4.527 / 4.660）** ⇒ 这两格在本机身下**到不了 1.00×**（`AGENTS §0.1` 第 3 条已记，此处是第二重独立确认）。

### 19.4 c1 的机身真身 = 点集 DMA，不是 V→S

- fp32 `x` 面 = **2048 × 3 × 4 = 24.6 KB/核**（L2447）；按 50 GB/s 量级 ≈ **0.49 µs** `[UNVERIFIED]` ⇒ 占机身 **0.699 的 70 %**。
- ⇒ **c1 的机身是 DMA 价。** 而 DMA 这条线本仓已闭：`v380-notab` 无表跨步 DMA **2.5~3.5× 慢**（`AGENTS §0.5` 第 5 条）；`pad8` 32 B 写粒度**不可删**（`AGENTS §9` 红线）。
- **⇒ c1 在本机身下没有剩余杠杆。**

### 19.5 两个副产品（都是有价值的正面知识）

1. **`VEC_QB = 16` 是一个从未被进入过的兜底钩子。**
   定义 `radius.cpp:447`；实际使用在 L487–491 / L604–629 的 `RadiusVecGateScan` / `RadiusVecGateScanHalf`。
   但 L3516/L3525 只在 `RadiusTile4Scan` **与** `RadiusGridScan` 都返回 false 时才轮到它；
   而 c1/c8 在 L3496 被 `RadiusSmallDirect` 接走、c7/c2 在 L3516/L3525 被 `RadiusGridScan` 接走 ⇒ **四格零次进入**。
   ⇒ **任何"把查询铺进 `VEC_QB` 宽度"的设计，在四个 µs 格上都是死路**（那条臂根本不跑）。
2. **`QM = GRID_QMAX = 512` 不是查询外层的真实步长**；真步长是 L1400 的 `qchunk`（`≤ min(2048/kk, 32)`）。
   查询维**已经向量化一半**（L1490 的 `for (q...)` 一次跑 `na` 条，`mcnt = na*al` lane），
   但 **`tbMax = min(4096/al, 2)`（L1488–1489）硬顶 2**，物理原因是 `oD2B`/`oTTB` 各只有 2×NB float（L1317–1318）与 `tailCap`（L1330）。
   ⇒ **「把查询铺宽」的现成旋钮是 `tbMax`，不是 `VEC_QB`，也不是 `QM`。**
   与 `AGENTS §0.7(a)` 的 `T_max = min(4, 4096 // al)` 一致 ⇒ **`al ≤ 1024` 时 `tbMax` 可以到 4。**
   ⚠️ **但这只惠及 c7/c2（`GridScan` 两格），而 c2 的机身 0.212 µs 本身就吃不到 −5 %** ⇒ 预期价值很低，除非与别的事合并。

### 19.6 战略后果（这才是本节的重点）

1. **µs 四格（c1/c2/c7/c8）在本机身架构下已贴地。** 它们合计还有 207.6 分亏空，但**这 207.6 分不是"优化不足"，是"架构不同"** ——
   榜 #2 的 `c1 = 5.283 µs` 比我们的地板 `6.471` 低 1.19 µs（`AGENTS §0.1` 第 3 条），说明**别人用的是另一套机身**（更少的核启动、更少 prep），不是在我们这套上少跑了一口气。
2. **⇒ 剩下的分只能从 ms 四格（c3/c4/c5/c6）出**，而且不是"调参数"级的量：
   `70 分`需要八格都 ≈ `1.19×`，而 c4 现在 `5.30×`、c6 `5.94×`、c5 `3.30×`、c3 `2.18×` ⇒ **必须做整数倍的算法族更换。**
3. **⇒ 与用户「每个 case 要特化」的指令完全一致**：通用内核在 µs 四格上已经到顶，在 ms 四格上还没分段。
4. **c6 是唯一一条"病因已确定到行、药方在本仓已被验证过"的线**：它因为运行时谓词 `spOK` 判假而掉进逐命中标量插入排序臂
   （直测 `spOK` 计数 c4 = 1047 / **c6 = 2**），而 L4993–4994 的注释记录了 c3 犯过同一个病、药方是「优先走整池排序 + 逐查询 bulk 压实」。
"""
t2 = t.rstrip('\n') + '\n' + SEC
assert '\r' not in t2 and '\ufffd' not in t2
assert not [c for c in t2 if ord(c) < 0x20 and c not in '\n\t']
b = t2.encode('utf-8')
io.open(P, 'w', encoding='utf-8', newline='\n').write(t2)
print('AFTER  bytes=%d lines=%d md5=%s' % (len(b), t2.count('\n') + 1, hashlib.md5(b).hexdigest()))
