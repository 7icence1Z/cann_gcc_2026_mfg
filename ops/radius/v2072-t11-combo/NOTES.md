# v2072-t11-combo —— T11 组合包：`v2071` 基座 + **Stage 5 按查询数均衡分区**

> 状态：**4 道门禁全 PASS，未发（sid = 未发）**。本包只有一处改动，已逐字节证明其余全部继承 v2071。
> 目标提交窗口 `08:36:50 +08:00`；本包在窗口后完成装配与门禁。

---

## 1. 血统（md5 前 12 位）

| 文件 | 来源 | md5 | 字节 |
|---|---|---|---|
| `op_host/radius.cpp` | **= `v2071-c6-c3-base` 逐字节**（= `v2066-c6-2dgrid`，含 c6 `csr_shaped` 分派） | `44e286f74326` | 19 091 |
| `op_kernel/radius_tiling.h` | **= `v2071` 逐字节**（= `v2058`） | `1036a1500402` | 1 562 |
| `op_kernel/tiling_key_radius.h` | **= `v2071` 逐字节**（= `v2058`） | `afada4ae46bf` | 3 430 |
| `op_kernel/radius.cpp` | `v2071` + 唯一改动（见 §2） | `1337561687c5` | 251 421 |

- **4 文件合计 275 504 B < 399 360 B**（余量 123 856 B；< 300 KB）；`CRLF = 0`；`workspace = 0`（host 未动）。
- 基座 `v2071-c6-c3-base` 本身是 4 门 PASS 的清白基座：clean `v2058` `RadiusSmallDirect` + clean `v2058`
  `RadiusUbDirect` + 已判题 T10 `v2063-c3-fast` + `v2066-c6-2dgrid` kW 模式 + `v2062` S1/S2/S4/Stage3 + `haloG=false`。
- 唯一改动的**语义来源**：`ops/radius/v2070-csr-part/` 的 `RadiusGlobalCSR` Stage 5（加权等查询数 40 核分区）。

---

## 2. 唯一变量（具体到行）

**文件**：`op_kernel/radius.cpp` · 函数 `RadiusGlobalCSR<DD, FP16>` · **阶段 5**（`// ===== 阶段 5` 之后）。

| 位置（v2072 行号） | 父包 v2071 | 本包 v2072 |
|---|---|---|
| L4040–4061 分区 | `const int32_t cB = S*bid/40, cE = S*(bid+1)/40;`（**按格号**均分） | `Q0i = m*bid/bn`、`Q1i = m*(bid+1)/bn`（**按查询数**均分）+ 在 `qOff[0..S]` 上两次二分求覆盖区间 `[cB, cE)` |
| L4074–4085 内层头 | `qn = qOff[c+1]-qOff[c]; if (qn<=0) continue;` | `cLo/cHi = qOff[c]/qOff[c+1]`；`qLo = max(cLo,Q0i)`、`qHi = min(cHi,Q1i)`、`qn = qHi-qLo` |
| L4166 / L4351 / L4390 / L4435（**4 处**） | `qbase = qOff[c] + qp` | `qbase = qLo + qp` |

**覆盖 4 个内层分支，含 `kW` 两条路径**（这正是任务点名的雷区，已逐条核过）：

| 分支 | 行号 | `kW==true` | `kW==false` |
|---|---|---|---|
| ① 排池路 `spOK`（`RadiusCsrGatherTab` / qsArm 96-lane 排序） | L4166 | `DataCopyPad(gST[…], row32…)`，`rst*4` 字节 | `Cast(row64←row32)` + `DataCopyPad(gO1[…], row64…)` |
| ② 光环路 `useHalo`（`haloG=false` ⇒ 本包实际不走，仍保持等价） | L4351 | 同上 | 同上 |
| ③ 非光环标量扫（`al64 > pcap` 超密格） | L4390 | 同上 | 同上 |
| ④ `real == 0` 整段 `-1` 落盘 | L4435 | 同上 | 同上 |

`qn` 在四个分支里都被用作循环上界（`for (qp = 0; qp < qn; qp += qblk)`）与 `qm = min(qn-qp, qblk)`，
因此 `qLo`（起点）+ `qn`（长度）**对 `kW` 两种写回完全同构**——`kW` 只决定「写 `gST` 还是 `gO1`、`rst` 还是 `kk`」，
不参与查询分区，故不存在「改了 `kW=false` 忘了 `kW=true`」的可能。Stage 5 里已无 `qOff[c]` 作为基址的读（`verify` G 组：0 处）。

**Stage 6 一行未动**（任务要求核对项）：它本来就是 `qi ∈ [m*bid/bn, m*(bid+1)/bn)` 的等查询数分区，
与 Stage 5 的分区方式**完全独立**；本包没碰它，`nqsum == m` 全 34 例成立可证。

**为什么这样一个格会被两个核处理却仍然正确**（v2070 已证、本次 34 例复证）：
装池（`gSX/gSY/gSZ/gSJ` → UB）是**只读**，重复读无害；写回用的是 `u.qif` 里的**全局查询号 `qi`**
（`gO1[qi*kk]` / `gST[qi*rst]` / `pCN[qi]`），而 40 核的 `[Q1i,Q0i)` 严格互不相交 ⇒ 行与 cnt 槽零冲突。
零额外 `SyncAll`、零 GM 工作区、零 UB 增量（只在 UB 内多 2 次二分 ≈ 2×log2(S) 次标量读 + 每格 2 条标量读）。

**为什么这不是已封方向**：已封的是「按格号/块号均分」的静态分区（偏斜点云上结构性失衡）。本改动是
**按查询数（排序位置）加权**的等量分区，属 AGENTS §0.2 里仍开着的「空间侧重排/分区」一族，
不涉及块级 AABB 预筛、一维 F2 桶、标量 qgrid 三种已闭实现，也不改候选生成顺序（不碰 first-K 契约）。

**没有带回来的东西**（逐条已核）：`v2070` 的 `RadiusCsrUB::pcap` 由 512→256 的 L1 批步长改动 **未取**；
`v2070` 的 `RADIUS_PROBE` 读数代码只在 `#ifdef` 内新增 1 行探针（真机包不编译，见 §5）；
`op_host` / 两个 tiling 头 **0 字节改动**。

---

## 3. 门禁 1：`_prefire_check`（PASS）

```
python -X utf8 -B build/_prefire_check.py ops/radius/v2072-t11-combo
[WARN] v2072-t11-combo  (0 err / 0 warn)   ← 无 --parent，只体检
RESULT: PASS
```
差分模式（`--parent=ops/radius/v2071-c6-c3-base`，见门禁 2 的 step 1）同样 **0 err**：
新增行里没有 `DMA blockLen`、没有非 32 B 对齐的 UB 基址、没有 `x/8` 位图步长、没有新增 flag 编号。

## 4. 门禁 2：**34 例 40 线程真同步 CSR + kW + 偏斜矩阵**（PASS）

`build/v2072_gate/gate_v2072_csr.py`（以模块方式**只读复用**冻结的 `build/v2071_gate/gate_v2071_csr.py`：
30 例 + 全部断言原样继承；再加 `build/v2070_gate/_run_matrix.py` 的 4 个极端偏斜/单格支配例）。

```
================ [2/3] 34-case 40-thread A/B matrix (v2072-t11-combo) ================
...
RESULT: PASS   (34 个用例：40 线程真同步 A/B 逐字节相同 + 全 ok + 光环关闭(T9) + cid 缓存双向 + 向量前缀和 40/40)
GATE PASSED ON v2072-t11-combo!
```

判据逐条兑现：

| 判据 | 读数 |
|---|---|
| **34/34 PASS** | 全 34 例 `A==B: True`、`ok=40/40`、`nqsum=m`、`unw=0/0`、`viol=0` |
| `kW` 8 例 `pfx=80`（40 核 × 2 次 `RadiusCsrPrefixVec` ⇒ 真进 CSR） | `kW-k31-n4k-m8k=80 … kW-k31-n8k-m12k=80` 共 8 例 |
| fail-closed **7 例** `ok=0/40` | `r0-allminus`、`degenerate-bigr`、`k2048-d3-degrade`、`kW-k31-dense-r2`、`kW-k7-nofit`、`kW-k9-nofit`、`kW-k25-nofit`（pfx 全 0） |
| **AFTER max_q == ceil(m/40)** | 27 个 hit 例全成立：`halo-c4-real=557`(=⌈22272/40⌉)、`c5-d3-*=128`(=⌈5120/40⌉)、`qcell-dom-d3=128`、`skew-x31=154`、`qcell-dom-d2=205`、`qbimodal-d2=205`、`kW-k17-n4k-m32k=820`、`nofit-cid-d2=26` … |
| 探针证据（新增，仅门禁用） | id=11 在 `#ifdef RADIUS_PROBE` 内把「本核 Stage-5 实处理查询数」**按值累加**，驱动取 40 线程 **max** |

> ⚠️ AGENTS §9 ⑳ 要求：`bn=40` 必跑 + 报**每核 `ok=0/1` 计数 + `Σnq == m`**。本门禁的 harness 恒为
> 40 线程 = 40 核、逐例打印 `ok=40/40` 与 `nqsum=m/m`（上表），并额外给出 Stage-5 的逐核均衡读数。
> 另：`v2072` 的分区改成 `m*bid/a.bn`，而 `RadiusGlobalCSR` 入场门是 `if (a.seg || a.bn != 40) return false;`
> ⇒ `bn` 在此恒为 40，与 v2070 硬编码 `/40` 完全等价（本包用 `a.bn`，与 Stage 6 同源，更不易漂）。

## 5. 门禁 3：**26 例 40 线程 c3 fp16**（PASS）

`build/v2072_gate/gate_v2072_c3.py`（只读复用 `build/v2071_gate/gate_v2071_c3.py` 的用例表 / `h16` 松弛 / `C3POOL` 打印）。

```
RESULT: PASS   (26 个用例：40 线程真同步 A/B 逐字节相同 + 全覆盖 + fp16 机制每核计数)
  fp16 臂真执行证据：9 个用例达到 40/40 核（g_h16_cmp > 0 每核都有）
-------- 与基线 v2058-t8-halo2d-ycast 逐字节比对 --------
  比对 52 个 dump，不一致 0 个
RESULT: PASS  （v2072 A列==B列 逐字节 + 40/40 核 + 与 v2058 逐字节相同）
```
- **26/26 PASS**，`ok=40`、`nqsum=1024/1024`（或对应 m）逐例成立。
- `C3POOL`（`v2063` 池插桩）在 **9 个用例**上活跃（`C3POOL cores=40/40` 恰 9 行、`g_h16_cmp > 0` 恰 9 例，机械点名）：
  `judge-c3-f16-k8`、`c3-k8-h37-n18432`、`c3-k16-h58-n18432`、`c3-k24-fill-n20480`、
  `c3-k32-fill-n20480`、`c3-k32-dense-n18432`、`c3-lat-k16-r200`、`c3-lat-k32-r199`、`c3-lat-k8-r0126`。
- 与 `v2058` **52 个 dump 逐字节相同**。

## 6. 门禁 4：**清白性核对**（PASS）

`build/v2072_gate/verify_v2072_clean.py`（只读复用 `build/v2071_gate/verify_v2071_clean.py`，被测包改 `v2072-t11-combo`）。

```
ok  RadiusSmallDirect 与 v2058 逐字节相同（去注释口径）  379 行 / 18803 B 两边一致
ok  RadiusSmallDirect 体内 tmpB = 0、GatherMask = 9（= v2058）
ok  RadiusUbDirect     与 v2058 逐字节相同（去注释口径）  391 行 / 19885 B
ok  RadiusUbDirect     体内 Sort32 / RadiusSortBatch / RadiusSort512 / RadiusMrg4 各 0 次
ok  host 保留 `int32_t cap = wide_axis ? block_dim : 20;`（cap = 20）
ok  host 含 c6 csr_shaped 分支（fp32 ∧ d==2 ∧ n<=8192 ∧ 9<=k<=31），`cap = 8`/`bd8`/`BD8` 各 0 次
ok  haloG 被强制 `false`（恰 1 处，无 `(DD == 2)` 表达式）
ok  kW 机制四件（kW 门 / rst / stOff / gST）全在
ok  4-file 合计 275504 B < 399360 B；CRLF 0
G. v2072 独占：旧的 `qOff[c] + qp` 基址 0 处；`qbase = qLo + qp` 恰 4 次；`u.qOff.GetValue` 共 4 处
RESULT: PASS  （A–F 全绿 + G 均衡分区形态正确）
```

---

## 7. 预期增益与**预登记判据**（未发 ⇒ 全部 `[UNVERIFIED]`）

**机制**：父包 Stage 5 按**格号**均分 ⇒ 查询在格间分布极不均（单格支配/双簇/31-32 偏斜）时，
一个核吃掉绝大部分查询、其余 39 核几乎空转，Stage 5 成为尾巴。改成按**查询数**均分后，
每核 Stage-5 工作量被钳到 `⌈m/40⌉`（门禁 2 已用探针实测确认「max_q = ⌈m/40⌉」）。

- **预期**：`[UNVERIFIED]` 偏斜形状（判题 c4/c5 的密度 10~20%，格间分布并不均匀）Stage 5 尾延迟下降，
  `c4`/`c5` 的 µs 可能小幅改善；均匀形状（c1/c7）应**中性**（分区只多 2 次 UB 二分 ≈ 几十 cycle/核）。
- **预登记判据（发炮后逐条对账）**：
  1. **必须 8/8 Pass**，且逐格 µs 与**同夜基线**（同窗口重交的 `v2071`）逐格比，不许与旧台账比；
  2. **正向**：`c4` 或 `c5` 任一格 µs 下降 **≥ 0.5 %**，且 `c1`/`c7` 不退化 > 0.2 %；
  3. **反证（出现即判负、回滚）**：`c1`/`c7`（查询分布近均匀）任一格 **变慢 ≥ 0.5 %**，
     或 `c4`/`c5` 无变化而 `c3`/`c6` 变慢 ⇒ 说明「二分 + 每格 2 条标量读」的固定价超过了尾延迟收益；
  4. 因判题数据稀疏（命中率 10~20%），**本改动在稀疏档可能近中性** —— 这是已知风险，
     故判据 2 要求 ≥0.5 %，不接受「噪声内算赢」。
- **风险与已核事实**：`t0(B)`/`prep` 不变（host 未动、核数不变）；`workspace` 仍 0；UB 布局未变
  （12 条 `static_assert` 在门禁 2 step 0 复核通过）⇒ 不存在「加代码税」式的全局位移。

## 8. 我这一炮的证据文件（都在 `build/v2072_gate/`）

| 文件 | 作用 |
|---|---|
| `make_pkg.py` | 装配本包（copy `v2071` + 唯一改动；`newline='\n'`，末尾打印 4 文件字节 / CRLF / md5） |
| `gate_v2072_csr.py` | 门禁 2（34 例，含 4 个 v2070 偏斜例 + `AFTER max_q` 断言） |
| `gate_v2072_c3.py` | 门禁 3（26 例，与 `v2058` 逐字节） |
| `verify_v2072_clean.py` | 门禁 4（A–F 继承 + G 本包形态） |
| `_run_matrix.py` / `_run_v2072.py` | 门禁生成的驱动（**可复现**，勿手改） |

**未做**：没有 `git add/commit/push/reset`；没有改任何既有包或冻结文件；没有提交 cannjudge。
**本包的 sid：未发。**
