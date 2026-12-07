# 10 · ceprei_Tnx 的 Cube 引擎逐行拆解（`KernelSwiGluDirectCv`，74–2425 行）

> 这是 `03_ceprei_Tnx_SwiGLU.md` 的续篇。上一篇只到"入口 + 分派 + 三个 Run*"，
> 这一篇是**真正的手写 Cube 流水**。
> 读的范围：函数清单（40 个）＋ `RunSlabPipelineM`(1087–1268) **全文逐行** ＋
> `RunResidentTile` 头(1270–1280) ＋ 关键常量/事件 ID 的全局 grep。
> 仍未逐行：`RunBasicTileBulk` / `RunBulkTileWPK` / `RunCombinedTile` / `GroupProjectionTile`
> （合计约 900 行，机制与 `RunSlabPipelineM` 同族）。

---

## 1. 先看它的"内存地图"：L1/L0 全靠常量偏移手算

`RunSlabPipelineM`（`:1107-1112`）：

```cpp
DataCopy(LocalTensor<T>(TPosition::A1, kA1_0, kBM * kSlabK), xGm_, pa);   // A 的 L1 slot0
DataCopy(LocalTensor<T>(TPosition::B1, kW1_0, kBN * kSlabK), w1Gm_, pb);  // W1 常驻
DataCopy(LocalTensor<T>(TPosition::B1, kW2_0, kBN * kSlabK), w2Gm_, pb);  // W2 常驻
```

- `kA1_0` / `kA1_1`：A 在 L1 的**双缓冲**两个槽（ping-pong）。
- `kW1_0` / `kW2_0`：W1/W2 **只搬一次就常驻**（因为 `mBlocks` 循环里 W 不变）。
- L0A：`kL0A_0` / `kL0A_1`；L0B：`kL0B_10/11`（W1）、`kL0B_20/21`（W2）——**两套 ping-pong**。

★ 对比我方：`InitBuffer` 交给 TPipe 分配，地址不可见；**他连 L1/L0 的偏移都自己算**，
所以能在"W 常驻 / A 双缓冲 / L0 双缓冲"三层同时 ping-pong，而不担心 TPipe 把地址排错。

---

## 2. 事件 ID：四组管道各占一段（这是硬约束，不是风格）

同一个函数里四组事件：

| 管道对 | 用的 ID | 代码 |
|---|---|---|
| `MTE2_MTE1`（L1 搬完 → L0 可读） | `0/1`（= slot） | `:1113` `SetFlag<MTE2_MTE1>(EVENT_ID0)`；`:1138` `SetFlag<MTE2_MTE1>(nextSlot)` |
| `MTE1_MTE2`（L0 读完 → L1 可覆盖） | `2/3`（= 2 + slot） | `:1123` `WaitFlag<MTE1_MTE2>(2 + nextSlot)`；`:1237` `SetFlag<MTE1_MTE2>(2 + slot)` |
| `MTE1_M`（L0 装好 → Mmad 可发） | `4/5`（= 4 + l0slot） | `:1185` `SetFlag<MTE1_M>(4 + l0slot)`；`:1191` `WaitFlag<MTE1_M>(4 + prevSlot)` |
| `M_MTE1`（Mmad 读完 → L0 可覆盖） | `6/7`（= 6 + l0slot） | `:1160` `WaitFlag<M_MTE1>(6 + l0slot)`；`:1206` `SetFlag<M_MTE1>(6 + prevSlot)` |
| `FIX_M`（Fixpipe 读完 C → Mmad 可覆盖 C） | 只用 `EVENT_ID0`，靠 `fixPending_` 串行化 | `:1188` / `:1253` |

文件头（`tiling_key_swi_glu.h:45-48`）的原话：

```
Every pipe pair owns a distinct EVENT_ID range (MTE2_MTE1 0/1, MTE1_MTE2 2/3,
MTE1_M 4/5, M_MTE1 6/7) -- sharing IDs across pairs mis-pairs hardware
events in this pipeline depth and triggers aicore MPU faults.
```

★ **这条是"硬事件对"能不能用的分水岭**：
我方 v137 在 swiglu 上用 `FetchEventID` 取 ID 后 T6 WA 100%，原因就是**与 TQue 内部事件撞 ID**；
cepri 的解法不是"避开事件对"，而是**给每组管道划死一段 ID**，物理上不可能撞。

---

## 3. `havePrev` 延迟发射：把 L1→L0 的延迟藏进上一次 Mmad

`:1146-1150` 的注释就是设计意图：

```
c115: load-ahead software pipeline (same shape as the WP engine's proven havePrev
deferral): each iteration issues chunk u's LoadData, then emits the PREVIOUS
chunk's Mmad pair, so the L1->L0 latency hides behind the previous cube
execution instead of stalling on MTE1_M right after issuing the loads.
```

代码骨架（`:1155-1213`）：

```cpp
for (sub = 0; sub < nSub; ++sub, ++gsub) {
    ... LoadData(a2, a1, la);            // ① 搬第 sub 块到 L0A
    ... LoadData(l0w1, w1, lb);          // ② 搬 W1 第 sub 块到 L0B
    SetFlag<MTE1_M>(4 + l0slot);         // ③ 标记"这块装好了"
    if (havePrev) {
        WaitFlag<MTE1_M>(4 + prevSlot);  // ④ 等**上一块**装好
        Mmad(c1, aP, w1P, mp);           // ⑤ 发上一块的 Mmad（mp.unitFlag=2）
        Mmad(c2, aP, w2P, mp);
        SetFlag<M_MTE1>(6 + prevSlot);   // ⑥ 上一块的 L0 现在可以回收
    }
    prevSlot = l0slot; prevKt = kt; prevFirst = first; havePrev = true; first = false;
}
// 循环外再补一发（尾块），unitFlag=3
```

**三个细节值得单独记**：

### 3.1 `unitFlag = 2` 中段 / `= 3` 收尾

```cpp
mp.unitFlag = 2U; // c115: mid-chain; the tail pair is last
...
mp.unitFlag = 3U; // c115: tail pair completes the accumulation (0b11 / FIX wait)
```

`unitFlag` 的两位：bit0 = "本 Mmad 是这一串的最后一发"，bit1 = "允许 Fixpipe 硬件消费"。
中段用 `2`（不宣告结束），最后一发用 `3`（宣告 + 允许 FIX 直接接），
于是 **Fixpipe 不必等一条 `M_FIX` 事件就能开跑**（`:1244` `fp.unitFlag = 3U` 与之配对）。

### 3.2 `cmatrixInitVal = prevFirst`

```cpp
mp.cmatrixInitVal = prevFirst;   // 第一块：C 直接覆盖；后续块：C 累加
mp.cmatrixSource = false;
```

省掉了"先把 C 清零"的一整轮写。**第一发覆盖、后续累加**，是手写 Mmad 必备的一招。

### 3.3 只在"fractal 数 < 10"时补一道 M 屏障

```cpp
if (mp.unitFlag != 3U && (mp.m / 16U) * (mp.n / 16U) < 10U)
    PipeBarrier<PIPE_M>();
```

**这条是硬件行为，不读代码绝对想不到**：当 `(m/16)*(n/16) < 10`（fractal 对太少）时，
连续两发 Mmad 之间有写后写风险，需要显式 `PIPE_M` 屏障；fractal 多时硬件自己会排。
★ 判据可以复用：**小 tile 连续 Mmad 必须补 `PIPE_M`，大 tile 不要补（补了白等）。**

---

## 4. Fixpipe 直写 workspace + 提前放行 AIV

`:1238-1254`：

```cpp
FixpipeParamsV220 fp{};
fp.nSize = nTake;  fp.mSize = mTake;
fp.srcStride = mAl;                 // C 在 L0C 的行距（按 16 对齐后的 m）
fp.dstStride = workspacePitch_;     // ★ 写到 GM 时的行距（workspace 的 pitch）
fp.quantPre = QuantMode_t::F322F16; // fp32 → fp16 白送
fp.unitFlag = 3U;                   // c113: 硬件消费最后一发 Mmad 的 unit flag
const uint32_t cOff = mb * kBM * tiling_.n;
Fixpipe(zBase_[PlaneOffset(0U, cOff)], c1, fp);   // z1 平面
Fixpipe(zBase_[PlaneOffset(1U, cOff)], c2, fp);   // z2 平面
if (!DUAL_VECTOR && mb == 0U && SWIGLU_EXPERIMENT_C5_SPLIT_READY != 0) {
    CrossCoreSetFlag<2, PIPE_FIX>(kSplitReadyId);  // ★ 第一批行算完就放行 AIV
}
SetFlag<FIX_M>(EVENT_ID0);
fixPending_ = true;                 // c114: 延后一拍再等
```

**四个动作**：
1. `dstStride = workspacePitch_` ≠ `nSize`，说明 **workspace 里 z1/z2 是按"平面 + pitch"布局的**，
   不是紧排——这样 AIV 侧读的时候可以用固定 stride 取行，不用重排。
2. `quantPre=F322F16`：降精度在 Fixpipe 里完成（与 qunzhongjia/seu 一致，三家都这么干）。
3. **`mb == 0` 就放行 `kSplitReadyId`**：第一批 `kBM` 行一算完，AIV 立刻开始做 epilogue，
   与后续 `mb` 的 Mmad 重叠。这是"v-split"（按行分段的 AIC/AIV 流水）。
4. **`fixPending_` 延迟等待**：`SetFlag<FIX_M>` 之后不当场 `WaitFlag`，
   而是等到**下一轮的第一次 Mmad 之前**才等（`:1187-1190`）。
   ⇒ Fixpipe 排空与下一次 L1→L0 搬运重叠。

★ 我方 `swi_glu.cpp` 的 `Fixpipe` 计数是 **0**（全靠 `Mmad` 之后 `Cast`）。
仅这一项，就少了一条"降精度 + 直写 + 硬件消费 unitFlag"的整链优化。

---

## 5. 收尾：把在飞的事件全部等回来

`:1256-1267`：

```cpp
if (mBlocks >= 1U) WaitFlag<MTE1_MTE2>(2 + ((mBlocks - 1U) & 1U));
if (mBlocks >= 2U) WaitFlag<MTE1_MTE2>(2 + ((mBlocks - 2U) & 1U));
if (gsub    >= 1U) WaitFlag<M_MTE1>(6 + ((gsub    - 1U) & 1U));
if (gsub    >= 2U) WaitFlag<M_MTE1>(6 + ((gsub    - 2U) & 1U));
```

**为什么必须等**：`SetFlag`/`WaitFlag` 是成对的硬件计数器。如果函数结束时还有 `SetFlag` 没被 `Wait`，
计数器会**残留**，下一次 kernel 调用（或同一次调用的下一条路径）就会"多等一次"或"错配"。
★ 这是硬事件对最容易被忽略的收尾义务：**每个 SetFlag 都要有对应的 WaitFlag，包括循环外的尾部**。
我方 v137 的 WA 100%，除了 ID 冲突，"尾部没等干净"也是嫌疑之一。

---

## 6. 与我方 Cube 路径的逐项对照

| 项 | ceprei | 我方 |
|---|---|---|
| L1/L0 分配 | 常量偏移手算，三层 ping-pong | `InitBuffer` 托管，单层 |
| 事件 ID | 四组管道各占 0/1、2/3、4/5、6/7 | `FetchEventID` 现取，与 TQue 池混用 |
| Mmad 流水 | `havePrev` 延迟发射（搬第 u 块、发第 u-1 块） | 顺序 搬→发→等 |
| `unitFlag` | 中段 2、尾段 3，Fixpipe 硬件消费 | 未设 |
| `cmatrixInitVal` | 首块覆盖、后续累加 | 未用（依赖 Cast 后处理） |
| 小 tile 屏障 | `(m/16)*(n/16)<10` 才补 `PIPE_M` | 无此判据 |
| 降精度 | `Fixpipe quantPre=F322F16` | `Mmad` 后 `Cast` |
| AIC→AIV 放行 | `mb==0` 即 `CrossCoreSetFlag`（v-split） | 全算完再给 |
| 尾部事件 | 显式等回最后 2 个 slot | 未处理 |

**结论**：差距不在"会不会写 Mmad"，而在**把 Mmad 当成一条流水线来编排**：
搬运、发射、降精度、放行、回收、收尾，六个动作全部错开一拍。
我方是"六步串行"，他是"六步流水"。

---

## 7. 可以直接搬到我方的四条（按风险从低到高）

1. **`Fixpipe unitFlag=3 + quantPre=F322F16`**：替掉 `Mmad` 后的 `Cast`，风险最低。
2. **`cmatrixInitVal = (首块)`**：省一次 C 清零。
3. **小 tile 补 `PIPE_M`**：`(m/16)*(n/16) < 10` 时补，否则不补——修复"小 case 偶发 WA"。
4. **`havePrev` 延迟发射**：改动最大，但收益也最大（L1→L0 延迟完全隐藏）。
   移植时必须同时做 §5 的收尾等待，否则会留残旗。
