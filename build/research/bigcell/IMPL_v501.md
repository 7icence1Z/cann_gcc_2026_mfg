# IMPL_v501 —— 候选 1「每查询 ordering 原语瘦身」的落地记录（纯删除）

> 本文件只记**落地事实**；算法与预算在 [`REPORT.md`](REPORT.md) §8 候选 1、常数在 [`model.py`](model.py)。
> 包：[`ops/radius/v501-thin/`](../../../ops/radius/v501-thin/NOTES.md)。**未上机、未发射**（sid = 未发）。

## 1. 落地了什么

| 项 | v468-mixaiv | v501-thin |
|---|---|---|
| 内核 md5 | `473BE1DA0185CCBD90AF6C8BBD6CC6F2` | **`D3FB19A82E2098C893AEAAFD797035CF`** |
| `op_kernel/radius.cpp` | 107 792 B / 1719 行 | **107 705 B（−87 B）/ 1716 行** |
| 其余 7 个文件（含 `op_host/`、两个 tiling 头、两个 CMakeLists、README） | — | **逐字节相同**（md5 已逐个复核） |

**删除项（v468 行号）**：L1235–L1236 `S_V` 事件对、L1252 `PipeBarrier<PIPE_V>`、L1259 `PipeBarrier<PIPE_V>`。
**保留项**：L1271（掩码 RAW）、L1275（`PIPE_ALL`，V→S）、L1291–L1293（块尾）、L1130（造表后的 `PIPE_ALL`）。
**未做**：L1275 的 `PIPE_ALL → V_S` 降级（即 `REPORT.md` 里的"降 1"）—— 第二变量，本包刻意不含，
所以本包的读数会**低估**候选 1 的上界，但能干净归因。

## 2. 与 `REPORT.md` §8 的差异（重要，防止误引）

`REPORT.md` §8 的机制写的是「删 4 个 + 降 1 个」，即 6 个原语里删 L1235/L1236/L1252/L1259、留 L1271、把 L1275 降级成 `V_S`。
本包**只做了前半**（删 4 个原语 = 三处删除）。**百分比账不受影响**：§8 的「@40cyc 省 162.0 / 117.6 / 71.0 µs」
只按 iter × 4 × `c` 算，与 L1275 降级无关 ⇒ 本包的理论预期仍是 **c4 −12.1% / c5 −12.5% / c6 −15.5%、均分 +0.32**（@100 cyc = +1.03）。

## 3. 门禁（本机，2026-11-21）

- `python -X utf8 -B build\_suite_vec.py v501-thin` ⇒ **PASS 29/29**（A 列标量链 / B 列向量臂逐字节相同，RESULT 行原文见包内 NOTES §4）。
- **这道门不证 hazard**：删除纯同步不改变任何数据流 ⇒ A==B 在改动前就是必然的。它是**必要条件**。
- **反空跑已做**（未改包，内核副本放 `%TEMP%`）：在删掉那段的首行插 `if (q >= 0) continue;` 后重编 A/B，
  7 个代表用例里 6 个 r>0 的（fp32/fp16 × D=2/3，含 c4/c5/c6 的形态）**输出全部与 A 列不同**，
  1 个 r=0 的相同（`canScan=false ⇒ remain=0 ⇒` 块循环不进，基线同样不进）
  ⇒ **被删代码确实被 B 列执行**，29/29 不是门控 fail-closed 的空跑。
- 预处理器核验：B 列输出含 `CompareScalar(mk8` / `GatherMask(sel`，A 列不含 ⇒ 编辑区在 B 列真被编译（`#ifdef RADIUS_HAVE_VEC` 内）。

## 4. 发炮判据（已写进包内 NOTES §3，此处只留一行）

**c4 的 ms 尺读数没降 ≥5% ⇒ 模型错**（`c ≤ 40 cyc` 被压到 ≈0–17），删 ordering 原语这条线关闭；
WA/RE ⇒ 我判错依赖，回退顺序 = ① 加回 L1252 → ② 只删 L1259。

## 5. 边界

本文件与包内内核之外，未新增/修改任何文件；未跑 `_dlx.py`/`_devlab.py`、未碰判题平台、无 git 写。
