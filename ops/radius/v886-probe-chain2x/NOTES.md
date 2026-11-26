# v886-probe-chain2x —— 幂等放大器：`RadiusCellExact` 算术链整条再跑一遍（**探针，不是候选**）

> 本包**没有发过炮**，一切性能数字 `[UNVERIFIED]`，只写「预期值 / 依据 / 反证条件」。
> 仿真门禁（`_golden_cmp` / `_suite_cells` / `_suite_vec`）**只证语义与幂等**，不证 API、不证 UB 对齐、不证性能。
> **本包不许单独当候选发炮**：它的唯一用途是给「2 链交错」定价（见 `build/spatial-a/CONFLICTS.md`）。

## 血统

- 父包：`ops/radius/v870-slim-mech`（当前 best 机制包）
  - `op_kernel/radius.cpp` = **131 316 B / 2154 行 / md5 `04D9720CD00CDCC59E1D0FC2E75D74BB`**，CRLF **0**
  - 判题读数（sid `6b0646e885ad43bbe06f38ae`，8/8 Pass）：`8.997 / 7.430 / 75.121 / 600.029 / 260.158 / 382.410 / 9.450 / 7.683`
- 本包：`op_kernel/radius.cpp` = **132 090 B / 2163 行 / md5 `8A8617F035722F2E17BD77EE8E2A571D`**，CRLF **0**
  - 相对 134 104 B 基线：净 **−2 014 B**；相对父包 **+774 B / +9 行**（其中 8 行是注释，代码只多 1 个 `for` + 1 个 `PipeBarrier`）
- 生成器：`build/_mk886.py`（可重放；1 处锚点替换，`assert count==1`，写出后 `assert '\r\n' not in`）

## 唯一变量（具体到行，行号 = 本包）

`op_kernel/radius.cpp` **L1519 起**（`RadiusCellExact` 内、`for (int q...)` 循环体内）：
把整条 `for (int d=0; d<DD; ++d)` 算术段外面套 `for (int rep=0; rep<2; ++rep)`，
两遍之间夹一个 `PipeBarrier<PIPE_V>()`（防编译器跨屏障做 CSE）。

```
for (rep=0..1) { for (d=0..DD) { Adds(v,packed(d),-ys[d],al); ▮; Mul(v,v,v,al); ▮; if(d){Add(dist,dist,v,al); ▮;} } ▮; }
```

**不动**：`slab / packet / capacity`（L1408）、`packed(d)/plane(d)/raw/halves/dist/term/work/hits/mask`
的全部 UB 地址、候选顺序、掩码语义、`GatherMask`、`counts/rows`、写回、快路径。

## 幂等性（为什么输出必须逐字节不变）

- `d == 0`：`Adds(v, packed(0), -ys[0], al)` 把 **`dist` 覆盖**成 `(p_0 − y_0)`（不是累加）；
  `Mul` 后 `dist = (p_0 − y_0)²`。
- `d >= 1`：`Adds/Mul` 重算 `term = (p_d − y_d)²`，再 `Add(dist, dist, term)`。
- ⇒ rep=1 的每一次 `Adds` 都从 `packed(d)` 与 `ys[d]` **从头重算**，不经任何第一遍的残留量
  ⇒ rep=1 结束后 `dist` 与 rep=0 结束后**逐位相同**（同指令、同操作数、同 IEEE 舍入序）。
- `CompareScalar / GatherMask / 写回` 全部在 rep 循环**之外**，一查询仍只执行一次 ⇒ 掩码与压实结果不变。
- 硬证据：`_golden_cmp … v870-slim-mech v886-probe-chain2x` **8/8 逐字节相同**（见下）。

## 这一发在测什么、不测什么（预登记，先说死）

- **测**：ms 三格里「`RadiusCellExact` 的算术链（Adds/Mul/Add × DD + `PIPE_V` 屏障）」的**全长单价**。
  第二遍 = 这条链的完整副本 ⇒ `Δµs` 就是它的价格，没有别的解释通道。
- **不测**：`CompareScalar` / `GatherMask` / 标量命中环 / 写回（它们不在 rep 循环里）。
- **不测**：2 链交错能否兑现（那要另发 `v887`；本包只给上限定价）。
- 已知偏置：rep 循环多出的那 **1 个 `PipeBarrier<PIPE_V>`/查询** 也算进了 Δµs。
  按 §0.5.3 的屏障口径（`PIPE_ALL`→flags 只值 0.08 µs 量级）它 ≤2~3% 的 Δµs，**不改变判据符号**。

## 预登记判据（**先写死，再看读数**；口径 = 相对 `v870` 的 c4）

| c4 Δ | 结论 | 动作 |
|---|---|---|
| **+20~35%**（600 → 720~810）| 算术链 ≈ 60~90% 的账，且是**延迟/串行**性质 | **做 2 链交错**（`v887`），预期拿回 40~45% |
| **+2~5%**（600 → 612~630）| 算术便宜 ⇒ 账在 `CompareScalar`/掩码 或标量段 | **放弃交错**，改打掩码（每 2 查询一次比较 / 掩码位宽） |
| **+0%（±1.7% 以内）** | 探针被编译器消掉，或整段无成本 | **两个解释都成立 ⇒ 探针无效**，必须换法再定价（不许当成"算术便宜"的证据）|

- 同判：c5（`260.158`）应给更大 Δ（`al`≈2 倍宽）；c6（`382.410`，grid 臂）**应几乎不动** ——
  如果 c6 也大幅变慢，说明我把它归到 grid 臂的判断错了，`NOTES` 必须改。
- 通过门槛：8/8 Pass、precision 全 1（幂等 ⇒ 必须逐位相同，`precision` 掉一点点都是 bug）。

## 为什么不是已闭方向（两条反证的正面回答，全文见 `build/spatial-a/CONFLICTS.md`）

- §0.5.3 的「**依赖深度 0.00**」：那一条**没有独立 sid**；同机理的实现是 `ops/radius/v636-chain` 的 **(d) 项**
  （「依赖链 9 环 → 6 环，B/C 两项可同时起飞」），那一发的目标格是 **c1/c7/c8（µs 格）**，
  而 `v637-gmfloor` 已独立证明 **µs 格的向量算术 ≈ 0 µs** ⇒ 「0.00」恰好是"那里本来没钱"的读数，
  **对 ms 格零信息**。本包是第一次在 **ms 格（cells 臂）** 给算术链定价。
- §0.5 闭的是**单链内**的旋钮（换屏障类型、加深度）；本包**不改任何语义、不加任何缓冲**，
  只把同一条链跑两遍来**定价**。它不是候选，是量具。
- 不是 `packet/slab/capacity` 炮：`v871`（packet 512 ⇒ c5 +58.6%）、`v875`（capacity 2048 ⇒ c5 +41.3%）已判死，
  本包这三个常量**一个字节都没动**。
- 不是 `v876-cap2kpair` 的重发：那一发是**两条查询链交错**（需 `dist2/term2/mask2/hits2` 四块新缓冲）；
  本包**不交错、不加缓冲**，只给交错的收益空间定价。

## 本地门禁（本机 mingw g++ 真编译 + 逐字节对拍；**只证语义与幂等**）

| 仪器 | 读数 |
|---|---|
| `build\_golden_cmp.py v870-slim-mech v886-probe-chain2x` | 见下（幂等 ⇒ 必须 **8/8 逐字节相同**）|
| `build\_suite_cells.py v886-probe-chain2x` | 见下 |
| `build\_suite_vec.py v886-probe-chain2x` | 见下 |
| `build\_prefire_check.py ops\radius\v886-probe-chain2x` | 见下 |

## 未发

**未发**（无判题 sid）。**不许发判题平台**（本阶段全体禁发）。是否排炮由主控决定。
