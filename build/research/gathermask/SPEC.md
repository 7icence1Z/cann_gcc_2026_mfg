# GatherMask 路线（官方一手模板）—— 共享规格

> 本文件是 `g5`（`!seg` fp32 臂）与 `g1`（`seg` 臂）两份任务的共享规格。写于 2026-11-20 03:40。
> **一手来源**：`build/refhunt/_driving/kernels__op_kernel__radius.cpp`（Ascend/DrivingSDK@ed256510 PR #1204，265 行）
> 与 `build/research/cann-api/API_CHEATSHEET.md` §4/§5/§6（每条都带行号与"一手/二手"标记）。

## 1. 官方核心循环（原文，L141–169）

```cpp
for (int32_t pointIdx = 0; pointIdx < numBatchPointsY; pointIdx++) {
    y1 = -1 * pointsYLocal.GetValue(pointIdx);
    y2 = -1 * pointsYLocal.GetValue(numLocalPoints + pointIdx);
    Adds(distLocal, pointsXLocal, y1, numBatchPointsAlignedX);                 // x0 - y0
    Adds(tempLocal, pointsXLocal[numLocalPoints], y2, numBatchPointsAlignedX); // x1 - y1
    PipeBarrier<PIPE_V>();
    Mul(distLocal, distLocal, distLocal, numBatchPointsAlignedX);
    Mul(tempLocal, tempLocal, tempLocal, numBatchPointsAlignedX);
    PipeBarrier<PIPE_V>();
    Add(distLocal, distLocal, tempLocal, numBatchPointsAlignedX);
    PipeBarrier<PIPE_V>();
    CompareScalar(maskUint8, distLocal, r, CMPMODE::LT, numBatchPointsAlignedX);
    maskUint32 = maskUint8.ReinterpretCast<uint32_t>();
    pointIdxAbs = pointIdx + ptrYLeft;
    Duplicate(indexYTensor, pointIdxAbs, numBatchPointsAlignedX);
    CreateVecIndex(indexXTensor, ptrXLeft, numBatchPointsAlignedX);
    GatherMask(indexXTensor, indexXTensor, maskUint32, true, numBatchPointsX, {1, 1, 0, 0}, selectCnt);
    PipeBarrier<PIPE_ALL>();
    if (selectCnt > maxNumNeighbors) { selectCnt = maxNumNeighbors; }
    PipeBarrier<PIPE_ALL>();
    DataCopyExtParams outCopyParams {1, static_cast<uint32_t>(selectCnt * sizeof(float)), 0, 0, 0};
    DataCopyPad(outTempGm[outputGmOffsetX + numOutputPoints], indexXTensor, outCopyParams);
    DataCopyPad(outTempGm[outputGmOffsetY + numOutputPoints], indexYTensor, outCopyParams);
    numOutputPoints = numOutputPoints + selectCnt;
    PipeBarrier<PIPE_ALL>();
}
```

**要点（每条都有独立意义）**
1. **x/y 是"坐标平面分离"的**：`pointsXLocal` 与 `pointsXLocal[numLocalPoints]` 分别是 x 坐标和 y 坐标的连续平面（`CopyInPoints` L124–127 用 4 条 `DataCopyPad` 分两次搬 `xGm[..]` 与 `xGm[numPointsX + ..]`）。
   ⇒ **官方根本没有交错的 `[n][DD]` 布局，也就没有 `Gather`！** 我们的 stride-8 分组 + 3 次 `Gather` 是自找的。
   ⚠️ 但**题面给我们的输入是 `[n][DD]` 交错**，所以我们要么自己用 `DataCopyPad` 带 stride 拆平面（见 §5），要么先拆一次。
2. **`CompareScalar` 出 `uint8` 掩码 ⇒ `ReinterpretCast<uint32_t>()` ⇒ 1 bit/元素**（L152–153）。
3. **`GatherMask` 第 5 参用"精确元素数"（`numBatchPointsX`），而算 `dist` 用 "对齐后的元素数"（`numBatchPointsAlignedX`，向上取 64 的倍数）** —— 官方的分工是：垃圾尾部照样算、消费掩码时只认精确长度。**照抄这个分工。**
4. **`selectCnt` 是 `uint64_t&` 出参 = 被保留的元素个数**；读它之前必须 `PipeBarrier<PIPE_ALL>()`（官方 L159）。
5. **`indexYTensor` 不需要 GatherMask**：它只是把查询号重复 `selectCnt` 次，靠"只搬前 `selectCnt` 个"就够。**我们的 `row0 = i` 同理。**
6. **写出去用 `DataCopyPad` + `{1, selectCnt*4, 0, 0, 0}`**（按字节数，不是 32 B 块数）⇒ 未对齐长度靠 pad 语义处理。
7. **官方也没有 `Compare`（张量版）**，只有 `CompareScalar`（标量阈值）—— 我们的判据 `d2 <= r2` 也是标量阈值 ⇒ 直接用 `CompareScalar`。

## 2. 为什么这一条能把 c4 从 63.8 ms 打到 1–2 ms

c4 = fp32、`m ≈ 7600`、`n = 131071`、`P = m·n ≈ 1e9` 对。
每查询的向量元素量 = `5 遍 × n`（2 个 `Adds`/`Mul`/`Add`，其中 2 条 `Adds` + 2 条 `Mul` + 1 条 `Add`）= `5n`，再加 `CompareScalar`+`Duplicate`+`CreateVecIndex`+`GatherMask` 各 `n` ⇒ **约 `9n` 元素/查询**。
`7600 × 9 × 131071 / 64 lane / 40 核 / 2.6 GHz` = **1.35 ms**。
对比现在 63.8 ms ⇒ **47×**。榜首 493.7 µs 说明他们还省了 2–3 遍（只算必要的 3 遍 + 掩码类 2 遍）。

## 3. 我们与官方的三处本质差别（必须自己解决）

1. **语义**：官方 = "每查询取**全部**邻居（截到 `maxNumNeighbors`）"。我们 = **"按扫描序取前 K 个"**，扫描序由 `[xb, xbe) ++ 回绕` 这套窗决定，且未命中槽要写 `(-1, -1)`、要 `ignore_same_index`。
   ⇒ **做法：把"扫描序"拆成 ≤3 个连续区间，按序处理每个区间，每区间做一次 `Compare`+`GatherMask`，取其中前 `min(selectCnt, K剩余)` 个**。区间顺序必须**从现有标量代码逐行反读出来**，不许照文档摘要写。
2. **`ignore_same_index`（跳过 `j == i`）**：`CompareScalar` 无法排除单个 lane。
   ⇒ **在掩码上把第 `i - 区间起点` 个 bit 清掉**：`maskUint32[idx/32] = maskUint32[idx/32] & ~(1u << (idx%32))`，`idx = i - rangeStart`，越界（不在区间内）就跳过。位序 = **LSB-first**（`pinv_dsl_common.h:28` 的 `pv_mask_clear` 就是这个写法，一手-间接）。清位后要 `PipeBarrier<PIPE_V>()` 再 `GatherMask`。
3. **`out` 是 `int64`（官方是 `int32`）**：不要试图向量化 int64。
   ⇒ **向量只负责把命中索引压进 `int32` 的 UB 张量并给出 `selectCnt`；标量循环只遍历 `min(selectCnt, K剩余)` 个（≤K≤128）读 UB `GetValue` 再写 int64 GM。**
   c4 的代价 = `7600 查询 × 128 次 GetValue` ≈ 1e6 次（可忽略），对比现在的 `0.25×1e9 = 2.5e8` 次标量复核 ⇒ **降 250 倍**。

## 4. `CompareScalar` 的 256 B 对齐（官方注释里的硬要求）

`CompareScalar` 的 `calCount` 必须是 **64 个 fp32 = 256 B 的整数倍**（官方 `ALIGN_NUM_64 = 64`，L15/L116、注释"CompareScalar function requires 256B alignment"）。
⇒ 每区间：`aligned = (len + 63) / 64 * 64`，算 `dist` 用 `aligned`（UB 里必须够长、尾部填不可命中值），消费掩码用精确 `len`。
⚠️ 这是我们**没有一手证明**的一条（官方只在注释里写）；若 `calCount` 不是 64 的倍数后果未知 ⇒ **按 64 对齐写，不赌**。

## 5. 交错输入怎么拆成平面（官方没这问题，我们必须解决）

题面 `x: [n][DD]` 连续交错。三种候选，**按优先级**：

- **A（首选，纯 DMA）**：`DataCopyPad` 带 `srcStride` 一次搬一个坐标平面：`DataCopyExtParams{blockCount=len, blockLen=4, srcStride=(DD-1)*4, dstStride=0}`。
  ⚠️ `blockLen=4` 字节、`blockCount=len` 的粒度**没有一手证据**（官方用的是连续整块）⇒ **必须先做本地静态检查 + 标注 `[不确定]`**，并准备好 B 方案。
- **B（保守）**：保留现在"整块搬进 UB + `Gather` 拆平面"的做法，**只在平面已经就位之后**换成 GatherMask 主循环。这样即使 §5 的 A 不可用，主收益（去掉标量复核）仍然拿到。
- **C**：一次 `DataCopyPad` 搬整块交错数据，然后用 `Muls`/`Adds` 配"每 8 元素一份"的 pattern 向量直接在交错域算 `d2`（官方 A 的等价，但需要 32 B 对齐的配对求和，风险高）。

⇒ **第一版用 B**（最小风险、收益已最大），把 A 写进 NOTES §候选并在本地验证形状合法性，**不要在第一版里赌 A**。

## 6. 不许碰的东西

- `[CORE-BEGIN]..[CORE-END]` 里的标量路径（`RadiusScanQuery` / `RadiusRunRangeBlocked` / `RadiusDist2` / `RadiusPut`）**一行都不许改**：它们是 oracle 与兜底。
- 另一 dtype 的向量臂、`seg`/`!seg` 另一侧的代码。
- `workspace_bytes = 0`：**不许开临时 GM 区**（官方用 `outTempGm` 是它自己的输出张量，我们没有多余的）。所有中间结果只能落在 UB，或直接写进 `o0/o1` 的正确槽位。
- `PRINTF` / `getenv` / 自造头文件；编译面 < 390 KB。

## 7. 预登记口径

每份包的 NOTES 必须写：**八格预登记 µs 区间 + `t/tbest` + 逐格倍数降低量**，并明确"本包不能解决哪几格"。
判据用**绝对 µs 与 ALU 地板**，不许用分数说事。至少给一条**可证伪的结构判据**（例如"c7 必须 ≈55 µs 不变"或"fp16 6 条逐字节 = v325"）。
