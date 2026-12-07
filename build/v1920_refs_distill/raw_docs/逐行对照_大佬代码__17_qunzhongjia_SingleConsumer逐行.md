# 17 · qunzhongjia `SingleConsumerSwiGlu` 逐行（单消费者 Cube+向量同核协作）

> 本轮**逐行**读完 `single_consumer_swi_glu.h`（17–320，全文）。
> 这份回答的问题：**MIX_AIC_1_1 下，AIC 和 AIV 怎么共享同一个逻辑核号、UB 怎么精确到字节。**

---

## 一、实现方式

```
Run(): core_ = GetBlockIdx();
       // AIC:AIV 1:1: both processors have the same logical block index.（:126 原文）
       SharedPrimitivecbf5c24993 → col_/grp_/baseRow_（列块/组/起始行）
       AIC: PrepareWeights + 逐 I 发 Mmad；AIV: 逐 I 做 Epilogue
       Step<I> 编译期递归，Slot = I%4（workspace 4 槽）
Epilogue（AIV）: WaitFlag<MTE2_V(vEv)> → bias 加 → σ 链 → V_MTE3 → 存出
```

`Groups = Cores / TN`（核按列块分组），`M = (Groups==4 ? 512 : (Groups==10 ? 8192 : 4096))`——
**M 总量是从组数推出来的编译期常量**（shape 反写进模板）。

---

## 二、好在哪里

1. **1:1 混合的核号映射**：`MIX_AIC_1_1` 下 AIV 不需要 `core_/2`（那是 1:2 的事），
   AIC 与 AIV 天然同号 ⇒ workspace 的 4 槽布局 `(core*4+Slot)*2*Plane` 两边算出同一个地址。
2. **五级容量 `static_assert` 一条不少**（`:61-65`）：
   L0A `TM*D*2 ≤ 64K`、L0B 半槽 `N*D*2 ≤ 64K`、L0C `2*TM*N*4 ≤ 128K`、
   UB `((2*InSlots+3+OutSlots)*Cap + 2*N)*2 ≤ 192K`（InSlots=OutSlots=3）。
   **UB 预算是公式，不是逐缓冲清单**——改一个槽数，公式自动重算。
3. **不均匀 TM 起步**（`StepGroupFour`，`:149-150`）：`I==0 → TM=32, rowOff=0/32/80`——
   第一拍用小块（32 行）**让流水更早出第一块 C**，后两拍 48 行。3 拍覆盖 128 行。
4. **存出与预取的交错**（`EpilogueStage1de823e0 :252-255`）：
   `SetFlag<V_MTE3>` → **PrefetchTile(下一块输入)** → `WaitFlag<V_MTE3>` → DataCopy 存出。
   预取插在存出事件的 Set/Wait 之间 ⇒ **MTE2 预取与 MTE3 存出就绪重叠**。
5. **mask 惰性设置**：`if constexpr (N != 128U) SetVectorMask(...)`——
   N=128 时全量 mask 是默认值，**能不设就不设**。

---

## 三、不容易想到的

1. **`LocalTensor(pos, offset, count)` 的 offset 单位是字节**。
   证据：本文件 `:306-309`——`u(VECCALC, 66048U + Cap*sizeof(T), Cap)`：g 占 `Cap*sizeof(T)`
   字节，u 紧跟其后；若 offset 是元素，这里就错位了。再用 ceprei `RunFixedGemv` 交叉验证：
   `wh(0,2048)` 2048 个 half=4096 字节，`xh(4096,…)` 正好紧接——**两份代码一致指向"字节"**。
   ★ 我方文档此前从未写明这一点，容易踩。
2. **`if constexpr (I == 0 && Iterations > 4)` 才发 `SharedConsumed`**（`:220-222`）：
   消费者通知只在第一拍发——后面每拍的"槽腾空"由别的机制顺带完成，**通知次数也是流水线的一部分**。
3. **`SplitL0B` 决定存出走哪个 stage**（`:311-315`）：L0B 装不下整块时，
   存出前要先做一次平面重排（`EpilogueStage368944e2` 里 `SetFlag/WaitFlag<V_MTE3>` 成对 + 先 Prefetch）；
   装得下走直存。**同一类，两条存出路径**，由编译期容量判定选择。

---

## 四、容易想错的

| 陷阱 | 正解 |
|---|---|
| 1:1 混合也做 `core_ /= 2` | 只有 1:2 才除；1:1 下两边天然同号 |
| UB 预算逐缓冲手加 | 写成 `((2*In+3+Out)*Cap + 2N)*sizeof(T)` 的**公式**并 `static_assert` |
| `LocalTensor` 偏移按元素算 | **按字节**（两个独立代码库交叉验证） |
| 每拍都发"槽已消费"通知 | 只在 `I==0 && Iterations>4` 发一次；通知也是调度资源 |
| 每个 iteration 用同一 TM | 起步拍用小块（32），先出第一块 C，后拍补大块（48+48） |
| mask 每条指令都设 | `N==128` 全量 mask 是默认值，`if constexpr` 能省则省 |

---

## 五、同步进手册

已写入：R5 追加（`LocalTensor` 偏移单位是字节 / 1:1 不除核号 / 不均匀 TM 起步 / mask 惰性）；
R4 补一条"UB 预算公式化"指引（归入 K 类之外的 E 类注记）。
