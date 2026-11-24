# v736-qcells-exact2 —— `RadiusCellExact` 改成**两查询一批**（屏障数减半）

- 血统：`v735-qcells-ncby-n`，md5 `DEDA94B5A45279914314F687E144A922`
- 本包 md5 **`228CCA926357DC552D9093652A76CAC1`**，**163 060 B（Δ = +2 324 B）**，CRLF 0
- 探针 `v736x-probe-exact2`（`armWorth=true`，29 例全部走臂）md5 `15AFF7E4A9E453CA2BE2531C09EA0414` ⇒ **PASS 29/29**

## 为什么这是**新机制**而不是调参

`F`（每查询固定开销 ≈1400 cycle，模型由 c4 = 571 µs / 550 查询、c5 = 132 µs / 63 查询两发独立读数标定）
的大头不是算术，是**屏障与 V→S**：每个查询结束要 2 次 `PIPE_ALL`（`GatherMask` 后的 V→S 与计数收尾）
＋每维 3 次 `PIPE_V`。两个查询**彼此独立** ⇒ 可以共享同一组屏障。

**向量算符条数完全不变**（同一组 `Adds/Mul/Add` 各做两遍），只是把屏障从「2 查询 × 一套」压成「1 套」：

| | 现状（逐查询） | 本包（两查询一批） |
|---|---|---|
| 每维 `PIPE_V` | 3 | 3（**两查询共用**） |
| `CompareScalar` 后 `PIPE_V` | 1 | 1（**共用**） |
| `GatherMask` 后 `PIPE_ALL` | 1 | 1（**共用**） |
| 收尾 `PIPE_ALL` | 1 | 1（**共用**） |
| ⇒ 每查询屏障数 | 3·DD+3 | **(3·DD+3)/2** |

## UB 全部借位，**零新增字节**

| 借用张量 | 位置 | 为什么安全 |
|---|---|---|
| `dB`（第二累加器） | `plane(0)+plane(1)` 的连续 16 KB @16K | Exact 期间两平面已死；下一次 slab 的 `RadiusCellLoad` 会重载 |
| `termB`（第二 Scratch） | `u.work` @136K（与 `hits` 同址） | 累加阶段用，`GatherMask` 阶段让给 `hits` |
| `mkB`（第二掩码） | `cut(0)+cut(1)` @152.5K，512 B | 只有 `RadiusCellRows` 用，Exact 期间已死 |
| `hitB`（第二命中表） | `u.term` @120K | 累加结束即死（与 `halves` 重叠，`halves` 在 load 后已死） |

`used ≤ 4096` 时掩码正好 512 B（`capacity/8`），与 `u.mask`（@152K）不交叠。

## 唯一变量（`op_kernel/radius.cpp`，`RadiusCellExact` 整体重写）

```
- for (int q=0; q<nq; ++q) {        // 逐查询：每维 3 屏障 + 2 次 PIPE_ALL
+ for (int q=0; q<nq; q+=2) {       // 两查询一批
+     bool two = (q+1 < nq);        // 尾查询走同一路径（B 侧整体跳过，cB 置 a.k ⇒ 不进 pending）
+     ... 两查询各自的 Adds/Mul/Add，共用每组一条 PipeBarrier<PIPE_V>
+     ... 两次 CompareScalar ⇒ 一次 PIPE_V；两次 GatherMask ⇒ 一次 PIPE_ALL
```

`pending` 语义保持「还有几个查询没填满」：`(cA < a.k) + (cB < a.k)`，尾查询时 `cB` 预设 `a.k` ⇒ 贡献 0。

## 预期增益 + 预登记判据

F 的屏障部分按 460 cycle 计，减半 ⇒ F 1400 → ~1170（−16%）：

- c4：F 571 → ~477 ⇒ −94 µs ⇒ 655 → **~561**（−14%）
- c5：F 132 → ~110 ⇒ −22 µs ⇒ 317 → **~295**（−7%）
- ⇒ 逐格 c4 +1.1、c5 +0.9 ⇒ **均分约 +0.25**（单发在噪声边缘，但这是**可叠加的机制**：F 是 c4/c5 的主要残项）

| # | 判据 | 结论 |
|---|---|---|
| 1 | **c4 ≤ 600**（−8% 以上） | 屏障假设成立 ⇒ F 是屏障主导 ⇒ 继续压 F（下一步：4 查询一批需 64 KB 累加器，UB 不够 ⇒ 改「查询块复用掩码位宽」） |
| 2 | c4 ∈ (600, 640] 且 c5 ≤ 305 | 部分兑现 ⇒ 保留（不亏），F 模型里屏障占比下调 |
| 3 | **c4 > 655 或 c5 > 317** | 机制无效（借位导致伪共享/额外搬运）⇒ 回滚到 v735 |
| 4 | c1/c2/c7/c8 | 只有 +2.3 KB 体积税；`c2` 同夜比（v735 读数作参照） |
| 5 | 任一格 WA/RE / `precision_ratio != 1` | 本发作废。⚠️ 重点是 UB 借位：`dB`/`termB`/`mkB`/`hitB` 四处重叠若触真机对齐规则，症状会是 RE |

## 复现

```
python -X utf8 -B build\_mk_v736.py
python -X utf8 -B build\_mk_v736x.py
python -X utf8 -B build\_suite_vec.py v736-qcells-exact2    # ⇒ PASS 29/29（臂不执行，只证不越界）
python -X utf8 -B build\_suite_vec.py v736x-probe-exact2    # ⇒ PASS 29/29（臂全执行，证语义）★关键
```

## 本包 sid

未发（2026-11-24 07:49:33 窗口）。
