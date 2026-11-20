# 04 Radius —— 语义格矩阵（49 格）× 真机变体对照

> 生成脚本：`build/cellrank/gen_matrix_1118.py`（本文件全表由它写出）
> 生成时间：2026-11-17 夜（夜炮 v192/v195/v193/v194 决策用）
> 本文件只读 `tools/radius_ref.py` 的 `MATRIX`；**未改动 `ops/**`、未执行 git**。
> 前一份 47 格报告：`build/cellrank/REPORT.md`（其 §10 的真机结论仍是本文件的前提）。

## 0 先读这三条（机器事实，不是推断）

1. **本地用例集里有 `by > 1`。** hostsim `--all` 的 519 条自检（518 条打 `CASE` 标签 + 1 条 sample）里，
   B（= `a.by`，`G_SEG=0` 时 `a.by = c.B`）的直方图是 `{1: 501, 2: 8, 3: 4, 4: 5}` ⇒ **17 条 `by>1`**，
   全部是 `[multi]` 段。清单见 `build/_by_gt1_table.txt`。
   AGENTS.md §0.3「本地 hostsim 用例集全是 `by==1` ⟹ 新路径在本地是死代码」**不成立**。
   S6 的 12 条语料里也有 9 条 `by>1`（case02–case10）。
2. **v195 的 kernel 与 v115 的 kernel 在本地逐元素不等。** 同一 12 条 IO 用例上，两条独立通道给出同一个数：
   `cell_diff` 判 v115 的精确格 = **505** 个元素不同；直接跑两颗 kernel 对比 IO 输出 = **505**（8/12 例不同）。
   ⇒ 「v195 只在 `by>1` 时生效、本地不可见」这个前提是错的，**S4/`--all` 不是"只证明能编译"**。
3. **v195 是两格的混合体，矩阵里任何单格都不可能全等**，所以 S6 必 FAIL：

   | 分支 | 实际语义 | 证据 |
   |---|---|---|
   | `by > 1`（新路径） | `full` 窗 + `attr`（全局 `j==i`）+ 最近 K 按索引升序 + `beyond=clamp_last` | 9/9 条 `by>1` 用例 **0 错** |
   | `by == 1`（旧路径） | `suffix-attrlocal-global-scan`（= v115 的格） | 3/3 条 `by==1` 用例 **0 错** |

   根因：新路径复用的是 v115 的 **`seg=0` 分支**（`xb=0, xe=n, yb=0` ⇒ 全量窗 + 全局剔除），
   而不是 `seg=1` 的 suffix/attrlocal 分支 ⇒ 它同时改了**窗、剔除、选 K** 三件事，
   00:00 那一炮无论读数是什么都**无法归因**。修法见 §5。

## 1 49 格全表

`order`：`scan`=升序前 K；`dist`=按 d2 升序取 K **并按距离序输出**（18 格旧 dist 全属此类，语义未变）；
`distidx`=按 d2 升序取 K **但按索引升序输出**（新增，仅 1 格，就是为 v195 假设建的）。
`excl`：`attr`/`attrlocal` = 只在 `ignore_same_index=1` 时分别按全局/批内剔除。

| # | cell | window/excl/jframe/order/beyond/batch | 真机命中 |
|---|---|---|---|
| 1 | `full-none-global-scan` | full/none/global/scan/empty/py | 纯假设（无真机包精确命中） |
| 2 | `full-none-local-scan` | full/none/local/scan/empty/py | 纯假设（无真机包精确命中） |
| 3 | `full-global-global-scan` | full/global/global/scan/empty/py | 纯假设（无真机包精确命中） |
| 4 | `full-global-local-scan` | full/global/local/scan/empty/py | 纯假设（无真机包精确命中） |
| 5 | `full-local-global-scan` | full/local/global/scan/empty/py | 纯假设（无真机包精确命中） |
| 6 | `full-local-local-scan` | full/local/local/scan/empty/py | 纯假设（无真机包精确命中） |
| 7 | `suffix-none-global-scan` | suffix/none/global/scan/empty/py | 纯假设（无真机包精确命中） |
| 8 | `suffix-none-local-scan` | suffix/none/local/scan/empty/py | 纯假设（无真机包精确命中） |
| 9 | `suffix-global-global-scan` | suffix/global/global/scan/empty/py | 纯假设（无真机包精确命中） |
| 10 | `suffix-global-local-scan` | suffix/global/local/scan/empty/py | 纯假设（无真机包精确命中） |
| 11 | `suffix-local-global-scan` | suffix/local/global/scan/empty/py | 纯假设（无真机包精确命中） |
| 12 | `suffix-local-local-scan` | suffix/local/local/scan/empty/py | 纯假设（无真机包精确命中） |
| 13 | `closed-none-global-scan` | closed/none/global/scan/empty/py | 纯假设（无真机包精确命中） |
| 14 | `closed-none-local-scan` | closed/none/local/scan/empty/py | 纯假设（无真机包精确命中） |
| 15 | `closed-global-global-scan` | closed/global/global/scan/empty/py | 纯假设（无真机包精确命中） |
| 16 | `closed-global-local-scan` | closed/global/local/scan/empty/py | 纯假设（无真机包精确命中） |
| 17 | `closed-local-global-scan` | closed/local/global/scan/empty/py | 纯假设（无真机包精确命中） |
| 18 | `closed-local-local-scan` | closed/local/local/scan/empty/py | 纯假设（无真机包精确命中） |
| 19 | `full-none-global-dist` | full/none/global/dist/empty/py | 纯假设（无真机包精确命中） |
| 20 | `full-none-local-dist` | full/none/local/dist/empty/py | 纯假设（无真机包精确命中） |
| 21 | `full-global-global-dist` | full/global/global/dist/empty/py | 纯假设（无真机包精确命中） |
| 22 | `full-global-local-dist` | full/global/local/dist/empty/py | 纯假设（无真机包精确命中） |
| 23 | `full-local-global-dist` | full/local/global/dist/empty/py | 纯假设（无真机包精确命中） |
| 24 | `full-local-local-dist` | full/local/local/dist/empty/py | 纯假设（无真机包精确命中） |
| 25 | `suffix-none-global-dist` | suffix/none/global/dist/empty/py | 纯假设（无真机包精确命中） |
| 26 | `suffix-none-local-dist` | suffix/none/local/dist/empty/py | 纯假设（无真机包精确命中） |
| 27 | `suffix-global-global-dist` | suffix/global/global/dist/empty/py | 纯假设（无真机包精确命中） |
| 28 | `suffix-global-local-dist` | suffix/global/local/dist/empty/py | 纯假设（无真机包精确命中） |
| 29 | `suffix-local-global-dist` | suffix/local/global/dist/empty/py | 纯假设（无真机包精确命中） |
| 30 | `suffix-local-local-dist` | suffix/local/local/dist/empty/py | 纯假设（无真机包精确命中） |
| 31 | `closed-none-global-dist` | closed/none/global/dist/empty/py | 纯假设（无真机包精确命中） |
| 32 | `closed-none-local-dist` | closed/none/local/dist/empty/py | 纯假设（无真机包精确命中） |
| 33 | `closed-global-global-dist` | closed/global/global/dist/empty/py | 纯假设（无真机包精确命中） |
| 34 | `closed-global-local-dist` | closed/global/local/dist/empty/py | 纯假设（无真机包精确命中） |
| 35 | `closed-local-global-dist` | closed/local/global/dist/empty/py | 纯假设（无真机包精确命中） |
| 36 | `closed-local-local-dist` | closed/local/local/dist/empty/py | 纯假设（无真机包精确命中） |
| 37 | `beyond-empty` | closed/none/global/scan/empty/py | 纯假设（无真机包精确命中） |
| 38 | `beyond-clamp-last` | closed/none/global/scan/clamp_last/py | 纯假设（无真机包精确命中） |
| 39 | `full-attr-global-scan` | full/attr/global/scan/empty/py | 纯假设（无真机包精确命中） |
| 40 | `full-attrlocal-global-scan` | full/attrlocal/global/scan/empty/py | 纯假设（无真机包精确命中） |
| 41 | `full-attrlocal-local-scan` | full/attrlocal/local/scan/empty/py | 纯假设（无真机包精确命中） |
| 42 | `suffix-attr-global-scan` | suffix/attr/global/scan/empty/py | 纯假设（无真机包精确命中） |
| 43 | `suffix-attrlocal-global-scan` | suffix/attrlocal/global/scan/empty/py | v115-suffixlocal（S6 精确 PASS）; v169-fullscan（仅 seg=1 探针）; v179-suffixnoign（S6 精确，未见过真机读数） |
| 44 | `suffix-attrlocal-local-scan` | suffix/attrlocal/local/scan/empty/py | v191-localj（仅 seg=1 探针；真机走的是 seg=0 分支） |
| 45 | `closed-attr-global-scan` | closed/attr/global/scan/empty/py | v173-closedattrg（S6 精确 PASS，但真机用例 1 = WA 0.95854 ⇒ 已被真机否决） |
| 46 | `closed-attrlocal-global-scan` | closed/attrlocal/global/scan/empty/py | v178-closedattrl（S6 精确 PASS，shotlog 无真机读数） |
| 47 | `closed-attrlocal-local-scan` | closed/attrlocal/local/scan/empty/py | 纯假设（无真机包精确命中） |
| 48 | `suffix-equalbatch-globalj` | suffix/attrlocal/global/scan/empty/equal | v192-equalbatch（S6 精确 PASS） |
| 49 | `suffix-attrlocal-global-dist` | suffix/attrlocal/global/distidx/empty/py | 本次新增的 v195 名义假设格（按 d2 取 K、按索引升序输出）；S6 = 581 错 ⇒ v195 并没实现它 |

## 2 真机变体 → 格（全部机器判定）

口径：`python tools/cell_diff.py --kernel ops/radius/<variant>/op_kernel/radius.cpp`
（12 条固定 IO 用例，`RADIUS_SEG=1 / RADIUS_BXMODE=1`）与 `tools/pre_submit.py` 的 S6 同源。

| 变体 | host 侧 `args_.seg` 公式 | cell_diff（seg=1 探针） | 真机实跑的那一路 | 证据 |
|---|---|---|---|---|
| v115-suffixlocal | `(td.bx > 1)` | `suffix-attrlocal-global-scan` **0** | 同左（bx>1 ⇒ seg=1） | `build/cellrank/baseline_v115.txt`：`[S6] OK ... PASS` |
| v169-fullscan | `false`（硬写 0） | `suffix-attrlocal-global-scan` **0** | 无格全等（seg=0 最近 `suffix-attrlocal-global-scan` **48**） | `build/_cd_v169-fullscan.u8.txt` / `build/_cd_seg0_v169-fullscan.u8.txt` |
| v183-fullwinlocal | `(td.bx > 1)` | **无格全等**，最近 `full-attr-global-scan` **48** | 同左 | `build/_cd_v183-fullwinlocal.u8.txt` |
| v191-localj | `false` | `suffix-attrlocal-local-scan` **0** | 无格全等（seg=0 最近同格 **48**） | `build/_v191_matrix_cellreg.txt` / `build/_cd_seg0_v191-localj.u8.txt` |
| v192-equalbatch | `(td.bx > 1)` | `suffix-equalbatch-globalj` **0** | 同左 | `build/_v192_gate_cellreg.txt`：`[S6] ... PASS` |
| v195-nearestk | `(td.bx > 1)` | **无格全等**：新格 `suffix-attrlocal-global-dist` **581**、旧格 `...-scan` **505**、矩阵最近 `full-attr-global-scan` **445** | 混合体（§0.3 表） | `build/_v195_matrix.u8.txt`、`build/_io_v195_decomp.u8.txt`、`build/_gate_v195_*.u8.txt` |

⚠️ **探针口径警告**：`cell_diff` 的 IO 驱动强制 `a.seg = (bx > 1)`（`RADIUS_SEG=1`）。
对 host 侧把 `seg` 硬写成 `false` 的包（v169/v191），探针测到的是 **seg=1 分支**，而判题跑的是 seg=0 分支
⇒ 这两个映照只对 seg=1 成立，已在表里分开列出。`RADIUS_SEG=0` 可复现另一路（数字见证据文件）。

**结论：49 格里只有 5 格被真机包精确命中过**（`suffix-attrlocal-global-scan` ← v115/v169/v179、
`suffix-attrlocal-local-scan` ← v191、`suffix-equalbatch-globalj` ← v192、
`closed-attr-global-scan` ← v173、`closed-attrlocal-global-scan` ← v178），其余 **44 格是纯假设**。
其中 `closed-attr-global-scan` 已被真机用例 1 的 WA 0.95854 否决（REPORT §10）。
`-distidx` 与新增的 `-dist` 格**从未有任何真机包命中**。

## 3 本地用例集里的 `by > 1`（回答"是不是死代码"）

| 项 | 值 | 来源 |
|---|---|---|
| hostsim `--all` 用例总数 | 519 = 518 条 `CASE` 行 + 1 条 sample | `build/_sim_v195_stdout.u8.txt` 尾行 `519 用例` |
| `by` 直方图 | `{1: 501, 2: 8, 3: 4, 4: 5}` ⇒ **17 条 by>1** | `build/_sim_v195_cases.u8.txt` 按 `CASE` 行统计 |
| 这 17 条的共性 | 全部 tag=`multi`，`K=4`、`r=1.0`、`D∈{2,3}`、`py.size()==B+1` | 清单 `build/_by_gt1_table.txt` |
| S6 语料 | 12 例，其中 **9 例 by>1**（case02–case10） | `tools/cell_diff.py::PLAN` |

复现：`python -c "import sys;sys.path.insert(0,'tools');import radius_ref as R;print(len(R.MATRIX))"` 之外的统计脚本
在 `build/_cases_cellreg.py`（解析 `CASE` 行）与 `build/_local_case_table.txt`（已落盘的 519 行表）。

## 4 v195 的逐用例分解（`build/_io_v195_decomp.u8.txt`）

`A` = `suffix-attrlocal-global-dist`（本次新增，v195 名义假设）；
`B` = `suffix-attrlocal-global-scan`（v115 的精确格）；
`C` = `full` + `attr`(全局 `j==i`) + 最近 K 按索引升序（= 我读出的新路径语义）。

```
case  bx by  k   n  m  r     A    B    C
case00  1  1   8  60 20    1   158    0  158
case01  1  1   8  60 20    1   157    0  157
case02  2  2   4  80 24    1    43   95    0
case03  3  3   4  80 24    1    44   94    0
case04  2  3   4  50 18    1    64   94   48
case05  3  2   4  50 18    1    21   69    0
case06  4  4   2   3  5    2     9   11    0
case07  2  2  32  12  6    5    54   54    0
case08  2  2   6  40 10    0     0    0    0
case09  2  2   4  64 16    1    21   64    0
case10  5  5   3 100  8  1.2     9   24    0
case11  1  1   1   7  1   10     1    0    1
TOTAL                       581  505  364
```

* `C` 在 9 条 `by>1` 用例里只有 case04（`by=3 > bx=2`）非零 48 ⇒ 把 `beyond` 换成 `clamp_last` 后 case04 **也归零**
  （9/9 条 `by>1` 用例 0 错，含 `ign=1` 的 case09 ⇒ 剔除确为**全局** `j==i`）。
* `C` 在 case00/01/11 非零，正是因为这三条 `by==1` 走的是旧扫描路。
* `A` 全面比 `B` 差（581 vs 505）⇒ **新格比旧格更远**，这也说明新路径改的不止是"选哪 K 个"。

## 5 00:00 那一炮怎么改才可归因（两个选项）

**选项 A（推荐）**：把新路径接到 **seg=1 分支**上，并去掉 `a.by > 1` 门控：

* 调用点改成 `RadiusScanQueryNear(i, xb, xe, yb, ...)`（用 `seg` 分支已经算好的 `xb/xe/yb`），
  而不是现在的 `(i, 0, a.n, 0, ...)`；
* 去掉 `a.by > 1` 门控 ⇒ kernel 逐元素 == `suffix-attrlocal-global-dist` ⇒ **S6 PASS**（这是唯一能过门禁的形态）；
* 用例 1 安全性：`by<=1`、`bx>=2`、`ign=0`（REPORT §10.2 已用真机读数证明），
  且 3.9 命中/查询 ≪ K=32 ⇒ 最近 K 与升序前 K **是同一集合同一顺序** ⇒ 逐位不变；
* 风险：**用例 1 无风险**（相对 v115 只改「半径内候选的选 K 规则」，该规则在稀疏时恒等）；
  用例 2 才是唯一未知量，而这一炮正好只检验它。

**选项 B（不推荐）**：保留 `by>1` 门控，另加一格"混合格"（`by>1` 用 distidx、`by==1` 用 scan）去过 S6。
它能让门禁变绿，但那不是假设格，是给实现发证 ⇒ 证伪能力归零，别用。

**无论选哪个，都不要按现状发射**：现状在 用例 2 上同时改了窗/剔除/选 K，
`precision` 无论落在 0 还是 0.7 都无法区分"按距离取 K"假设成不成立。

## 6 复现命令

```
python tools\radius_ref.py --selftest                    # 期望: 49 cells, 23/23 checks
python tools\cell_diff.py --kernel ops/radius/v195-nearestk/op_kernel/radius.cpp
python tools\pre_submit.py ops/radius/v195-nearestk --semantics contract --cell suffix-attrlocal-global-dist
python tools\pre_submit.py ops/radius/v195-nearestk --semantics contract --cell suffix-attrlocal-global-scan
python build\_io_equiv.py                                # v115 vs v195 kernel 输出逐元素对比
python build\_io_v195_decomp.py                           # v195 vs 格 A/B/C
```

门禁原始读数：`build/_gate_v195_dist.u8.txt`（S6 **581 FAIL**）、`build/_gate_v195_scan.u8.txt`（S6 **505 FAIL**）；
两份都是 `[S4] 64/519 不一致` + `RESULT: FAIL 不许提交`。
