# v2091-f1-qbt-csr —— F1：CSR Stage-5 **查询批平铺**（Query-Batch Tiling, QBT）

> 状态：**本地门禁 3/3 PASS（160 组单元 + prefire 0 err/0 warn + 34 例 40 线程 A/B 逐字节）。** 未发（sid = 未发）。
> 父包 = `v2072-t11-combo`；本包**只改 `op_kernel/radius.cpp` 的 `RadiusGlobalCSR` 阶段 5**，host 与两个 tiling 头逐字节未动。

---

## 1. 血统（md5 前 12 位）

| 文件 | 来源 | md5 | 字节 |
|---|---|---|---|
| `op_host/radius.cpp` | **= `v2072-t11-combo` 逐字节** | `44e286f74326` | 19 091 |
| `op_kernel/radius_tiling.h` | **= `v2072` 逐字节** | `1036a1500402` | 1 562 |
| `op_kernel/tiling_key_radius.h` | **= `v2072` 逐字节** | `afada4ae46bf` | 3 430 |
| `op_kernel/radius.cpp` | `v2072` + 唯一改动（§2） | `e376690a4105` | 252 889 |

- **4 文件合计 276 972 B < 399 360 B**（余量 122 388 B）；**`CRLF = 0`**（4 文件逐个二进制数过）。
- `workspace = 0`（host 未动）；UB 布局未动（`RadiusCsrUB` 一个字节没改，12 条 `static_assert` 在门禁 [0/3] 里复核通过）。

---

## 2. 唯一变量（具体到行）

**文件**：`op_kernel/radius.cpp` · `RadiusGlobalCSR<DD, FP16>` · 阶段 5 · 内层批循环。

| # | v2091 行 | 父包 v2072 | 本包 |
|---|---|---|---|
| A | L4178 | `if (TbB > 4) { TbB = 4; }` | `if (TbB > 16) { TbB = 16; }` |
| B | L4186–4189 | `int32_t nb = ((qm-q)>=TbB) ? TbB : 1;`（**尾批退化成 nb=1**） | `int32_t nb = qm - q;`（**部分尾批**）再夹 `TbB` / `rowBo` / `>=1` |
| C | L4227–4253 | 循环内**逐查询**：`GatherMask(u.hits,…)` + `PipeBarrier<PIPE_ALL>` + `Cast(u.row32[tq*kk8], …)` | **整个批**先发 `nb` 次 `GatherMask` 到 `u.dd[tq*as]`（各带 `PipeBarrier<PIPE_V>`），**一道 `PipeBarrier<PIPE_ALL>` 收全部 V→S**，再逐 tq `Cast` |
| D | L4231–4232 | 无 | `Duplicate(u.dd, -1.0f, w)` 预填 ⇒ `Cast` 的 `[cnt, nc8)` 天然 `-1`，**删掉父包批尾的整轮标量补 `-1`（原 `nk2/nkA` + 第二道 V→S）** |
| E | L4190–4195 | — | `#ifdef RADIUS_PROBE`：`id=13` 报 `nb`（驱动取 max）、`id=12` 报 `nb>=8` 批次数 |

`as = (al + 255) & ~255`（`as % 256 == 0`）**原样保留**；`TbB = pcap // as` 的比值式未改，只抬上限。
非 `spOK` 路（`qsArm` 96-lane 排序 / 标量插入）**逐字保留**父包写法，整体挪进 `else`（L4254 起），
只把 `if (spOK) … else if (qsArm …` 改成 `if (qsArm …`——因为 `else` 已蕴含 `!spOK`。

**为什么不是已封方向**：AGENTS §0.1 明确「真正未解的是能不能把 V→S 从每查询一次降到每批一次」，
本包就是这一条（`q-vs`）在 CSR 臂上的最小实现；不碰候选生成顺序（first-K 契约）、不碰写端、不碰分区。

**与 `v2088-t16-combo` 的关系（必须写清）**：`v2088` 已有同型**批 GatherMask + 单次 V→S**，但它的
`TbB` 上限是 **8**，且批尾仍用 `nk2/nkA` + 第二道 `V→S` 标量补 `-1`。本包相对它 = 上限 **16** +
**部分尾批** + **预填代替批尾补**。本包的分支来源是 `v2072`（上限 4、尾批 `nb=1`、无批平铺），
所以相对**本包父包**的唯一变量就是 §2 那 5 行；相对 `v2088` 不能算「新机制」。

---

## 3. UB 安全证明（红线逐条）

- **`GatherMask` 落点**：`ddI[tq*as]`，单次写 ≤ `al` 个 lane，槽宽 `as ≥ al` ⇒ 不越槽；`nb*as = w ≤ pcap`
  ⇒ 不越 `u.dd`（cap `pcap`）。`u.dd` 基址 `oDD = 111 616`（÷32 = 3 488，32 B 对齐）。
- **`Duplicate(u.dd,-1.0f,w)`**：`w` 是 `as` 的倍数（`as % 256 == 0` 且 `w = nb*as`）⇒ 长度 32 B 对齐。
- **掩码字偏移**：`(tq*as)/32` 个字；`as % 256 == 0` ⇒ 偏移是 8 字的倍数 = **32 B 对齐**；
  掩码总位宽 `w ≤ pcap = 4096` bit ≤ `mskB*8 = 4096` ⇒ 不越 `u.msk`。
- **`CompareScalar` 长度**：`w = nb*as`，`as` 是 256 的倍数 ⇒ 满足「64/128 的倍数」。
- **`Cast` 长度**：`nc8 = (cnt+7)&~7 ≤ ((al)+7)&~7 = al ≤ as`（`al` 本身是 64 的倍数）⇒ 只读本槽前 `nc8` 个 lane。
- **`row32` 容量**：`nb*kk8 ≤ rowBo*kk8 ≤ pcap/2 = 2048 int32` = `u.row32` cap ⇒ 贴合不溢出；
  `row64` = `u.hits` 的 int64 视图，cap `pcap/2` 个 int64 ⇒ 同界。
- **流水**：`CompareScalar` 读完 `dB=u.dd` 之后才 `Duplicate(u.dd,…)`（L4224 + L4226 两道 `PIPE_V` 隔开，WAR 安全）；
  `GatherMask`(V) → 标量读 `nhv[]`(S) 用 `PipeBarrier<PIPE_ALL>`；`Cast`(V) → 批量 `PipeBarrier<PIPE_ALL>` → `Cast(row64)`。
- UB 峰值 `ubEnd = 188 928 < 192 512`，`static_assert` 原样保留并通过。

---

## 4. 门禁 3/3（`build/v2091_gate/gate_v2091_csr.py`）

```
[0/3] RadiusCsrPrefixVec 单元：PREFIX UNIT: 160 组  bad=0            -> PASS
[1/3] prefire（--parent=ops/radius/v2072-t11-combo）：差分 39 行；0 err / 0 warn；RESULT: PASS（可发）
[2/3] 34 例 40 线程真同步 A/B：RESULT: PASS  ->  GATE PASSED ON v2091-f1-qbt-csr!
```

| 判据 | 读数 |
|---|---|
| **34/34** | 全 34 例 `A==B: True`、`ok=40/40`（fail-closed 7 例 `ok=0/40`）、`nqsum == m`、`unw=0/0`、`viol=0` |
| `kW` 8 例 `pfx=80`、fail-closed 7 例 `ok=0/40` | 与父包逐例一致（未动） |
| `AFTER max_q == ceil(m/40)` | 27 个 hit 例全成立（`halo-c4-real=557`、`kW-k17-n4k-m32k=820` …） |
| **`nb >= 8` 真触发**（本包唯一变量的执行证据） | 见下表，**10 个用例命中，含任务点名的 3 例全部命中** |

`nb>=8` 逐例读数（40 线程合计；`nbmax` = 全局最大批宽，`nb8` = `nb≥8` 的批次数）：

| 用例 | `nbmax` | `nb8` | 用例 | `nbmax` | `nb8` |
|---|---|---|---|---|---|
| **halo-c4-real** | **8** | **499** | kW-k25-same | 16 | 1043 |
| **halo-c4-r012-d2** | **16** | **167** | kW-ign-k25 | 16 | 1035 |
| **halo-c4-r005-d2** | **15** | **244** | kW-k17-n4k-m32k | 16 | 2048 |
| halo-c4-gp1360 | 16 | 555 | kW-k31-n8k-m12k | 16 | 1269 |
| kW-k31-n4k-m8k | 16 | 517 | kW-k25-n4k-m16k | 16 | 898 |

- `halo-c4-real` 的 `nbmax=8` 而非常数 5：`TbB = 4096/as` 是**逐格**量，该例主格 `al=704..768`（`as=768` ⇒ `TbB=5`），
  但边界格 `al=320`（`as=512` ⇒ `TbB=8`）真实存在（`used(spOK)=320:1`）⇒ 该格拿到 `nb=8`。
  `halo-c4-r012-d2` 有 `al=192` 的格（`as=256` ⇒ `TbB=16`）⇒ `nbmax=16`。**上限 4 时这两个数只能 ≤4。**
- 另 3 个 hit 例（`halo-c4-med-d2` / `halo-c4-pool-d2` / `halo-c4-hot-d2`/`skew-x31`/`kW-k31-hot`）`spok=0`
  ⇒ 全走非 `spOK` 路，本变量不参与，`nbmax=0`（`else` 分支逐字继承，A/B 逐字节相同已证）。

**门禁怎么改的**：`build/v2089_gate` 只换了包名的 wrapper；本包把探针 12→**14** 槽
（`12`=`nb>=8` 批次数、`13`=`nb` 上界，驱动取 max），并加断言：10 个指定用例 `nb8>0` + 所有 hit 例 `nbmax<=16`。

---

## 5. 预期增益与预登记判据（未发 ⇒ 全部 `[UNVERIFIED]`）

**机制**：父包每个查询一次 `GatherMask` → `PIPE_ALL` → 读回计数，V→S 停顿按**查询**付；本包按**批**付，
且 `nb` 上限 4→16、尾批不再退化成 1 ⇒ V→S 次数降到 `ceil(qn/nb)`。稀疏格（`al ≤ 256`）收益最大（`nb` 可到 16）。

- **预期**：`c4`/`c5`（CSR 臂、命中率 10~20%）Stage-5 的 V→S 次数下降 2~4× ⇒ `c4` 有可见改善；
  `c1`/`c7`（small-direct 臂，不进 CSR）**零影响**。
- **预登记判据（发炮后逐条对账）**：
  1. 必须 8/8 Pass；逐格 µs 与**同夜重交的 `v2072`** 比，不与旧台账比；
  2. **正向**：`c4` **或** `c5` 的 µs 下降 ≥ 0.5 %，且 `c3`/`c6` 不退化 > 0.2 %；
  3. **反证（出现即判负、回滚）**：`c1`/`c7` 任一格变慢 ≥ 0.2 %（说明多出的 `Duplicate(w)` 把税加到了不该加的地方），
     或 `c4`/`c5` 无变化而 `c6` 变慢 ⇒ 说明 V→S 本来就不是瓶颈（`v637-gmfloor` 的读数被过读）。
- **已知风险**：`w` 变大后单条向量 op 更长（最多 4096 lane），若真机在长 op 上有额外代价，`nb=16` 可能不如 `nb=8`；
  届时把上限改 8 只动 L4178 一行。

---

## 6. 证据文件（都在 `build/v2091_gate/`）

| 文件 | 作用 |
|---|---|
| `gate_v2091_csr.py` | 唯一门禁：[0]/[1]/[2] 三步（单元 / prefire / 34 例矩阵） |
| `_run_matrix.py` | 由门禁生成的 A/B 驱动（**可复现，勿手改**） |

**未做**：没有 `git`；没有改任何既有包或冻结文件；没有提交 cannjudge。**本包 sid：未发。**
