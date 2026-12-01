# v2065-t9-combo —— T9 三臂合并包（c4/c5 CSR · c6 Sort32 · µs 四格 bd8/cap2k）

> 子代理 `build-v2065-t9` 产出。**未发炮**（sid `未发`）。本包只做「三条已各自真机/门禁验证过的
> 互斥臂」的**结构合并**，不引入任何新算法。

## 0. 血统与指纹

| 文件 | 字节 | md5 | LF 行 | CRLF |
|---|---:|---|---:|---:|
| `op_kernel/radius.cpp` | 251,218 | `4df7ac6156a20bcb45c8d0f5653456b5` | 4,915 | 0 |
| `op_host/radius.cpp` | 19,509 | `46c47747a7fabb15a173d006d5c8e058` | 279 | 0 |
| `op_kernel/radius_tiling.h` | 1,562 | `1036a15004028cf2b3069319c56a7618` | 29 | 0 |
| `op_kernel/tiling_key_radius.h` | 3,430 | `afada4ae46bf3485043760dd0bd40bde` | 58 | 0 |
| **4 文件总计** | **275,719** | — | — | **0** |

- 父包：`ops/radius/v2058-t8-halo2d-ycast/`（T8 基线；kernel 363,754 B / host 18,571 B / 两 header 逐字节相同）。
- 三路来源：`v2062-csr-prefix`（CSR S1/S2/S4 + `cidP` 缓存 + Stage 3 向量前缀和）、
  `v2061-c6-sort32`（`RadiusUbDirect` 的 `Sort32/MrgSort` 排序族）、`v2064-us4-bd8-cap2k`（µs 四格 `cap 20→8` + 入口 cap2k）。

## 1. 唯一变量（三臂，逐条给出文件与行号）

### 1.1 c4/c5 —— CSR 臂（来自 v2062，但**关闭 2D Halo**）

- `RadiusGlobalCSR` / `RadiusCsr*` 系列整体逐字取 `v2062-csr-prefix/op_kernel/radius.cpp`：
  v2060 的 S1 采样 bbox + S2/S4 向量 `Gather` + `cidP` 缓存，v2062 的 Stage 3 `RadiusCsrPrefixVec`
  （`Gather` 走 1/2/4 步、向量直写走 ≥8 步，float32 精确整数）。
- **唯一偏离 v2062 的一行**（本包 L3769）：

  ```cpp
  bool haloG = false;   // [v2065 T9] 关闭 2D Halo（9n scatter 税）
  ```

  原 v2062 为 `bool haloG = (DD == 2) && (9ull * (uint64_t)n <= 16777216ull);`。
  关闭后 `pSE = pStep`、`oTot` 不加 2×`htB`、`useHalo = false`、`cidBase = 0`。
- **理由（判题读数，不是我推的）**：T8 判题 `c4 = 452.907 µs` vs T7 `c4 = 445.159 µs`（**+7.7 µs**）
  ⇒ 9n 的 GM scatter 税**大于**它省下的 192-lane `Sort32`。关掉后 c4/c5 保留 S1/S2/S4 向量化 +
  `cidP` 缓存 + Stage 3 前缀表**全部收益**，只去掉 scatter 成本。
- 该臂对 c4/c5 生效（`USE_CSR` 要求 `k % 8 == 0`，且 `b.gmCSR` 由 host 置位）。

### 1.2 c6 —— 排序族臂（来自 v2061）

- 新增 `RadiusMrg4` / `RadiusSort512` / `RadiusSortOne` / `RadiusSortBatch`（本包 L2674–2745 附近），
  `RadiusUbDirect` 内两处批量块改为 `if (sortOK != 0)` 走排序族 + 自标定 fail-closed。
- UB 增量零：`uEndT = 185,856 <= 192,512`（scratch 复用 `uIXC` 死槽：`uSD = uIXC + 128`、
  `uL1 = +4096`、`uMD = +4096`、`uNJ = +2048`、`uO8 = +256`）。
- 路由条件：`RadiusRunRange` 里 `if constexpr (!SMALL_US && !USE_CSR)` 才实例化 `RadiusUbDirect`；
  c6 判题 `n < 8192` 且 `m % 8 == 0`、`k % 8 != 0`。**风险**：若判题 c6 的 `m*k < 65536`（`wide_axis=false`），
  c6 仍走 `RadiusSmallDirect`，本臂**机制不触发**（届时结论应写"未触发"，不是"无收益"）。

### 1.3 µs 四格 —— `cap 20→8` + 入口 cap2k（来自 v2064）

- `op_host/radius.cpp` L209：`int32_t cap = wide_axis ? block_dim : 8;`（原 `20`）。
- kernel：`RadiusSmallDirect` 入口闸 `nq > 64 || tot8 > 2048`、UB 布局 `oO0I/oO1I` 各 4096→8192、
  `oO0/oO1` 16,384 B（2048 int64）、`oMKP` 128→256、`oPK32` 4096→8192、`uEnd 166,016→186,624`、
  `cS/qv` 2048 float 落 `oRAW`、`maxNq*kpad0 > 2048LL` 与 `(nq <= 64 && nq*fk <= 2048)` 两道闸、
  以及 `radius()` 入口 `1024→2048` / `nq <= 64` 的 fast-path 判定。
- 对 c1/c2/c7/c8 生效（`blockDim` 由 20 钳到 8 ⇒ 每核工作量上升、启动税下降）。

## 2. 合并方法与可复现性

- `build/v2065_t9_gate/merge3.py`：基于 `difflib` 的**行级三方合并**，把 A 相对 base 的 hunk
  只施加到 base→B 的**同一等值块**内，落不进就报冲突（绝不错位）。
- 结果：`v2061→v2062` 施加 **9 个 hunk**、`v2064` 再施加 **19 个 hunk**，**零冲突**；三臂改动在
  base 坐标里两两不相交（v2064 在 L2676–2822/L2995/L3182/L5740/L5752；v2061 在 L3285–3666/L3710/L3752；
  v2060/v2062 在 L4375+）。
- host 侧逐行 diff 证明 `v2058→v2064` 只有 `cap` 一行 + 注释块，本包直接取 v2064 的 host。

## 3. 体积：**只删整行 `//` 注释**（`build/v2065_t9_gate/strip_comments.py`）

- 规则：只删 `line.lstrip().startswith("//")` 的**整行注释**；含代码的尾注释、`#` 指令、字符串、
  续行 `\`、raw string 一概不动。**保留全部 `// ====` 横幅注释**与 `[v2032] 格首排池` 标记
  （本地 40 线程门禁靠这些注释切片内核 `[CORE]` 段，删了门禁就编不到被测代码）。
- 实测：384,779 B → **251,218 B**（删 1,195 行、−133,561 B）；CRLF 恒 0。
- **语义等价论证**：被删行全部以 `//` 开头且整行无代码 ⇒ 删后 token 流不变（这是 C++ 注释的定义），
  `strip_comments.py` 末尾还断言"每条被删行确实以 `//` 开头"。
- 预算：4 文件 **275,719 B < 385,000 B 目标 < 399,360 B 硬上限**（390 KiB）。

## 4. 门禁结果（全部本机跑，`[UNVERIFIED]` 仅指性能）

| 门 | 结果 | 日志 |
|---|---|---|
| `build/_prefire_check.py ops/radius/v2065-t9-combo` | **0 err / 0 warn，RESULT: PASS** | 见 §4.1 |
| v2062 CSR 臂（`_gate_v2062_t9.py`） | **18/18 40 线程 PASS**；`RadiusCsrPrefixVec` 单元 **160/160 bad=0** | `build/v2065_t9_gate/log_v2062.txt` |
| v2061 c6 臂（`_gate_v2061_t9.py`） | **25/25 PASS**（G == B == B0 逐字节同 + 排序桩零违规 + 快路计数非零） | `build/v2065_t9_gate/log_v2061.txt` |
| v2064 us4 臂（`_gate_v2064_t9.py`） | **91/91 对拍 + 36/36 逐核窗口 PASS**（bn=8/20/40、`entryFull=true`、`alignas(64)` out） | `build/v2065_t9_gate/log_v2064.txt` |

关键证据（逐条可复查）：

- **CSR 真跑**：18 个用例全部 `A==B`（`RADIUS_HAVE_VEC` 开/关两列逐字节相同）、`ok=40/40`、`Σnq==m`、
  `unw=0`、`viol=0`；探针 id10（`RadiusCsrPrefixVec` 每核 2 次：点表 + 查询表）在全部 CSR 用例上 = **80**
  （= 40 核 × 2），在 4 条非 CSR 回退用例上 = **0**。
- **Halo 关闭真跑**：探针 id5（`useHalo2D` 命中格数）在 5 条 halo 用例上全 = **0**，与 `haloG=false` 一致。
- **c6 排序族真跑**：25/25 用例 `G == B == B0` 逐字节相同；`sort32/mrgsort` 计数非零且 `viol=0`；
  负例（`neg-k8/k16/k32/k33`、`neg-n16384`、`neg-r0`）全部 0 命中，fail-closed 成立。
- **us4 入门路真跑（bn=8）**：`T.hit == 8`（8 个核全部进 `RadiusSmallDirect`，门禁断言 `hit != bn` 即失败），
  同一批用例 B 列（v2058，cap=20）`hit == 0` ⇒ `cap 20→8` 的机制确实被触发；`uEnd = 186,624 B <= 192,512 B`。


### 4.1 prefire

```
[OK] v2065-t9-combo  (0 err / 0 warn)
RESULT: PASS
```

`--parent=ops/radius/v2058-t8-halo2d-ycast` 差分模式下另有 4 条 **WARN**（新增 `SetFlag<HardEvent::V_S>(0)`
/ `WaitFlag` 各两处，逐字来自 v2061 排序族，父包无此编号）——**不阻断**，`RESULT: PASS（可发）`。

### 4.2 halo 关闭后的门禁口径调整（只改**门禁副本**，不动冻结脚本）

- v2062 门禁原断言"探针 id5 光环命中 > 0"（T8 时代）。本包 `haloG=false` ⇒ 改为断言
  **id5 五个用例读数为 0**；其余断言（A/B 逐字节、ok=40、`Σnq==m`、`unw=0`、`viol=0`）一条不减。
- 三个适配副本由 `build/v2065_t9_gate/make_gates.py` 从冻结脚本**只读生成**（`PKG`/输出目录/父包替换 +
  上述 halo 断言替换），冻结脚本一字节未改。

## 5. 红线自检

- 4 文件、CRLF=0、`workspace[0] = 0`（host L~155）、无 `PRINTF/getenv`。
- 禁构造式全 0：`(float)(<unsigned>)` **0**、`Muls<int32>` **0**、`RoundMode::CAST_FLOOR` **0**、
  `Select(` **0**、`Duplicate<int64_t>` **0**。
- 未改任何既有包、冻结目录、`build/` 既有脚本；未跑任何 `git add/commit/push/reset`。

## 6. 预期与预登记判据（`[UNVERIFIED]`）

- c4/c5：关 Halo 后相对 T8 应 **−7~10 µs（c4）**；相对 T7 至少不倒退，且保留 Stage 3 前缀收益。
- c6：排序族替换 `Sort32` 级联，预期 c6 **−3~8 µs**（v2061 本机机制已证，真机未测）。
- c1/c2/c7/c8：`cap 20→8` 降低启动税，预期 **−0.3~0.8 µs**（c2 噪声 ±0.18 ⇒ 需 ≥0.4 µs 才可信）。
- **预登记反证条件**：若 c4 `> 452.907`、或 c6 无变化（先查 `m*k >= 65536` 是否成立 → 机制未触发）、
  或 c1/c7/c8 任一 **> +0.1 µs**，则本合并按"某臂税 > 收益"处理，回退到对应单臂包。

## 7. 回滚

- 任一臂退化 ⇒ 从本文 §0 指纹表取对应来源包重建（三臂来源互不依赖）：
  c4/c5 → `v2062-csr-prefix`（再把 `haloG` 置 false）；c6 → `v2061-c6-sort32`；
  µs 四格 → `v2064-us4-bd8-cap2k`。
