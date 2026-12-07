# 11 · qunzhongjia 的极小 case：`PackedSubBlockGemv<D=4>` 逐行

> 对应 case：(m=1, d=4) 的 GEMV，全部计算量 2×4×4 = **32 个 MAC**。
> 读的范围：`packed_sub_block_gemv_impl_1.h` 的 17–150 行**全文**（`SharedStage`/`RunStage`/`RunActive` 头部）。
> 这份文件是"亚微秒级 case 怎么写"的最完整样本。

---

## 1. 先看它为了 32 个 MAC 付出了什么

`RunStage7b956e3f`（`:104-118`）里的全部搬运：

```cpp
DataCopyExtParams wc{D, D * 2U, 0, 0, 0};          // W：D 行，每行 D*2 字节
DataCopyExtParams bc{1, D * 2U, 0, 0, 0};          // bias
DataCopyExtParams xcIn{Rows, D * 2U, 0, 3, 0};     // ★ x：dstStride = 3 个 block
DataCopyPadExtParams<T> pad{true, 0, 3, static_cast<T>(0)};
DataCopyPad(hw1, gw1, wc, pad);
DataCopyPad(hw2, gw2, wc, pad);
DataCopyPad(halfExpandedX, gx[row * D], xcIn, pad);
SetFlag<HardEvent::MTE2_V>(EVENT_ID0);
DataCopyPad(hb1, gb1, bc, pad);
DataCopyPad(hb2, gb2, bc, pad);
```

**三次搬运**（W1+W2、x、bias），其中 **W 是一次搬 4 行**（`wc.blockCount = D`），
不是"每列一次"。x 只有 4 个 half（8 字节），但 `dstStride=3` 意味着**每行在 UB 里占 3 个 block（96B）**——
这是为后面的"三份复制"预留地址空间。

★ 对 32 个 MAC 来说，DMA 的**建立开销**远大于计算。所以策略不是"少搬"，而是
**"把所有东西一次搬完，然后一条向量链算完"**。

---

## 2. UB 地图：每个 LocalTensor 都写死偏移

`:87-103`：

```cpp
LocalTensor<T>     hw1          (VECIN,   0,      W);
LocalTensor<T>     hw2          (VECIN,   2U*W,   W);
LocalTensor<T>     hb1          (VECIN,   HB,     K);
LocalTensor<T>     hb2          (VECIN,   HB+2U*K,K);
LocalTensor<T>     gu           (VECCALC, GB,     128);
LocalTensor<T>     sig          (VECCALC, GB+256, 128);
LocalTensor<T>     ones         (VECCALC, GB+512, 128);
LocalTensor<T>     out          (VECOUT,  GB+768, 128);
LocalTensor<T>     bothHalfW    (VECIN,   0,       512);   // ← 与 hw1 同起点，重叠！
LocalTensor<T>     bothBias     (VECIN,   HB,      32);    // ← 与 hb1 同起点，重叠！
LocalTensor<T>     halfExpandedX(VECIN,   10752,   192);
LocalTensor<float> bothP        (VECCALC, 19904,   1536);
LocalTensor<float> bothBlock    (VECCALC, 34048,   192);
LocalTensor<float> acc          (VECCALC, AB,      96);
```

**两个关键手法**：

1. **`hw1`(0, W) 与 `bothHalfW`(0, 512) 是同一起点的两个视图**。
   `hw1` 是"half 的 W 矩阵"，`bothHalfW` 是"含 W1|W2 且补齐后的 512 元素视图"。
   **同一块内存，换个长度和用途来看**——省掉一次复制。
2. **`SetFlag<MTE2_V>(EVENT_ID0)` 插在 x 与 bias 之间**（`:112`）：
   先标记"W 和 x 到了"，让向量先开始算 U 的乘加；bias 的 DMA 在此期间继续飞，
   到 `:113-114` 才发，`WaitFlag(MTE2_V, EVENT_ID0)` 在 `RunStage082ff1a2` 的 `:55` 才等。
   ⇒ **一次搬运的延迟被藏在计算后面。**

---

## 3. 复制 x 三份：`Adds(x+0, ...)` 当 memcpy 用

`:56-61`：

```cpp
SetVectorMask<T, MaskMode::NORMAL>(0, 0xFFFFULL);          // 16 个元素
Adds<T, false>(halfExpandedX[16], halfExpandedX, (T)0, mask, 3U,
               UnaryRepeatParams{1, 1, 4, 4});
SetVectorMask<T, MaskMode::NORMAL>(0, 0xFFFFFFFFULL);      // 32 个元素
Adds<T, false>(halfExpandedX[32], halfExpandedX, (T)0, mask, 3U,
               UnaryRepeatParams{1, 1, 4, 4});
```

**`Adds(dst, src, 0)` 就是 memcpy**（加 0 不变值），但它走的是向量管道，
比标量循环快一个数量级。这里把 4 个元素的 x 复制到 `[0,16)`、`[16,32)`、`[32,48)` 三段——
**用两条 `Adds` 完成"三份复本"**，供后面 3 个 W-block 分组各读一份。

`UnaryRepeatParams{1, 1, 4, 4}`：`dstBlkStride=1, srcBlkStride=1, dstRepStride=4, srcRepStride=4`
—— 每个 repeat 前进 4 个 block（128B），正好跳过刚写的那 16 个元素。

★ 这解释了我方从来没做过的事：**在小 case 里"复制数据"不是浪费，反而比"多一次搬运"便宜**。
判据：`复制量 < 32B × repeat 数` 时，向量复制比 DMA 快。

---

## 4. 乘加：8 个 repeat + 广播 x

`:30-34`（`SharedStage11510c1ed8`）：

```cpp
const BinaryRepeatParams rp{1, 1, 1, 8, 0, 4};        // src1(x) repStride = 0 ⇒ 广播
#pragma unroll
for (uint32_t i = 0; i < Rows; ++i) {
    MulAddDst<float, T, false>(bothP[i * 512U], halfExpandedX[i * 64U], bothHalfW, mask, 8, rp);
}
BlockReduceSum<float, false>(bothBlock, bothP, 24, mask, 1, 1, 8);
PairReduceSum<float, false>(acc, bothBlock, 3, mask, 1, 1, 8);
```

- `repeat=8`：一次处理 **8 行 W**（= 4 个输出列 × 2 个投影 g/u）。
- `rp` 末位 `0`：x 广播，8 个 repeat 读同一份 x（不用复制 8 份）。
- `bothP` 每行 64 个 float（`i*512` 是 8 个 repeat × 64），`bothP` 总 1536 = 24 × 64。
- `BlockReduceSum(..., 24, ...)`：把 24 个 64 宽块各归约成一个数（24 个部分和）。
- `PairReduceSum(..., 3, ...)`：再做 3 级折半。

（**诚实说明**：24 与 3 的精确对应关系需要配合 `bothHalfW` 的 512 元素布局才能完全确定，
我没有逐字节验证这一步；能确定的是"8 行 × 多级归约"，以及后面 `Cast` 的 `repeat=2` 正好对应 g/u 两段。）

---

## 5. 门控：5 条指令 + 一个"隔块取 u"的 stride

`:63-73`：

```cpp
Add<T, false>(gu, gu, bothBias, mask, 3U, BinaryRepeatParams{1, 1, 1, 2, 2, 0});  // bias 广播
SetVectorMask<T, MaskMode::NORMAL>(~0ULL, ~0ULL);
const UnaryRepeatParams  ur8{1, 1, 8, 8};
const BinaryRepeatParams br8{1, 1, 1, 8, 8, 8};
Muls<T, false>(sig, gu, (T)(-1), mask, 1U, ur8);
Exp <T, false>(sig, sig,        mask, 1U, ur8);
Adds<T, false>(sig, sig, (T)1,  mask, 1U, ur8);
Div <T, false>(sig, ones, sig,  mask, 1U, br8);      // 1/(1+e^-g)，用 ones 而不是 Reciprocal
Mul <T, false>(sig, gu, sig,    mask, 1U, br8);      // g * sigmoid
SetVectorMask<T, MaskMode::NORMAL>(0, 0xFFFFFFFFFFFFULL);   // 48 个元素
Mul <T, false>(out, sig, gu[16], mask, 1U, BinaryRepeatParams{1, 2, 2, 8, 8, 8});
```

**两个细节**：
1. `Div(sig, ones, sig)` 而不是 `1/x` —— 用"ones 除"避免 `Reciprocal` 的精度坑
   （与 shu 的结论一致：`u/den` 只舍一次）。
2. **`Mul(out, sig, gu[16], ..., {1,2,2,8,8,8})`**：`gu[16]` 是 u 段的起点，
   `blkStride=2` 表示**每两个 block 取一个**——因为 g 和 u 在 `gu` 里是**交错存放**的
   （`Cast` 时 `repeat=2` 一次写 g、u 两段，布局就是隔开的）。
   ⇒ 不用先把 u 抽出来，一条 `Mul` 带 stride 就完成 `sig * u`。

★ 这是我方从未用过的**"数据布局为指令服务"**：把 g/u 摆成间隔 1 个 block，
后续所有逐元素运算都能用 `blkStride=2` 一次算两个分支。

---

## 6. 这个 case 的完整成本账

| 动作 | 条数 |
|---|---|
| DMA（W1+W2 / x / bias1+bias2） | 3 |
| 复制 x 三份（`Adds`） | 2 |
| 乘加（`MulAddDst` 8 repeat） | 1 |
| 归约（`BlockReduceSum` + `PairReduceSum`） | 2 |
| Cast g/u | 1 |
| bias + 门控（`Add/Muls/Exp/Adds/Div/Mul/Mul`） | 7 |
| 写回 DMA | 1 |
| **合计** | **17 条指令 / 3 次 DMA** |

而我方同 case（`ProcessTinyT6`）是：2 条 `InitBuffer` + 队列构造 + 事件 + 逐通道循环。
**差距不在算法，在"是否承认这个 case 只需 17 条指令"。**

---

## 7. 三条可迁移的规则

1. **极小 case（MAC < 64）不要"优化"，要"压平"**：一次搬完 + 一条向量链 + 一次写回，
   任何循环、任何条件、任何 `InitBuffer` 都是净损失。
2. **复制比搬运便宜**：`Adds(dst, src, 0)` 复制 16 个元素 ≈ 1 条指令；
   而多一次 DMA 至少 ~150ns。**判据：复制量 < 一次 DMA 的固定开销时，复制胜。**
3. **布局为指令服务**：把 g/u 交错摆，让后续所有逐元素运算用 `blkStride=2` 一次算两路；
   先把数据摆对，再写指令——**不是先写指令再迁就布局**。
