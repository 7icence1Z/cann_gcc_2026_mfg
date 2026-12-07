# 15 · ceprei 极小路径逐行：`RunSingleKFast`（AIC）+ `FinishTinyRaw`（AIV）+ `ProcessTiny`

> 本轮**逐行**读完 `swi_glu.cpp:186-386`（RunSingleKFast 全文 / FinishTinyRaw 全文 / ProcessTiny 全文）。
> 这是 key 系"极小 case"的 AIC/AIV 1:1 分工样本。

---

## 一、实现方式

```
ProcessTiny（每个 blockIdx 一个 tile）
 ├─ AIC：RunSingleKFast()   —— K 整段进 L0，两发 Mmad（W1/W2 各一）+ 两发 Fixpipe
 └─ AIV：FinishTinyRaw()    —— 两平面各做一次 bias+SiLU，最后 pack 写回
```

AIC 侧（`:186-258`）：

```cpp
DataCopy(w1, w1Gm_, wp);                 // W1 先走
// Flag 0 covers W1 and X: MTE2 is in-order, so X completing implies W1.
SetFlag<MTE2_MTE1>(EVENT_ID0);           // ← 一面旗罩两个 DMA
DataCopy(ap, xGm_, xp);
// W2 is not needed until the second Mmad. Issue it after X and only join its
// flag before the B2 load, so plane0 starts one DMA earlier.
DataCopy(w2, w2Gm_, wp);
SetFlag<MTE2_MTE1>(2U);                  // ← W2 的旗晚挂
...
Mmad(c1, a2, b20, mp);   Fixpipe(c1);   CrossCoreSetFlag<2, PIPE_FIX>(0U);
WaitFlag<MTE2_MTE1>(2U); LoadData(b21, w2); Mmad(c2, a2, b21, mp);
Fixpipe(c2);             CrossCoreSetFlag<2, PIPE_FIX>(1U);
```

AIV 侧（`FinishTinyRaw :262-371`）：编译期 UB 地图 + `static_assert(host 与 kernel 一致)`
→ 两次"取平面 → bias 广播加 → Counter 模式 SiLU" → pack 写回。

---

## 二、好在哪里

| 手法 | 说明 |
|---|---|
| **一面 MTE2 旗罩两个 DMA** | MTE2 在核内**按序完成** ⇒ X 完成蕴含 W1 完成，省一次 Set/Wait |
| **W2 的旗晚挂** | W2 第二发 Mmad 才用 ⇒ 先发 W1/X，让 plane0 的 DMA 早一格出发 |
| **算 padded 列、只写有效列** | `mp.n = na`（对齐后），`fp.nSize = nUse_`；注释原文："Extra columns stay inside this tile's workspace pitch and are never read"，AIV 丢弃图丢掉脏列 ⇒ Fixpipe 每行流量仍 N×2B |
| **Fixpipe 后立刻 `CrossCoreSetFlag<2,PIPE_FIX>(0)`** | plane0 一落盘就放行 AIV ⇒ **plane0 的 epilogue 与 plane1 的 cube 重叠**（1:1 分工的流水） |
| **Q24 定点除法造行号** | `reciprocal = ((1<<24)+cols-1)/cols; row = (idx*recip)>>24`；注释证明 `rows≤64, 17≤cols≤64` 时**精确**。用乘移代替除法生成 pack 索引 |
| **一次 Cast 罩两块 bias** | `Cast(bias, bh, NONE, 64+cols)`：b1 在 [0,cols)、b2 在 [64,64+cols)，中间没用到的 lane 不读，b2 仍 32B 对齐 |
| **Counter mask 一次配 4 条** | `SetMaskCount + SetVectorMask<float,COUNTER>(count)` 罩住 Muls/Exp/Adds/Div 整条 SiLU 链（与 qunzhongjia 的 GateCounter 同源） |
| **`SetFlag<V_MTE2>` 提前放行** | 第一次 `Cast(z, stage)` 后 half stage 就空了 ⇒ MTE2 可以开始搬 plane1，SiLU 继续算 |
| **pack 用 Gather 收尾** | `Gather(stage, out, indices, 0, flatCount)` 把 padding 挤掉再落盘，行距差 `(pitch-cols)*sizeof(T)` 已编进索引 |

---

## 三、不容易想到的

1. **`CreateVecIndex` 被弃用**：注释原文 "CreateVecIndex uses GetTPipePtr() on 2201; seed and
   grow explicitly"——它内部走 `GetTPipePtr()`，某些平台版本有兼容问题，于是**手搓倍增链**
   （8 个种子 → `Adds` 翻倍）。snnu fire 的 `FastArithProg` 是**同一个解法的独立再发现**。
2. **Q24 定点的适用边界要证明**：`(1<<24)/cols` 在 cols≤64 时误差 <1 LSB，
   所以 `floor(i/cols)` 精确——**这个证明写在注释里**，不证就别用。
3. **AIC/AIV 的握手是"每平面一个旗"**（0/1），不是"整 tile 一个"：
   AIV 等 flag0 → 处理 plane0（同时 AIC 已在做 plane1）→ 等 flag1 → 处理 plane1。
   **粒度切到平面级才有重叠**，整 tile 一个旗就串行了。
4. **host 与 kernel 的 UB 布局用 `static_assert` 互锁**
   （`indexOff + E*sizeof(uint32_t) == SWIGLU_TINY_RAW_UB_BYTES`）：
   两边各写一份布局，谁改了谁编译失败——**布局漂移在编译期暴露**。

---

## 四、容易想错的

| 陷阱 | 正解 |
|---|---|
| "MTE2 完成要等所有 DMA" | 同核 MTE2 **按序**，后发者完成即蕴含先发者完成——一面旗可以罩多个 DMA（但要写注释说明依赖链） |
| "对齐后的列必须写回" | 算 padded 列（Cube 粒度要求）+ Fixpipe 只写有效列（`nSize=nUse_`），padding 留在 workspace 里不读 |
| "SiLU 要逐 repeat 设 mask" | Counter 模式一次配置罩 4 条指令；用完 `SetMaskNorm+ResetMask` 还原 |
| "bias 广播要先 Duplicate" | `Add(z, z, b1, cols, rows, {1,1,1,rowStride,rowStride,0})`——src2 的 repStride=0 就是广播，不用先造 ones |
| "行号用 `%` / `/` 算" | 小 case 上除法也贵：Q24 乘移（需证明精确）或 Gather 索引表 |
| "pack 要第二块缓冲" | Gather 原地写回 stage（out 的 half 视图），不另开块 |

---

## 五、与我方的对照

我方 swiglu 的 tiny 路径（`ProcessTinyT6`）是**纯 AIV**：2 条 `InitBuffer` + 队列 + 事件。
ceprei 的 tiny 是 **AIC 出两个平面 + AIV 做门控**，用 `CrossCoreSetFlag(0/1)` 做平面级流水。
差距的根源不是指令数，是**把 Cube 用在了"看起来只配用向量"的小 case 上**——
只要 `m*n*k` 过了某条线，AIC 两发 Mmad 就比 AIV 一串 Cast 便宜。
★ 这条线的具体位置：key 系判定是 `totalOutputs ≤ 512 && !(k==256 && m==1)`（host `:487-488`）。
