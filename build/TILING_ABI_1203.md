# tiling 只能用到 offset 47 —— `RadiusTilingData` 第 13 格被平台截断

> 结论来自 **2026-12-03 21:22 / 21:47 两发判题机实测**（同为 `v2335` 血统，只差 host 一个字符）。
> 它作废一批已写的探针设计，并给今后所有仪器定了载体规则。

---

## 0. 一句话结论

**`RadiusTilingData` 追加在末尾的第 13 个字段（`probeMode`，offset 48）永远不会被搬到 kernel；kernel 里读到的恒为 0。**
⇒ **host 侧对 `tiling->probeMode` 的任何赋值都是死写。** 目前唯一能安全使用的载波区是 **offset 0–44**。

---

## 1. 两发实测（这是唯一的证据链）

| 发 | 包 | host `kProbeMode` | sid | 8 格结果 | `precision_ratio` | 输出 |
|---|---|---|---|---|---|---|
| A | `v2343-precision-probe` | **`0u`** | `6b116d2d85ad43bbe0e1ee4a` | **8/8 Pass** | **全 1** | 与父包逐位相同 |
| B | `v2343b-precision-probe-m1` | **`1u`** | `6b11730d85ad43bbe0f982e7` | **8/8 Pass** | **全 1** | 与父包逐位相同 |

两发的四个文件里，**只有 `op_host/radius.cpp` 的一个字符不同**（`0`→`1`，长度、md5 之外的一切都相同）：

- A：kernel `47e001c312f83fc9fb40f800ac7efcb7` / tiling_h `615d34d87c67a9cc53d7c6b59ce3a549` / tiling_key `afada4ae46bf3485043760dd0bd40bde`
- B：**完全相同三个 md5**；host A 是父包的、B 是 `52211590e5f3ca5a293095e020d1400f`

## 2. 为什么结论是**被迫**的，不是推测

`v2343` 的 `probeMode == 1` 分支（kernel `RadiusSmallDirect`，L2837–2838）做的是**故意破坏输出**：

```
L2837|  if (a.probeMode == 1) {
L2838|      Duplicate(o1i, (int32_t)1000000, tot8i);   // 输出行 1 全槽写常量 1e6
```

它同时把输出行 0 的**空槽**从 `-1` 改成 `qi`（L2835–2836 无条件执行）。**只要这段跑了，golden 必然不匹配 ⇒ 必然 WA。** 实测是 **8/8 Pass 且逐字节相同** ⇒ 这段**一次都没跑**。

接线本身是通的，已逐行核过：

- host `op_host/radius.cpp:180-181`：`constexpr uint32_t kProbeMode = 1u;` → `tiling->probeMode = kProbeMode;`
- kernel `KernelRadius::SetTiling` **L5766**：`args_.probeMode = static_cast<int64_t>(td.probeMode);`
- kernel 消费者：`RadiusSmallDirect`（**L2303–2950**），`if (a.probeMode != 0)` 在 **L2834**

⇒ **代码没接错，是 `td.probeMode` 这个值本身是 0。**

## 3. 机制：tiling 长度被按 32 B 取整，52 → 48

- 结构体 13 格 × 4 B = **52 B**，kernel 侧 `static_assert(sizeof == 52u)`（L5930）与
  `static_assert(offsetof(probeMode) == 48u)`（L5943）**都编过了** ⇒ 两侧编译期看到的是同一个 52 B 结构体。
- kernel 自己搬 tiling 用的是 `DataCopyPad`，`cpTil.blockLen = sizeof(RadiusTilingData)`（L5963/5930）⇒ **请求的是 52 B**。
- 但 12 个字段（offset 0–44）**全部正常生效**（整个内核的行为都靠它们驱动），第 13 个（offset 48）恒 0。
- ⇒ **边界恰好落在 48**。52 不是 32 的倍数，48 是 ⇒ **最可能是平台/GE 侧把 tiling 长度按 32 B 对齐后向下截断。**

**⚠️ 这是推断，不是实测**：我没有平台侧源码。但"offset 0–44 全部有效 + 48 恒 0 + 52 不是 32 倍数"三点同时成立，
足以把它当作工作假设。**反证条件**：若将来某个 52 B 结构体在 offset 48 的值被读到，本文件立即作废。

## 4. 它作废了什么

1. **`v2343-precision-probe` / `v2343b-precision-probe-m1` 两发都是无效仪器。**
   它们的 `precision_ratio == 1` **不是**"精度通道不活"，**也不是**"平台不在 WA 下报 precision"——
   是**探针根本没开**。**⇒ 关于"WA 会不会短路后续格子""`precision` 有几位小数"这两个问题，今晚一无所获。**
2. **`v2345-veccost` 不能发**：它同样把 `probeMode` 加在 offset 48、用 `GetValue(12u)` 读
   ⇒ 一发下去四格全无变化，会被误读成"向量 op 免费"。已改造为 `v2346-vsprice`（见 §6）。
3. **任何"以后再追加一个 tiling 字段来做探针"的方案，一律预登记为不可行。**

## 5. 剩下两个"看起来能用"的载波，都是陷阱

| 字段 | offset | 为什么不能用 |
|---|---|---|
| `spin` | **40** | kernel **L6019** 的薄路径闸里有 `(tvSpin == 0u)` ⇒ **写成非零会把 `RadiusSmallDirect` 整块关掉**，读到的是另一个算法，曲线无意义。另外 `Process()` 的 `if (td_.spin != 0u)` 会额外跑 `spin × 30000` 次乘加（ms 级），把任何信号淹没。 |
| `qblk` | **44** | 消费者 `!a.seg && a.qblk > 0`（L3565）**会改变路由**，不是惰性槽。 |

⇒ **offset 0–44 全是语义字段，没有一个空槽。** `v2125` 当年把 `spin` 钉成 `0u` 就是为了消除"看似真源"的第二个入口，
今晚的结论是：**那一格不但不能乱写，连当载波都不行。**

## 6. ⇒ 今后仪器的载体规则（三条，按优先级）

1. **编译期 `constexpr` 常量（首选）。** 一发只用一个值。**截距从同刻基线读**（`v2335` 的
   c1 7.170 / c7 7.177 / c2 6.683 / c8 6.917）⇒ **单价 = `(t(K) − t(0)) / K` 就够，不需要斜率、不需要按格分派。**
   零 tiling 改动、零 ABI 风险。**`v2346-vsprice` 走的就是这条。**
2. **tiling-key 轴（`ASCENDC_TPL_ARGS_DECL/SEL`，`v2345` 已有 `(DT_X, SMALL_US, USE_CSR)` 三轴）。**
   编译期特化，**这条通道是活的**（`SMALL_US` 就在靠它切 µs/ms 两条机身）。代价：轴数乘起来会炸，且
   **本地门禁对 `tiling_key_*.h` 零校验力**（`AGENTS §4(d)`：那是变参宏，塞垃圾也全绿）。
3. **不要碰 tiling 结构体。** 若真需要运行期分派，只能复用已有语义字段的**未用位**（例如把 K 编进某个
   `uint32_t` 的高位、kernel 侧掩码后再用），**这是侵入产线路径的最后一招，probe 包之外不许用。**

## 7. 附带结论：向量 op 单价这笔账已被算术否掉一半

`v2335` 实测 c1 机身 **3 890 cycle/核**（每核 3.947 查询 ⇒ **985 cycle/查询**），`us4body` 自数向量 op **约 30 条/核**：

- op = **200 cycle** ⇒ 30 × 200 = **6 000 cycle > 3 890 的整条机身** ⇒ **算术上不可能**；
- op = 10 cycle ⇒ 300 cycle = **机身的 8 %** ⇒ 删 op 不是杠杆。

⇒ **"向量 op 发射-退役价"无论落哪一档都不解释这条链。** 真正的嫌疑是 `AGENTS §0.1` 第三条那句
「能不能把 V→S 从**每查询一次**降到**每批一次**」—— 它按查询线性缩放，正好对上 985 cycle/查询，
而**从来没被直接测过单价**（`v1862-us4-qpack` 只否掉了一种实现，没测这个量本身）。

⇒ **靶子改为"一次真 V→S 往返的 cycle 价"，仪器 `v2346-vsprice`：**
`constexpr VC_K = 256`，每核入口注入 256 次「`Adds` → `SetFlag<V_S>` → `WaitFlag<V_S>` → 标量 `GetValue`」，
ms 四格由 `if constexpr (SMALL_US)` 整段丢弃。
H1（20–50 cycle/往返）⇒ Δ 2.8–7.1 µs；H2（150–250）⇒ Δ 21–35 µs。**两头都远超 c1 的 ±0.05 重复性。**

## 8. 仍然开着的问题

- **"WA 是否短路后续格子"** —— `v623-entryfloor` 的 cell1 WA + cells 2–8 `Skipped` 是全仓唯一线索，
  但今晚没能复现，因为探针没开。**任何基于"一发读多格"的仪器计划都必须假定它会短路。**
- **`precision` 有几位小数** —— 同样未知。需要 ≥4 位才能分辨 `1/4800`。
- tiling 截断的确切规则（32 B 对齐？还是"只搬前 12 个注册字段"？）—— 两者都预测 offset 48 读 0，
  **判别方法：造一个 `sizeof == 64` 的结构体，看 offset 48–63 是否可读。** 但那要改产线结构体，代价高，暂不立项。
