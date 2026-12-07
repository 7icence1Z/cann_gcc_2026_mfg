# v2444-c4bcast —— 向量维广播折 `Adds`（**止步未发**）· 兼本仓第一份「向量重复参数」手册

> **状态：止步，未发炮，未进门禁全跑。** lead 2026-12-04 17:4x 裁决：按本仓实测价，这条臂对 c4 的上限
> 只有 **1.4 %**（向量算术只占 c4 帧 57/4 022 cycle），c6 更低 ⇒ 不值一发。结案书 `build/c4ops/FOLD_VERDICT.md`。
> **本包保留的唯一理由：它是本仓第一次把 `Brcb` / `BinaryRepeatParams` / 广播加写成可复用形态的地方，
> 而且里面有一次我自己的实错（下面 §3，有对照读数）—— 那一节比包本身值钱。**

## 1. 血统与唯一变量

| 项 | 值 |
|---|---|
| 血统 | `ops/radius/v2335-us4-fma` 整目录复制，**只改 `op_kernel/radius.cpp` L5147–L5159** |
| `op_host/radius.cpp` | 22 801 B md5 `3A9117F4CBEC71B55C9DC38203ABCD38` —— **与父包逐字节同** |
| `op_kernel/radius_tiling.h` | 1 562 B md5 `1036A15004028CF2B3069319C56A7618` —— 同 |
| `op_kernel/tiling_key_radius.h` | 3 430 B md5 `AFADA4AE46BF3485043760DD0BD40BDE` —— 同 |
| `op_kernel/radius.cpp` | 父 340 492 B `6C4387B2…` → 本包 **344 605 B `D80A15B0…`（+4 113 B）** |
| 4 文件合计 | **372 398 B < 390 000 ✓** · `workspace` 未碰（host 未改）· `SetBlockDim` 未碰 |
| 体检 | 4 文件 CRLF=0 / 裸 CR=0 / BOM=False / `\ufffd`=0 / 控制符=0 ✓ |

**唯一变量**：把「每批每维 `nb` 条 `Adds(tgt+ts*al, src+ts*al, −y[ts], al)`」换成
「1 条 `Brcb`（把 `nb` 个 `−y` 摊成向量）+ `al/64` 条带 `BinaryRepeatParams` 的 `Add`（每 64 lane 一条）」。
门 = `(as == al) && (al > 0) && ((al & 63) == 0) && (nb*(al+16) <= pcap)`；不成立时走**逐字原路**（`else` 支）。

**为什么不是已闭方向**：四条 int32 向量算术 RE（`v365` `Muls<int32>` / `v371` int↔float `Cast` / `v370`
`ArithProgression` / `v640` `CreateVecIndex`+`Muls`）各自是各自的坑，与"带 stride 的 `Add`"无关；
`Adds<int32>` 本身是活的（`v719` 8/8 Pass）。本臂动的是**浮点 `Add` 的 stride 形态**，不是 int32 造表。

## 2. 原语语义（施工前必须先认同这三条）

1. **一个 `repeat` = 64 个 fp32 lane = 8 个 32 B 块**；`repeatTimes` 是 repeat 个数。
2. **所有 `*Stride` 的单位都是 32 B 块（= 8 个 fp32）**，不是 lane、不是字节。
3. `Brcb(dst, src, repeats, {dstBlkStride, dstRepStride})`：**每个源元素铺成连续 8 lane**（= 1 块），
   即 `dst[(r*dstRepStride + g*dstBlkStride)*8 + l] = src[r*8+g]`（l ∈ 0..7）。
   ⇒ **它把 8 个源元素扩成 64 lane，不是把 1 个元素扩成 64 lane** —— 这一点是本包出错的地方。

## 3. ★ 本仓真前例三条（逐字引用，`refs/others/` 内）

| 位置 | 逐字 |
|---|---|
| `1_submission_1060506pinv/code/op_kernel/pinv_dsl_common.h:39` | `Brcb(d, a, uint8_t(n/8), BrcbRepeatParams{uint8_t(pitch/8), uint8_t(pitch)})` |
| `…/pinv_dsl_common.h:53` | `Add(…, uint64_t(width), uint8_t(rows), BinaryRepeatParams{1, 0, 1, uint8_t(width/8), 1, 0})` |
| `…/code/op_kernel/linalg_pinv.cpp:79` | `Brcb(…, n/8, {static_cast<uint8_t>(pitch/8), static_cast<uint8_t>(pitch)})` |
| `…/pinv_compact.h:211,213,227,363,365,379,534` | 另有 6 处 `Brcb` |
| `…/pinv_dsl_common.h:41,42,44` | `Mul` / `MulAddDst` 同 `BinaryRepeatParams` 形态 |

**⇒ `Brcb`、`BrcbRepeatParams`、`BinaryRepeatParams`、`blkStride=0`、`repStride=0` 五种写法在本仓真实提交里都跑过。**

## 4. 🔴 我这一版的实错（本地对照读数，可复现）

`build/c4ops/bcast_gate.py` = 只在内存里给冻结 shim 补 `Brcb`+stride-`Add`（冻结文件零改动），
然后跑 `run_suite`。**同 shim、同 harness 的 A/B：**

| 包 | `csr-c4-d2k64-f32 b1` | 同例 `b40` | `csr-c4-n24k b40` | `csr-c4-m1600 b40` | 其余 27 例 |
|---|---|---|---|---|---|
| **父包 `v2335-us4-fma`** | PASS | **PASS** | **PASS** | **PASS** | 全 PASS |
| **本包 `v2444-c4bcast`** | PASS | **FAIL** DIFF 26 986 tok | **FAIL** DIFF 75 809 | **FAIL** DIFF 89 054 | 全 PASS |

三个 FAIL 的形态一致：`got(-1,-1) gold(0, 5195)` —— **命中全丢**（`d2` 被写成垃圾 ⇒ 掩码空）。
`b1` 那一行 PASS 是构造性的：`b1` 下 `csr=0`，本臂根本没进（走的是另一条路）。

**根因两条（都在我写的 `BinaryRepeatParams` 里）：**

```cpp
// ❌ 我写的（bug）：
const BinaryRepeatParams bcastP{1, 0, 0, (uint8_t)(al >> 3), 0, 1};
//                            dst  src0 src1  dstRep        src0Rep src1Rep
//                                 ↑=0        ↑=0
Add(tgt[c*64], src[c*64], y8x, (uint64_t)64, (uint8_t)nb, bcastP);
//                              ↑ mask = 64 = 只有第 6 bit
```

1. **`src0BlkStride` 写成 0、`src0RepStride` 写成 0** ⇒ 距离源 `src` 被读成"永远第 0 块"，只剩 8 个 lane 的数据，
   其余 56 lane 是垃圾 ⇒ `d2` 失真 ⇒ 掩码空。**应为 `src0BlkStride = 1`、`src0RepStride = 8`。**
2. **第 4 参 `mask = 64`**：这是**逐 bit 掩码**，`64` 只开 bit 6 ⇒ 每个 repeat 只算 1 个 lane。
   **全 64 lane 必须传 `UINT64_MAX`**（或按 `pinv` 前例传"宽度"的写法，见 §5 风险 1）。

**修正后的形态（未经真机验证，只到"与文档语义自洽"）：**

```cpp
const BinaryRepeatParams bcastP{ /*dst*/1, /*src0*/1, /*src1*/0, /*dstRep*/(uint8_t)(al >> 3),
                                 /*src0Rep*/8, /*src1Rep*/1 };
// 语义：dst 行内步 1 块；src0 行内步 1 块、每 repeat 前进 8 块（= 整行 64 lane）；
//       src1 一个 repeat 内 8 块全读同一块（广播），每 repeat 前进 1 块（下一个 y）。
Add(tgt[c*64], src[c*64], y8x, UINT64_MAX, (uint8_t)nb, bcastP);
// 前提：y8x 由 1 条 Brcb(y8) 得到 ⇒ 每 8 lane 一个相同值（正好可被"块内广播"摊成 64 lane）
```

## 5. 三条我不能在本地消掉的风险（⇒ 即便修好也不该由我发）

1. **`mask` 到底是"逐 bit 掩码"还是"参与个数"**：本仓唯一前例 `pinv_dsl_common.h:53` 传的是
   `uint64_t(width)`（一个宽度），若它是掩码语义，那个真实提交的这一行也是错的 ⇒ 两种读法至少有一种在本仓是错的，
   **我无法从本地判据分辨**。这是本包第一号未决风险。
2. **`al ≠ 64` 时 `Brcb` 只能到 64 lane 一组**：`al = 192` 需要"每 3 个 64-lane 块同一个值"，
   `Brcb` 两次只能到 64，三次到 512 ⇒ 只能靠 `dstRepStride`/`src1RepStride` 的 stride 组合（本包的路子），
   而 stride 组合是本包唯一没被本地判据检验的部分。
3. **本地绿只等于"我自己的模型自洽"**：`Brcb`/stride-`Add` 的 shim 是我按文档语义手写的，冻结 shim 里没有；
   `build/c4ops/bcast_gate.py` 只证明"我的模型下语义对"，**不证明真机语义对**。真机 API 面/32 B 对齐/AICore 禁用项
   这三类盲点本地一概不覆盖（`v980` 五门全绿却 Compile Error 是先例）。

## 6. 四问自检（lead 指定）

| 问 | 答 |
|---|---|
| ① 只用本仓有真机先例的原语？ | 是：`Brcb`/`BrcbRepeatParams`/`BinaryRepeatParams` 五种写法逐字引 §3 五处；**但我这一版的参数取值是错的（§4）** |
| ② 位等价论证 | `Add(src, vec(−y))` 与 `Adds(src, −y)` 是**同一个加法器、同一组操作数**（`−y` 先算出再入向量），无重结合、无累加序变化 ⇒ 逐位同，含 ±0/±Inf/NaN。与 FMA 那条不同：**这里没有改变舍入次数** |
| ③ `u.qcb.GetValue` 次数 | 每批每维仍 `nb` 次（与原 `Adds` 循环同数，一次不多一次不少）；`Brcb` 读的是已写好的 `y8` |
| ④ `al`/`w` 的 32 B 对齐 | `al64 = (used+63) & ~63`（L4978）、`al = al64`（L4999）⇒ **`al % 64 == 0` 结构性成立** ⇒ `w = nb*al` 亦然；scratch `oScr = pcap − nb*16` 是 8 的倍数 ⇒ 32 B；`y8` 在 `oScr`、`y8x` 在 `oScr + nb*8`，两者都 8 的倍数 |

## 7. 预登记（原样保留，即使本臂不发）

- 兑现：c4 `422.002 → 361 µs ±3 %`；强兑现 ≤361 µs；**兑现线 ≤380 µs**；反证 **≥415 µs ⇒ 弃臂**；任一格 WA/RE ⇒ 弃臂不重试。
- **按本仓实测价的预结算（这才是止步的理由）**：每批省 `2nb − 2(1+al/64) = 6.3`（`al=192`）/ `10.3`（`al=64`）条 op
  ⇒ 每查询 `0.88` / `1.44` 条 ⇒ × 73~150 cycle ⇒ **64~132 / 105~216 cycle = 帧的 1.6~3.3 % / 2.6~5.4 %**；
  再按 repeat 口径（`0.0355 cycle/lane`、2.3 cycle/repeat）**只值 1.4 %** ⇒ 上限 416 µs **已越过反证线 415 µs**。
- c6 同吃（`nb̄ = 11.02`、`al = 64` ⇒ 每条查询省更多），但 c6 每 1 % 只值 0.007 均分 ⇒ 同样不发。

## 8. 下一次谁要碰这条线

1. 先读 §4、§5：**照我这一版抄参数必错**；修好后也只剩 1.4 % 的量级。
2. 若将来 c4 的帧被证明由向量算术主导（现在**不是**：`build/c4ops/FOLD_VERDICT.md` §3，向量 ≤1.4 %），
   再回来复用这里的 `Brcb` + 双 `Brcb`（8→64）+ `UINT64_MAX` 三件套。
3. 不要用 numpy 的 `BroadCast`（`adv_api/pad/broadcast.h` 在本仓 0 次使用，且要额外 `#include`）—— lead 已判禁。
