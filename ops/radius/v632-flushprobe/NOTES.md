# v632-flushprobe —— **计时探针**：尾段跑完、两次 `DataCopyPad` 落盘之前返回

| 项 | 值 |
|---|---|
| 血统包 | `ops/radius/v626-vecfill`（**当前纪录 30.67**） |
| 血统内核 md5 | `9C6EB0F3535CDB818DC97FB5E1A9D555` |
| 本包内核 md5 | `DBEABAA83D572C2789CB82C68700CEDE` |
| 本地门禁 | **FAIL 1/29** —— 探针设计如此（只有 `n257-d3-k32` 因 n<512 提前返回） |
| 判题机 sid | **未发** |

## 1. 唯一变量

`RadiusGridScan` 的 chunk 循环内、落盘段 `if (sk.burst) {` 之前插一行：

```c++
if (n > 0 && n < 512) { return true; }
```

故意不写输出 ⇒ 必然 WA（判题保留历史最好成绩，纪录 30.67 不动），只烧一发额度。

## 2. 为什么建在 `v626-vecfill` 上（而不是血统 `v616`）

已判下的四段拆分：

| 探针（都建在 v616 上） | c1 µs | 段 |
|---|---|---|
| `v623-entryfloor` | 5.090 | 入口（launch + tiling DMA + 派发） |
| `v624-setfloor` | 6.687 | + 块准备 1.597 |
| `v616` 整发 | 9.967 | + 每查询链 3.280 |
| `v626-vecfill` 整发 | **9.343** | 尾段的逐槽标量写被向量铺底替掉 ⇒ 尾段 ≈ 0.62 |

⇒ 本包 X 直接与 **9.343** 比，一次读出两段（不用再发第二个探针）：

- **每查询链 + 命中 drain = X − 6.687**
- **落盘（2 次 `DataCopyPad` + 2 对旗）= 9.343 − X**

（尾段在 v626 里已是两次 `Duplicate`，量级 ~10 cycle，两项里都近似为 0。）

## 3. 判决怎么用（预登记）

- **若 `9.343 − X ≥ 1.2`** ⇒ 钱在落盘等待：下一发攻「两次 pad 合一 / 去掉尾随 `MTE3_S` 等待 / 把 pad 提到尾段之前」。
  ⚠️ 注意输出**不是**逐槽 `[row0,row1]` 16 B 连续 —— `Process()` 里 `o1 = o0 + m*k`，
  row0 在 `[0,E)`、row1 在 `[E,2E)`，两行相距 `E` ⇒ 合一必须带 `dstStride`，风险高一档。
- **若 `X − 6.687 ≥ 1.2`** ⇒ 钱在每查询标量/向量链本身（`GetValue` 串行读 → `GatherMask` → L1271 全屏障），
  直接下一发 `v625-flags`（三处 `PIPE_ALL` → 定向旗，已建好、门禁 PASS）。
- **若两段都 < 1.0** ⇒ 3.28 里剩下的部分被这两项摊薄了，回头查「每 chunk 的 `PipeBarrier<PIPE_V>` +
  `SetFlag/WaitFlag<V_MTE2>` 一对」与 `qct/qfl` 的 `SetValue`。

## 4. 读数与判决（2026-11-23 15:44，sid `6b03eec585ad43bbe011e0eb`）

**c1 = 9.333 µs**（整发 WA，判题保留最好成绩 30.67 不动）。

| 段 | µs |
|---|---|
| 块准备地板（v624） | 6.687 |
| **每查询链 + 命中 drain + chunk 头铺底** = 9.333 − 6.687 | **2.646** |
| 落盘（2 次 `DataCopyPad` + 2 对旗）= 9.343 − 9.333 | **0.010** |

⇒ **落盘是免费的**（异步 DMA + 尾部等待本来就被链条遮住），`v628-padmerge` 这条线彻底关闭。
⇒ 余下的 2.646 µs **全部**在每查询体的同步点与标量读上：`qy*/qct/qfl` 的 `GetValue`、
矢量链、`CompareScalar`/`GatherMask`、**L1271 的 `PipeBarrier<PIPE_ALL>`**、
每槽命中 drain 的 `sel.GetValue`、以及 chunk 尾的 `PipeBarrier<PIPE_V>` + `SetFlag/WaitFlag<V_MTE2>`。

下一发改 `v625-flags` 的同一处改动，但**建在 `v626-vecfill` 上**（`v633-flags-v`），以便与纪录包可加。
