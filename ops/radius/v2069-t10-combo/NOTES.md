# v2069-t10-combo —— T10 提交候选：干净 T8 机身 + 三条**互不相交**的已过闸补丁

> **一句话**：从 `v2058-t8-halo2d-ycast`（T8，8/8 Pass，最干净的机身）出发，只把三块**已经各自
> 单独过闸**的函数/区段换成新版本 —— `RadiusTile4Scan`（c3）、`RadiusSmallDirect`（µs 四格）、
> CSR 区段（c4/c5）。**`RadiusUbDirect` 与 `op_host/radius.cpp` 一个字节都不动**，
> 因此 `c6` 保持 T8 的 `219.7 µs`、`cap` 保持 `20`（**不带** `v2064` 的 `cap=8`）。

- **Base（100% 逐字节）**：`ops/radius/v2058-t8-halo2d-ycast/`
  - 4-file `387,317 B`；`op_host/radius.cpp` md5 **`7183ffb1ed`**；`op_kernel/radius.cpp` md5 `a892bcc3b4`；
    `radius_tiling.h` md5 `1036a15004`；`tiling_key_radius.h` md5 `afada4ae46`
- **本包 4-file**：**`271,093 B`**（= **`264.7 KB`**，< `399,360 B` 上限，余量 **`128,267 B`** / 32.1 %），**CRLF = 0**，**`workspace = 0`**
- **本包 MD5**
  - `op_host/radius.cpp`：**`7183ffb1ed`** —— **与 base 逐字节相同**（`cap = 20`，无 `v2064` 的 `cap=8`，无 `v1770` 之后的 host 改动）
  - `op_kernel/radius.cpp`：**`3994df3c73`**（`247,530 B`，4,824 行）
  - `op_kernel/radius_tiling.h`：**`1036a15004`**（与 base 同）
  - `op_kernel/tiling_key_radius.h`：**`afada4ae46`**（与 base 同）
- **正式读数**：无（sid **未发**）。本文件任何 µs / 分数只能是 `[UNVERIFIED]`。
- **组装脚本**：`build/v2069_t10_gate/make_combo.py`（只读父包，逐段断言后拼装 + 调 `build/v2065_t9_gate/strip_comments.py` 去注释）
- **去注释前快照**：`build/v2069_t10_gate/_v2069_unstripped.cpp`（`359,728 B` / 5,838 行）

---

## 1. 三条补丁（**严格互不相交**，逐条给出源包）

| # | 源包 | 区段（本包 `op_kernel/radius.cpp` 行号） | 机制 |
|---|---|---|---|
| **P1** | `v2063-c3-fast` | `RadiusTile4Scan` **L1251–L1648**（banner L1227）+ 其**前移**的 `FPGATE_LAND` Cast shim | c3：定长 32-lane `int32` 池 + 每（查询,块）1 个 `uint32` 位掩码 + 段末 `GatherMask` 压实 + `Cast(int64 ← int32)` ⇒ **每命中 0 次 int64 标量存** |
| **P2** | `v2068-us4-fast` | `RadiusSmallDirect` **L2271–L2671** | µs 四格：压实落点 `tmpf`(oTT) → `oRAW` 上的 `rem` 个互不相交槽 `tmpB`；`rem` 条 `Duplicate / GatherMask / Adds` 分三段发射；`-1` 预填 `rem → 1`；屏障 `3*rem → 3` |
| **P3** | `v2067-c4c5-2x` | CSR 区段 **L3226–L4480**（`struct RadiusCsrUB` L3232 / `RadiusCsrPrefixVec` L3588 / `RadiusGlobalCSR` L3642–4474，到 `// ======== [CORE-END] ========` L4481 之前） | c4/c5：`v2062` S1/S2/S4 + **Stage-3 Hillis-Steele 向量前缀和** + `haloG=false`（2D Halo **显式关闭**）+ S5-B 批宽 8 的 `GatherMask` 装进段式 `hits[tq*as]` + `hi64` 落在死槽 `hrow` + `TbB<=8` |

**为什么可以这样拼**（三条各自在源包里就是「唯一变量」，且三块代码**无任何交叉引用**）：

- P1 区域内的 `RadiusTile4Scan` 不调用 `RadiusSmallDirect` / CSR 任何符号；反向也没有
  （机械核验：`RadiusGlobalCSR` 区段内 `RadiusSmallDirect` / `RadiusTile4Scan` / `RadiusGridScan` 出现 **0** 次）。
- P3 区段内 `RadiusSortBatch` / `RadiusMrg4` / `RadiusSort512` / `RadiusSortOne` 出现 **0** 次
  ⇒ **不会把 `v2061` / `v2064` 的 `Sort32` 机身回归带进来**（见 §2）。
- P1 与 base 的差异只在 `RadiusTile4Scan` 区域 + `[v809]` shim 的**位置**（v2063 把它前移到
  `RadiusTile4Scan` 之前，因为 `Cast(int64←int32)` 的实参类型不依赖模板参数 ⇒ 非依赖名查找发生在使用点）。
  合并后全文件 `#if defined(FPGATE_LAND)` 指令**恰好 1 条**（已断言）。

---

## 2. 零 T9 回归的两条硬证据

1. **`RadiusUbDirect` 100% 逐字 = `v2058-t8-halo2d-ycast`**（本包 **L2703–L3107**，405 行）。
   `make_combo.py` 用**花括号配平**抽出两边的函数体做**逐字节比较**（`assert ub == base_ub`），
   并断言体内 `Sort32` = 0、`RadiusSortBatch` = 0。
   ⇒ c6 走的就是 T8 那一版（T8 判题读数 `c6 = 219.7 µs`），**没有** `v2061` 的 `Sort32` 机型回归。
2. **`op_host/radius.cpp` md5 `7183ffb1ed` = base**（逐字节相同）。
   `v2067` 的 host 与 base 只差一行 `int32_t cap = wide_axis ? block_dim : 8;`（v2064 `cap=8`）——
   **本包不取那一行**，`cap` 保持 **`20`**。`v2067` 的 CSR 区段不依赖 host 的任何新字段
   （`grep` 核验：`RadiusCoreArgs` 字段集与 base 完全一致，host 差异只有 `cap` 这一行）。
3. **`RadiusSmallDirect` 的 T8 `1024` 槽布局**：P2 只改**压实段的落点与发射分段**，
   `cap` / 槽容量 / UB 布局 / `kpad0` 全部继承 base（`v2068` 的 NOTES 明写 `cap` 一个字节不动，
   且 `v2068` 的 host md5 也是 `7183ffb1ed` ⇒ 与 base 同一口径）。

---

## 3. 体积与规约

| 项 | 值 |
|---|---|
| `op_host/radius.cpp` | 18,571 B |
| `op_kernel/radius_tiling.h` | 1,562 B |
| `op_kernel/tiling_key_radius.h` | 3,430 B |
| `op_kernel/radius.cpp` | 247,530 B（去注释前 359,728 B，**−112,198 B**，丢 1,014 条整行 `//` 注释） |
| **合计** | **271,093 B = 264.7 KB**（上限 399,360 B） |
| CRLF | **0**（四个文件逐一断言） |
| `workspace_bytes` | **0**（`op_host` 与 base 逐字节相同 ⇒ `GetWorkspaceSizes(1)[0] = 0`） |

去注释用 `build/v2065_t9_gate/strip_comments.py`（**只丢整行 `//` 注释**，保留 `// ====` banner 与
`// ============== [v2032]` 哨兵 —— CSR 单元门与 40 线程门就切在这些 banner 上）。

---

## 4. 门禁（全部 PASS，脚本在 `build/v2069_t10_gate/`）

| 门 | 脚本 | 结果 | 日志 |
|---|---|---|---|
| 1. 发炮前体检 | `python -X utf8 -B build/_prefire_check.py ops/radius/v2069-t10-combo` | **0 err / 0 warn → PASS**；4-file `271,093 B < 399,360 B`；`CRLF = 0`；`workspace = 0` | — |
| 2. c4/c5 CSR 40 线程 | `build/v2069_t10_gate/gate_v2069_csr.py`（由 `build/v2067_gate/gate_v2067.py` 只读适配，5 处锚点） | **18/18 PASS**，`A==B` 逐字节，`ok=40/40`，`Σnq == m`，`viol=0`，`unw=0` | `build/v2069_t10_gate/_log_csr.txt` |
| 3. c3 40 线程 fp16 | `build/v2069_t10_gate/gate_v2069_c3.py`（由 `build/v2063_c3fast/gate_v2063.py` 只读适配，8 处锚点） | **26/26 PASS**，`A==B` 逐字节，`C3POOL` active，与 v2058 `52/52` dump 逐字节相同 | `build/v2069_t10_gate/_log_c3.txt` |
| 4. us4 `RadiusSmallDirect` | `build/v2069_t10_gate/gate_v2069_us4.py`（由 `build/v2068_gate/gate_v2068.py` 只读适配，1 处锚点） | **75/75 PASS**，`hit=20/20` on c1/c7/c8，逐核窗口 `20/20` | `build/v2069_t10_gate/_log_us4.txt` |
| 5. 回归核对 | `build/v2069_t10_gate/verify_t8_clean.py` | `RadiusUbDirect` == v2058（逐字节）、`Sort32`/`RadiusSortBatch` 在体内 = 0、`op_host` md5 == `7183ffb1ed` | — |

### 4.1 门 2（c4/c5 CSR）逐条读数

```
[0/3] PREFIX UNIT: 160 组（C/DD/分布/UB 预填）bad=0  -> PASS
[1/3] prefire --parent=v2058-t8-halo2d-ycast：新增/改动 330 行，0 err / 2 warn（B2 V_S(0) 编号提示），RESULT: PASS
[2/3] 18 个用例 全部  A==B: True  ok=40/40  nqsum==m  unw=0/0  viol=0  => PASS
      向量前缀和证据：id10 调用次数（每核 2 次）= 15 个 hit 用例 **pfx=80**、3 个回退用例 `pfx=0`
      排池分支执行证据：12/18 个用例里有格子真进排池路（Sort32 次数 c5-f32=4308 / c5-f16=4188 / …）
      光环证据：haloG=false ⇒ 探针 id5 在全部 c4 用例上 **0**
```
判题形状两格（`c5-d3-f16-n61k` / `c5-d3-f32-n61k`，`n=61440 m=5120 d=3 k=64`）：`ok=40/40`，`Σnq=5120/5120`，
`sort32=4188/4308`，`mrgsort=7670/7444`，`viol=0` ⇒ **新 CSR 区段在这两格上是真执行且逐字节正确的**。

### 4.2 门 3（c3）逐条读数

```
c3_fp16  v2069-t10-combo  : 26 个用例 全部 A==B:True  ok=40  nqsum==m  unw=0/0  viol=0   => PASS
  C3POOL cores=40/40 inserts>0 的用例 = 9 个（正是 8 个新增 c3 形状 + 1 个 k=8 旧例）
    c3-k8-h37-n18432  inserts=12000  →  c3-k32-fill-n20480  inserts=32736  maxpos=32
    ⇒ 池路径每核都真跑、`maxpos=32` 说明 32-lane 定长池顶满（不是"池空转"）
c3_fp16  v2058 基线      : 26 个用例 全部 A==B:True  ok=40   （C3POOL 全 0，符合基线无池）
-------- 与基线逐字节比对 --------  比对 52 个 dump，不一致 0 个
```
⇒ `k ∈ {8,16,24,32}` 的 c3 真形状上，**新机制真执行 + 输出与 T8 逐字节相同**。

### 4.3 门 4（us4 `RadiusSmallDirect`）逐条读数

```
对拍: 75/75 通过（共 75 个 (用例,bn) × 3 列 REF/B/T，三列逐字节相同）
逐核窗口: 20/20 通过          （每核 nq_max / tot8_max 都在 cap 窗口内）
执行证据（T = 本包，B = v2058）：
  c1-m75-k32-d3-f32   bn=20 → hit 20/20（B 同 20）   bn=40 → 40/40
  c7-m75-k32-d3-f16   bn=20 → hit 20/20（B 同 20）   bn=40 → 40/40
  c8-m256-k17-f16     bn=20 → hit 20/20（B 同 20）   bat=64  Σtot8=6144
  ctrl: r0-m64 / capblock-m64-k64 → hit=0（回退门逐字节正确）
```

> 本地门禁**只证语义 + 执行次数**（AGENTS §7）：本机无 NPU/CANN，桩无排序模型 ⇒
> 任何 µs / 收益一律 `[UNVERIFIED]`。所有门都跑**判题拓扑 `bn=40`**（AGENTS §9-⑳），并报逐核 `ok` 计数与 `Σnq == m`。

---

## 5. 预登记判据（发炮前写死，读数回来后逐条对照）

| 格 | 期望（相对 v2058 / T8 首炮） | 反证条件（出现即判负） |
|---|---|---|
| **c3** | `RadiusTile4Scan` 的逐命中 int64 标量存降到 0 ⇒ 期望 **≥ −8 %**（`v580` 只删 1/2 就 −8.7 %） | `c3 > 73.6 µs`（T8 同刻基线） |
| **c4** | CSR 段式装池 + 向量前缀和 + 批宽 8 ⇒ 期望 **≤ −10 %**（`v2067` 单包预登记口径） | `c4` 回落 > 3 % 或 Runtime Error |
| **c5** | 同上 | `c5` 回落 > 3 % |
| **c6** | **必须与 T8 同刻读数同档**（`RadiusUbDirect` 逐字节同 ⇒ 只允许 ±1 % 噪声） | `c6 ≥ 227 µs`（= T7 的 ADW 机型读数）或出现 `Sort32` 归档 |
| **c1/c2/c7/c8** | `RadiusSmallDirect` 三段流水 ⇒ 期望 `c1/c7/c8` **各 −0.05 ~ −0.15 µs** 级；`c2` 是最灵敏的窗口计，须与 `c1` 同向 | `c1` 或 `c7` **变慢 > 0.1 µs**（⇒ 屏障合并反而变贵） |
| 全局 | 8/8 Pass，`workspace = 0`，编译不超时 | 任一格 WA / RE |

**口径纪律**：比时间不比分数；逐格 µs 与**同夜重交的 `v2058`** 比（AGENTS §5-5/§5-11）；
不符时先查「`bn=40` 下新分支是否真执行」再下结论。

---

## 6. 已知边界（不许当证据用）

- 本机无 NPU/CANN；shim 无排序模型 ⇒ 三道门只证**语义**与**执行计数**，不证时间。
- 本地 `bn=40` 的 40 线程是**模拟拓扑**（`for bid in 0..39` 真同步），不是真机 40 AIV。
- `RadiusTile4Scan` 只在 `kk <= 32` 的结构门下才走新池路径（`k >= 64` 的 D=2 fp16 形状仍走
  `RadiusGridScan<2,true>`，输出逐字节相同）——这是 `v2063` 的设计，不是本包的退化。
- `v2067` 的 `haloG=false` 意味着 c4 的 **2D Halo 零排序**路径在本包里是**显式关闭**的；
  这是 `v2067` 已过闸的形态（`v2065`/`v2067` 判题 8/8 Pass），不是遗漏。

---

## 7. 证据文件（全部在 `build/v2069_t10_gate/`，冻结区一个字节没动）

| 文件 | 作用 |
|---|---|
| `make_combo.py` | 组装本包：三段切片拼接 + 逐段断言 + 去注释 + 写 4 文件 |
| `_v2069_unstripped.cpp` | 去注释前的合并快照（359,728 B / 5,838 行）—— 可复现本包的中间物 |
| `make_gates.py` | 从三份**冻结**门禁脚本只读生成下面三个适配版（逐锚点断言唯一命中） |
| `gate_v2069_csr.py` / `_log_csr.txt` | 门 2：c4/c5 CSR 40 线程（18/18） |
| `gate_v2069_c3.py` / `_log_c3.txt` | 门 3：c3 fp16 40 线程（26/26 + 52/52 dump 对拍） |
| `gate_v2069_us4.py` / `_log_us4.txt` | 门 4：`RadiusSmallDirect`（75/75 + 逐核窗口 20/20） |
| `verify_t8_clean.py` | 门 5：`RadiusUbDirect` 逐字节同 T8、体内 `Sort32`/`RadiusSortBatch`=0、host md5 同 T8、体积/CRLF |

复现命令（全部可重跑）：

```
python -X utf8 -B build/v2069_t10_gate/make_combo.py
python -X utf8 -B build/_prefire_check.py ops/radius/v2069-t10-combo
python -X utf8 -B build/v2069_t10_gate/make_gates.py
python -X utf8 -B build/v2069_t10_gate/verify_t8_clean.py
python -X utf8 -B build/v2069_t10_gate/gate_v2069_csr.py
python -X utf8 -B build/v2069_t10_gate/gate_v2069_c3.py
python -X utf8 -B build/v2069_t10_gate/gate_v2069_us4.py
```

> **发炮状态**：**未发**（sid 未取）。本包所有 µs / 分数 / 判题结论一律 `[UNVERIFIED]`，
> 只有 §4 的门禁读数是真的，而它们只证**语义 + 执行次数**。
