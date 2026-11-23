# v628-padmerge —— 落盘「row0 / row1 两次 `DataCopyPad`」合成一次 `blockCount=2`

| 项 | 值 |
|---|---|
| 血统包 | `ops/radius/v616-bdmix`（整目录复制后改） |
| 血统内核 md5 | `578A5F72D1078AB46483E2DB7076E1DA`（140591 B） |
| 本包内核 md5 | `785DBCCAA487CFFA80FF1840403AB22B`（143029 B） |
| 本地门禁 `_suite_vec` | **FAIL（15/29 不一致）—— 但败因是桩的盲区，不是语义缺陷，见 §4** |
| 判题机 sid | **未发** |

## 1. 唯一变量

`op_kernel/radius.cpp` 的落盘段（血统包 L1320–L1321）：把

```cpp
DataCopyPad(gw0[sbase + f], v0, cp);   // row0 一段
DataCopyPad(gw1[sbase + f], v1, cp);   // row1 一段
```

换成**一次** `DataCopyPad(gw0[sbase + f], v0, c2)`，其中 `c2.blockCount = 2`、
`c2.srcStride = (WSLOT − len)*8/32`（UB 侧，**32 B 为单位**）、`c2.dstStride = (E − len)*8`（GM 侧，**字节**）。
运行时守卫 `one = (a.o1 == a.o0 + E) && ((len*8) & 31) == 0 && ((WSLOT−len)*8) % 32 == 0 && (E >= len)`，
任一不成立就**原样走两次 pad**（fail-closed）。

## 2. 为什么这不是已封方向

- **不是 `v372-burstsink`**：v372 建的是「攒 UB + 两次 pad」这件事本身；本包是**在它之上把两次合成一次**。
- **不是 `v383`/`v384-wsink`**：那两个改的是**标量逐槽写 GM → UB 攒批**（踩的是 UB 源基址对齐与尾段取整）；本包的 UB 源基址 `oW0`（`(ubEnd+63)&~63`）与长度都和血统包**完全相同**，只改 `blockCount`/两个 stride。
- **不是 `v378-p6tail`**：不往 GM 铺 `-1`。

## 3. 机制依据（这一条是硬事实，来自源码）

`Process()` L2076：`args_.o1 = args_.o0 + args_.m * args_.k;` ⇒ **row0 与 row1 是同一块输出张量的相邻两半**（row0 在 `[0,E)`、row1 在 `[E,2E)`，`E = m*K`），
**不是**「逐槽 `[row0, row1]` 交错」。所以本 chunk 的两段 GM 起点 `o0 + sbase*8` 与 `o0 + (E+sbase)*8` 之间恒差 `E*8` 字节 —— 正好是 `blockCount=2` + 一个 `dstStride` 能表达的形态。

> ⚠️ 顺手纠正一个流传中的说法：**输出不是逐槽 16 B 连续**。如果是，合并就只需要一次无 stride 的 `blockCount=1`，本包的 stride 风险根本不存在。正是「两行分开」才逼出 stride。

## 4. 门禁 FAIL 的确切原因（**必须读这一段**）

`_suite_vec` 29 格里 15 格不一致（`packmix-d2-n4097` 首个差异 @ offset 1487、`packofl-d2-n4097` @ 1430 …）。
败因**不是**合并写错了，而是**本地桩对 UB→GM 的 `DataCopyPad` 只实现了 `blockLen`**：

```cpp
// build/research/2dtile/shim2dt.h L426–429
inline void DataCopyPad(GlobalTensor<T> dst, const LocalTensor<T> &src, DataCopyExtParams p) {
    const uint32_t n = p.blockLen / (uint32_t)sizeof(T);
    for (uint32_t i = 0; i < n; ++i) { dst.p[i] = src.p[i]; }      // ← blockCount / srcStride / dstStride 全被忽略
}
```

⇒ 桩只把 **block 0** 写进 GM，row1 整段丢失 ⇒ 必然不一致。**这道门对 `blockCount>1` 结构性看不见**：
它既不能证伪也不能证实本包。**这是本项目已知的最坏情况**（门禁红、但红得不说明问题；对照 AGENTS：`v383`/`v384` 是门禁**绿**、上台 WA）。

## 5. 预期增益（`[UNVERIFIED]`）

- 省下的是一次 `DataCopyPad` 的**发射开销**（约 100~200 cyc）与**一次等待**的一半。两次 pad 是**同一条 MTE3 队列**串行发的，第二段的发射本来就能和第一段的传输重叠 ⇒ 真实节省远小于「一次 pad 的全价」。
- 保守估计：**0.1~0.4 µs**（占「每查询链+刷写+尾段 3.280」的 3%~12%；中枢 ≈0.2 µs）。
- 均分：c1 9.967 → 9.77~9.87 ⇒ **c1 +0.4~1.6 分** ⇒ **均分 +0.05~+0.2**。
- **诚实结论：单发过不了「均分 > +0.5」那道门，而且它是本批里唯一门禁红的包。建议不发，或只在 `v631-flushfloor` 探针证明「刷写段 ≥ 0.6 µs」之后再考虑。**

**灵敏度**：若探针 `v631` 读出 `c1 − v631 ≥ 0.6 µs` ⇒ 刷写段确实贵，合并的价值上限随之升到 ~0.3 µs；若 `≤ 0.2 µs` ⇒ 本包**永久作废**（省无可省）。

**反证条件**：若真机 c1 变化在 ±3 µs 噪声带内 ⇒ 判无收益，关闭「合并 pad」这条线。

## 6. 真机风险

| 风险 | 评估 |
|---|---|
| **RE** | **高**。本仓**没有任何一发真机跑过 UB→GM 的 `blockCount>1` 或 `srcStride≠0`**。仓里所有 `srcStride`/`dstStride` 先例（`v336`/`v340`/`v341`/`v342`/`v355`/`v357`）都是 **GM→UB** 方向。**单位口径**（GM 侧字节 / UB 侧 32 B）取自桩注释对 CANN 文档的记载，**不是真机验证过的**。 |
| **WA** | **高**。若单位口径反了（UB 侧也按字节），块 1 的源起点会算到 `oW0 + len*8 + (WSLOT−len)*8/32*8` ≈ `oW0 + len*8 + (WSLOT−len)*8/4` ⇒ 读到 `u0` 缓冲之外的垃圾 ⇒ row1 整段错，**但 row0 仍对**（`precision` 会精确掉一半，很好认）。 |
| **TLE** | 无。 |

## 7. 未发

本包**未发**，包内不含任何判题 sid。
