# v2234-s5evt-fix —— 修掉 `v2233` 第 4 处的真机必炸竞争（含 `qcb/qif` 装载的二次收紧）

| 项 | 值 |
|---|---|
| 血统包 | `v2233-s5evt`（= `v2221-s4pack-c4dma` + 4 处 `PIPE_ALL`→精准事件） |
| 唯一变量 | 与 `v2233` 同一件事（同步档位），**只修同步正确性**：第 4 处补齐 `V→V` 与 `V→S` 两条边；另把 `qcb/qif` 装载处的 `PIPE_ALL` 收到 `MTE2→S` |
| 🔴 `v2233` 状态 | **废包，禁止发炮**：第 4 处漏了 `V→V` RAW 冒险（`c3/c5` 真机必 WA） |
| 预期 | c4 **335~362 µs**、c5 **112~140 µs** `[MODEL]`（与 v2233 同量级，多一道 `PIPE_V` 的代价 ≈ 1.04 cycle×40 道/核 ⇒ 可忽略） |

---

## 0. 修的是什么（lead 逐行审计抓的，本地 shim **查不出来**）

`v2233` 把批尾 `PipeBarrier<PIPE_ALL>()` 换成了只有 `S_V`。原文注释「S 写 `rw` / V 写 `row32` -> 读」里的
**"V 写 `row32`" 是 V 流水线**，而 `S_V` 只保 S→V：

| # | 冒险 | 具体位置 | `v2233` 是否保 | 后果 |
|---|---|---|---|---|
| (a) | **V→V RAW** | `spOK` 臂批内 `Cast(rw, u.dd[...])` 是 V 写 `u.row32`；**最后一轮** `tq == nb-1` 时 `if (tq+1 < nb) { PipeBarrier<PIPE_V>(); }` **不执行**；紧随 `Cast(u.row64(), u.row32)` 是 V 读 | ❌ | 真机读到未落地数据 ⇒ `c3/c5` 必 WA |
| (b) | S→V | `rw` 由标量 `SetValue` 写，`Cast` 是 V 读 | ✅ | — |
| (c) | **V→S RAW** | `kW && kScal` 时 `RADIUS_ROWSCAL(a.o1, ..., u.row32, ...)` 是**标量**读 `u.row32` | ❌ | 真机 WA |
| (d) | V→MTE3 | `DataCopyPad(gST/gO1, u.row32/u.row64)` | ✅（父包既有 `SetFlag/WaitFlag<V_MTE3>`） | — |

### 修法（逐字）

```cpp
PipeBarrier<PIPE_V>();                        // (a) V→V
SetFlag<HardEvent::S_V>(0);                   // (b) S→V
WaitFlag<HardEvent::S_V>(0);
if (kW && kScal) {
    SetFlag<HardEvent::V_S>(0);               // (c) V→S（仅标量行路径需要）
    WaitFlag<HardEvent::V_S>(0);
}
```

`V_S` 只在 `kW && kScal` 时付，与消费者 `RADIUS_ROWSCAL` 的守卫**同一条件** ⇒ 不多付。

## 1. 顺带收紧：`qcb/qif` 装载后的满排空

原文（`spOK` 臂 `qp` 循环头）：4 条 `DataCopyPad`（`gQX/gQY/gQZ/gQJ` → `u.qcb/u.qif`）+ `PipeBarrier<PIPE_ALL>()`。

**全文 `grep 'qcb\|qif'` 逐个消费者核过**，在本批活跃区间（v2233 L5128–5334）里**只有 6 处标量 `GetValue`**：
L5128 `u.qcb.GetValue`、L5153/L5173/L5209/L5222/L5334 `u.qif.GetValue` —— **无任何向量消费者**。
⇒ 只需 `MTE2→S` 一条边：

```cpp
SetFlag<HardEvent::MTE2_S>(0);
WaitFlag<HardEvent::MTE2_S>(0);
```

**批尾 `PIPE_ALL` 保留**（`qp` 循环末）：它承担"上一轮标量读完成 → 下一轮 MTE2 覆写 `u.qcb/u.qif`" ⇒ 不删。
也就是说这里只删掉了"每批一次全排空"里**多余的那一半**（MTE3/V 队列的等待）。

---

## 2. 门禁

| 门 | 结果 |
|---|---|
| `run_suite.py v2234-s5evt-fix` | **34/34 PASS**、`RESULT: PASS`（`Sort32>0` 11 / `MrgSort>0` 11 / `RadiusSortPoolG>0` 11） |
| 静态红线 | 4 文件 **367 607 B**（内核 **339 814 B**）⇒ 门 `< 390 000` 余 **22 393 B**；`CRLF=0`；`PRINTF/getenv/cstdio/iostream=0`；`noinline=5` |
| `PIPE_ALL` 真道数 | **130**（父包 135；`v2233` 131） |
| 新事件计数 | `SetFlag<MTE2_S>` 3 / `<V_S>` 18 / `<S_V>` 9 / `<V_MTE2>` 6 / `<MTE2_V>` 16 |

⚠️ **本地门禁对同步语义仍是零校验力**（shim 的 `SetFlag/WaitFlag` 是 no-op）。34/34 只证"数据流没改坏"；
方向正确性的依据 = §0 的四条边逐条推导 + 这五种 `HardEvent` 在父系里早已真机在用。

## 3. 与 `v2233` 的关系

- `v2233` **作废**（NOTES 已加红头），未提交、未进台账。
- `v2234` 是**唯一可发**的同步档位包；与 `v2221` 的差异仍只有一个文件、5 处 hunk（4 处 `PIPE_ALL`→精准事件 + 1 处 `PIPE_V` 补边）。
- 反证条件不变：c4 ≥ 410 且 c5 ≥ 190 ⇒ 满排空不是大头，同步方向永久关闭。
