# 18 · qunzhongjia `SwiGluCubeImpl` 逐行（官方 Matmul 的"正确用法"模板）

> 本轮**逐行**读完 `swi_glu_cube_impl.h`（17–397，全文）。
> 这份回答：**当选择用官方 `Matmul` 时，怎么把它用到极限**——与 ceprei"完全手写"是两个流派。

---

## 一、实现方式

```
Init:  AIC 用官方 mm（SetSingleShape/SetOrgShape/SetHF32(false)）；AIV 建 5 TQue + 6 TBuf
       padded_ 模式额外规划 paddedX/W1/W2 三块 GM 工作区 + packRows_=4096/computeD_
Process:
       AIV 先 PackMatrix（把 X/W1/W2 补齐进 GM 工作区）→ SyncAll → CrossCoreSetFlag(0x4) 放行 AIC
       循环 task：AIC 四槽握手 WaitConsumed→Projection(IterateAll 写 workspace)→SignalReady
                  AIV WaitReady→Epilogue→SignalConsumed
       收尾 AIC 把未清的槽 WaitConsumed 排空
```

---

## 二、好在哪里（5 条可直接抄）

1. **`TQueBind<VECIN, VECOUT, 1> packQ_`**（`:60,171`）——**双向绑定队列**：
   PackMatrix 里 Alloc→（搬入/补零）→EnQue→DeQue→搬出→Free，
   一条队列同时承担"进"和"出"两个方向的节流。绝大多数代码只会用 TQue 单向。
2. **`mm.SetHF32(false, 0)`**（`:150`）——**显式关掉 HF32**（fp32 矩阵乘的加速模式）。
   精度口径是题目给的，HF32 默认状态不能假设，必须显式钉死。
3. **`SetTail + SetOrgShape + IterateAll(workspace)` 组合**（`:284-293`）：
   每个任务用 `SetTail(rows, cols, computeD_)` 收缩本任务的真实尺寸，
   `SetOrgShape(taskM, matmulN, computeD, computeD)` 固定原始布局（merged 时 `matmulN=2N`），
   `IterateAll(slots_[off], false)` 同步写 GM 工作区。**官方库也能"每任务定制形状"**。
4. **PackMatrix 预补齐换矩形**（`:253-278`）：K 不整齐（d 与 dAlign 不等）时，
   **先把 X/W 补齐成矩形搬进 GM**，让 MMAD 侧永远面对矩形——用一次 GM 流量换掉
   "ragged K 分支"。补零走 `Duplicate + FetchEventID(V_MTE3) 成对`（`:268-271`）。
5. **AIV 双子块分摊行**（`:343-348`）：`halfRows=(rows+1)/2; begin=sub_*halfRows`——
   `GetSubBlockIdx()` 的两个 AIV 子块各做一半行，**负载按行分而不是按列**。

---

## 三、不容易想到的

1. **预补齐是"负优化"还是"正优化"取决于形状数量**：只有少数 ragged 形状时，
   预补齐的 GM 往返 < 每任务做 ragged 分支的成本。他们用 `padded_` 模板参数把两种都保留，
   host 侧按形状选——**不是二选一，是都留着按形状路由**。
2. **四槽握手的第一批不等待**（`:187-189`）：`if (local >= kSlotCount) WaitConsumed(slot)`——
   前 4 个任务直接灌满，从第 5 个才开始等消费。这与 ceprei 的 `I>=4 才 Wait` 同构，
   **"先灌满再节流"是跨核 4 槽流水通式**。
3. **收尾必须排空所有在飞槽**（`:239-243`）：AIC 循环结束后把 `Min(local, 4)` 个槽逐个
   `WaitConsumed`——**不知道哪些真的在飞就全等一遍**，代价是一次空等。
4. **merged 布局改变所有偏移**：`merged_` 时 C 是 `[TM, 2N]` 连续，
   `up` 平面的偏移从 `+plane_` 变成 `+taskN_`（`:358`），`matmulN=2N`——
   **拼宽之后，所有下游偏移都要跟着改**，漏一处就是读错半张矩阵。

---

## 四、容易想错的

| 陷阱 | 正解 |
|---|---|
| HF32 状态默认即可 | **必须显式 `SetHF32(false,0)`**，否则 fp32 精度口径可能不成立 |
| ragged K 直接在 MMAD 里处理 | 少量形状时**预补齐更便宜**；大量形状时反过来——用模板参数两种都留 |
| IterateAll 异步 | 注明 `IterateAll(slots_, false)` 第二参数 false = **同步**；之后还跟一道 `PipeBarrier<PIPE_ALL>` |
| 子块按列分摊 | 按**行**分（`halfRows`），bias/输出按行连续更好写 |
| 输出连续 DataCopy | `DataCopyExtParams{nr, cols*2, 0, (d_-cols)*2, 0}` 第四参数是 **GM 侧行间跨**——单位字节 |

---

## 五、定位：这是"官方库流派"的天花板

- ceprei（13/16 号）：全手写，赢 `k≤1024 && m 不太大`；
- 本份：官方 `Matmul` + 每任务 SetTail + 四槽 GM 流水 + 预补齐，
  **在它被路由到的形状上就是最优**——两流派不冲突，靠 host 的形状表分流。
- 我方的教训：不是"官方库不能用"，是**官方库用默认参数跑所有形状**。
  正确姿势是本份的姿势：`SetTail/SetOrgShape/SetHF32/IterateAll(同步)` 一个不落。
