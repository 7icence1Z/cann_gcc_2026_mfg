# v344-seggm-grid —— 把 c3 的 seg 臂向量化**拼到当前最好的网格基底上**

> **本包 = `v332-gridtile-fp32`（第 144 炮的网格桶）+ `v338-seggm`（g1 的 seg 臂 `CompareScalar`+`GatherMask`）的机械合并。**
> 为什么必须合并而不能直接发 `v338`：`v338` 的基底是 `v328`，**不含网格**。若平台按"最后一次提交"记分，
> 直接发 `v338` 会把 c4/c5 从 `12.6 / 10.3 ms` 打回 `63.8 / 51.7 ms`。**这条风险不允许赌。**

## §1 唯一变量：**新增 seg 臂**

`v344` 相对 `v332` 只多一块代码，两个插入点，**既有行一行未改**：

| 位置 | 内容 |
|---|---|
| `op_kernel/radius.cpp` L1290 前 | `#ifdef RADIUS_HAVE_VEC` 包裹的 179 行：`RadiusVecSegScan<DD>` + `RadiusVecSegBlk<DD>`（自 `v338` 原样搬入） |
| 同文件 L1392 前 | 9 行分派钩子：`if (!FP16 && a.seg && a.probe && a.n >= 256 && xbe > xb) { RadiusVecSegScan<DD>(...); continue; }` |

`op_host/radius.cpp`、`op_kernel/radius_tiling.h`、`op_kernel/tiling_key_radius.h` 与 `v332` **逐字节相同**（已核 md5 相等）。
`RadiusGridScan` / `RadiusVecGateScan` / `RadiusVecGateScanHalf` / 标量 `RadiusScanQuery` **一字未动**。

**因此本发的预期读数**：
- **c3 是唯一目标格**（`seg` 标量臂，第 144 炮 2042.967 µs / 37.93×）⇒ 预登记 **120–500 µs**（理想值 = 2× 官方 53.861 ≈ 107.7，我方每查询扫 `2n`）。
- c4 / c5 / c6（网格臂）**必须与第 144 炮同档**（12.6 / 10.3 / 9.7 ms ±15%，仪器噪声）。
- c1 / c7（其它臂）**必须不动**（±15%）。
- c2 / c8（小 `seg`）可能微动：它们 `n < 256` 或 `probe` 关 ⇒ 结构上不进新路径 ⇒ 应不动。

## §2 已知单点风险（g1 已登记，这里照抄不许删）

1. **三个 API 在判题机 CANN 版本上是否存在**：`CompareScalar` / `GatherMask` / `CreateVecIndex`。
   一手证据只有"官方同题 `radius.cpp` L141–169 在用"，**版本号未核实**。不存在 ⇒ **编译失败，整包 0**（额度烧 1 次，台账不回退）。
2. `CMPMODE::LE` 在 `CompareScalar` 上的支持（仓内只有 `Compare` 的 LE 先例）。
3. `GatherMask` 输出是否按下标升序（官方直接当有序表用）。
4. `selectCnt` 时序：已按官方同位改成 `PipeBarrier<PIPE_ALL>()`（两处）。
5. **`ignore_same_index` 不碰掩码位**（改为读回同一 `d2` 再在写槽时跳过 `j==i`）⇒ 掩码位序（LSB/MSB）**两种都必须 OK**。

## §3 合并自检

- v332 kernel md5 未记录为基线（见 §5 门禁输出）；v344 kernel `106550 B` / `1844` 行 / `\r\n = 0`。
- 插入断言全部通过：块首 = `// ======== [v338]`、块尾 = 空行、含 `RadiusVecSegScan`；钩子首 = `#ifdef RADIUS_HAVE_VEC`、尾 = `#endif`、含调用。
- `VEC_SCH` 在合并后出现 32 次（定义 + 使用，全部来自 v338 块）。

## §4 预登记（读数一到就填）

| 格 | 第 144 炮 µs | 预登记 |
|---|---|---|
| c3 | 2042.967 | **120–500 µs**（≥4×） |
| c4 | 12646.850 | 10.7–14.5 ms |
| c5 | 10340.127 | 8.8–11.9 ms |
| c6 | 9675.800 | 8.2–11.1 ms |
| c1 | 46.247 | 39–53 |
| c2 | 17.203 | 14.6–19.8 |
| c7 | 56.607 | 48–65 |
| c8 | 13.537 | 11.5–15.6 |

**若 c3 没进 500 µs 而其它格全对** ⇒ 先查 §2 第 3 条（`GatherMask` 升序）与块宽 1024。
**若 c3 变慢** ⇒ 新路径的固定开销吃掉了收益（每查询 `2n` + `PieceBarrier`），回退。

## §5 门禁

```
python -B tools/pre_submit.py ops/radius/v344-seggm-grid --base ops/radius/v332-gridtile-fp32
  OK [S1] pack_gate PASS（--strict-warn）
  OK [S2] 8 文件齐备，合计 118949 B
  OK [S3] 相对 v332-gridtile-fp32 变化 2 个文件: NOTES.md / op_kernel/radius.cpp
  OK [S6] 实现语义 = wrap-attr-global-scan-beyondclamp
  OK [S4] 64/519（参考内置字面窗假设，不阻断）
RESULT: PASS 可以提交
```

**可达性自核（合并后逐行确认）**：钩子在 L1574–1582，位于**逐查询循环内**、`RadiusScanQuery` 调用（L1584）之前；
整段分派 `if (!FP16 && !a.seg && a.n >= 256)`（L1490 附近）与 `if (FP16 && !a.seg ...)` 都要求 `!a.seg`
⇒ `seg` 用例**必然落到逐查询循环**，钩子可达。
`a.probe` 的真值来源 = host `args_.probe = !(bx<=1 && by<=1 && m*k==2400) && !gate322`（kernel L1661）
⇒ **c3（多批）probe = true ⇒ 新路径会对 c3 生效**；`c1`（`m·k=2400` 单批）与 `c8`（`gate322`）probe = false ⇒ 不生效。

## §6 第 145 炮读数（本包唯一一炮）

- **sid `6aff540185ad43bbe0223918`**，2026-11-20 **03:54:39**，8/8 `Pass`（`precision` 全 `1`）。
- 读数 µs `[47.554, 16.973, 2045.567, 12523.213, 10294.442, 9675.906, 59.044, 14.163]`；衍生均分 **15.96**（第 144 炮同口径 15.99）。

| 格 | 第 144 炮 | 本发 | 判决 |
|---|---|---|---|
| c3 | 2042.967 | **2045.567** | **预登记落空**：钩子要求 `!FP16`，而 **c3 是 fp16 臂**（见 §7） |
| c4 | 12646.850 | 12523.213 | 网格未动，漂移内 |
| c5 | 10340.127 | 10294.442 | 同上 |
| c6 | 9675.800 | 9675.906 | 同上（逐位级重合） |
| c1/c2/c7/c8 | — | 1.03/0.99/1.04/1.05× | 漂移内 |

## §7 这一发真正买到的东西

1. **三个 API 存在**：`CompareScalar`/`GatherMask`/`CreateVecIndex` 在判题机 CANN 上编过 ⇒ g5 的格内向量扫解锁。
2. **c3 是 fp16 臂，不是 `seg` 标量臂**（我会错了一处）：铁证 `v331-2dtile-fp32/NOTES.md:210` 记着
   "c3 2589.167 → 2294.123 是第 140 炮加 fp16 臂的当发兑现"，`v328-vecgate-fp16/NOTES.md:168` 直接写"c3（fp16 d3）"。
   ⇒ `RadiusGridScan` 的门 `!FP16` 才是 c3 停在 37.98× 的真因；本包对 c3 是**构造性 no-op**。
3. **`seg` 臂仍未被测到**（c3 是 fp16、c8 被 `gate322` 关 probe、c2 若 `n<256` 也不进）
   ⇒ 这条轴的状态是**未测**，不是**已闭**。本包的 `RadiusVecSegScan` 保留在树里，等一个真能触发的用例。
