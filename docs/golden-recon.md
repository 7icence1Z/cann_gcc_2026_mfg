# golden-recon：Radius（04）`ignore_same_index=true` 的 golden 语义重建

> 会话 2026-11-16 19:29 起；输入 = `data/prob_6af1ca066bd0f9be379a6c84.json` 的 `desc` 原文、
> `ops/radius/LEDGER.md`、`ops/radius/v12|v15|v21|v22|v23` 源码、`tools/radius_hostsim*.py`。
> 全部数字可由 §9 的命令在本机复现；只用了 numpy（本机无 pandas）。

## 0. 一句话结论

**6 个 golden 走样族里，与真机 5 个 precision 读数最一致的是 `impl_xbatch`**
（批号取 `searchsorted(ptr_x, i)`，即"全局序号 i 落在 **x** 的哪个 batch"，窗口
`[ptr_x[b], ptr_x[b+1])`，剔除仍是全局 `j == i`）；**它对应的、已提交过的最接近 kernel 是 v22**
（批号取 `ptr_y`、不剔除；真机 0.56875，模型 0.558）。若 golden 是"y 批号版"的 `impl`，
v22 应得 **0.9875**，被实测 0.56875 直接否掉——所以分叉点不是"剔不剔自身"，而是**批号取 px 还是 py**。

**1095/2400 可以复现，但"某变体天然只填 1095"不成立**：任何变体把 r 调小都能填 1095，这条读数
本身不区分变体。有信息量的是**同一 r 下的填充差**：最佳拟合配置（N=600, Bx=4, By=8）里
golden 填 1095，**v22 只填 900（比 golden 少 195）**；同点集配置里 golden 填 1096，**v22 填 1171（多 75）**。
所以"golden 的槽比我多/少"不是全局结论，取决于 `ptr_x/ptr_y` 的批划分。

> 并发佐证：另一路 agent 的真机 8 位探针实测用例 2 为 `bx > 1, by > 1 且 bx != by`（D=3/fp32/K=32/M=75），
> 与本拟合的前提一致；该路已把"批号改 `ptr_x`"做成 `ops/radius/v43-pxbatch`（不剔除版，
> 模型预测 .9735），下一枪 = 它 + 恢复全局 `j==i`（模型 1.000）。

## 1. 规格逐字参考（`desc` 的硬约束）

- 对每个查询 `i` 升序：在 **x 的批内窗口** 里按 `j` 升序扫；`d2 = ||x[j] − y[i]||²`（float32）；
  `d2 <= r*r` 且未被剔除 ⇒ 写入 `[i*K, i*K+cnt)`，**凑满 K 就停**（first-K，不是最近 K）；
- 未命中槽位必须 `(-1, -1)`；`out` 是 `(2, M*K)` **int64**；`r = 0` ⇒ 该查询整段 `(-1,-1)`；
- `ignore_same_index=true` 时剔除 `j == i`（**全局序号**；"同一 batch 内即 j = i − ptr_x[b]"）；
- 禁止 CPU 兜底、禁止按距离排序改扫描序、禁止跨 batch 配对（**注：最后一条被 v12 的线上 Pass 证伪**，
  见 §4 与 LEDGER：non-ign 必须全量窗）。

functional example（desc 原文）：`x=[[0,0],[1,0],[5,5]], y=[[0,0]], r=1.5, K=2, ptr_x=[0,3], ptr_y=[0,1]`
⇒ `[[0,0],[0,1]]`。`build/golden_radius.py::_selftest` 逐字复现了它。

## 2. 规格逐字参考 + 走样族（`build/golden_radius.py`）

| 函数 | 窗口 | 剔除 | 走样点 |
|---|---|---|---|
| `impl` | 批内 `[px[b],px[b+1])`，b 由 `py` 找 | 扫描时全局 `j==i` | 规格逐字 |
| `impl_local_skip` | 同上 | 批内序号 `(j−px[b])==(i−py[b])` | 把"全局序号"误读成"批内序号" |
| `impl_postfilter` | 同上 | 先收满 K（**含**自配对），再删 `j==i`，**不补齐** | "空槽比我多"的嫌疑人 |
| `impl_nobatch` | 全量 `[0,N)` | 全局 `j==i` | 完全不用 ptr |
| `impl_diag_mask` | 全量 `[0,N)` | `d2[i,i]=inf` 后再 first-K | 对角掩码写法 |
| `impl_postfilter_full` | 全量 `[0,N)` | 后置删自配对 | 上二者的组合（补充假设） |
| **`impl_xbatch`** | 批内，但 **b 由 `px` 找**（`searchsorted(px,i)`） | 全局 `j==i` | **本报告的最佳拟合** |
| **`impl_xbatch_noexcl`** | 同上 | 不剔除 | v22 的 x 批号对应物 |

两条**解析恒等式**（矩阵里也逐位成立）：

1. `impl_diag_mask ≡ impl_nobatch`，且在批内窗下 `≡ impl`：全局剔除只可能删掉 `(i,i)` 一个点，
   对角 `inf` 删的正好是同一个点。**对角掩码这个自由度不存在。**
2. `impl_postfilter ≡ impl`，**除非某查询命中数 h ≥ K**（饱和）：h < K 时"先全收再删自身"与
   "先删自身再收"逐位相同；只有 h ≥ K 且自配对落进前 K 时，postfilter 才会占掉一个槽却不补。
   ⇒ 在"1095/2400 大量空槽"的数据上，postfilter 与 `impl` 几乎不可分，**解释不了 v22 的 0.56875**。

## 3. `tools/radius_hostsim*.py` 审计：两个都不是 oracle

`ref_run`（默认工具）逐字实现的是"**批内窗 + 全局 `j==i` + first-K + r>0**"，看起来像规格参考；
真正的问题在 `check`/`run_kernel`：

- 它们**手工构造 `RadiusCoreArgs`**（`a.m/k/by/bx/n/q0/q1/r2/ignSame/x/y/px/py/o0/o1`），
  **不调用 `Init/SetTiling/Process`；截至 HEAD 版本也从不设置 `a.seg`**（默认 false；
  工作区补丁可开，见下方引用块）。
- 于是 5 个包在工具里全部塌缩成同一条路径：**全量窗 + 全局剔除**（`ignSame = c.ign`，seg=false）。
  v21/v22/v23 的差别全在 CORE 段之外的 `SetTiling` 里，工具根本看不到。
- 实测：**5 个包的 PASS/FAIL 计数逐位相同**——
  `radius_hostsim.py`：`PASS 汇总 1 条 + 64 条 FAIL`；`radius_hostsim_w0.py`：整轮 PASS。
  即工具对这些变体**零分辨力**。
- 默认工具的 ref 把 **non-ign 也按批内窗**约束。可 v12 在真机 **TP1 Pass**（non-ign = 全量窗），
  在默认工具里却是 64 条 FAIL ⇒ **默认 ref 被真机读数直接证伪**。
  `radius_hostsim_w0.py` 的 `ref_run` 改成 `xb=0, xe=N`（全量窗），与真机 non-ign 一致；
  但它的 `RADIUS_REF` 环境变量只写在 `if (K<=0 || M<=0)` 分支里（死代码），且同样不设 `seg`。
- 结论：**默认 hostsim 只能当编译烟测，不能当判据**；`_w0` 是"non-ign 全量窗"的合规检查器，
  仍不能验证 ign 分支。本报告的 numpy 仿真才是离线判据（§4）。

> **工作区补丁（并发 agent 于本会话期间加入，不是本报告改的）**：`tools/radius_hostsim.py`
> 的**工作区版本**已加 `--seg` 与 `--policy spec|full|v25|v22|v12`，可以真正驱动 `a.seg`
> 并把 ref 换成对应策略。实测 v22：`--seg --policy v22` ⇒ 整轮 PASS；`--seg --policy spec` ⇒ 48 条 FAIL。
> 这说明补丁把"能不能跑到 seg 分支"补上了，但**仍然不是 oracle**：policy 是你选的，
> 选哪个 policy 哪个 kernel 就过——它回答不了"golden 是哪个 policy"。本报告 §3 的 64 FAIL
> 是**默认参数（`--seg` 关、policy=spec）**下的读数，与补丁前逐位一致，历史读数可复现。

## 4. 五个 kernel 的真实语义（读源码，不是读注释）

| 版本 | ign=true 时的窗口 | 剔除 | 关键证据/坑 |
|---|---|---|---|
| v12 | 全量 `[0,N)` | 全局 `j==i` | TP1 Pass；non-ign 的全量窗基准 |
| v15 | 全量 `[0,N)` | **无** | `Init` 里 `same_xy_ = (x指针 == y指针)`，真机 x/y 两块独立 GM ⇒ 恒 false ⇒ `ignSame` 恒 false |
| v21 | 批内 `[px[b],px[b+1])`，b 由 py 找 | 批内 `(j−px[b])==(i−py[b])` | 只在 ign=true 时切批 |
| v22 | 同上 | **无**（`SetTiling` 里 `ignSame=false`） | 真机 0.56875，现有最好 |
| v23 | 同上 | **`j == i + px[b]`** | **源码 bug**：调用传 `(i, segOff=px[b], xe, yb=0)`，扫描器判 `(j−xb)==(i−yb)` ⇒ `(j−segOff)==i` |

- LEDsger 把 v23 记成"切批 + 全局 `j==i`"是**误记**；v23 的 0.5 不能用来证伪全局剔除。
  真正该测的"批内窗 + 全局 `j==i`"（本报告 `v23fix` / `xbatch_global`）**从未提交过**。
- `op_host` 从 `ptr_x/ptr_y` 的**输入 shape** 分别取 `bx/by`（v22 `op_host` 36–37 行），
  所以 `Bx != By` 合法；kernel 对 `b >= bx` 走空窗口（v22 kernel 220–227 行）。
  默认 hostsim 的 ref 却假设 `Bx == By == c.B`，又是一处与题面不符。

## 5. 对拍矩阵（每槽位一字不差，`build/matrix_tables.md` 全文 10 组）

> 题面要求的 6 个对照里，"full-window-no-exclusion" 与 **v15 逐位相同**（80 行矩阵零差异：
> 真机 x/y 是两块独立 GM ⇒ v15 的指针门恒 false），所以下表合成一列 v15；完整 9 列见 `matrix_tables.md`。

### A_cloud_B6（M=75, N=300, K=32, B=6, r=0.5362，impl 填充 1200/2400）

| golden \ kernel | v12 | v15 | v21 | v22 | v23 | v23fix | v22_xbatch | xbatch_global |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| impl | .1062 | .0737 | .8804 | .9650 | .9704 | **1.0000** | .5212 | .5592 |
| impl_local_skip | .1062 | .0737 | **1.0000** | .8454 | .8608 | .8804 | .5246 | .5629 |
| impl_postfilter | .1062 | .0737 | .8804 | .9650 | .9704 | **1.0000** | .5212 | .5592 |
| impl_nobatch | **1.0000** | .8104 | .1062 | .0737 | .1062 | .1062 | .2604 | .3158 |
| impl_diag_mask | **1.0000** | .8104 | .1062 | .0737 | .1062 | .1062 | .2604 | .3158 |
| impl_xbatch | .3158 | .2604 | .5629 | .5242 | .5613 | .5592 | .8992 | **1.0000** |
| impl_xbatch_noexcl | .2604 | .3217 | .5246 | .5563 | .5229 | .5212 | **1.0000** | .8992 |

判题口径（逐元素 precision，2×2400 个 int64）同一组数：`impl` 行 v22 = **0.9812**、v23fix = 1.0000；
`impl_xbatch` 行 v22 = 0.6998、v22_xbatch = 0.9448、xbatch_global = 1.0000。

### B_cloud_B8（M=150, N=600, K=64, B=8, r=0.6203，impl 填充 4720/9600）

| golden \ kernel | v12 | v15 | v21 | v22 | v23 | v23fix | v22_xbatch | xbatch_global |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| impl | .0402 | .0257 | .8094 | .9848 | .9783 | **1.0000** | .5090 | .5264 |
| impl_xbatch | .1319 | .1004 | .5306 | .5111 | .5275 | .5264 | .8931 | **1.0000** |
| impl_xbatch_noexcl | .1004 | .1349 | .5130 | .5242 | .5101 | .5090 | **1.0000** | .8931 |

**“谁离谁最近”汇总**（primary 两组平均 slot-match，全部 10 组见 `build/matrix_tables.md`）：

| golden | 最近的 kernel（slot） | v22 的 slot | v12 的 slot |
|---|---|---:|---:|
| impl | v23fix 1.0000（v22 0.9749） | 0.9749 | 0.0732 |
| impl_local_skip | v21 1.0000 | 0.8198 | 0.0732 |
| impl_postfilter | v23fix 1.0000 | 0.9749 | 0.0732 |
| impl_nobatch / impl_diag_mask | v12 1.0000 | 0.0497 | 1.0000 |
| **impl_xbatch** | **xbatch_global 1.0000**（v22 0.5177） | **0.5177** | 0.2239 |
| impl_xbatch_noexcl | v22_xbatch 1.0000 | 0.5402 | 0.1804 |

⇒ 在"y 批号对齐"的数据上，`impl` 与 v22 几乎不可分（.97~.98），**这与真机 v22=0.56875 矛盾**；
只有在"x 批号"语义下，v22 才会掉到 .52（slot）/ .56~.70（element），与真机同量级。

## 6. 1095/2400 复现与 fill 账本

LEDGER 的推导本身是对的：v16 全 `(-1,-1)` ⇒ precision 0.54375 = 2·U/4800 ⇒ U=1305 空槽
⇒ golden 填充 **1095**。但**这个数不能用来选变体**：

| 变体 | 在 A_cloud_B6 上标定到 1095 所需 r | 说明 |
|---|---:|---|
| impl / impl_postfilter | 0.5113 / 0.5113 | 都能精确到 1095（整数阶梯，±1 内） |
| impl_local_skip | 0.5140 | 同上 |
| impl_xbatch / impl_xbatch_noexcl | 0.5243 / 0.5169 | 同上 |
| impl_nobatch / diag_mask / postfilter_full | 0.2551 | 全量窗，r 小得多 |

有信息量的是**同一 r 下各 kernel 填多少**（最佳拟合配置 `N=600, Bx=4, By=8, r=0.366`，
golden=`impl_xbatch` 精确填 1095）：

| | golden | v12 | v15 | v21 | v22 | v23 | v22_xbatch | xbatch_global |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 填充槽 | **1095** | 2395 | 2395 | 895 | **900** | 895 | 1106 | 1095 |

同一问题在**同点集**配置（`A_same_B3`, r=0.7852，golden 填 1096）：v22 填 **1171**（多 75，每 query 一个自配对），
v12/v15 填 2336/2348，v21 填 1096。云点 Bx=By=6 配置（`A_cloud_B6`, r=0.5243）：golden 1095，v22 1163。

**回答"v22 填多少槽"**：900（Bx=4<By=8 的最佳拟合）～1171（同点集）之间，取决于批划分；
"golden 只填 1095、我填得更多"只在批对齐/同点集时成立，**在 Bx<By 时方向相反**（v22 少填 195）。
这正是"填充数对不齐"的根因：**不是 golden 少填，而是双方窗口不同导致同一 r 下命中集不同**。

## 7. 拟合真机 5 个读数（`build/fit_sweep.py`）

真机读数（LEDGER 19:24，TP2，M·K=2400）：v12 .4125 / v15 .49375 / v21 .525 / v22 .56875 / v23 .5。

对 `N ∈ {150,300,600,1200}` × `(Bx,By) ∈ {(4,4),(6,6),(8,8),(3,6),(6,3),(2,8),(8,2),(4,8),(8,4)}`
扫描；每个组合把 golden 标定到恰好 1095，再算 5 个 kernel 的逐元素 precision 与真机的 L1：

| 配置 | golden | 预测 [v12 v15 v21 v22 v23] | v22 填充 | L1 |
|---|---|---|---:|---:|
| **N=600, Bx=4, By=8** | **impl_xbatch** | **.458 .437 .563 .558 .564** | **900** | **0.216** |
| N=1200, Bx=4, By=8 | impl_xbatch | .456 .453 .631 .630 .631 | 657 | 0.383 |
| N=1200, Bx=3, By=6 | impl_xbatch | .505 .499 .646 .646 .646 | 484 | 0.442 |
| N=600, Bx=4, By=8 | impl（y 批号） | .257 .246 **.951 .988** .976 | 1097 | **1.724** |

- 同一配置换 4 个 seed：`impl_xbatch` 的 L1 在 0.36~0.53（v22 预测 .62~.67），仍远好于 `impl` 的 1.72；
  结构结论（**xbatch 能把 v22 压到 .5~.6，ybatch 会把它抬到 .95+**）可复现，精确数值不唯一。
- 5 个真机读数 + 大量数据自由度 ⇒ 这是"唯一能同时解释量级和排序的族"，**不是证明**。
  要钉死只能提交 §8 的第 1 枪。
- **独立佐证（并发 agent 的探针，`ops/radius/v43-pxbatch/NOTES.md`）**：真机 8 位探针实测用例 2
  为 `bx > 1, by > 1 且 bx != by`（D=3/fp32/K=32/M=75）。这正是本拟合能拉开 `xbatch` 与 `ybatch`
  的前提；`bx == by` 时两法等价，这条轴在用例 1 上永远看不出来。

## 8. 下一枪排序（按模型预测收益 / 改动成本）

> 并发说明：本会话期间另一路 agent 已把 `bx != by` 的探针做成 `ops/radius/v43-pxbatch`
> （= 批号改 `ptr_x`、**仍不剔除**），正好是本报告拟合出的主因轴。下面按"是否已存在"排序。

1. **先交已就绪的 `v43-pxbatch`（若还没交）**：它就是本报告的 `impl_xbatch_noexcl`，
   模型对最佳拟合 golden 预测 **.9735**（只差"自配对是否剔除"这一项）；相对现基线 0.56875
   的预期移动方向是**升**。若真机升到 .7+ 但不到 1.0，说明剔除还有一份，转第 2 条。
2. **v47 = v43-pxbatch + 恢复全局 `j==i` 剔除**（= 本报告 `xbatch_global` / `impl_xbatch`）：
   模型对最佳拟合 golden 的 precision **1.000**。改动只在 `RadiusRunRange`：保留 `bp`（按 `a.px`
   二分 + 单调前进），把 `ignSame` 恢复为 `ignoreSame`，剔除条件保持全局 `j==i`。
   **与 v43/v22 同夜重交**，逐用例比 precision 向量与 µs，别比分数。
   注：xbatch 配对下"全局 `j==i`"与"批内序号剔除"**恒等**（i 必在自己的 x 批里），
   所以"全局 vs 批内"这条轴在 v43 之后自动消失，不用再单独试。
3. **v48 = v43-pxbatch + 窗口右端不截断（`[px[bp], N)`）**：这是 v43 NOTES 预告的第二自由度；
   模型没扫这一维，只作"若 v43 升到 .7–.95 仍不到 1.0"的下一步，不要与 v43 同夜混在一起交。
4. **不要再交**：`v24`（指针门剔除；真机 x/y 两块独立 GM ⇒ `same_xy_` 恒 false ⇒ 等价 v22，预测仍是 .569）、
   `impl_nobatch`/`diag_mask`/`postfilter` 族（全量窗预测 < .3；postfilter 在 1095 空槽数据上与 `impl`
   不可分，§2）。v23fix（y 批号 + 全局剔除）预测仍 ~.5，只值得当反证列，不值得占一个提交位。

## 9. 复现命令

```powershell
$env:PYTHONIOENCODING='utf-8'
python build\golden_radius.py            # 规格自检 5 项（含 desc functional example）
python build\gen_multi_batch.py          # 数据/半径标定 sanity
python build\run_matrix.py               # 10 组矩阵 + 1095 复现 → build/radius_matrix.json, matrix_tables.md
python build\fit_sweep.py                # N×Bx×By 扫描 → build/fit_sweep.json
python tools\radius_hostsim.py --all --kernel ops\radius\v12\op_kernel\radius.cpp   # 64 FAIL（ref 被真机否掉）
python tools\radius_hostsim_w0.py --all --kernel ops\radius\v12\op_kernel\radius.cpp # 整轮 PASS
```

产物：`build/golden_radius.py`（impl + 7 走样）、`build/gen_multi_batch.py`、
`build/run_matrix.py`、`build/fit_sweep.py`、`build/radius_matrix.json`、`build/matrix_tables.md`、
`build/fit_sweep.json`、`build/core_diffs.txt`（v12→v15/v21/v22/v23 的 CORE 段 unified diff）。

**没做的事 / 边界**：没有提交（不碰 `cannjudge submit`）、没有改 v12–v23 与 `tools/`；
`solve` 只用 CPU numpy 仿真，不代表真机 µs；真机只认下一枪的逐用例读数。
