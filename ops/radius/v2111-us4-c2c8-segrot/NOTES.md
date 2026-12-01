# v2111-us4-c2c8-segrot —— c2 的 multiB 旋转臂（把 V→S 从"每查询一次"降到"每批一次"）

> **一句话**：把 `v2024-c2direct-clean` 的 `segRot / multiB`（单趟旋转解交错）**只**搬进薄路径
> `RadiusSmallDirect`，装成 `RadiusSmallDirect` 的**尾参**（默认 `false`）⇒ 所有既有调用点逐字节不动，
> 只有 `bx>1 ∧ fp32 ∧ D=2`（判题 c2）会走新臂；c8/c1/c7 一个字节的行为都没改。
> 性能**未发炮、未实测**，全部标 `[UNVERIFIED]`。

## 0. 状态

* **sid：未发**（本文所有性能结论均为 `[UNVERIFIED]`）。
* 本地门禁：`python -X utf8 -B build\v2111_verify.py` ⇒ **RESULT: PASS**（51 个 (用例, bn)，bn ∈ {20, 40, 1}），
  `python -B build\_prefire_check.py ops\radius\v2111-us4-c2c8-segrot --parent=ops\radius\v2102-c3-csr-unlock` ⇒ 见 §6。

## 1. 血统

| 角色 | 包 | md5 |
|---|---|---|
| **父包（基线，唯一血统）** | `ops/radius/v2102-c3-csr-unlock` | host `e1073e93b2aeab2757612cb6dce7ff76` / tiling `1036a15004028cf2b3069319c56a7618` / key `afada4ae46bf3485043760dd0bd40bde` / kernel `a4dc87618d64d969b7c6a545c047415e` |
| 机制来源（**只取 `segRot/multiB`，其余一概不取**） | `ops/radius/v2024-c2direct-clean` | 见该包 `NOTES.md` |

**为什么不基于 `v2110-combo-us4-c6-runmerge`**：v2110 的 T28 判题发回 `36.28` 均分，逐格
`[7.837, 6.823, 75.596, 447.254, 205.551, 223.546, 7.990, 7.270]` µs，对比 v2102 的
`[6.853, 6.667, 70.629, 452.445, 201.221, 218.888, 7.233, 6.967]` **c1/c3/c5/c6/c7/c8 全退**。
它把 v2106（c3/c5/c6 退）与 v2107（D=3 `GatherMask`，c1 +0.90 / c7 +0.60 µs）一起合了进来，
**那些都不是本包要的东西** ⇒ 本包改从 v2102 干净基线上只做一个变量。
（规则：不许改 v2102 / v2110 或任何既有冻结包；本包是**新目录**。）

## 2. 唯一变量（具体到文件与行）

**只改一个文件**：`op_kernel/radius.cpp`（父 268 265 B → 281 779 B，diff `+193 / −16` 行）。
`op_host/radius.cpp`、`op_kernel/radius_tiling.h`、`op_kernel/tiling_key_radius.h` **与父包逐字节相同**（见 §6 表）。

| 位置（子包行号） | 改动 |
|---|---|
| L2269–2278 | `#ifdef V2111_PROBE` 计数器 `g_v2111_mb_{enter,seg,rot,q}`（**本地门禁用，提交构建里是空**） |
| L2291 | 签名单变量：`RadiusSmallDirect(..., bool entryFull = false, bool segRot = false)`；注释写明"尾参默认 false ⇒ 既有调用点不动" |
| L2295–2307 | `const bool multiB = segRot && (DD == 2) && (!FP16);` + 为什么只对 D=2∧fp32 开（`multiB` 的旋转只在 `st = DD*4 = 8` 时能用整数 8 车道步长；fp16 的 `rb = px[0] = 0` ⇒ 旋转是恒等、白付一次 `Gather`） |
| L2309 | 第一道闸改 `if (!((!a.seg) || (a.bx == 1) || multiB) \|\| n < 64 \|\| ...` |
| L2312–2321 | 新增**失败即回退**闸：`multiB && (a.bx < 2 \|\| a.bx > 64 \|\| a.by < 1 \|\| nq*(DD*4) > 1536) ⇒ return false` |
| L2370–2389 | UB 图：把 v2102 里**声明了但从不读**的 `oIXF/oIXB`（各 8 KB）复用成 `ixF/ixB`，并在 `uEnd` 后新增 `oIXT`（8 KB，旋转索引）⇒ `uEndR = 174 208 B`，`static_assert(uEndR <= 188*1024)`、`static_assert((oIXT & 31u) == 0u)` |
| L2424–2430 | 8 个种子的 `SetValue` 之后，`multiB` 时补 `ixB.SetValue(j, j*st)` |
| L2481–2495 | 倍长循环：`multiB` 时先用 `Adds(ixB[sp], ixB, (int32_t)sp*st, c8)`（**不是** `Muls<int32_t>`，§0.5 第 1 条），`PipeBarrier<PIPE_V>()` 之后再走原来的 `Adds` |
| L2511–2513 / L2529–2530 | `pmsk` 的 `Duplicate` 包进 `if (!multiB)`（多批支在段循环里按批重建） |
| L2570 | v2006 动作 4 的**单趟解交错整块**包进 `if (!multiB) { ... }`（多批支改成"每批一次旋转 + 一次 `Gather`"） |
| L2597–2601 | 段循环入口 `for (qcur = 0; qcur < nq; qcur = qseg)` |
| **L2604–2689** | **新臂本体（+86 行）**：① 对 `a.py` 二分找批 `b`；② `qgEnd` 取 `py[b+1]`（越界用 `a.m`）并夹到 `qs1`；③ `xb = min(b, bx-1)`、`rb = a.px[xb]`（夹到 `[0, n]`）；④ 旋转 `c0[t] = x[(t+rb) mod n]`：`rb==0` 走恒等 `Gather`，否则 `nvr = n-rb` 用两条 `Adds`（步长 `rb*st` / `(rb-n)*st`，第二段用 `ixB[L8]`/`ixf[L8]`，`L8 = (nvr>>3)<<3` 保 32 B 对齐），剩下 ≤7 条车道标量补，两侧 `PIPE_ALL`；⑤ 毒尾 `nvu8 = (nvu+7)&~7` 起 `Duplicate(GRID_FAR)` |
| L2738–2741 | `ignSame` 的毒化下标改成旋转域 `pp = qi - rbCur`（`<0` 则 `+= n`） |
| L2772–2782 | `GatherMask` 的源表按 `multiB && rbCur != 0` 在 `ixF` / `ixf` 之间切 |
| L2796 | 段尾 `+1` 的探针计数 |
| L5192–5201 | 入口注释：**故意不要求 `tvBy == 1u`**、**故意不在入口夹 `bx <= 64`**（两个都下沉到 `RadiusSmallDirect` 自己的闸，回退更早、代价更小） |
| L5203 | 入口新增 `const bool segB = (tvBx > 1u) && (tvD == 2u) && (tvFp16 == 0u) && (tvBy >= 1u);` |
| L5204–5210 | `fastOK` 第一子句由 `(tvBx == 1u)` 改成 `((tvBx == 1u) \|\| segB)`，例如其余条件（`spin==0`、`m<=1048575`、`n∈[64,2048]`、`k∈(0,64]`、`D∈{2,3}`、`r>0`、对齐）一字未动 |
| L5262–5266 | 分派：fp16 分支照样传 `false`，fp32 分支传 `segB` |

新增行数 193、删除 16；**没有任何一行落在 `RadiusGridScan` / `RadiusVecGateScan` / `RadiusQueryCells` /
`RadiusRunRangeBlocked` / `RadiusScanQuery` 里** ⇒ 没被点名的那 6 格走的是同一份字节。

## 3. 为什么不是已封方向

* 不在 §0.5 的闭线清单里（造表向量化 / 启动 / 流水屏障 / 写端攒批 / blockDim / 空间索引三种具体实现）。
* 它动的**不是**算术、不是屏障、不是写端，而是 §0.1 第 ③ 条点名"真正未解"的那一条：
  「**能不能把 V→S 从"每查询一次"降到"每批一次"**」—— `multiB` 的做法是把 8 个（`DD=2`）车道
  按批旋转一次，此后**每个 y 批的扫描起点都是车道 0**，于是 `CompareScalar` 的掩码、计数、`GatherMask`
  全都不再需要逐查询回标量（段内 0 次 V→S）。
* 与 `q-vs` 那条立项的关系：`q-vs` 要的是"把查询铺进向量宽度"（改查询维），`multiB` 改的是**点维的起点**
  （不动 first-K 扫描序语义，见 §5）⇒ 两者正交，可以叠加。

## 4. `tvBy == 1u` 到底有没有互相咬住 —— **答：没咬住，而且必须诚实说明 c8 不受益**

父包 `fastOK` 只要求 `(tvBx == 1u)`、**从来不要求 `tvBy == 1u`** ⇒ 判题的 **c8（`bx==1, by>1, fp16`）
在 v2102 里本来就已经进了薄路径**（走 `bx==1` 那一支），只是走的是"每查询一次解交错"的单趟形态。
本包对 c8 的判断是：

> **c8 必须**不要**走 `multiB`。** 理由三条：① 它是 fp16，`rb = px[0] = 0` ⇒ 旋转是恒等变换，
> 白付一次 `Gather`（n 个点 × 8 B）；② `multiB` 的整数 8 车道步长只在 `DD == 2 ∧ fp32` 时成立；
> ③ 它的 `by>1` 已经由 `a.seg` 表达，父包的单趟解交错对它已经是对的。
> ⇒ `multiB = segRot && (DD == 2) && (!FP16)` 里 `(!FP16)` 这一项就是这道门，`segB` 里也有 `tvFp16 == 0u`。

**插桩实测（`build/v2111_verify.py`，判题拓扑 `bn=40` 与 `bn=20` 两遍）**：

| 用例 | 入口放行核数 | 真进 `multiB` 核数 | 段数 | 旋转段数 | `diffM`（改动 vs 基线） |
|---|---|---|---|---|---|
| `c2-bx4by4-k20` bn=40 | 40 | **40** | 40 | 30 | **2995** |
| `c8-f16-bx1by4-k20` bn=40 | 40 | **0** | 0 | 0 | 0 |
| `c1-f32-bx1by1-k20` bn=40 | 0（`m·k` 不是 8 的倍数时入口就拒；改成 `m=80` 后 40）| **0** | 0 | 0 | 0 |
| `c7-f32-bx1by1-d3-k8` bn=40 | 40 | **0** | 0 | 0 | 0 |

⇒ **c2 是唯一真跑的格**；c8/c1/c7 的 `mb` 计数恒 0，且与父包输出逐字节相同（`PB == 0` 在 51 个
(用例, bn) 上全为 0）。

## 5. 语义：为什么旋转不破题面的 first-K 扫描序

题面（`data/statements.md` L279, raw-LF 口径）与 `tools/radius_ref.py` 的
`wrap-attr-global-scan-beyondclamp` 单元格都规定：y 批 `b` 的扫描序是 `[px[b_eff], n) ++ [0, px[b_eff])`，
`b >= by ⇒ b_eff = by-1`（`bx == by` 时即 `px[b]`）。`multiB` 的旋转**逐字**就是这条扫描序的
"从车道 0 开始"的等价表示：全局点 `qi` 落在车道 `(qi − rb) mod n`，扫描仍按车道升序
⇒ **first-K 截断顺序不变**（不是"改成按距离取最近 K"）。`ignore_same_index` 的比较仍是**全局下标**
`j != i`（`pp = qi − rbCur` 只是把毒化位置搬进旋转域，比较的数还是全局号）。
空槽 `(-1,-1)`、空批（`py[b] == py[b+1]`）、`px` 非均匀（`c2-pxn8`）都已经在 §6 的用例里过。

## 6. 本地门禁与判据（全部 `[UNVERIFIED]` = 本地语义，不是真机性能）

### 6.1 `build/v2111_verify.py`（新脚本，本包专用）

**入口级**驱动：把 kernel TU 的 `__global__ / GetBlockNum / GetBlockIdx` 打桩，按 48 B 的
`uint32` tiling 缓冲调 **`radius<DT_X, true, false>` 入口本体**（不是直接调 `RadiusSmallDirect`），
三个可执行体：

* `B` = 本包；`P` = 父包 `v2102`（同一条驱动、同一份 tiling ⇒ 逐字节对拍）；
* `M` = 本包 + 单点变异（把 `rb = a.px[xb]` 改成 `rb = 0`，即关掉旋转）⇒ 用来证明
  "新臂真的被执行且真的改变输出"，否则 `diffM == 0`。

判据（预登记，脚本里逐条 assert）：
1. `diffB == 0 ∧ miss == 0 ∧ canary == 0 ∧ (k&7 ? true : Σnq == m)`；
2. `diffP == 0 ∧ PB == 0`（与父包逐字节相同）；
3. `fire`：所有有活干的核 `ok=1 ∧ seg=1`、`nMb == 活核数`、`seg >= 活核数`、`diffM > 0 ∧ diffM*2 >= m ∧ rot > 0`；
   `fire0`：`diffM == 0`（`rb == n` 的退化批，旋转是恒等）；
   `carry`：入口放行（`ok=1`）但 `seg==0 ∧ diffM==0`（c8/c1/c7）；
   `nofire`：入口就拒（`ok=0` 全核）。

**实测结果**：`RESULT: PASS（51 个 (用例, bn) 全部合格）`，
bn ∈ {20, 40, 1}；用例 22 条，含 c2-like（`bx>1, f32`，含 `px` 非均匀 / 空批 / `b>=by` 夹取 /
`rb>=n` / `ignore_same_index` / `bx=65` 越界回退 / `nq` 超 1536 回退 / `n=4097` 回退 / `D=3` 回退 /
fp16 回退）、c8-like（`bx==1, by>1, f16`）、c1/c7（`bx==1, by==1`）。

### 6.2 上传面（与目标同一份字节）

| 文件 | 尺寸 | CR | md5 |
|---|---|---|---|
| `op_host/radius.cpp` | 22 111 B | 0 | `e1073e93b2aeab2757612cb6dce7ff76`（= 父包） |
| `op_kernel/radius.cpp` | 281 779 B | 0 | `2a88d973fd012823bdb78fb05b8aca56` |
| `op_kernel/radius_tiling.h` | 1 562 B | 0 | `1036a15004028cf2b3069319c56a7618`（= 父包） |
| `op_kernel/tiling_key_radius.h` | 3 430 B | 0 | `afada4ae46bf3485043760dd0bd40bde`（= 父包） |
| 合计 | **308 882 B** | 0 | 限 399 360 B / 390 KB |

* `currentWorkspace[0] = 0`（host L261，未改）；
* `(float)(<无符号>)` **0 处**、`Muls<int32_t>` **0 处**、`Duplicate<int64_t>` **0 处**、
  `PRINTF`/`printf` **0 处**、`getenv` **0 处**（`build/_v2111_audit.py` 逐行正则扫的）；
* 所有新增向量写/跨步都是 8 个 fp32 = **32 B** 的整数倍（`st = DD*4 = 8`，`L8 = (nvr>>3)<<3`，
  `oIXT` 32 B 对齐有 `static_assert`）；
* 相邻 UB 读写之间：倍长循环里 `Adds` 之后插 `PipeBarrier<PIPE_V>()`、旋转里两条 `Adds` 之间插
  `PipeBarrier<PIPE_V>()`、标量补车道两侧插 `PipeBarrier<PIPE_ALL>()`。

### 6.3 `build\_prefire_check.py`

```
python -X utf8 -B build\_prefire_check.py ops\radius\v2111-us4-c2c8-segrot --parent=ops\radius\v2102-c3-csr-unlock
```
结果见 §0 与提交前复核记录。

### 6.4 ⚠️ 常设门禁 `build\_suite_vec.py` 对**本谱系已陈旧**（父包自己就编不过）

`python -X utf8 -B build\_suite_vec.py v2111-us4-c2c8-segrot` ⇒ **Compile Error**（31 个 error）。
**但父包 `v2102-c3-csr-unlock` 跑同一脚本、同一个桩，报出逐条同一类的 31 个 error**：

| 错误类 | 父包 | 子包 |
|---|---|---|
| `'MTE2_S' is not a member of 'AscendC::HardEvent'` | 2 | 2 |
| `'MrgSort' / 'MrgSortSrcList' / 'Sort32' was not declared` | 9 | 9 |
| `no matching function for call to 'Cast'`（缺 `int64←int32` / `int32←float`） | 4 | 4 |
| 级联 `expected primary-expression` / `there are no arguments` | 11 | 11 |
| 其余 `no matching function` | 5 | 5 |

⇒ **不是本包引入的退化**：`build/research/2dtile/shim2dt.h` 是 v2098 时代的桩，落后于 v2106+ 的 kernel ——
kernel 的 `RadiusSort256` 用到 `HardEvent::MTE2_S`（v2107 fork 才给 `shim_us4.h` 补上），
以及 v809 起被判题机实证可用的 `Cast(int64←int32)` / `Cast(int32←float)`（AGENTS §0.8 第 1 条、§0.5 第 1 条）。
**该脚本在冻结区、一个字节都没改**；本包的语义门禁改用 §6.1 的 `build/v2111_verify.py`
（入口级、51 个 (用例, bn)、自带父包三方对拍），它不依赖那个陈旧桩。

> 给验收人：**这条门禁对本谱系的任何包都是红的（含冻结基线）** ⇒ 它既不能判本包死刑，
> 也不能给「绿的错觉」；判断力来自 `v2111_verify.py`（语义 + 触发计数）与 `_prefire_check.py`（上传面）。
## 7. 预期增益 `[UNVERIFIED]` + 预登记判据

**收益上界是算出来的，不是猜的**（AGENTS §0.1 第 3 条那套账，判题机读数）：

* 判题 c2 现值 **6.667 µs**，_`v940` 这套机身的地板_ = `t0(20) + prep = 5.090 + 1.381 = 6.471 µs`
  ⇒ **c2 全部剩余余量只有 0.196 µs**（这是"我们的地板"，不是物理下界）；
* 而 `tbest(c2) = 4.527 µs` **低于**我们的地板 1.944 µs ⇒ 这一格永远到不了 1.00×，
  能争的只是 6.667 → 6.47~6.60；
* 每 1% ⇒ c2 单格 +0.9 分 ⇒ **均分 +0.12**（用 `score = 100/(1+ln(t/tbest)/ln1.5)` 两端各算一遍：
  6.667 ⇒ 51.16 分；6.567 ⇒ 52.15 分；6.471 ⇒ 53.16 分）。

⇒ **预期 `[UNVERIFIED]`：c2 −0.10~0.20 µs ⇒ 均分 +0.12~+0.25**；三格不动。
**这个量级比 c2 的逐格噪声（±0.18 µs）还小 ⇒ 单发可能读不出来**，报账时按"c2 与 c1 一起看"的规矩办。

**预登记反证条件（任一条兑现即判本包无效，不许事后改口径）**：

1. **判题 `m(c2) > 511`** ⇒ host `spin = min(m>>9, 24) != 0` ⇒ 入口 `fastOK` 的 `tvSpin == 0` 失败
   ⇒ 整个薄路径根本不进（连父包都不进）⇒ 本包收益 **恒 0**、且新增 13.5 KB 变成纯税。
   （旁证：`m(c2/c8) > 20` 已由 `v1702-bd20all` 证伪"每核 1 条查询"，但**具体值全仓未知**，AGENTS §0.3 ④。）
2. **判题 `nq(每核) > 192`**（D=2 时 `nq*8 > 1536`）⇒ `RadiusSmallDirect` 的 `multiB` 闸 `return false`
   ⇒ 回退到父包老路 ⇒ 收益 **恒 0**。
3. **c2 逐格改善 < 0.30 µs**（噪声 ±0.18 的 1.7 倍以下）⇒ 视为机制未兑现，按 0 记账。
4. **c1 / c7 / c8 任何一格移动超出噪声**（c1 ±0.05 / c8 ±0.05 / c7 ±0.15 µs）
   ⇒ 新增代码的**体积/UB 占用税**是真的（UB `uEndR` 166 016 → 174 208 B，AGENTS §5 第 5 条），
   必须回滚而不是解释成窗口。
5. **c2 变快但 c1 同向变快** ⇒ 先怀疑窗口（§0.6 第 6 条：c2 就是窗口计，同码可漂 18%），
   不许当成机制兑现。

## 8. 已知风险 / 未做的事

* **没有真机读数**：旋转臂用到的 `Gather`（`LocalTensor` 索引取点）、`Adds<int32_t>`（§0.5 第 1 条证明是活的）、
  `SetValue` 只用在 8 个种子与 ≤7 条补车道上 —— 这三样都在本仓有过判题机成功记录，但**组合形态没上过真机**。
* **UB 占用从 166 016 B 涨到 174 208 B**（仍 < 188 KB，且有 `static_assert`）：对没被点名的 6 格是**纯税**，
  这是第 4 条反证条件要盯的东西。
* **c8 明确不受益**（§4）：如果后续要救 c8，要另开一臂（它的问题不是"每查询一次 V→S"，而是 fp16 的解交错
  与 `CompareScalar` 的掩码宽度），不在本包范围内。
