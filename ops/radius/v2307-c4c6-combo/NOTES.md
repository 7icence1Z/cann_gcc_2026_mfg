# `v2307-c4c6-combo` —— c4（`k%8==0`）× c6（`k%8!=0`）双响合包

> **状态：未提交平台。** 交付给 lead 审核 / 发射。
> 血统：`ops/radius/v2302-flat-idx-dynnb`（c4 臂，`RadiusFlatIdx2`）⨯ `ops/radius/v2304-c6-batchcast`
> （c6 臂，`RadiusGlobalCSR` 的 `kW` 支）。**整目录从 `v2302` 复制**，只在 kernel 上并入 c6 那两块。

## 0. 体积（⚠️ 红线 `390 000 B` / soft `386 000 B`，本包目标 `≤ 383 000`）

| 文件 | 体积 | md5 |
|---|---|---|
| `op_kernel/radius.cpp` | **352 327 B** | `5718d3aaa1b489f78d1f6eac58eef2ae` |
| `op_host/radius.cpp` | 22 801 | `3a9117f4cbec71b55c9dc38203abcd38` |
| `op_kernel/radius_tiling.h` | 1 562 | `1036a15004028cf2b3069319c56a7618` |
| `op_kernel/tiling_key_radius.h` | 3 430 | `afada4ae46bf3485043760dd0bd40bde` |
| **合计** | **380 120 B** ✅（余量 2 880 B） | — |

`CRLF=0 / BOM=0 / 控制字符=0`；`PRINTF=0 / getenv=0`。host 与两个 `.h` 与 `v2293`/`v2285` 血统**逐字节相同**。
瘦身只删整行注释（45 行 / 约 9.5 KB，分两次），并用「去注释+去空行」代码哈希证明**可执行代码零变化**
（`build/v2302_slim.py` / `build/v2307_slim.py`，哈希 `182fedff39a72d18` 前后一致）。

## 1. 唯一变量（两组，**互斥不交**）

### 组 A（c4，来自 `v2302`）—— `RadiusFlatIdx2` 内三处
1. **删** `if (a.ignSame && m != n) { return false; }`（T100 `v2293` c4 `422.933 µs` 的**第一真凶**：c4 `n∈[16384,24576) ≠ m=24576`）。
2. `ignSame` 的**精确按 id 剔除**：`poolJ` 补位由 `-1` 改为**本块末值 `lastJ`**（数组非减，真点号必在同值补位之前）
   ⇒ 每查询一次标量 `lower_bound`，把**那一道**的 `d2` 写成 `3.4e38f`，**不碰掩码位**。
3. **删** 整段 `d2==0` 毒化 + `CompareScalar(EQ)` + `GatherMask` 计 `zv` + `zv>1` 回退（第二真凶：重合坐标让 40 核全回落）。
   另：`pw = clamp(align64(nPool),64,1024)`、`nbMax = min(8, 2048/pw, 512/kk8)` 取代常量 `PP/NB`（坡道按 `pw` 重建 + `rampBase` 倍增补回）。

### 组 B（c6，来自 `v2303`+`v2304`）—— `RadiusGlobalCSR` 的 `kW` 支
1. `[v2303]` `spOK`：`real >= 64` → `real >= (kW ? 16 : 64)`（L4890）；`qsWant`：`(qn<8)&&(al64>=512)` → `(kW || (...))`（L4892）。
2. `[v2304]` **整批一次 `Cast`**：`rowWB = kW && !FP16 && spOK && as>0 && as<=256 && rst<=as`（L5057）；
   `rowCap = 2048/as`（L5068，`u.row32` 只有 2048 int32）、`rowW = rowWB`（L5071）、
   `Cast(u.row32, u.dd, ..., w)`（L5180）、`rws = rowW ? as : kk8`（L5276）、两处写出用 `tq * rws`（L5286/L5290）。

**为什么能合**：组 A 全在 `RadiusFlatIdx2`（`if constexpr (DD==2 && !FP16)` 的 CSR 快路），组 B 全在
`RadiusGlobalCSR` 的 `kW`（`(a.k & 7) != 0`）支；**判题 c4 是 `k=64`（`k%8==0` ⇒ `kW=0`，组 B 逐字不进编译路径的运行时分支），
c6 是 `k%8!=0`（`kW=1`）**。两组没有任何共享变量（`pw/nbMax/poolJ` 只在 A 内，`rowWB/rws` 只在 B 内）。
⚠️ 本血统**没有 `kDir`**（`v2293` 支线早于 kDir 改造），故 `rowWB` 去掉 `!kDir`、`rws` 只作用于 `kW` 两臂——
这两个差异已在 `build/v2307_merge.py` 里逐条断言（8 个 anchor 各 `count==1`）。

## 2. 门禁（全绿，本地）

| 门 | 命令 | 结果 |
|---|---|---|
| 34 用例 | `python -B build/v2202_suite/run_suite.py v2307-c4c6-combo` | **34/34 PASS**（编译 10.84 s + 运行 2.45 s） |
| c4 `m!=n` + 重合点 | `python -B build/v2302_ign.py v2307-c4c6-combo --kind=diffmn,dup` | **12/12 PASS**（`diffmn` 点 20 000/查询 24 576 六格；`dup` 六格；`ndiff=0` 全格） |
| c6 路径核查 | `python -B build/v2307_qn.py` | 6 格（k=12/17/20/30 × n/m）`scal_q=0`、`spOK_q == qn_sum`、`gold=OK`，**与 `v2304` 逐格读数完全相同** |
| c6 机制探针 | `python -B build/v2307_probe.py B` | 51 例 `gold 失败 0`，**RESULT: PASS**；子包 `qsarm>0` **49/51**（父包 0/51）⇒ kW 档真进 96-lane 排序臂 |

c6 探针口径 B = 「`spNmax` 夹到 256（平台口径）」：`k ∈ {12,17,20,30,31}` × `n∈{4096,6000,8192}` × `m∈{12288,16128}` × `r∈{0.126,2.0}`，
`k=16` 作 `k%8==0` 对照组（两包应同路，实测父 0/子 40 的 `csrok` 差异来自父包不进 CSR，属预期）。

## 3. 预期与预登记判据

- **c4**：从「臂从未进入」（T100 `422.933 µs` = 父路径刻度）变为「臂进入 + 每查询向量宽 `1024→pw`（判题 c4 估 `≈192`）」。
  **兑现判据**：c4 **≤ 317 µs**（0.75×）。部分兑现 (317, 422]。**反证**：c4 仍 422.933 ±1 % ⇒ 臂仍没进去
  ⇒ 按序查 (a) `num_cores_aiv==40`、(b) `Process` 的 `off==0`、(c) 臂内剩余门、(d) 40 核投票。
- **c6**：`spOK`/`qsWant` 双门放开 + 整批 `Cast` ⇒ 每格 `scal_q` 从大量查询归零（本机 6 格已全 0），
  **兑现判据**：c6 ≤ 0.85 × T100 同格（若 T100 有 c6 读数）；反证：c6 不动且 `k%8!=0` 格仍标量 ⇒ 判题机 `spNmax`/`al64` 与本机不同。
- **其余格**：c1/c2/c7/c8（`USE_CSR=0` ⇒ 两段代码都不编）、c3/c5（`FP16`/`D=3` 门挡住）⇒ 预期 ±1 %。

## 4. 盲点（必须随报告一起说）

1. `csrok` **不是**臂入口证据（T100 反证：`pw` 砸到 8 仍 `ok=40`）；c4 入口证据靠 `build/v2302_flatprobe.py` 的 token-160 插桩（本包未重跑，逻辑代码与 `v2302` 逐字相同）。
2. 本地 `run_suite` 34 例是 `bn=1` ⇒ **对该 c4 臂零覆盖**（`a.bn != 40` 硬门）；c6 门已用 `bn=40` 单独跑。
3. 本地 `DataCopyPad` shim 忽略 `blockCount>1`/`srcStride`/`dstStride`；无 32 B 对齐模型；`pw` 只在 5 个 fixture 上量过（判题 c4 估 192）。
4. `rowW` 档的位等价依赖 `u.dd` 在 L5145 已被 `Duplicate(-1.0f, w)` 铺满（本血统已核）；`rst <= as` 是硬门，不得放宽。

## 5. 未做/未测

- 未上判题机（**严禁由本 agent 提交**）。
- `v2302_flatprobe.py` 的逐核入口表未在 `v2307` 上重跑（成本约 2 min；逻辑代码与 `v2302` 相同，改动全在 `kW` 支）。
