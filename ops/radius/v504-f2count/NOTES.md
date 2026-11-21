# ⛔ 不得提交判题 ⛔

> **本包 `v504-f2count` 的输出是故意写错的**：它把每条查询的第 0/1 个槽改写成一枚计数探针
> `(cand, H, moves, ns)`，**与 golden 必然不同**。
> 它的唯一用途是**在真机（devlab）上把 F2 臂的四个口径计数读回来**。
> **提交它 = 一发 Wrong Answer，白烧额度。** 任何 `sim / pre_submit / 判题` 流程都不许指向本目录。

> sid = **未发**（本包永不发射）；血统 = `ops/radius/v504-f2bucket`（**不是** v468，见下）
> 全部时间/收益 `[UNVERIFIED]`；本仓无 NPU、无判题额度。
> 实现与正确性论证见 [`build/research/f2/REPORT_IMPL.md`](../../build/research/f2/REPORT_IMPL.md)。

## 1. 血统与唯一变量

| 项 | 值 |
|---|---|
| 血统 | `ops/radius/v504-f2bucket` 的**整目录 + 同一份 `radius.cpp`** |
| 内核 md5 | `04E7FBAA923312F77D79F74B91FB9EAE`（生产）→ `C40D63B2778AC8D1C521B9294A2655CD`（本包） |
| 与生产包的 diff | **1 行代码 + 2 行注释**（`build/research/f2/_facts2.py` 可复算）：`radius.cpp:1338` `#define F2_COUNT 0 → 1` |
| `op_host/`、两个 tiling 头 | 与生产包**字节相同** |

**唯一变量**：`op_kernel/radius.cpp:1338` 的 `F2_COUNT`。它控制两处 `#if F2_COUNT`：

1. `radius.cpp:1801` 查询循环末尾：把三路 run 全部走到耗尽，得到窗口内**全部**命中数 `H`、
   `cand = l0+l1+l2`、`moves`（归并期间真实推进次数）、`ns`，写进 `tr[4q..4q+3]`；
2. `radius.cpp:1855` chunk 攒批 flush **之后**：把这 4 个数直写 GM（覆盖每行 2 槽）。

顺带**旁路** `ns ≥ F2_NSMIN = 8` 这道闸（`#if !F2_COUNT`）—— 这正是目的：生产路径会因为 `ns` 太小而交回，
但我们要知道真机上的 `ns` 到底落在哪一档。

## 2. 读数编码（真机上必须按这张表解）

| 槽 | 编码 | 含义 |
|---|---|---|
| `row0[K·i + 0]` | `-(cand + 2)` | **`≥ 0` ⇒ 这一行探针没跑（F2 臂没进去），整行读数作废，不许当 0 用** |
| `row0[K·i + 1]` | `H` | 3 段窗口内的命中总数（未截断，可能 > K） |
| `row1[K·i + 0]` | `moves` | 3 路归并期间推进的次数（= 实际取出的点数，≤ `min(H, K)`） |
| `row1[K·i + 1]` | `ns` | 桶数（桶宽 = `max(1.001r, span/ns)`），`ns ≤ 64` |

缺口设计：`-1` 是空槽的合法值，所以哨兵取 `-(cand+2) ≤ -2`；
`probe_read()`（`build/research/f2/f2ab.py:183`）用 `v <= -2` 判"触发"，用一个 `v < 0` 就会被空槽骗过去（本地踩过）。

**作废阈值**：任一行 `cand > 3000` 或 `H > 1500` ⇒ 该形状整体读数作废
（那两档会撞上 `F2_LIM = 2048` 的单桶掩码面上限，探针与生产路径不再同源）。

## 3. 为什么它不是"已封方向"的重开

它**不是**一个候选炮，没有"预期增益"这一栏：它产出的 4 个数是**度量**，不是优化。
用它判定 F2 线生死：`cand/n ≤ 0.10` ⇒ 继续；`> 0.30` ⇒ 关闭（见生产包 `NOTES.md` §4）。

## 4. 本地验证

| 仪器 | 结果 |
|---|---|
| `python -X utf8 -B build\_suite_vec.py v504-f2count` | **FAIL 4/29**（预期：`sparse-k64-d2-n2049` / `sparse-k128-d2-n2049` / `m75-k64-d2-n256` / `m75-k128-d2-n256`） |
| 失败的 4 格 | 首差都在 offset 5/6 = 第 0 条查询的第 5/6 槽 = 探针写的 2 槽；**其余 25 格与 oracle 逐字节相同** |
| 失败是否影响控制流/内存安全 | **不影响**：`RET=0`、无崩溃、无越界写；输出**只是内容**被哨兵覆盖（这正是设计） |
| `python -X utf8 -B build\research\f2\f2ab.py`（列 E） | 10 条进臂格**探针全部触发**；`cand/n` 中位 **0.051** |

⚠️ **harness 陷阱（本地踩过）**：`f2ab.py` 的 `compose()` 只抽 `[CORE-BEGIN]..[CORE-END]`，
而本包的 `#define F2_COUNT` 在这段**之前** ⇒ 列 E 必须显式注入 `-DF2_COUNT 1`。
另：`_suite_vec.py` 抽的是整份文件 ⇒ 它看得到本包的 `#define F2_COUNT 1`（那 4 格失败就是这么来的）。

## 5. 复现

```powershell
python -X utf8 -B build\_suite_vec.py v504-f2count      # 预期 FAIL 4/29
python -X utf8 -B build\research\f2\f2ab.py             # 列 E = 本包
```
