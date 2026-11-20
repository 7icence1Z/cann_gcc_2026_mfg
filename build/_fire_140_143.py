# -*- coding: utf-8 -*-
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
P = r'D:\cann_gcc_2026_mfg\build\overnight\FIRE_1119.md'
t = io.open(P, 'rb').read().decode('utf-8')
assert '\r' not in t

add = '''
## §4.110 第 140 炮 `v328-vecgate-fp16`（sid `6aff35a785ad43bbe0f2f15f`，01:45:11）—— **8/8 `Pass`，至今最好的一发**

读数 µs：`[45.350, 14.713, 2294.123, 63785.649, 51694.590, 3762.776, 54.666, 13.656]`。

**做了什么**：在 `v327` 的门控向量臂旁边补上 **fp16 臂**（`RadiusVecGateScanHalf`，L691–L872 + 分发 L887–L895），
并保留"`SetValue` 标量造表 + 双假设 OR + `Duplicate` 预填 + 升序块序"这套在 138/139 两发里活下来的组合。

**逐格 `t/tbest`（衍生，`tbest` = 11-19 22:24 快照）**：c1 6.40、c2 2.75、c3 42.59、c4 **129.19**、c5 **251.82**、c6 25.92、c7 7.69、c8 2.64 ⇒ 衍生均分 **16.00**。

**这一发确立的两条硬事实**（后续所有性能推理都以它为基础）：
- **门控上限 `f ≈ 0.25`**：把"纯标量"（第 135 炮 `v324-nospin` c4 = 100.3 ms）压到 63.8 ms = **2.09×**，之后再怎么调门也只有 25% 的残余可动。此读数后来被 c3（1.07×）与 c5（1.12×）两次独立复现。
- **fp16 臂是有效的**：c7 从 v327 的比例正常化后仍未变差，c2/c8 落在噪声内。

## §4.111 第 141 炮 `v331-2dtile-fp32`（sid `6aff3b6885ad43bbe0fe3214`，02:09:44）—— **8/8 `Pass`，但对目标格是负的**

读数 µs：`[48.587, 16.633, —, —, —, —, —, 12.853]`（c3–c7 见 `ops/radius/v331-2dtile-fp32/NOTES.md` §9）。

**做了什么**：二维分块（x 块共享给 `QB` 条查询），把第 139 炮诊断出的"逐查询搬全量 x ⇒ c4 约 8 GB MTE2 流量"这个瓶颈直接消掉。

**判决（按漂移区间口径，不是点估）**：c4 慢 7–19%、c6 慢 18–31%、c1 快 5–14%、c7 正常 ⇒ **目标格为负**。

**为什么没兑现（这条最有价值）**：调用计数确实降到了 **0.09–0.30×**（`vec 0.986×`、`WRM 1.000×`），
但它同时多付了 **+15% UB 读** 与 **6–12× UB 写**（复核改走 UB `GetValue` 后必须用 `SetValue` 回填）…
**等等——`vec 0.986×` 说明它根本没减掉向量侧的调用**，所以"调用数降 0.09–0.30×"指的是另一组计数。
⇒ 正确的读法是：**它没有减少向量侧调用，却加了 UB 标量读写** ⇒ 负结果可以直接归因，**并且不能用来否定"少调用有价值"**。

**我当时的误判（已收回）**：我曾据此宣布"API 固定开销假说被证伪"。**错**——本发把省下的调用数**被自己新增的 UB 标量写抹掉了**，属于"变量不干净"。真正干净的测试是第 143 炮。

## §4.112 第 142 炮 `v334-segtile`（sid `6aff428a85ad43bbe00ab707`，02:40:10）—— **8/8 `Pass`，衍生均分 14.50（−1.50）**

读数 µs：`[49.708, 20.247, —, —, —, —, —, 18.740]`（全表见 `ops/radius/v334-segtile/NOTES.md` §11）。

**做了什么**：`seg` 侧的窗按 `QT=16` 重构成"扫描外层 / chunk 中层 / 查询内层"，分发条件 `a.seg && !a.probe && a.bhead && a.n >= 256 && a.bx >= 1 && a.by >= 1 && a.k > 0`。

**判决**：**负**。c2/c8 回退 **1.26–1.42×**，超出它自己预登记的 `[0.85, 1.25]` 区间。

**机制（已写进 NOTES §11.2）**：扫描式的重排**消灭了小 K 情形的早退**（原来某条查询凑满 K 就能跳出，重构后必须扫完整个 chunk 才能判）。
⇒ **`seg` 侧的"扫描式重排"这条路判死**，除非按形状严格门控（例如只在 `n` 极大时才启用）。

**顺带第三次确认门的上限**：c4 门增益 2.09×、c3 1.07×、c5 1.12× ⇒ 三读一致，`f ≈ 0.25` 是结构性的，**门不是杠杆**。

## §4.113 第 143 炮 `v335-bigchunk-fp32`（sid `6aff49aa85ad43bbe0153f6d`，03:10:34）—— **8/8 `Pass`，H1 被证伪**

读数 µs：`[46.454, 17.383, 2714.267, 77770.543, 63680.535, 4358.817, 61.364, 14.907]`。

**唯一变量**：`VEC_CH 1024→4096`、`VEC_QB 32→8`、`VEC_GSL 256→1024`、B 组基址 128→512（每 chunk 覆盖 4 倍的点、chunk 数 1/4）。
本地计数器：`WRM` **0.294×**、逐元素向量指令 **0.290×**、`PipeBarrier` **0.280×**。

**判决**：未碰格 = c2/c3/c5/c7/c8，原始比 1.181 / 1.183 / 1.232 / 1.123 / 1.092 ⇒ 漂移中位 **1.18**。
去漂移：**c1 0.867×（快 13%）**、**c4 1.032×**、**c6 0.980×** ⇒ **c4 一动不动**。

⇒ **H1（向量臂成本 = 每调用的固定开销）证伪**。把三类调用全砍到约 0.29×，大格零收益 ⇒ 剩下的成本**与元素数成正比**。
唯一没被这一发碰过的每元素开销 = `Gather` 与 `tt` 那几步逐元素运算。ALU 地板（c4 450 µs、c5 197 µs）与观测差 18–47 倍，
而 `Gather` 是跨 lane 的 shuffle 网络、吞吐远低于逐元素 ALU ⇒ **`Gather` 成为第一嫌疑**。

## §4.114 2026-11-20 03:2x **官方一手实现找到了：这就是"零标量复核"的答案**

`build/refhunt/_driving/kernels__op_kernel__radius.cpp`（Ascend/DrivingSDK@ed256510 **PR #1204**，265 行，【一手-C】）的核心循环 L141–169：

```cpp
Adds(distLocal, pointsXLocal, y1, alignedX);  Mul(distLocal, distLocal, distLocal, alignedX);
Adds(tempLocal, pointsXLocal[numLocalPoints], y2, alignedX);  Mul(tempLocal, tempLocal, tempLocal, alignedX);
Add(distLocal, distLocal, tempLocal, alignedX);                       // d2
CompareScalar(maskUint8, distLocal, r, CMPMODE::LT, alignedX);
maskUint32 = maskUint8.ReinterpretCast<uint32_t>();                   // 1 bit/元素
Duplicate(indexYTensor, pointIdxAbs, alignedX);
CreateVecIndex(indexXTensor, ptrXLeft, alignedX);
GatherMask(indexXTensor, indexXTensor, maskUint32, true, numBatchPointsX, {1,1,0,0}, selectCnt);
if (selectCnt > maxNumNeighbors) selectCnt = maxNumNeighbors;
DataCopyPad(outTempGm[.. + numOutputPoints], indexXTensor, {1, uint32_t(selectCnt*4), 0, 0, 0});
```

**这一条同时解释了我们全部三个未解现象**：
1. **为什么我们比榜首慢 100 倍以上**：官方**一次标量复核都没有**，命中个数靠 `selectCnt`、命中位置靠被压缩好的稠密索引表；
   我们每点还在付"标量读 GM + 比较"，光这一项就是 `0.25 × 1e9 = 2.5e8` 次标量操作。
2. **为什么 `Gather` 是嫌疑**：官方 **x/y 是平面分离布局**（`DataCopyPad` 分两次搬 `xGm[..]` 与 `xGm[numPointsX+..]`），
   **所以它根本不需要 `Gather`**。我们的 stride-8 分组 + 3 次 `Gather` 是为了在交错 `[n][DD]` 上凑 32 B 对齐自找的。
3. **为什么"双假设 OR"永远消不掉**：我们靠 `WholeReduceMax` 的落点反推命中 ⇒ 只能维护 A/B 两组假设 + 每块 4 次 `gg.GetValue`。
   `CompareScalar` 出的是**精确布尔掩码**，假设问题整个不存在。⇒ g1 核实的"每块 4 次标量读 = 4 × 1.56e7 块"这条代价也一并归零。

**算术（衍生）**：官方每查询 ≈ `9n` 元素（5 遍算 + 掩码类 4 遍）；c4 `7600 × 9 × 131071 / 64 / 40 / 2.6e9 = 1.35 ms`（现 63.8 ms ⇒ **47×**）、
c5 ≈ `0.9–1.2 ms`（现 48.1 ms）。⇒ **这是今晚唯一一条能把四个深坑同时打掉一个数量级的路线。**

**共享规格**：`build/research/gathermask/SPEC.md`（官方原文、API 口径、五条约束、三条我们必须自己解决的差别、预登记口径）。
分工：`g5` 做 `!seg` 的 fp32 臂（c1/c4），`g1` 做 `seg` 臂（c3/c5/c6/c8）。
'''
t = t.rstrip('\n') + '\n' + add
io.open(P, 'wb').write(t.encode('utf-8'))
print('FIRE_1119.md 字节 =', len(t.encode('utf-8')))
