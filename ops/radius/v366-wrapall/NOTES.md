# v366-wrapall —— 多批向量臂拆掉 `n` 门槛（`WV_MIN 256 → 1`），同时带上表修复

- 血统：`v364-wrapvec-half`（= `v361-fp16grid` + `RadiusWrapScanVec<DD,FP16>`，门槛 `WV_MIN = 256`）
  **再加**本文件两处改动 ⇒ 相对 `v365-vtab` 的唯一变量 = **多批向量臂到底跑不跑**。
- kernel：`op_kernel/radius.cpp` **108796 B / 1786 行**，md5 `CFA15053FC616730DA39957299BD6C29`
- 门禁：`_syn342.py` ⇒ `rc=0 core=71093 B tu=98153 B`；`pre_submit.py` ⇒ `RESULT: PASS 可以提交`

## 1. 改动

| # | 改动 | 依据 |
|---|---|---|
| A | 索引表向量化（`CreateVecIndex` + `Muls` 取代 4096 次标量 `SetValue`） | 见 [`v365-vtab/NOTES.md`](../v365-vtab/NOTES.md) §2–§3 |
| B | `constexpr int64_t WV_MIN = 256` → **`1`** | 见下 |

## 2. 为什么门槛是关键（第 156 炮的 no-op 必须先解释掉）

第 156 炮 `v363-wrapvec`（8/8 Pass，`WV_MIN = 256`）对 c2 是 **no-op**：20.353 → 20.020 µs（−1.6%，噪声垫内）。
两种解释**互斥**，只差一个数：

- **H1**：c2/c8 的 `n < 256` ⇒ 门槛把它们挡在臂外 ⇒ **这一发里那段新代码一次都没执行** ⇒ no-op 是必然，
  而且**收益还在**（拆门槛就能拿）。
- **H2**：`n ≥ 256` ⇒ 臂执行了但打不过标量链 ⇒ 多批这条线该关掉，转去打串行 GM 链。

**支持 H1 的三条**：
1. 形状普查（第 131 炮 `s = [73,1,23,19,31,17,77,5]` 反解，[`specialize/REPORT.md`](../../build/research/specialize/REPORT.md) §2.1）：
   **c2 = `bx > 1` 多批 · fp32 · D2 · K<64；c8 = `bx = 1 ∧ by > 1` 多批 · fp16 · D2 · K<64**，且 `N ≥ 131072` 全 0 命中。
2. c2 只 20 µs，而**稠密臂光造表就要 ~14–29 µs** ⇒ c2 若在稠密臂里不可能这么便宜 ⇒ 它的扫描量极小。
3. [`v343-tinypro/NOTES.md`](../v343-tinypro/NOTES.md) L68–72/L83 明确记：c2/c8「一个都不进三条 `!seg` 臂」，
   走**标量尾段的串行 GM 读链**（`py`/`px`/`y`），`m = 20`、`blockDim = 20` ⇒ 每核只有 1 条查询，
   延迟 100% 落在墙钟上、一分摊不掉。

## 3. 小 n / fp16 的逐槽等价性（新的验证面）

`build/_wv_equiv.py` 原本的取值域是 `n ∈ [1,3000)`，**小 n 本来就在里面**。为了这一发又加了两档：

| 命令 | 结果 |
|---|---|
| `WV_NMAX=300 python -B build/_wv_equiv.py 500` | `mismatched_queries=0`, `points_scanned=611145` ⇒ PASS |
| `WV_NMAX=60 WV_FP16=1 python -B build/_wv_equiv.py 500` | `mismatched_queries=0`, `points_scanned=112609` ⇒ PASS |
| `WV_FP16=1 python -B build/_wv_equiv.py 400`（原域 + fp16） | `mismatched_queries=0`, `points_scanned=5259253` ⇒ PASS |

## 4. 预登记

| 读数 | 判决 |
|---|---|
| c2 **20.35 → ≤10 µs**（`t/tbest` 3.80 → ≤1.9） | **H1 成立**：门槛一直是病根。c8 应同步掉（同 shape），`+~1.5–2.5` 均分 |
| c2 掉到 12–16 µs | 臂生效但只拿回一半 ⇒ 剩下的在串行 `py`/`px`/`y` 前导链（tinypro 那条线） |
| c2 仍 ~20 µs（±2%） | **H2 成立**：多批向量臂这线**关掉**，不再发它；转去打固定开销/前导链 |
| c2 变慢 | 臂的固定成本（表 1024 项 + 每块 DMA/barrier）在极小 n 上不划算 ⇒ 改用「小 n 专用：单块 + 不做表」 |
| 任一格 WA | 小 n 的块/DMA/掩码边界错了 ⇒ 回滚，先重建 `n < 64` 的本地逐槽对拍再发 |

**必须同时看 c8**：c8 是 `bx = 1`（x 只有一批）⇒ 它的两段退化成 `[0, xbe) ++ [xbe, n)` 即整段一次扫，
`xbe = n` 时直接把 `[0,n)` 扫完 —— 若 c8 明显掉而 c2 不动，说明 `bx > 1` 的两段逻辑有问题（而不是门槛）。
