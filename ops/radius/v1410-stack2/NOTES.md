# v1410-stack2 —— usprep + qprefetch 合成包（**未发**）

> 本包从未提交平台。下文所有时间/收益一律 `[UNVERIFIED]`（本机无 NPU/CANN）。

## ① 血统 / md5 / 每个机制的来源包与 hunk

父包 `ops/radius/v940-c2vec`：134 063 B / 2 201 行 / md5 `3FDCDA816CE866E4E122719D2524F237` / crc32 `4CE34977` / CRLF 0。
本包内核：**138 302 B / 2 259 行 / md5 `D431061DE76EF09145332CE53DCB5D7F` / crc32 `332837AC` / CRLF 0**。
`op_host/radius.cpp`、`radius_tiling.h`、`tiling_key_radius.h` 与父包**逐字节相同**（md5 `0EF3BB2B99F536484B11AAAA63611DA5` / `1036A15004028CF2B3069319C56A7618` / `617ECDA0A215F355F7493123EB2FEFC3`）：**已实测核对，不是假设** —— 两个机制包本来就只改 `op_kernel/radius.cpp`。

| 机制 | 来源包 | hunk | 函数（合并包内锚行） | +/− | 原始 B | code B |
|---|---|---|---|---|---|---|
| usprep | `v1340-usprep` | 1 | `RadiusGridScan`，`ntab`(L1068) 之后、造表之前 | +29/−0 | +2 038 | |
| | | 2 | `RadiusGridScan`，两处 `DataCopy` 各包 `if(!pre)`，`preNb` 消费点 L1210 | +5/−2 | +239 | |
| | | 小计 | | +34/−2 = 净 +32 | +2 277 | **+447** |
| qprefetch | `v1350-qprefetch` | 1 | `RadiusCellRows` 回填循环（`++found` L1563 / `return found` L1566） | +12/−1 | +664 | |
| | | 2 | `RadiusCellGroup` 签名加 `celSize` + 读侧 `ubQ`(L1673) | +19/−4 | +1 293 | |
| | | 3 | `RadiusQueryCells` 调用点改传 `size`(L1876) | +1/−1 | +5 | |
| | | 小计 | | +32/−6 = 净 +26 | +1 962 | **+247** |
| **合计** | 5 hunk | | | **+66/−8 = 净 +58** | **+4 239** | **+694** |

核对：行 2 201+32+26 = 2 259 ✓；字节 134 063+2 277+1 962 = 138 302 ✓。

**合并顺序**：`v940-c2vec` → +usprep（2 hunk）→ +qprefetch（3 hunk，其中 2+3 是**一个原子编辑**）= `v1410-stack2`。

**双向可逆性硬证**（比"8/8 相同"更强，它证明合成包 = 父包 + 恰好这两组 hunk、无第三处改动）：
- 父包 + usprep 两 hunk ⇒ md5 `C23EC6CF6E312C99CCB1BA385FE2BA5C` = **与 `v1340-usprep` 逐字节相同**；
- 合成包 − usprep 两 hunk（反打）⇒ md5 `FDB28237D5B2974B7C5D12E764F4DDCC` = **与 `v1350-qprefetch` 逐字节相同**。

## ② 为什么这不是"违反唯一变量"

1. **唯一变量纪律要的是"改动 ↔ 读数"一一对应**。这两条的输出不变性**各自已有独立实证**（v1340、v1350 各自与 v940 `_golden_cmp` 8/8），合成包的不变性由本包 `_golden_cmp` 8/8 直接证明，**且加了 bn=40（判题拓扑）的跨包逐字节 8/8**（`v1032_pc` 只证同包标量链 vs 向量臂，不含这一条）。加上①的双向可逆性，可证"合成包里没有任何第三处改动"。
2. **源码区域不相交**：usprep 全部落在 `RadiusGridScan`（L1068–L1210），qprefetch 全部落在 L1546 之后；**没有一行被两者共同改写**，所以合并是机械的。
3. **性能归属也不冲突（这是本对独一无二之处）**：usprep 的登记格是 **c1/c2/c7/c8**（走 `RadiusGridScan`），qprefetch 的登记格是 **c4/c5**（走 `RadiusQueryCells`）——**两组用例不相交**，插桩也证实 cells 臂格子上 usprep 一次都没发射（`PREISSUE=0`）。⇒ "归属损失"在本对上近似为零，不是被忽略。
4. **我确实接受了的损失**：判题机上若同内核的体积税/UB 布局让两组格互相拖累，单发无法分离两条机制的净贡献；用户口径是"先把一大批更改做完再发"，故接受 +1.38 作为**不可分离的合成预期**，逐机制真值只能等日后单独复测。

## ③ 收益账（预登记值之和，`[UNVERIFIED]`）

**+0.68（usprep，c1/c2/c7/c8）+0.70（qprefetch，c4/c5）= +1.38 均分**。
这是**两个单包预登记值之和，不是实测**，不得当读数引用。**反证条件**：① 任一机制自身判据作废（见④）⇒ 本栈按比例缩；② 合成后**任一格 µs 比父包慢 ≥0.10**（c1/c7 分辨率 ±0.05，c2/c8 ±0.18）⇒ 整栈作废并回滚；③ c2 只动而 c1 不动 ⇒ 先怀疑窗口（c2 是同码可漂 18% 的窗口计），不算兑现。

## ④ 预登记判据（写死，不许事后改）

- **usprep**：兑现 = c1 ≤ 8.70 µs **且** c7 ≤ 8.83 µs，且 8/8 Pass、precision 全 1；部分兑现 = 只有 c1 动（记为"只对 fp32 有效"）；作废 = 任一格慢 ≥0.10 或任一格 WA/RE。**c2/c8 单格不作判据**。
- **qprefetch**：兑现 = c4 跌幅 ∈ [−30%, −24%] **且** c5 ∈ [−23%, −18%]；作废 = c4 跌幅 <5%（说明真判题 `size` 分布远肥于复刻）或 c5 <3%（说明 GM 标量读单价远低于 280 cycle）。
- **本包新增**：两条**各自**成立才算合成成立；一条成立一条作废 ⇒ 保留成立那条、用反向 hunk 摘除另一条（反向可逆性①已证）。

## ⑤ 八门读数（全部在本包最终内核 md5 `D431061D…` 上跑）

| # | 门 | 读数 |
|---|---|---|
| 1 | `_suite_vec.py v1410-stack2` | **PASS**，0/29 不一致 |
| 2 | `_suite_cells.py v1410-stack2` | **PASS**，0/8 |
| 3 | `_suite_seg.py v1410-stack2` | **PASS**，0/13 |
| 4 | `_golden_cmp.py v940-c2vec v1410-stack2` | **PASS 8/8 逐字节相同**（核心证明）；**另加 bn=40 跨包逐字节 8/8 相同** |
| 5 | `_prefire_check.py ops\radius\v1410-stack2 --parent=ops\radius\v940-c2vec` | **PASS**（`[OK] 0 err / 0 warn`，与父包差异 66 行 = 账上 66 个 `+` 行） |
| 6 | `hostwin\host_syntax_check.py` | **HOST SYNTAX PASS** |
| 7 | `v1032_pc.py v1410-stack2 40` | **PASS**，0/8（判题拓扑 bn=40 下向量臂 == 标量链） |
| 8 | `cb01\root\_codesize.py` | raw 146 457→**150 696**；nocomment 79 581→**80 980**；**code 47 754→48 448（+694）** |

## ⑥ §5 的四类读数

**(a) hunk 账**：见①表。`code` delta **精确可加、零残差**：+447 + 247 = **+694**（实测 +694）；`nocomment` 872+527 = **1 399**（实测 +1 399）；`raw` 2 277+1 962 = **4 239**（实测 +4 239）。⇒ 无"合并税"、无未解释部分。

**(b) 两道闸合并后仍活着**（插桩探针 `build/cb01/stacker/probe.{py,mk_probe.py}`，只改探针副本，交付内核字节未动）：

*qprefetch 的门 `ubQ = (celSize <= 512)`，bn=40，判题同形直接实测*：

| 用例 | QGRP | QGRPUB | ubQ 真(调用) | SUMNQ_UB / SUMNQ | ubQ 真(查询) | QMAXSIZE | QBIG |
|---|---|---|---|---|---|---|---|
| **judge-c4like**（m=25 757, D=2, k=64） | 85 | 75 | 88.2% | 22 189 / 25 757 | **86.15%** | 805 | 5 |
| **judge-c5like**（m=5 148, D=3, k=64, fp16） | 40 | 40 | **100%** | 5 148 / 5 148 | **100%** | 270 | 0 |
| cells-ign-k16 | 83 | 77 | 92.8% | 18 422 / 20 000 | 92.1% | 535 | 3 |
| 其余 6 个仓内 fixture | — | — | 100% | 全等 | 100% | 104–189 | 0 |

- `celSize > 512` **确实整格落回原路**：judge-c4like 有 5 个窗口 `size>512`（最大 805）、10/85 次 Group 调用 `ubQ` 为假 ⇒ 那 3 568 条查询（13.9%）读回 GM。回退路径就是**父包原码**（`RadiusLoadPoint`），且 cells-ign-k16 的 6 次回退调用在 golden 8/8（bn=1 与 bn=40 双拓扑）里被逐字节证明无副作用。
- **`celSize` 与 bn 无关**（QMAXSIZE/QGRPUB 在 bn=1 与 bn=40 下逐位相同）⇒ 这条门**不是 `bn=1` 盲点**（与 `v1032` 的 `cap` 相反）。
- 与 v1350 的 numpy 复刻对齐：其模型预测 87.7% / 100%，本次**直接实测** 86.15% / 100%，差 1.5 pp。

*usprep 的闸（点 DMA 是否真在新位置发射）*：`PREISSUE`（提前搬运发出数）/`PREFIRE`（首迭代跳过自己的 `DataCopy` 数）/`ORDOK`（进入造表块时该搬运**已发出**的核数）。在唯一走到 `RadiusGridScan` 的 fixture `cells-c4like-k8` 上：bn=40 ⇒ **40 / 40 / 40**；bn=1 ⇒ 1/1/1。⇒ 每核发出一次、且每核的首迭代确实消费这次搬运（无白做），并且 `ORDOK==PREISSUE` 证明搬运**在造表之前**就已发出。**注意**：其余 7 个 fixture 走 cells 臂，`PREISSUE=0` —— 即 usprep 在本批本地 fixture 里只被覆盖 1 个用例，其真目标格（c1/c2/c7/c8 的 µs 形状）本地无从构造。

**(c) 反向对照（必须有）**：把写侧 `d*512+found` 改回 `d*512+local`（守卫同步改成 `local<512`，保证不越界）⇒ **变红**：bn=40 **7/8 DIFF**（首个差异最早在 offset 68–202），bn=1 **同样 7/8 DIFF**，两拓扑**同一副指纹**。唯一不红的是 `cells-c4like-k8` —— 它不走 cells 臂、结构性不碰 `u.ys`，正是预期。⇒ 门与那个下标**都是承重的**，且这条对照不是 bn 盲点。

**(d) `Σnq == m` 逐格**：全部 10 个形状（8 个 fixture + 2 个判题同形）**`SUMNQ == QRANGE` 逐格成立**，且 `QRANGE` = 该用例的 `m`（c4like 6 000 / k128 6 144 / d3-k32 6 000 / c5like 5 100×2 / ign 20 000 / judge-c4like 25 757 / judge-c5like 5 148）。`cells-c4like-k8` 是 `QRANGE=0`：cells 臂的门（`k&7`/`m`/`n` 等）直接 `return false`，该格由 `RadiusGridScan` 接手，故 Σnq 结构性为 0 —— 已单列，不算失败。

## ⑦ `[UNVERIFIED]` 清单

1. **+0.68 / +0.70 / +1.38 全部是预登记值之和，本机无 NPU 无从实测**。反证条件见③④。
2. **usprep「MTE2 与标量队列并行、378 cycle 被 1 436 cycle 造表盖掉」**：若 c1 只降 <0.08 µs 则作废。
3. **qprefetch「GM 标量读 280 cycle、UB 标量读 8.5 cycle」**：若 c5 跌幅 <3% 则单价高估，账按比例缩。
4. **judge-c4like 的 `m=25 757` 取自 v1350 的复刻**，不是平台读数；本包 86.15% 快路比例随 `m` 变。
5. 探针的 `mk_probe.py` 行级插桩**只用于本地计数**，不进交付面；它的计数器位置若有偏，读数会偏，但 `SUM NQ==QRANGE` 与 `ORDOK==PREISSUE` 的恒等式是自洽校验。
6. 任何"与父包逐字节相同"只证**语义**（shim 是伪 UB、无排序模型、无对齐规则）；**本机绿 ≠ 真机不炸**。

## ⑧ 失败记录

1. **qprefetch hunk 2 单独打入时编不过**：`error: no matching function for call to RadiusCellGroup`（调用点 L1876 还传 5 个实参）。这不是语义分歧，是**签名变更的中态**，故 hunk 2+3 声明为一个原子编辑。**我没有为过门而改任何东西** —— 补的是同一来源包 `v1350` 的第三个 hunk，补后立刻 8/8。
2. 逐 hunk 的 golden 轨迹：usprep h1 ⇒ PASS；usprep h2 ⇒ PASS（且 md5 恰等于 v1340）；qprefetch h1 ⇒ PASS；qprefetch h3 ⇒ PASS。**全程没有一格变红**（唯一一次 exit≠0 就是上面的中态编译失败）。
3. `check_scope.py --check` 仍是 **FAIL / 61 项**，全是继承漂移（分支 `main`、整棵 `ops/radius/` 未提交）。**按用户明令不修**。已核对：本包新增的两条路径 `ops/radius/v1410-stack2/` 与 `build/cb01/stacker/` **在整个报告里一次都没出现**（既不在 `[FAIL]`，也不在可见的 `[INFO]` 片段 —— 后者被截断为"共 24 983 条"）。
4. `_codesize.py` 第一次按路径传参报 `MISSING package`（它只认包名）⇒ 改为包名重跑，无副作用。

## ⑨ 还能往上叠什么（第二批）

本包**已按"可继续叠"组织**：①的机制栈表每行就是"来源包 / hunk / 函数 / 行数 / code B / 值"，第二批照行追加即可；combining 顺序固定为
`v940 → usprep(2) → qprefetch(3) → 下一机制`，因为**前两条只占 `RadiusGridScan`(L1068–1210) 与 L1546 之后两段**。

- **`qyplane`（查询点整 chunk 向量载入）**：与 qprefetch **同段**（都在 `RadiusCellGroup` 的读侧/`u.ys` 使用面）⇒ 叠之前必须先判它们是否争 `u.ys` 与 `first+q` 索引；`ubQ` 门要统一成一道，别造第二道门。
- **`rowwide`（chunk 步长夹紧，基于 `v1231-idrow`）**：落在命中路径 L1277–1309 一带，与现有两段**不相交**，可机械叠。
- **⚠️ 两对互斥（铁律）**：`v1380-us4planA` 与 `v1231-idrow` 改**同一段**（命中路径 L1277–1309），是同一修复的两种实现，**只能选一个进栈**；`v1390-rowwide` 是 `v1231-idrow` 的**超集**，若 `rowwide` 成立则 `idrow` 只是它的子集 ⇒ **栈里放 `rowwide`，不放 `idrow`**。
- 叠新机制时的门序**照抄本包**：逐个 hunk 打 → 每个 hunk 后立刻 `_golden_cmp` → 打完再用反向 hunk 证明"合成 = 父 + 恰好这些 hunk"。
