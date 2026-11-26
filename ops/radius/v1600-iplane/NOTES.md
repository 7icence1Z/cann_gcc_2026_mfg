# v1600-iplane —— `i` 平面（`out[0,*]`）搬出查询内层

**状态：未发。** 本包**只有本地门禁与本地插桩读数**，一个字节都没有上过判题机。
判题读数一律写 `[UNVERIFIED]`（AGENTS「远端交接硬性规则」第 1 条）。

---

## 1. 血统

| | |
|---|---|
| 父包 | `ops/radius/v940-c2vec` |
| 父包 kernel | `op_kernel/radius.cpp` **134 063 B / md5 `3FDCDA816CE866E4E122719D2524F237`**（建包脚本每次先断言这两个数） |
| 父包 host | `op_host/radius.cpp` `0EF3BB2B99F536484B11AAAA63611DA5` |
| 父包 tiling | `op_kernel/radius_tiling.h` `1036A15004028CF2B3069319C56A7618` |
| 父包 tiling_key | `op_kernel/tiling_key_radius.h` `617ECDA0A215F355F7493123EB2FEFC3` |
| 本包 kernel | **138 084 B / md5 `0CFABD38E9AFF7069351668A13596C12`**（2 251 行，父包 2 202 行，**+50**，`CR=0`） |
| 本包其余三件 | 与父包**逐字节相同** |
| 建包脚本 | `build/cb01/cliff/_v1600_build.py`（幂等：每次 `rmtree` 重建） |

---

## 2. 唯一变量（具体到文件与行）

**只改 `op_kernel/radius.cpp` 三处 + 一处本地 shim 声明**：

| 位置（本包行号） | 改什么 |
|---|---|
| **L917–924** | `#if defined(FPGATE_LAND)` 里补一条 `Cast(LocalTensor<int64_t>, const LocalTensor<int32_t>&, RoundMode, int32_t)` 的**声明**。父包 L1471 已有同一个重载的**定义**（v809 抄来），但它在模板 `RadiusGridScan` 之后 ⇒ 定义点查不到。**真机不编这段**（`FPGATE_LAND` 只有本地门禁定义）。 |
| **L930–947** | `struct RadiusGridSink` 加 `bool vec`；`Put` 由「`u0.SetValue(t,vi)` + `u1.SetValue(t,vj)` 两条标量写」变成「`vec` 时只写 `j` 平面」。 |
| **L1135–1143** | `RadiusGridScan` 里 `sk.burst = bs;` 之后算 `vecOK = (kk*8 % 32 == 0) && (0 < kk <= NB) && (a.m < 2^31)`，`sk.vec = bs && vecOK`。三条都是**构造性**条件，任何一条不满足就逐字回父包行为（fail-closed）。 |
| **L1382–1404** | rot 循环闭合之后、空槽收尾之前，插一段每查询一次的 `Duplicate(int32, qbase+q, cntq)` + `PipeBarrier<PIPE_V>` + `Cast(int64←int32, CAST_NONE, cntq)`，补 `[0, cntq)` 的 `i`。 |

**为什么是一个变量**：四处合成一个动作 ——「把 `i` 平面的命中前缀从逐槽标量 `SetValue` 换成每查询一条向量 `Duplicate+Cast`」。
少了任何一处都不成立（少了 C 就是漏写 `i`，少了 B 就没有闸门，少了 A 本地编不过）。**不能拆。**

### 等价性（逐字节，三条独立理由）

1. `-1` 铺底是 chunk 头的 `Duplicate(w0v, -1, 2*nslot)`（父包 L1130，覆盖**两块平面全 `nslot`**），本包不动 ⇒ 空槽仍是 `(-1,-1)`。
2. `Cast(int64←int32, CAST_NONE)` 是**符号扩展**；入参恒 `>= 0` ⇒ 与 `(int64_t)i` 逐位相同。判题机先例：同一文件 cells 臂 L1581–L1595（`v809`/`v867`，判题 **8/8 Pass**）。
3. `Put` 只在 `bs` 时进 UB 攒批臂；非攒批臂 `RadiusPut2 → RadiusPut` 走 GM 标量原路，**本包一行没碰**。

---

## 3. 为什么不是已闭方向

AGENTS §0.5 第 4 条关的是「写端整族」的**三种具体做法**：`QMc` 收窄窗口、靠空槽比例吃收益、只换一种批量 `DataCopy`；
§0.7 第 3 条关的是「铺底/写端整族」（`v649-outprefill` 30.31 / `v650-coldprefill` 30.62）。
**本包不是那三条**：它不动 DMA 次数、不动 DMA 长度、不动 `-1` 铺底、不动槽宽，只把**命中前缀的标量 `SetValue` 换成向量写**，
且**写回时机从「查询内层逐槽」搬到「查询末尾一次」** —— 这正是 `FACTS.md` §23 ④ 与 `q-vs` 线要的
「每查询一次的标量操作」降级路线，不是「攒批」路线。

---

## 4. 预期增益 + 预登记判据（**这一包的主要结论是负的**）

### 4.1 省的是哪一段（计价律，`AGENTS §0.7-5`）

父包每命中的槽：`u0.SetValue` + `u1.SetValue` = 2 次 UB 标量读改写。本包把其中**一半**（`i` 平面）换成
每查询 1 次 `Duplicate`（`cntq` lane）+ 1 次 `Cast` + 1 次 `PipeBarrier<PIPE_V>` + 1 次 `qct.GetValue`。

- 省：`Σcntq × 7.4 cycle` / 核
- 花：`nq_nonempty × (≈2 op × 40? + 1.04 屏障 + 7.4 读)` / 核 ≈ **`nq × 40~60` cycle**

### 4.2 本机插桩实测的 `Σcntq`（`_v1600_inst.py`，`bn=40`，判题拓扑）

| case | `m` | `k` | `Σcntq`（全 40 核） | 每核 | 若省下来的 cycle/核 |
|---|---|---|---|---|---|
| `c6-m600-k32` | 600 | 32 | 1 693 | 42 | 311 |
| `c6-m2600-k32` | 2 600 | 32 | 7 441 | 186 | 1 376 |
| `c6-bnd-m5120-k32` | 5 120 | 32 | 14 182 | 355 | 2 627 |

即 **每查询 ≈ 2.8 个命中**（密度接近判题机的 10~20%），每核省 **311~2 627 cycle = 0.17~1.46 µs**；
而每查询的固定开销 40~60 cycle × `nq`（`m=600` ⇒ `nq=15` ⇒ 600~900 cycle）**与它同量级**。

⇒ **`c6` 靠这一条到不了 `< 400 µs`**（现在 `423.495`，需要省 **23.5 µs**，本条最多省 ~1 µs，还可能被固定开销吃掉）。
预登记判据（若判题机发）：

- **成立**：`c6 < 415 µs`（即至少省 8 µs，约 2%）—— **本机模型下不可能，若出现必须查是否混进了别的变量**；
- **不成立（预期）**：`c6 ∈ [418, 429] µs`（噪声内）；
- **必须为红（反证条件）**：`c4`/`c5` **任一格**与同夜基线不是逐位相同，或 `c2/c8` 变慢。
  这一包按设计**不碰 cells 臂**（`RadiusQueryCells` 一行未改），所以 `c4/c5` 必须逐位相同。
- **"没跑"的判据**：`Δg_n_dc == 0`（无新 DMA）、`Δg_n_dcc == 0`（无新 DataCopy）、
  且 `v1600` 的机制在 `nq_max × kk > 4096` 或 `kk % 4 != 0` 时**一个计数都不许动**（插桩已分别验到）。

### 4.3 覆盖边界（**这一包最重要的副作用**：它把 `c6` 的 `m` 变成可读量）

攒批臂 `bs` 要求逐核 `nq·kk <= WSLOT = 4096`（L1111–L1114）。用 `_c6_ub.py` 复算：

| `k` | `nq` 上限 | `m` 上限（`bn=40`） |
|---|---|---|
| 8 | 512 | 20 480 |
| 16 | 256 | 10 240 |
| 32 | 128 | **5 120** |
| 48 | 85 | 3 400 |
| 63 | 65 | **2 600** |

⇒ 若 `c6` 的真实 `m` 超过上表，**攒批臂根本没开**，本包机制结构性不覆盖，`i` 平面全走 GM 标量原路。
反向也一样有用：**判题机上本包的 `Δg_n_get`/`Δg_n_vec` 若为 0，就同时证明了 `c6` 的 `m·k > 163 840`。**

---

## 5. 本地门禁（全部在 `bn` 拓扑下，`AGENTS §9 ⑳`）

| 门 | 结果 |
|---|---|
| `build/_suite_vec.py`（29 用例 × 2 列） | **PASS 29/29** |
| `build/_suite_cells.py`（8） | **PASS 8/8** |
| `build/_suite_seg.py`（13） | **PASS 13/13** |
| `build/_golden_cmp.py v940-c2vec v1600-iplane`（8） | **PASS 8/8，逐字节相同** |
| `build/cb01/cliff/_v1600_inst.py`（12 用例，`bn` = 判题核数） | **PASS 12/12** |
| `build/v1032_pc.py v1600-iplane 40`（判题拓扑；cells 臂 8 用例 ×2 列） | **PASS 8/8，A==B** |
| `build/_prefire_check.py ops\radius\v1600-iplane --parent=ops\radius\v940-c2vec` | **PASS，0 err / 0 warn**（+51 行） |

插桩的四条**精确**等式（不是量级）：
① `Δg_n_set == 0`（shim 不把 `int64 SetValue` 计进 `g_n_set`，两侧同口径 ⇒ 这个数无鉴别力，已如实记录）；
② `g_v1600_lane == g_v1600_hit`（向量覆盖的 lane 数 **恰等于**被删掉的标量写数）；
③ `Δg_n_get == m + hit`（`m` = 每查询一次 `qct.GetValue`；`+hit` 是本地 `FPGATE_LAND` 的 `Cast` 补丁逐 lane `GetValue`，
真机 `Cast` 是一条向量指令）；
④ `Δg_n_vec == #(cntq>0 的查询)`、`Δg_n_bar == #(cntq>0) + 核数`。

---

## 6. 边界自检

`check_scope.py --check` 在本仓报 FAIL（61 条），但**全部是陈旧基线**（HEAD `0307e013a3` 把 `build/cell_diff/*.txt`、
`build/devlab/*`、`2_roxy/TRANSCRIPT.md`、`AGENTS.md`（mtime 11-26 10:39，早于本轮）都算成"被改"）。
**没有一条落在本包或 `build/cb01/cliff/` 上。** 逐件 md5 取证见
`build/cb01/cliff/_c6_iplane_report.md` §9：父包四件、`v1593-ybulk` 内核、本包内核全部等于登记值。

本包**只新建** `ops/radius/v1600-iplane/`；`build/` 既有脚本、既有包、`data/`、`tools/`、`docs/` 一个字节未动。
