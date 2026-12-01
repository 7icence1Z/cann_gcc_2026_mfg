# v2041-csr-v3 —— 通用归并树排池（256 → 1024）+ 阶段 5 查询维批处理（Tb ≤ 4）

**状态：`sid：未发`。三门全绿（读数见 §7/§8）。所有时间/收益都是 `[UNVERIFIED]`（CPU 桩只证语义）。**

## 1. 血统

- 父包：`ops/radius/v2038-csr-v2`（整目录复制；`op_kernel/radius.cpp` `361 437 B`
  `md5 a51d08be384a3b3ed0720f69d9494ee3`）
- 继承但**未改**的父包修复：P0/P0b（`RadiusSortCalib` 与 `Cast(row32←hits)` 之后的
  `SetFlag/WaitFlag<HardEvent::V_S>`）、P1（阶段 6 批量 `o0` 写）、P3（删 `sync#2b`）。
- 未改动文件（与父包逐字节相同）：`op_host/radius.cpp` `18 571 B`
  `md5 7183ffb1ed4a26997b8cd76867fe3abb`（**`workspace_bytes = 0` 未动**）、
  `op_kernel/radius_tiling.h` `1 562 B` `md5 1036a15004028cf2b3069319c56a7618`、
  `op_kernel/tiling_key_radius.h` `3 430 B` `md5 afada4ae46bf3485043760dd0bd40bde`。
- 唯一改动文件：`op_kernel/radius.cpp` `367 702 B` `md5 009c7d9ff129ce706f964f88c2d19ecc`。
- **零新增 UB 字节**：峰值 `180 736 + 8 192 = 188 928 B ≤ 192 512 B`；**零新增 `static_assert` 位置**。
- 4 文件合计 `391 265 B < 399 360 B`；`CRLF = 0`；`(float)(<无符号>)` 出现 0 次。

## 2. 唯一变量（**两条**，都在 `RadiusGlobalCSR` 及其专属 helper 内）

本包把两件**互相支持**的事一起进（拆开各自都只值一半，理由见 §2.3）：

### 2.1 V1：排池的「长度上限」从写死的 256 lane 换成「自检通过的通用长度」（≤ 1024 lane）

| # | 行 | 改动 | 为什么必须一起改 |
|---|---|---|---|
| A0 | L4297–L4301 | `spA` `512 → 2048` float（`180 736`）；`spB` `182 784 → 30720`（`2048` float，落 `cAcc`+`qAcc` 死区） | 1024 对 × 8 B = 8 KiB，尾段只有 11 776 B ⇒ 两块放不下 |
| A0b | L4309–L4310 | 两条新 `static_assert` | 布局变了，断言必须跟钉死 |
| A1 | L4350 / L4354 | `RadiusSortTabs` 的 ramp 与 `off8` 范围 `256 → 1024` | `Sort32` 的 idx 与 `Gather` 的字节偏移表同步加倍 |
| A2 | L4363–L4440 | 新增 `RadiusSortGP`（通用归并树）+ `RadiusSortPoolG<DD>`（替换 `RadiusSortPool`） | 定长 256 的三级手写归并不能跑任意长度 |
| A3 | L4442–L4492 | `RadiusSortCalib` 返回值 `bool → int32_t`（0 / 256 / 1024）+ 两段新自检 | 新结构若在真机上排错必须**自证**并降级 |
| A4 | L4807 / L4858 / L4863–L4866 / L4871 / L4891 | `spNmax`；门 `(DD==2)&&(qn>=4)&&(real>=64)&&(used<=256)` → `(qn>=2)&&(real>=64)&&(al64<=1024)`；`spOK = spCal && (al64<=spNmax)`；`al = al64`；调用点 | 覆盖率（§3）+ D=3（§5） |

**通用归并树的正确性要点**
- `Sort32(spA, sf, idx, nb)`，`nb = n/32 ∈ [2,32]`；之后每级 4 合 1（`MrgSort<float,false>`，
  `validBit ∈ {3,7,15}`，`vbit=1` 官方不合法）。
- 每条 run 的**长度逐个记在标量数组 `rl[32]`**（4 合 1 后各组长度不同，按定长读会读出垃圾）。
- 余数 1 条不调 `MrgSort`，改用 **`Adds<int32_t>(... , 0, len*2)` 搬运**：
  ✅ 已按 lead 的提醒改成 **int32 域**（浮点 `+0.0f` 在开 FTZ/DAZ 的 910B 上可能把 payload 的
  次正规位型刷成 0 ⇒ 索引表全乱）。int32 `Adds` 有真机先例：`v719-tabdouble`（8/8 Pass）。
- `MrgSort` dst 与所有有效 src 不重叠（`spA`/`spB` 轮换）；结果可能落在 `spB` ⇒ 函数**返回 tensor**。

### 2.2 V2：阶段 5 距离链 / `ignSame` 惩罚链 / `CompareScalar` 的**查询维批**（`Tb = min(4, 4096/as)`）

| # | 行 | 改动 |
|---|---|---|
| B1 | L4902–L4953 | `for (q)` 逐查询 5/8 条 `al`-lane op → `while (q < qm)` + `nb` 条一批：每维 `nb` 条 `Adds`(落点 `t*as`，各写 `al` lane) + 1 条 `Mul`/`Add`(`w = nb*as` lane)；`ignSame` 惩罚链同法批 |
| B2 | L4952 | 整批**一条** `CompareScalar(u.msk, dB, a.r2, LE, w)` |
| B3 | L4954 / L5010 | 逐查询体改成 `for (tq)`：`GatherMask` 的掩码换成 `maskU[tq*as/32]` 视图；其余（`Duplicate`/插入排序/`Cast`/DMA）逐字节不动 |
| B4 | L5015–L5016 | `q += nb` 收尾 |

- `as = ceil256(al)` ⇒ 每片起始 bit 是 256 的倍数 ⇒ 掩码字节偏移 `t*as/8` 是 32 B 倍数
  （`GatherMask` 掩码基址硬要求）⇒ 整批**一条 `CompareScalar`**，每条查询用 `maskU[t*as/32]` 当自己的视图。
- 每维 `Tb` 条 `Adds`（各写本片 `al` lane、落点 `t*as`）+ 1 条 `Mul`(`w=nb*as` lane) + 1 条 `Add`。
  逐位等价：每条 lane 与串行版是**同一条 IEEE 运算**，批量只改落点/lane 数；`nb == 1`（尾块）走同一段代码。
- `dB = u.dd` / `tB = u.tmp`（排池结束后两者都死）⇒ **零新增 UB**。
- 借 `RadiusCellExactFast`（L2241–2400）的**同一条机制**：它是 issue-bound（`v1971` 已证），
  把 `Tb` 条查询铺进同一轮宽 op，价从 `p = max(73, 0.036·lanes)` 的**固定 73**摊到 `Tb` 条查询上。

### 2.3 为什么两条不能拆

V2 的批宽 `Tb = 4096/as` 在 `al > 512` 时掉到 2、在 `al > 2048` 时掉到 1；而 V1 把**池长**从
256 抬到 1024 ⇒ 本包在 c4 的 `al ≤ 512` 上拿到 `Tb = 4`。反过来，V1 若没有 V2，排池只省掉
**逐命中标量插入排序**（152.6 µs / c4 34.5%），而 365 cycle/查询的距离链一分不动。
两条都只改「每条查询的串行 op 数」，不改任何语义 ⇒ 必须一起进才够看。

## 3. 为什么父包（v2038）在判题 c4 只拿到 6.8 µs

父包的 `spOK` 同时要求 `qn >= 4` **和** `used <= 256`。本机 40 核探针读数（v2038 §2）：
**只有 15.1% 的「格-查询」进排池路**，其中 762 次未进门的格里 `used < 256` ⇒ **卡在 `qn >= 4`**。
本包把它放宽到 `qn >= 2` 后，同一批用例上覆盖率（`spok/(spok+nosok)`）：

| 用例 | v2038 覆盖率 | 本包覆盖率 |
|---|---|---|
| `sortpool-d2-c4scale`（n=20k, m=2048, r=0.06） | 15.1% | **68.6%**（615/897） |
| `c4scale-r10-d2`（n=20k, m=3072, r=0.10） | — | **100%**（400/400） |
| `pool-1024-d2`（n=20k, m=3072, r=0.18） | 0（`used>256` 全被拒） | 27.8%（40/144，余者 `used>1024`） |
| `pool-1024-d3-f16`（D=3, r=0.30） | 0（`DD==2` 硬门） | 53.8%（183/340） |

## 4. 成本账（单位价全部取本仓实测，**含对我自己先前三条错误前提的更正**）

| 量 | 实测价 | 出处 |
|---|---|---|
| 依赖向量 op | `p = max(73, lanes × 0.036)`，≤ 2028 lane 恒 73 | `OPLAW.md` §2 |
| `PipeBarrier<PIPE_ALL>` | **1.04 cycle** | `v836`（加 2 904 道 ⇒ c4 +0.36%） |
| GM 标量存 | **0.53 cycle/store** | `v860`（74 存/查询 = +13.6 µs） |
| GM 标量读 | ≈73 cycle | `v886` / `celltab` |
| UB 标量访问 | 7.4 cycle | `v867`（L1560 注释） |
| 插入排序（c4） | **152.6 µs = 34.5%** ≈ 549 cycle/查询 | v2038 §2 实测 |

**更正（本包设计讨论里我说错、此处留档）**
1. ~~「阶段 4 标量散写 73–150 cycle/次 ⇒ 120–250 µs」~~ —— 错。按 0.53 cycle/store，74 存/查询
   ≈ 39 cycle；`v2023 §6` 另有算术反证（64 存 × 500 查询 × 73 = 4.5 M cycle ≫ c4 的 8.1e5）。
   ⇒ 本包**不动**阶段 4。
2. ~~「3 道 `PIPE_ALL` 是大头」~~ —— 错，一道 1.04 cycle ⇒ 3 道/查询 ≈ 0.2% of c4。
   ⇒ 本包没把去屏障当卖点（屏障数确实降了，但那是副产品）。
3. ~~「查询批处理省不了距离链，因为 `Adds` 每人带一个标量」~~ —— **错，lead 纠正了我**。
   批量不改 `Adds` 的条数（每查询每维仍 1 条），但把 `Mul/Add/Mins/Muls/CompareScalar`
   从「每条查询各 1 条 73 cycle」摊到 `Tb` 条查询上，且 `Adds` 本身也只算 `al` lane
   （不是 `Tb*al`）⇒ c4 `al ≤ 512` 下 `Tb = 4`。

**本包自己的账（`[UNVERIFIED]`，只有判题机能定价）**
- 距离链：`5 条 × 73 = 365` cycle/查询 → 每批 4 条查询 `7 条 × 73 = 511` ⇒ **128 cycle/查询（2.9×）**。
  `ignSame` 再加：`6 × 73 = 438` → 每批 `438/4 ≈ 110`。
- 插入排序：覆盖率从 15.1% 抬到 `x` ⇒ 省 `152.6 × (x − 0.151)` µs；`x = 0.9` ⇒ **−114 µs**。
- 合计模型：`c4 448 − 114（排序）− 66（距离链 237 cycle/查询 × 500 查询 ÷ 1.8e9）≈ 268 µs`。
  ⇒ 判题 c4 落在 **250–300 µs** 是合理预期，**`< 200 µs` 需要 `qpc` 比估计更大或另有机制**，
  本包不敢承诺（c4 的 `qpc`/`m` 至今未测，`AGENTS.md` §0.3）。

## 5. D=3 的 `ppz`（本包扩出来的语义面）

父包只置换 `ppx/ppy/ppj`，`ppz` 不置换 ⇒ D=3 会**静默算错**距离，所以旧门写死 `(DD == 2)`。
本包在 `RadiusSortPoolG<DD>` 里对 `DD == 3` 增加一条 `Gather(u.raw, u.ppz, ...)` + 一条 `Adds`
（`u.raw` 1536 lane ≥ 1024，阶段 5 起已死）。
**判据**：`pool-1024-d3-f16`、`c5scale-d3-f16`、`k128-d3-f16` 与标量链**逐字节相同**（§7 已兑现）。

## 6. 预登记判据（发炮前写死，事后不许改）

**本地门禁（缺一不 PASS）**
1. `host_syntax_check.py` ⇒ `HOST SYNTAX PASS` ✅
2. `_prefire_check.py ... --parent=ops/radius/v2032b-csr-sortpool-fix` ⇒ `RESULT: PASS` ✅
3. `build/v2041_csr_v3/test_csr40.py`（27 用例）⇒ 26/26 PASS：A/B 逐字节相同、`ok=40/40`（`csr_hit=1`）、
   `nqsum == m`、`unw == 0`、`viol == 0` ✅
4. 机制真跑：`spok > 0` 的用例 20/26，`Sort32` 真实次数
   `sortpool-d2-c4scale=735 / c5scale-d3-f16=722 / c4scale-r08-d2=692`；`used(spOK)` 直方图覆盖到
   **1024**（`pool-1024-d3-f16`），`(512,1024]` 桶非空 ✅

**判题机（一发定生死）**
- c4：`≤ 400 µs` ⇒ 兑现（≥ 10%）；`≤ 320 µs` ⇒ 强兑现；`≥ 430 µs` ⇒ **反证，回滚**。
- c5：`≤ 190 µs` ⇒ 兑现；`≥ 205 µs` ⇒ 反证。
- c1/c7/c8 是 `bn=20` 且 `n < 4096`（本包两处门都不进）⇒ **不该动**；若移动 > 1% 说明 UB 布局位移产生了税。

## 7. 本地 bn=40 读数（`build/v2041_csr_v3/test_csr40.py`，26 用例全 PASS）

| 用例（name 同脚本） | 结果 | spOK 覆盖 | 备注 |
|---|---|---|---|
| `c4like-sparse-d2` / `-ign` | PASS | 全 40 核 | 判题 c4 密度档 |
| `dense-d2-hgtk-ign` / `-k128` | PASS | 部分 | 稠密 h≫k |
| `c5like-sparse-d3-f16` / `dense-d3-f16-hgtk` | PASS | 部分 | D=3 + fp16 走新 `ppz` 路 |
| `sparse-d3-fp32-ign` / `c5scale-d3-f16` / `-fp32-dens` | PASS | 部分 | c5 实规模 |
| `overfull-cell-hot-d2/d3` | PASS | 0（超挤格） | 逐格标量兜底 |
| `r0-allminus` / `degenerate-bigr` | PASS | 0 | 一致回退，`ok=0/40` |
| `sortpool-d2-c4scale[-ign]` | PASS | **615/897、387/396** | 覆盖率按 V1 抬升 |
| `c4scale-r08/r10-d2[-ign]` | PASS | 400/400 + 617/625 | `al` 到 384/448 |
| `pool-768-d2` / `pool-1024-d2` | PASS | `used` 到 960 | `al` 到 1024 |
| `pool-1024-d3-f16` | PASS | `used` 到 **1024** | D=3 满长度 |

## 8. 已知风险

1. **`spB` 落在 `cAcc`/`qAcc` 死区**：L4737 之后无任何读（已 grep）；判据是本地阶段 3/4 逐字节对拍。
2. **`MrgSort` 的等长假设**：判题机上第一次喂**不等长**（`128 + 32`）。若真机语义不同，
   `RadiusSortCalib` 的 `nb=3` / `nb=32` 两段会判死并**降级到 256 / 0**（fail-closed），
   本包退化成父包行为（不赚，不错）。这是敢发炮的唯一理由。
3. **`Tb` 批处理的掩码间隙**：`[al, as)` 的 bit 可能是 1，但 `GatherMask` 只读每片前 `al` bit；
   `RadiusCellExactFast` 用同一条论证（L2289–2290）已 8/8 跑过。
4. **`Adds<int32_t>` 的搬运**（余数 1 条 run）：只有 `nb % 4` 使某级出现孤 run 时才执行；
   本地 `nb=3`（96 lane）与 `nb=32` 已各跑一遍自检 ✅。
5. **判题 c4/c5 的 `m`/`qpc` 未测**：收益正比于每核查询数，`[UNVERIFIED]`。
6. **三密度**：用例覆盖 `r ∈ {0.06, 0.08, 0.10, 0.14, 0.18, 0.20, 0.25, 0.30, 0.40, 8.0}`，
   但**没有 `0.126`**（本地 fixture 无该梯度，`AGENTS.md` §0.5 第 5 条：`ab2dt.cloud` 上
   `0.1` 与 `0.126` 命中集相同，两档都绿不算两条证据）。
