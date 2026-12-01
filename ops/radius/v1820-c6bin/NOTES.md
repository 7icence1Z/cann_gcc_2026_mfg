# v1820-c6bin —— c6 的 x 一维分箱臂（NBIN = 96 槽稠密 CSR）

> **状态：未发**（本包 sid = `未发`，本文件不含任何真机读数）。
> **血统包**：`ops/radius/v1801-c6lean/`（判题机实测 c6 `389.594 µs` = `63.08` 向量 op/查询 = 9 块 × 7 op）。
> 本文件只记**本地读数**；本地仪器是 CPU 桩，**只能证语义与计数，不能证性能**（AGENTS §7 「仪器现状」）。
> 设计账 / 预登记判据：[`build/v1820_c6bin/DESIGN.md`](../../../build/v1820_c6bin/DESIGN.md)；
> 几何复算：[`build/v1820_bin_geom.py`](../../../build/v1820_bin_geom.py)、[`build/v1820_c6bin_used.py`](../../../build/v1820_c6bin_used.py)；
> A/B 台：[`build/v1820_c6bin_ab.py`](../../../build/v1820_c6bin_ab.py)；
> 装配（可重放）：[`build/v1820_arm_patch.py`](../../../build/v1820_arm_patch.py) + `build/v1820_fix_arm2.py` … `fix_arm5.py`。

---

## 0. 四个文件与 md5（只有 `op_kernel/radius.cpp` 变）

| 文件 | 父包 md5 | 本包 md5 | 字节 | 结论 |
|---|---|---|---|---|
| `op_host/radius.cpp` | `C281F275…` | `C281F275…` | 13 440 | **逐字节同父包** |
| `op_kernel/radius_tiling.h` | `1036A150…` | `1036A150…` | 1 562 | **逐字节同父包** |
| `op_kernel/tiling_key_radius.h` | `C34C69A6…` | `C34C69A6…` | 1 146 | **逐字节同父包** |
| `op_kernel/radius.cpp` | `221FE7DD…` | `14DDFD68…` | 187 576 | **唯一变量** |

* 上传面 4 个文件、源码合计 **203 724 B** < 390 KB；`\r\n` = **0**；`workspace` 仍 = 0（`op_host` 未动 ⇒ host L154-156 的 `currentWorkspace[0] = 0` 原样）。
* 没有自造头文件、没引外部文件：整臂死在 `op_kernel/radius.cpp` 一个 TU 里。

## 1. 唯一变量（具体到文件与行）

| 位置 | 内容 |
|---|---|
| `op_kernel/radius.cpp` **L2314–L2694** | 新增臂本体：注释块 L2314-2325、开关 L2326-2332、标量槽号 `RadiusBinSlot` **L2347**、`RadiusC6Bin` **L2364**–L2691（3 个建表循环 + 窗口闸 + 查询循环 + 命中写回） |
| `op_kernel/radius.cpp` **L2716–L2718** | 进臂闸：在父包 `RadiusC6Lean` 那一行**之前**插 3 行 |

进臂闸与父包同一个 `if constexpr` 门（`!FP16 && DD==2`）内：`!a.seg && bx==1 && by==1 && n0==0 && head==0 && 256 ≤ n ≤ 8192 && 8 ≤ k ≤ 32 && r > 0`。
条件不成立或臂内任一闸不成立 ⇒ 直接 `return false` ⇒ 下一行就是父包的 `RadiusC6Lean`，**行为与父包逐字节相同**（A/B 的 `off` 列已证）。

编译期开关（默认全 0 ⇒ 死码，判题构建不受影响）：

* `-DV1820_BIN_OFF=1`：本臂编成恒 `false`（A/B 的"关"列口径）。
* `-DV1820_BIN_TRACE=1`：每核写 `g_ab_ok[core]` / `g_ab_gate[core]`，供 `bn=40` 每核覆盖检查（AGENTS ⑳）。判题不定义 ⇒ 整段消失。

## 2. 为什么不是已封方向

`AGENTS.md` §0.2 已明确**空间索引整族没闭**，只闭了三种具体实现：**块级** AABB 预筛（跳过率恒 0.000）、
`v511-f2cast` 的**一维 F2 桶**（桶号算出来之后仍然逐桶全扫 ⇒ 候选数不减）、`v576-qgrid-csr` 的**标量**内层（本机 4.9× 慢）。
本臂与这三条逐条不同：

1. **候选数真的减了**：`used` 几何真值 p90 = **459 lane / max 481 lane**（§4），相对父包每查询 9×512 = 4 608 lane 是 10× 量级；
   不是"桶号变了、候选还是全量"。
2. **桶内压实走向量** `GatherMask`（每次 512 lane 一条 op）；标量只碰 ≤ 97 项基址表 `base[]` 与 ≤ 16 次命中插入，
   不走 `v576` 那种逐点标量循环。
3. **建表按流水价记**（10.27 cycle/op @ 512 lane），不按 `RadiusCellExact` 那条 73 cycle 依赖链 —— 这是 DESIGN §0 里
   上级 F5 的裁定（建表 op 互相独立 ⇒ 平底价）。
4. **价格律允许 4 B 下标表**（`FACTS §64.7`）：c6 的表 = 96+1 项基址（388 B）+ 点偏移表（`C`，≤ 12·1 168×4 B，全在 UB 188 KB 里），
   容量关已过，不碰 GM scratch（红线：`workspace = 0`）。

## 3. 结构（一页看完）

```
建表                                  （每核各建一份全表；与核/查询数无关）
 循环1  点 DMA → raw → Gather 解交错成 x0 平面 Ax、x1 平面 Bx（尾部毒化 1e30）
        bbox = chunk0 每 16 lane 采一个点（32 个标量 UB 读）→ 中点外扩 1.10×
 循环2  一级分桶：NB1 = 12 桶 × 固定步长 cs 的缓冲 C
        b = clamp(round(v/8 − 0.5), 0, 11)（折叠成 Muls+Adds+两次 round+Maxs+Mins = 6 条）
        每桶 16 条：CompareScalar(该桶) + GatherMask 压进 C
        桶载 > cap1 ⇒ ovf ⇒ 闸 17（整臂判负，交回父包）
 循环3  二级分桶：每桶按 512-lane 分段（段数 ≤ MCH = 3）
        sub = clamp(round(v − 0.5) − 8b, 0, 7)，8 条 CompareScalar + 8 条 GatherMask 数计数，
        再 8 条 GatherMask 落进稠密 CSR 表 D（基址表 base[0..96] 由标量前缀和给）
查询（每条 7 条计数 op）
 1  槽号 q = slot(y0 ± rr)，段 = [q_lo − 1, q_hi + 1] 夹 [0, 95]
 2  span = base[hi+1] − base[lo]（2 次 UB 标量读）
 3  ×⌈span/512⌉ 块：Gather 取 x0/x1（不计价）→ Adds/Mul/Adds/Mul/Add 出 d²
     → CompareScalar(LE) → GatherMask 压实 → 标量按升序插 `best[]`（≤ k 次）
 4  前 nh 个写 (i, id)，其余 k−nh 槽写 (−1, −1)
```

**顺序契约**：候选来自 ≤ 4 个槽，槽内 `GatherMask` 天然保序、槽间**不保序** ⇒ 标量插入用**全局点号升序**
（`best[]` 保序插入 + `id >= best[k−1]` 剪枝），等价于题面 L254 的"按扫描序 first-K"。`ignore_same_index` 用**全局** `j == i`
（题面 L279，`v202` 口径）。`r = 0` 不进本臂（闸 12）⇒ 父包照旧整段 `(-1,-1)`。`out` 仍是 int64（`RadiusPut` 9 参数原样）。

## 4. 本地读数（全部 CPU 桩 / 几何复算 ⇒ 只证语义与计数）

| 门 | 读数 |
|---|---|
| `build\_suite_vec.py v1820-c6bin` | **PASS 29/29**（0 不一致） |
| `build\_suite_cells.py v1820-c6bin` | **PASS 8/8** |
| `build\v1032_pc.py v1820-c6bin 40`（判题拓扑 `bn=40`） | **PASS 8/8** |
| `build\_prefire_check.py ops/radius/v1820-c6bin` | **PASS**，0 err / 0 warn |
| `build\v1820_c6bin_ab.py 40`（三路：`on` / `-DV1820_BIN_OFF=1` / 父包） | **PASS**，8 用例逐 token 全等 |

**A/B 逐用例（`bn=40`）**

| 用例 | vs `off` | vs 父包 | 每核 `ok` | `Σnq == m` | 闸 |
|---|---|---|---|---|---|
| `c6-n4097-m1200-k16-r3.5-sparse` | OK | OK | 40/40 | 1200 | — |
| `c6-n8191-m1200-k16-r3.5-sparse` | OK | OK | 40/40 | 1200 | — |
| `c6-n5000-m1000-k16-r6-mid` | OK | OK | 40/40 | 1000 | — |
| `c6-n8191-m600-k16-r3.5-ign` | OK | OK | 40/40 | 600 | — |
| `c6-n4097-m600-k8-r3.5` | OK | OK | 40/40 | 600 | — |
| `c6-n8192-m1000-k16-r40-dense` | OK | OK | 0/40 | 1000 | **19**（4 槽窗口 > 512，设计如此） |
| `nc-n8191-m400-k32` | OK | OK | 0/40 | 400 | **13**（k > 16，本臂只管 k ≤ 16） |
| `nc-n9000-m400-k16` | OK | OK | 0/40 | 400 | **0**（外层闸：n > 8192） |

**两个主数**（桩计数器差分，`n` 两档 × m = 40…440 逐核）

| 量 | n = 8191 | n = 4097 | 判据 |
|---|---|---|---|
| 每查询 op（斜率） | **7.175** | **7.000** | F8（> 12 判负）**过**；目标 ≤ 8 **过** |
| 建表 op/核（截距/`bn`） | **1 241.2** | 747.0 | — |
| 建表 cycle/核（× 10.27） | **12 747** | 7 672 | **F5′（> 15 000 判负）过**，贴线 85 % |

**`used` 几何真值**（[`build/v1820_c6bin_used.py`](../../../build/v1820_c6bin_used.py)，float32 逐位复现内核链；判题口径 `m = 43 264`、`r = 3.5`、`half = 400`）

| 形状 | used min / med / **p90** / max | > 512 | 每核 p90 最差 |
|---|---|---|---|
| `n = 8 192`（c6 上界） | 179 / 425 / **459** / 481 | 0.00 % | 460 |
| `n = 4 097`（c6 下界） | 71 / 209 / **242** / 257 | 0.00 % | 243 |
| `n = 5 000, r = 6, half = 40`（自造中密档） | 866 / **1 639** / 1 678 / 1 697 | 100 % | 1 695 |

⇒ 判题口径下**每条查询只发 1 块 512 lane**；`m` 档那行 100 % 越 512（≈4 块）⇒ 它走 4 段循环（语义仍对，只是这格不快）。

**预期收益 `[UNVERIFIED]`**（DESIGN §3 复算，四步全走）：

```
142 cycle/查询（7 op×10.27 + 4 次 UB 标量 + 16-lane 插入）vs 父包 648（9 块×7 op×10.27）
⇒ 全核 142 × 1082 / 1.8e9 = 85.2 µs  vs  389.594 µs
⇒ 85.2/38.860 = 2.192 → ln = 0.7847 → /0.405465 = 1.935 → +1 = 2.935 → 100/2.935 = 34.1 分（现 14.96）
⇒ c6 +19.1 ⇒ 均分 +2.39
```

## 5. 与 DESIGN 的四处偏差（全部为了让 F5′ 过线，逐条给理由）

| 项 | DESIGN | 实建 | 理由 |
|---|---|---|---|
| 一级桶 `NB1` | 16 | **12** | 建表模型（每 512 点一块）：`16×39 + 24×30 = 1 344` vs `12×31 + 22×30 = 1 156` ⇒ −14 % |
| 槽数 `NBIN` | 128 | **96** | 约束 `NBIN = NB1 × NB2`（`NB2 = 8`） |
| 分段上限 `MCH` | 2 | **3** | 桶载 ≈ n/12 ≈ 683 > 512 ⇒ 需要 3 段；宁可多一份掩码（512 B）也不让整核回退 |
| `cap1` | n/10 | **n·2/15** | ≈ 1.6 × 平均桶载 n/12（闸 17 的余量口径不变） |

**实测依据**：`NB1 = 16` 版建表 **15 692 cycle/核 > 15 000 ⇒ F5′ 判负**；换 `NB1 = 12` 后 **12 747 ⇒ 过线**，
代价是每查询 `7.000 → 7.175` op（96 槽比 128 槽的段宽 ≈ 1.074 倍，约 2.5 % 的查询发第二块）。
净账：每核省 `15 692 − 12 747 = 2 945` cycle，多花 `0.175 × 1 082 × 10.27 ≈ 1 945` cycle ⇒ **净省 ≈ 1 000 cycle/核**。

## 6. fail-closed 闸（**全部在任何 GM 写之前**；任一成立 ⇒ `return false` ⇒ 交回父包）

| 码 | 条件 | 现实命中 |
|---|---|---|
| 11 | `a.seg \|\| a.probe`（段扫描会绕回 ⇒ 扫描序不同；probe 改写出值形式） | 自造 seg/probe 用例 |
| 12 | `!(a.r > 0)` | `r = 0` |
| 13 | `k > 16 \|\| k <= 0` | `nc-n8191-m400-k32` ✓ |
| 14 | `nq <= 0 \|\| n < 256 \|\| n > 8192` | — |
| 15 | `cap1 > 2048 \|\| cs·NB1 > n + 16384` | — |
| 16 | `ubEnd > 188 × 1024`（静态 UB 预算） | n = 8 192 实测 ≈ 188.6 KB，**贴线 98 %** |
| 17 | 一级桶溢出 `ovf`（桶载 > `cap1`） | 只在极度偏斜分布上 |
| 18 | 段数 > `MCH`（= 3） | — |
| 19 | 任一 4 槽窗口 > 512 lane | 稠密 fixture ✓（`r = 40, half = 4`） |

`AGENTS ⑳`：**任一核回退 ⇒ 该格收益按 0 计**，所以 `bn=40` 每核 `ok` 计数见 §4；判题口径那 5 个用例是 40/40 全进臂。

## 7. 边界披露（**没验过什么，写清楚**）

1. **CPU 桩**：本地 shim（`build/research/2dtile/shim2dt.h`）是我们自己写的宽松实现 ⇒ **时间、带宽、对齐规则一条都没测**。
   本文所有 cycle 都是"op 数 × 桩实测价格律（10.27 cycle/op @ 512 lane）"，**不是真机读数**。
   `AICore 禁 unsigned↔浮点强转`（AGENTS §4 第 7 条）已逐条自查：本臂只用 `(float)(int32_t)` 中转、无 `(float)(uint32_t)`。
2. **`Gather` 偏移上界 = 本包最大的未证边界**：查询侧 `Gather(qv0, Ax, id8u, 0u, qn)` 的**字节偏移最大到 ≈ 32 764 B**
   （`n = 8 192` 时 `4·(n−1)`），本仓此前只在 ≤ 24 564 B 的档位用过这条 API（`v1030`/`curtile` 一类），
   **32 KB 档没有真机先例**。若该 API 的偏移字段比 32 位窄，本臂会在 `n ≥ 4 097` 直接崩或读错。
   **预登记反证条件**：真机 `n = 8 192` 上出现 ACL 报错 / 结果错 ⇒ 立刻改"点平面按 16 KB 分块 + `Gather` 只取块内偏移"，
   或直接把闸 14 收紧到 `n ≤ 4 096`（放弃 c6 上界、保住语义）。
3. **`used` 的 `half = 400, r = 3.5` 是我们的假设密度**（几何上 ≈ 2.4 个邻居/查询，对应判题 10–20 % 命中）。
   真实判题 `r/n/span` 未知 ⇒ 若 `r/span` 比本假设大 2.4 倍以上，`used` 会过 512 ⇒ 闸 19 整核回退（**语义仍对，收益归零**）。
4. **稀疏 fixture 的命中太少**：`half = 400, r = 3.5` 下平均命中 ≈ 0.5 个点，`k = 16` 的输出槽基本全是 `(-1,-1)`
   ⇒ 那几个用例对"排序/截断/写回"的覆盖是**弱**的。真正压到排序与写回的是 `r = 6, half = 40`（命中 100 %）和
   `_suite_vec`/`_suite_cells` 的 37 条用例；A/B 里它们全部与父包逐 token 相等。
5. `F6`（排序后机身 ≤ 300 cycle/查询）、`F9`（其它 7 格 ≤ +1 %）**本地无真实 µs，一条都没测**。

6. **`SetFlag/WaitFlag` 用 id 0**：`_prefire_check.py --parent` 报 10 条 `W B2`（`MTE2_V(0)` / `V_S(0)` 父包里没有）。
   本臂内部是严格成对的 `Set→Wait`、整臂跑完才返回，且父包从不碰这两个 event 的 id 0 ⇒ 不冲突（预检 `RESULT: PASS（可发）`）。

## 8. 预登记判据（照抄 DESIGN §5，读数回来照此判）

| # | 条件 | 判定 | 本地现状 |
|---|---|---|---|
| F5′ | 建表 > **15 000 cycle/核** | 分箱判负，不许硬发 | **12 747 ⇒ 过**（`NB1 = 16` 版 15 692 ⇒ 判负，已改） |
| F6 | 排序后机身 > **300 cycle/查询** | 退回不排序（归并式） | 测不了（桩无时间） |
| F7 | `bn=40` 任一核 `ok = 0` 或 `Σnq ≠ m` | 收益按 0 计，不许报平均 | 5 个进臂用例 40/40 + `Σnq = m` ✓ |
| F8 | 每查询 op > **12** | 候选没落进 1 块 ⇒ `nc`/门错了 | **7.175 / 7.000 ⇒ 过** |
| F9 | 其它 7 格任一 `> +1 %` | 体积税，止损 | 测不了；外层面（`op_host`/`tiling_key`）逐字节未动，风险只在 `.o` 体积 |

## 9. 复现（本机，全程无 NPU）

```powershell
python -X utf8 -B build\v1820_bin_geom.py            # 几何账（点集真值）
python -X utf8 -B build\v1820_c6bin_used.py          # ③ used 的 min/med/p90/max
Copy-Item ops\radius\v1801-c6lean\op_kernel\radius.cpp ops\radius\v1820-c6bin\op_kernel\radius.cpp -Force
python -X utf8 -B build\v1820_arm_patch.py           # 重新装配（幂等；打 5 轮 fix 后的 ARM）
python -X utf8 -B build\v1820_fix_arm2.py            # 若从父包重放：patch 脚本先依次做 2→3→4→5 轮 fix
python -X utf8 -B build\v1820_fix_arm3.py
python -X utf8 -B build\v1820_fix_arm4.py
python -X utf8 -B build\v1820_fix_arm5.py
python -X utf8 -B build\v1820_c6bin_ab.py 40         # 三路对拍 + bn=40 每核覆盖 + op 计价
python -X utf8 -B build\_suite_vec.py   v1820-c6bin  # 29 用例
python -X utf8 -B build\_suite_cells.py v1820-c6bin  # 8 用例
python -X utf8 -B build\v1032_pc.py     v1820-c6bin 40
python -X utf8 -B build\_prefire_check.py ops/radius/v1820-c6bin
```

**未发炮、未 git commit**（`tools\cannjudge.py submit` 一次都没跑；台账无本包记录）。
