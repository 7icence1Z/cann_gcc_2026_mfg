# prep 探针报告（`v2488-prepfloor`）

**读法**：判题 `c1` 读数 = `t0(20) + prep + 探针自开销(<0.02 µs)`，其中 `t0(20) = 5.090 µs`（`v623-entryfloor`，c1 单格、2–8 全 `Skipped`）。
⇒ **`prep = c1 − 5.090`**。本包不跑任何查询，因此 `c1` 必然 WA、`c2–c8` 必然 `Skipped`，属设计。

## ① `prep` 边界逐行（行号 = `ops/radius/v2488-prepfloor/op_kernel/radius.cpp`）

| 段 | 行 | 内容 |
|---|---|---|
| tiling 读取 | 5980–6011 | 入口 `DataCopyPad` tiling → `GetValue`×12（在 `RadiusSmallDirect` 之前，**在被测窗口内**） |
| `x` 点 DMA | 2457–2469 | `DataCopy(raw/rawH, …)`，`if constexpr (PREP_CUT != 2)` |
| `y` 点 DMA | 2477–2495 | `DataCopyPad(rawY/rawYu, …)`，`yUb` 含 `PREP_CUT != 2` |
| 造表开始 | 2498–2503 | `SetValue`×8（`ixf`/`ixs`），`if constexpr (PREP_CUT != 1)` |
| 掩码常量 | 2508–2512 | `Duplicate(pmsk 偶/奇)`（仅 `DD==2`） |
| 索引表倍增 | 2520–2528 | `S_V` + 8 轮 `Adds`；**造表最后一项 = L2526** |
| fp16 解码 | 2531–2539 | `MTE2_V` + `Cast(raw, rawH)` |
| 解交错 | 2545–2585 | `DD==2`：`GatherMask`×2（2552–2563）；`DD==3`：`Gather`×3（2567–2569） |
| `y` 就绪 | 2587–2601 | `MTE2_S` / `V_S` —— **prep 的最后一道同步** |
| **切点** | **2616 / 2632** | `PipeBarrier<PIPE_ALL>` → 读产物 → `a.o0[0] = prepWord` → **`return true`** |
| 第 1 条查询 | 2740 起 | 批次循环 `RadiusLoadPoint` 取 y / `Adds` 平移到 `d2`（本包**不可达**） |

**判据**：切点之前 = 全部 prep（造表 / 点 DMA / 解交错 / 就绪等）；切点之后第一条指令 = 第 1 条查询的第一条向量 op。
故该 `return` 的位置**恰好**等于「prep 全跑完、查询一条没跑」。

## ② 为什么这是「prep 跑完」而不是「prep 被优化掉」

三道独立保险，缺一不可：

1. **`PipeBarrier<PIPE_ALL>`（L2616）**：在 `return` 前把 V / MTE2 / MTE3 / S 四个 pipe **全部排干** ⇒ 不是「指令发出去就退」，
   而是 prep 的每一条 `Adds`/`GatherMask`/`Gather`/`DataCopy` 都**真执行完**（时间真实计入）。
2. **产物写回 `a.o0[0] = (int64_t)prepWord`（L2631）**：`prepWord` 是从 prep **终产物**读出的 32-bit 字
   （a 档 = 解交错输出 `c0[0]`，b 档 = 点 DMA 落地的 `raw[0]`，c 档 = 造表产物 `ixf[0]`），**不是常量、不是入参**。
   写 GM 是**不可消除的副作用** ⇒ 整条「造表 → 点 DMA → 解交错 → 读 c0」链路有消费者，编译器删不掉。
3. **返回值被消费**：`return true` ⇒ 调用点（`RadiusRunRange` L3555 / 入口快路 L6077）立即 `return`，不再走厚路径；
   bn=40 实测 `ok=40/40` ⇒ 每个核都真的执行到这一行（不是被 DCE 掉的空函数）。

> 探针自开销：1 道 `PIPE_ALL`（≈1.04 cycle）+ 1 次 UB 标量读（≈7.4 cycle）+ 1 次 8 B GM 标量存 ⇒ **<0.02 µs**，对 0.3–1.7 µs 的判读无影响。

## ③ 三种可能观测的后续动作

| `c1` | 推出 `prep` | 后续动作 |
|---|---|---|
| **5.0–5.5** | ≈0.3 µs | 冲刺线**不存在**（1.381 是老内核的数）⇒ 立即停手，改打别的格；把「压 prep」从排期表删掉 |
| **5.5–6.0** | ≈0.5–1.0 µs | 有 0.5–0.9 µs 可榨（+2~+4 均分）⇒ 发 b/c 两档把「点 DMA」与「造表+解交错」拆开，只打最大那一项 |
| **6.0–6.7** | ≈1.0–1.7 µs | 老口径成立（+10 均分）⇒ 全力压 `prep`：先打解交错（`GatherMask`×2 / `Gather`×3）与 8 轮倍增造表 |
| **≥6.7** | >1.6 µs | **先查再动**：确认 c1 真进 `RadiusSmallDirect`（bn=40 已证 40/40）、blockDim 是否 20、入口是否还有别的串行项；不许直接开新优化 |

> ⚠️ 本包是**仪器包**，不是候选包，**不许当候选发**；它的 `out` 永远不可能是 golden。
