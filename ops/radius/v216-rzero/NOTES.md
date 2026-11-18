# v216-rzero —— v115 的窗 + **host 侧 `r2` 下溢保护**（单变量）

## 1. 唯一变量

**只有 `op_host/radius.cpp` 的一行**（原 68 行）。kernel 一个字节没动
（`op_kernel/radius.cpp` md5 = `3d62a5844b0e1975d031aa4f318650dd`，与 v115 逐字节相同），
`op_kernel/radius_tiling.h`、`op_kernel/tiling_key_radius.h` 也都没动。

改前（v115，host 第 68 行）：

```cpp
        tiling->r2 = (r > 0.0f) ? (r * r) : 0.0f;
```

改后：

```cpp
        double r2d = static_cast<double>(r) * static_cast<double>(r);
        float r2f = (r > 0.0f) ? static_cast<float>(r2d) : 0.0f;
        if (r > 0.0f && !(r2f > 0.0f)) { r2f = 1.401298464e-45f; }
        tiling->r2 = r2f;
```

（包内保留 `[v01-fix2]` 那段关于 `r > 0` 判据的注释，上面再加了 8 行 `[v216-rzero]` 说明；去掉注释后净增 3 行。）

可粘贴的 `git diff` hunk 原文（以及"搬到 `v198`/`v195`/`v192` 等别的底座"的用法）在
[`build/check_rzero/PATCH_RZERO.md`](../../../build/check_rzero/PATCH_RZERO.md) —— **故意放在包外**：
`pre_submit.py` 的 S1 `pack_gate --strict-warn` 只容忍包内多一个 `NOTES.md`，多放一个 `.md` 会让 S1 直接 FAIL。

## 2. 为什么这是真缺陷，而且不是数值精度问题

题面判据是 `d2 <= r*r`（`data/STATEMENT_MAP.md` 的 `#11`，**别再引用旧的 `L242–L311` 行号**），
并且明确只在 **`r == 0`** 时要求该查询整段 `(-1,-1)`。而：

- `d2` 是 fp32，其**最小非零值**就是 `denorm_min = 1.401298464e-45f`；
- 完全重合点 `d2 == 0`，在 `0 < r` 的任何情况下都满足 `d2 <= r*r`；
- 但 host 的 `r * r` 也是 fp32：`0 < r < 2.586e-23` 时乘积**下溢成 `0.0f`**；
- kernel 的 `if (r2 > 0.0f)`（`op_kernel/radius.cpp:124`，**这行不许动**）于是把整段扫描跳过
  ⇒ 巧合点也拿不到，输出 `(-1,-1)` —— 与题面冲突。

最小反例（`build/genaudit/cases/D_r_tiny_dup.txt` 的同构）：`x=[(0,0),(1,0)]`、`y=[(0,0)]`、`r=1e-30`、`K=1`、`D=2`
⇒ v115 给 `(-1,-1)`，题面字面给 `(0,0)`，差 **2 元素**。这是本地 8 模型网格里**唯一"所有模型都对不上"的失败类**。

修法只动 host 一行：**让 `r > 0 ⇒ r2 > 0` 恒成立**。取 `denorm_min` 而不是"某个很小的数"的理由：
fp32 里不存在 `0 < d2 < denorm_min`，所以 `d2 <= denorm_min` **恰好等价于** `d2 == 0`
⇒ 在"只有重合点该命中"的场景里，两边逐元素相同，不会把远处点吸进来。
`r <= 0`（含负数、NaN）时 `r2` 仍严格是 `0` ⇒ `r == 0` 依旧整段 `(-1,-1)`，与改前**逐位相同**。

`r2` 先用 `double` 算：`float × float` 的**精确积**一定可被 `double` 精确表示，再单次舍入回 `float`
⇒ `r >= 2^-75` 时与旧的 `float` 乘法**逐位相同**（没有引入 double 双舍入误差）。

### 残留近似（诚实登记）

若某点的 `d2` 恰好落在 `(真 r², denorm_min]`（即 `d2` 自己也是个下溢区的次正规数、且 `r` 极小），
本包会把它判成命中，而实数语义是"不命中"。这需要 `r <= 2^-75` **且** `d2 ∈ [1.4e-45, 1.4e-45]`
这种 fp32 表示极限内的构造，题面没有覆盖，也不在 8 个判题用例的量级上；要彻底消掉只能把 `d2` 也升精度
——那就得动 kernel，违反本炮"单变量"约束，故不做。

## 3. 三条验证（全部本地可复现，命令与结果如下）

> 环境：Windows + `g++ 15.2.0`（mingw-w64），`python 3.13`，工作目录 = 仓库根。

### V1 零回归 —— `tools/radius_hostsim.py` 519 条逐元素

```
python tools/radius_hostsim.py --all --kernel ops/radius/v216-rzero/op_kernel/radius.cpp
python tools/radius_hostsim.py --all --kernel ops/radius/v115-suffixlocal/op_kernel/radius.cpp
```

| 包 | 汇总 | 退出码 |
|---|---|---|
| v216-rzero | `519 用例, 64 处不一致` | 1 |
| v115-suffixlocal | `519 用例, 64 处不一致` | 1 |

两次输出（去掉命令行里 kernel 路径那一行后）**逐字节相同** ⇒ **差 0/519**。
`64/519` 是 v115 本来就有的参考分歧（全部集中在 `[multi]` 批窗/剔除歧义上），本包既没加剧也没减少。

⚠️ **必须说清的口径**：`radius_hostsim.py` 只抽 kernel 的 `[CORE-BEGIN]..[CORE-END]`，
host 的 `r2` 是它自己在驱动里硬写的一行（`:337`）⇒ **它结构上就看不见本炮的改动**，
所以"0/519"是**构造性**结论，不是"跑出来才知道"。真正承重的是下面两条独立证据：

1. 本地 519 条用例喂的 `r` 只有 `{0, 0.05, 0.5, 0.7, 1.0, 1.5, 3.0, 10.0, 1e30}`（`--all` 的 case 构造在
   `radius_hostsim.py` 的 `main` 里），**最小正数 `0.05` ≫ 2.586e-23** ⇒ 守卫在这 519 条上恒不触发。
   也就是说：**本地根本没有 `r < 2.6e-23` 的用例**，这既是"零回归"的原因，也是"以前的本地全绿看不见这个 bug"的原因。
2. `build/check_rzero/v1_r2_sweep.py`：正 fp32 的 `exp 0..127` **穷举** 1,073,741,824 个值 + 抽样 1.0e8 个，
   比对旧式 `(r>0)? r*r : 0` 与新式，结论：
   差异集合**恰好** = `{0 < r <= 2^-75}` = **436,207,616** 个 fp32 值，**全部**满足 `old == 0`，
   `max(r) = 2^-75 = 2.6469779601696886e-23`；不变式（`r>0 ⇒ r2>0`、`r<=0 ⇒ r2==0`）违例 **0** 个。
   ⇒ 只要 `r` 不在下溢带里，`r2` **逐位不变**。

### V2 修复生效 —— 真编译入口 + host 原文注入，4 组最小用例

被 `tools/` 和 `build/covermatrix/run_matrix.py` 的"host `r2` 硬写"挡住，所以用了
`build/check_rzero/v2_harness.py`：kernel 仍取源文件 `[CORE-BEGIN]..[CORE-END]` 原文，
**host 侧那几行是从包内 `op_host/radius.cpp` 原文抽出来**（断言逐字节存在，只把 `tiling->r2 = X;` 改成 `return X;`），
再塞进 `radius_hostsim.py` 的 IO 驱动（只替换 `a.r2 = ...` 那一行为 `a.r2 = host_r2(c.r);`），`g++ -DRADIUS_IOMODE` 编译。

```
python build/check_rzero/v2_gen_cases.py     # 生成用例（7 行格式，与 build/genaudit/cases 同一份）
python build/check_rzero/v2_harness.py       # 两个包各编一个 exe，逐用例跑 bn=1 / bn=3
python build/check_rzero/v2_ref.py           # numpy 字面参考（r*r 用 double）+ RESULTS.md
```

| 用例 | `r` | v115 产物 | v216 产物 | 题面字面 | 差 |
|---|---|---|---|---|---|
| `R1a_r1e-30_dup_nondup` | 1e-30 | `[-1,-1,-1,-1]` | `[0,-1,0,-1]` | `[0,-1,0,-1]` | 2 元素 **修好了** |
| `R1b_r1e-30_nodup` | 1e-30 | `[-1,-1,-1,-1]` | `[-1,-1,-1,-1]` | `[-1,-1,-1,-1]` | 0（不误吸远处点） |
| `R2a_r1e-38_dup_nondup` | 1e-38 | `[-1,-1,-1,-1]` | `[0,-1,0,-1]` | `[0,-1,0,-1]` | 2 元素 **修好了** |
| `R2b_r1e-38_nodup` | 1e-38 | `[-1,-1,-1,-1]` | `[-1,-1,-1,-1]` | `[-1,-1,-1,-1]` | 0 |
| `R3a_r0_dup_nondup` | 0 | `[-1,-1,-1,-1]` | `[-1,-1,-1,-1]` | `[-1,-1,-1,-1]` | 0（`r=0` 语义不变） |
| `R3b_r0_nodup` | 0 | `[-1,-1,-1,-1]` | `[-1,-1,-1,-1]` | `[-1,-1,-1,-1]` | 0 |
| `R4a_r1e-3_dup_scaled` | 1e-3 | `[0,0,0,-1,0,1,3,-1]` | `[0,0,0,-1,0,1,3,-1]` | 同左 | 0（与 v115 **逐位相同**） |

- `r=1e-30` / `1e-38` 有重合点 ⇒ **必须命中**：v216 命中，v115 整段 `(-1,-1)` ✓（bug 复现 + 修好）
- `r=0` ⇒ **必须整段 `(-1,-1)`**：两包都 ✓
- `r=1e-3` ⇒ **必须与 v115 逐位相同**：✓
- 每组都同时放了**不重合点**：`R1b/R2b` 证明补了守卫也不会把 `d=1`、`d=2` 的点吸进来 ✓
- 两把尺子（`v2_ref.py` 的 numpy 字面参考 / `radius_hostsim.py` 的 `ref_run`）与 v216 产物 **7/7 用例全等**；
  v115 只在 `R1a`、`R2a` 上不等（= 被修的 bug 本身）
- `bn=1` 与 `bn=3` 结果相同（单批核数不影响判据）

### V3 语义格不动 —— `tools/pre_submit.py`

```
python tools/pre_submit.py ops/radius/v216-rzero --base ops/radius/v115-suffixlocal
```

```
== 提交前门禁: ops/radius/v216-rzero (contract 语义, 驱动 tools/radius_hostsim.py) ==
  OK   [S1] pack_gate PASS（--strict-warn）
  OK   [S2] 8 文件齐备，合计 24271 B
  OK   [S3] 相对 v115-suffixlocal 变化 2 个文件: .../NOTES.md", op_host/radius.cpp"
  OK   [S6] 实现语义 = suffix-attrlocal-global-scan
  OK   [S4] 本地字面参考分歧 64/519 项，但 kernel 已逐元素精确等于语义格 suffix-attrlocal-global-scan ⇒ 分歧源自参考内置的题面字面窗假设，不阻断；语义证据以 S6 为准
RESULT: PASS 可以提交
```

- **S6 = `suffix-attrlocal-global-scan`**（与 v115 同一格 ⇒ 语义格没被这次改动碰）
- **S4 = 64/519**（与 v115 同数 ⇒ 没有新增/减少分歧）
- S3 = 2 个文件（`op_host/radius.cpp` + 本文件；4 个上传文件里只有 host 变了）
- S1 `pack_gate --strict-warn` **PASS**、A6「4 个上传文件都是 LF」**PASS**、A3 workspace = 0、退出码 0
- 结果 **PASS**（原始输出：`build/check_rzero/V3_pre_submit.txt`）

## 4. 为什么用例 1 / 用例 2 不可能被伤

两个判题用例的 `r` 都不小（远大于 `2.6e-23`），故旧式 `(float)(r*r)` 本来就**没有下溢**、`r2 > 0` 本来就在
⇒ kernel 走的分支与改前完全一致，`d2 <= r2` 的比较值也逐位相同 ⇒ **两个用例的读数必然与 v115 逐位相同**。
再叠加 V1 的穷举扫描（`r >= 2^-75` 时 `r2` 逐位不变）与 V3 的 S6 同格，这条包对已 Pass 的用例 1 是**构造性安全**的。
唯一会被改变的输入是 `0 < r <= 2.6e-23`——本地 519 条里 0 条，历史上 42 炮的判题用例量级也不会有。

## 5. 炮次三要素（待 lead 提交后回填）

| 项 | 值 |
|---|---|
| sid | （待填） |
| 用例 1 | （待填） |
| 用例 2 | （待填） |

读法（先登记，防事后解释）：本包**只修 `r` 极小的边角**，用例 1/2 的读数应当与 v115 **同档、逐位同量级**；
若读到 v115 没读过的数（例如用例 2 突然 `1.0`），那**不可能是本包造成的**，必须怀疑是同批环境/随机化差异。
