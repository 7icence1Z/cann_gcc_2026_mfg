# `v1582-mutshare` —— **变异体，不是候选包，永不上平台**

> ⛔ **这是 `v1580-c4share` 的阴性对照，不是优化包。** 它比父包**慢**（每核多 13 次 `RadiusCellLoad`），
> 目标是让"新分支到底跑没跑"这件事**在本地可读**。若哪天有人把它当候选交上去，那是把一发额度直接烧掉。
> sid = **未发**（永不发）。

## 0. 它是什么

`v1580-c4share` 把 `RadiusCellLoad` 从"每格一次"升到"每 slab 一次、两格共用"。本包把这一步**打回原形**：
第二格在**它原来的逐格位置**再搬一次同一 slab。**其余一律不变。**

## 1. 血统与唯一变量

| 项 | 值 |
|---|---|
| 血统包 | `ops/radius/v1580-c4share`（md5 `C91D8E9ACBA71B73C7A3894CBEA63491`） |
| 本包 md5 | `838CC9A8B1BED8CB425C48BA3682D360` |
| 差分 | 新增/改动 **9 行**（`_prefire_check.py --parent=ops/radius/v1580-c4share` 实测） |

**唯一变量**（`op_kernel/radius.cpp`，`RadiusQueryCells` 的共用装载分支内）：

```cpp
++g_redundLc; ++g_redundShare;   // 父包：这一次装载服务 2 格
                                 // ⇒ 本包：++g_redundLc;   （只服务 A 格，不计 share）
...
if (!RadiusCellRowsSlab<...>(..., binA, ..., u.rows , szA, true)) { return false; }
RadiusCellLoad<DD,FP16>(u, a.y, epoch+st, len);   // ← 新增：B 格再搬一次
++g_redundLc;
if (!RadiusCellRowsSlab<...>(..., binB, ..., u.rowsB, szB, true)) { return false; }
```

## 2. 为什么"输出必须不变"是硬要求

坐标内容一字未改（`a.y`、`epoch+st`、`len` 全同）⇒ `u.plane(d)` 的内容与父包**逐位相同** ⇒
两张行表的内容与顺序、`Group` 的盒、`Exact` 的取点号、写回全部相同。
**如果本包的输出与父包有任何一字节不同，那就是父包的机制里有隐藏的"装载副作用"**（例如某处依赖装载次数/时序），
那是必须查清的真 BUG —— 这正是变异体存在的第二个价值。

## 3. 判别信号（本项目的标准手法）

| | 父包 `v1580-c4share` | 本包（变异体） |
|---|---|---|
| 输出 | 基准 | **必须逐字节相同** |
| `lc/核`（查询侧装载次数） | `ceil(m/2048)`（`m=25757` ⇒ **13**） | `每核格数 × ceil(m/2048)`（⇒ **26**） |
| `share/核` | `ceil(m/2048)`（⇒ **13**） | **0** |
| 驱动 `dcCalls`（第三方口径） | `1860 → 1340` | `1860 → 1860`（不动） |

**实测（`build/redund_pc.py`，`bn=40`，`REDUND_MUTANT=1`）**：6 用例 **6/6 `A==B` 逐字节相同**，
`m=25757` 那行 `lc/核 = 26`、`share/核 = 0`、`dcCalls = 1860`、`Σrows = 25757 = m` ⇒ **判别信号成立**。

参考先例（本项目两次"全绿但机制没跑"）：`v1290-qtile8` 七门全绿但触发次数实测 0；`v1231-idrow` 七门全绿但新向量写只真跑 2/37。

## 4. 门禁（全部 PASS，用于证明"变异体是合法内核、不是坏包"）

`_suite_vec` **29/29** · `_suite_cells` **8/8** · `_suite_seg` **13/13** ·
`_golden_cmp v940-c2vec → v1582-mutshare` **8/8 逐字节** · `_prefire_check` **PASS（0 err / 0 warn，差分 9 行）** ·
CRLF = 0（prefire A6 已过）。

⇒ 与父包的差异**只在装载次数**上，与 v940 的差异**只在父包那一处机制 + 本包那 9 行**上。

## 5. 规矩

零提交 / 零平台 / 零探针 / 零 git 写。**发包清单里不包含本目录**；它只活在 `build/cb01/redund/` 的验收记录里。
