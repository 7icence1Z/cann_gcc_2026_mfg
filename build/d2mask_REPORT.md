# `v2365-us4-d2mask` 判定报告 —— D=2 解交错有没有 38× 可省项

**结论：没有。热路径（c2 的 `RadiusGridScan`、c8 的 `RadiusSmallDirect`）的 D=2 解交错早已是 `GatherMask`。**
⇒ 按 lead 指示，**不建包、不改一行代码**。本报告即交付物。

- 血统（只读，未改动）：`ops/radius/v2363-uspipe-nofma/op_kernel/radius.cpp`
- kernel **341 860 B** / md5 **`81c342f362429886d7560a6c4cf0f695`** / 6 136 行（`read` 工具计数，末行号 6136）
- 伴生文件（未改动）：`op_host/radius.cpp` `3a9117f4cbec71b55c9dc38203abcd38` · `radius_tiling.h` `1036a15004028cf2b3069319c56a7618` · `tiling_key_radius.h` `afada4ae46bf3485043760dd0bd40bde`
- `sid: 未发`
- 口径：`[源码计数]` = 本机 `grep`/读窗口；`[推断]` = 由源码结构外推；**本报告无任何新实测**。

---

## §1 D=2 各格 `Gather` 判定表（本节是交付物）

`grep 'Gather\s*\(|GatherMask\s*\('` 全文件共 **72 处命中**（分布在 57 行上，一行多调用者如 L5102–5103），逐一归函数后如下。
「D=2 走哪条」一列是**编译期 `if constexpr (DD == 2)` 分派**的直接读数，不是推断。

| # | 函数（行区间） | 关键行号 | 转载形态 | **D=2 实际走哪条** | 判题热路径？ |
|---|---|---|---|---|---|
| 1 | **`RadiusGridScan`**（819–1262） | **1038–1049**；else 支 1063–1076（`Gather` 在 1072–1074） | `if constexpr (DD == 2) { GatherMask(c0/c1, rawI, pmsk…) }`；`else`（**DD==3**）才是 `Gather(ix,0/4/8)` ×3 | **`GatherMask`** ✅ | **是：c2**。`RadiusRunSegVecF32` L2276 → `RadiusGridScan<DD,false>` ⇒ **无此病** |
| 2 | **`RadiusSmallDirect`**（2302–2954） | **2548–2556**（D=2）；2588–2595（D=3，v2360 刚改） | `DD==2` → `GatherMask(pmsk)` ×2；`DD==3` → `GatherMask(m3)` ×3 | **`GatherMask`** ✅ | **是：c8**。L3536 `RadiusSmallDirect<2,true>` ⇒ **无此病** |
| 3 | `RadiusVecGateScan`（452–585） | 517–519 | `Gather(c0/c1/c2, raw, idx, 0/4/8, valid)`，`idx` = 运行期步长表 | `Gather`（**兜底**） | 否：仅当 `RadiusGridScan` 返回 false 时才进（L3557） |
| 4 | `RadiusVecGateScanHalf`（587–736） | 658–660 | 同上（fp16 版，`nG`） | `Gather`（**兜底**） | 否：c8 的兜底 L3566，`RadiusSmallDirect` 成功即不达 |
| 5 | `RadiusUbDirect`（2983–3525） | 3099–3100 | `Gather(c0[base]/c1[base], raw, ixcU, 0/4, cnt)`，`ixcU` 运行期表 | `Gather` | **仅 `SMALL_US==0`**（L3545 `!SMALL_US` 才试）；见 §4 (b) |
| 6 | `RadiusCellLoad`（1713–1766） | 1755 | `for d<DD: Gather(u.plane(d), u.raw, u.stride, 4d, bulk)` | `Gather` | cells 臂（c4/c5 档），**非 c2/c8** |
| 7 | `RadiusCsrCidPlanesF` / `RadiusGlobalCSR`（4010–4020 / 4232–5699） | 4018–4020、4736、4742、5102–5103、5341、5620、5625 | CSR 专用解交错 / 置换 / 命中取出 | `Gather` | 否（`USE_CSR` 支，判题八格不走） |
| 8 | `RadiusSortPoolG` / `RadiusCsrPoolLoadH` | 3878–3897 / 4157 | CSR 排序池的按索引取点 | `Gather` | 否（CSR 支） |

⇒ **判题八格里，D=2 的格（c2/c8/c4/c6）没有一个踩在 `Gather` 解交错上**：
c2 → #1 的 `GatherMask` 支；c8/c6 → #2 的 `GatherMask` 支（c6 若 `SMALL_US=1` 先被 `RadiusSmallDirect` 接走，见 §4）；c4 → #6 是 cells 臂的**逐维** `Gather`，但它不在 c2/c8 上，且 §4 (c) 算过账仍是负的。

### 1.1 关键证据：那两处 `Gather` 为什么 D=2 永远到不了

`RadiusGridScan` L1063–1076 的 `else` 与 L1038 的 `if constexpr (DD == 2)` **是同一个 `if constexpr` 的两支** ⇒ L1072 的 `Gather(c0, raw, ix, 0u, nvu)` 在 `DD==2` 的**实例化里根本不存在**（`if constexpr` 不进代码，不是运行期跳过）。
`RadiusSmallDirect` 同构：D=2 支 L2548–2556，`else` 支 L2573 起。

### 1.2 掩码是**编译期常量周期流**，不是运行期表

`RadiusBuildDeintMask<DD>`（L762–794）：
- `DD == 2`：`Duplicate(pmw, 0x55555555, nwtot)` + `Duplicate(pmw[nwtot], 0xAAAAAAAA, nwtot)`（L765–766）
  ⇒ 周期 2 位流（bit j set ⇔ `j%2==p`）**由常量铺出，一条 `Duplicate` 搞定，零造表**。
- `DD == 3`：`0x49249249` / `0x92492492` / `0x24924924` 三个常量 + `Adds` 倍长（L770–790）。

`RadiusSmallDirect` 更直接：L2406–2407 同样两条 `Duplicate(0x55555555 / 0xAAAAAAAA, 128u)`。
⇒ D=2 的解交错已经是「常量掩码 + `GatherMask`(32 elem/cycle)」这个**最优形态**，没有 1.19 cycle/lane 的东西可换。

---

## §2 为什么「搬 D=3 的做法到 D=2」在时序上不成立

`v2360` 的收益来源（`build/uspipe_REPORT.md` §1）：**`ixs` 表随 `Gather` 一起死掉**（省 ≈0.17 µs）+ `Gather`→`GatherMask` 的单价差（1.19 → 1/32 cycle/lane）。
在 D=2 上这一条**两头都空**：

1. **单价差已经是 0**：D=2 本来就走 `GatherMask`（§1）。
2. **没有表可死**：D=2 的掩码是 `Duplicate` 常量，压根没有 `ixs` 那样的步长表。
   ⇒ `v2360` 的 `+2.09` 是 **D=3 独占**的，与 c2/c8 无关。

**一个必须记下的推论**：`v2360` 只改 D=3 ⇒ 它**对 c8 零作用**（c8 是 `D=2 ∧ fp16`）。
但 c8 的 `prep` 里 D=2 解交错本来就已经是 `GatherMask` —— 也就是说 **c8 早就在用榜 #2 的那条原语**，它落后 `tbest` 1.48× 的原因不在解交错。⇒ 「c8 还能靠解交错提速」这条线**关闭**。

---

## §3 摊销分母（`AGENTS §0.7 (e)`：分母里要同时有「几条查询」与「几次块访问」）

| 位置 | 频次 | 依据 |
|---|---|---|
| `RadiusSmallDirect` 解交错（L2406–2450） | **每核 1 次**（在 `for q0` 查询组循环 L2522 之外、`for rot` 之外） | [源码计数] 该段在 L2522 之前 |
| `RadiusGridScan` 解交错（L1038–1049） | **每（查询块 `qbase`, `rot`, 点块 `nbase`）各 1 次** | [源码计数] 嵌套在 L961 / L1003 / L1006 三层循环内 |
| 多批（c2 `bx>1` / c8 `by>1`） | 按**核**分摊，不按批：`RadiusRunSegVecF32` 在 **L2276 逐批**调 `RadiusGridScan`（`for b` 循环），但每批的 `qs0/qs1` 已由 host 按核切好 | [源码计数] L2258–2280 |

⇒ 即便假设「把 #1 的 D=2 支改成 `Gather` 会变快」（事实相反），分母也让它对每查询只值 `每批一次 / 每核查询数`，量级远小于 `prep` 的 1.381 µs。
这一栏是本报告的**方法学**结论：`prep` 的摊销分母必须写成 `(每核/每批次数) ÷ (该核查询数)`，单写一个必错。

---

## §4 如果硬要改剩下的 D=2 `Gather`（#3 / #5 / #6），账仍然是负的

| 候选 | 可省 | 为什么仍是负的 |
|---|---|---|
| (a) `RadiusVecGateScan` #3 / `...Half` #4 | 单价差 × 2 平面 × `valid` | **臂不可达**：只有 `RadiusGridScan` 返回 false 才进（L3557/L3566）。c2/c8 正常走成功臂 ⇒ 判题增益**恒 0**。改了只是给其他格加代码税（`AGENTS §5` 第 5 条：加代码惩罚没碰的 shape）。 |
| (b) `RadiusUbDirect` #5（c6） | 同上，`valid` 为 c6 的 `n` | **只在 `SMALL_US==0` 时可达**（L3545 `!SMALL_US`）。`SMALL_US = wide_axis ? 0 : 1`，`wide_axis = (n>=8192) ‖ (m*k>=65536)`（host L64–65）。c6 `n<8192` 且 `m*k` 小 ⇒ `SMALL_US=1` ⇒ 先被 L3536 `RadiusSmallDirect` 接走 ⇒ **该支判题不可达**。[推断，需 host 侧 `n/m/k` 实测确认] |
| (c) `RadiusCellLoad` #6（cells 臂） | 单价差 × DD × `bulk` | 这是 **c4/c5 档**（422 / 196 µs）。同一绝对节省放到 422 µs 的格上，相对值 ≈ 报告里 D=3 那一半的 **1/60**；且 `u.stride` 是运行期表，换 `GatherMask` 要新常量掩码 + 改 `RadiusCellUB` 布局，**UB 预算风险 > 收益**（`AGENTS §4` 第 1 条红线）。 |

⇒ 三条都不具发射价值。**「c2/c8 的 `prep` 里没有 38 倍可省项」这个结论本身即交付。**

---

## §5 前序：候选 #2（c2/c8 分块扫 ＋ K 满早退）判死 —— 三重独立否决

（lead 已采信；记此备查，`+4.65` 归零）

1. **目标低于地板**：`AGENTS §0.8` 第 4 条 `t0(20)=5.090` + `prep=1.381` ⇒ **地板 6.471 µs**。c8 现 6.917（机身仅 0.446）、c2 现 6.683（机身仅 0.212）。即便机身砍到 0，`c8≤5.60`/`c2≤5.90` 也到不了；两格天花板合计 **+0.83 均分**。
2. **路由错**：`RadiusSmallDirect` 入口 L2330 门 `(!seg || bx==1 || segA)`，`segA=false`（L2327）+ c2 是 `seg∧bx>1` ⇒ **c2 必被拒**，走 L3549 `RadiusRunSegVec`。
3. **机制已存在**：`K 满早退` 在 `RadiusGridScan` 里**早已实现两层** —— L1140 `if (cntq>=kk){qfl=1;--remain;}`、L1048 `if (qfl) continue;`、L1003/L1006 `&& remain>0` 整块停扫；`分块扫按真实 n 收紧` 也已实现 —— L1007 `valid=min(hi-nbase,NB)`、L1009 `al=ceil64(valid)`。
   `v2323-v2202-best` / `v2335-us4-fma` / `v2360-uspipe` **三包逐包相同**（`remain>0`×5、`qfl=1`×1、`valid=min`×1）⇒ 最老基线就有，不是可加的。

---

## §6 预登记（若要另立 D=2 解交错包，才用得上）

**不适用**：本报告判定无可改项，无包、无发炮、无 A/B/C 档。

若 lead 仍要派这条线，唯一可测形态是 (c) cells 臂 `RadiusCellLoad`，其预登记必须是：
- 反证条件：`c4` 掉幅 `< 0.5 µs`（= 现 422.002 的 0.12%）⇒ 该线关闭，不许拿 c2/c8 的读数掩护。
- 需先补：cells 臂在 c4/c5 上的**每核解交错次数插桩**（`AGENTS §9 ⑳`：门禁全 `bn=1`，cells 臂的核数/并行度分支零覆盖）。

---

## §7 纪律自检

- 未改动任何既有文件：只读了 `v2363-uspipe-nofma` 的 kernel（只读）；未动 `v2360-uspipe`、`v2363-uspipe-nofma`。
- 未执行 git 操作；未调 `tools/cannjudge.py`、`build/fire_pkg.py`、`build/devlab9502.py`。
- 未建 `ops/radius/v2365-us4-d2mask/`（结论是「无内容」，建空包会让项目台账多一个假变体）。
- 本报告为**新增**文件 `build/d2mask_REPORT.md`；未改任何既有 `build/*.py`。
- 本报告无实测读数，所有数字标了 `[源码计数]` 或 `[推断]`。
