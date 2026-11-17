# v116-suffixlocalj 独立复核（v116-audit，2026-11-17 01:05）

**判决：可以发** —— 代码面/编译面/用例 1 三面都硬（#1–#4 PASS）；唯一 FAIL 是 NOTES 的推断链（#5 推断部分），它决定"下一枪打哪"，不决定这一枪是否安全。

## 逐项判决
| # | 复核项 | 判决 | 证据（file:line） |
|---|---|---|---|
| 1 | 只有 5 行变化，且 `xb` 在写出点作用域内 | **PASS** | `op_kernel/radius.cpp:135,143,151,159,170`；形参 `:116`，实参局部 `:218`/`:222`/`:225`，唯一调用 `:244` |
| 2 | 用例 1 逐位等价（`bx==1 ⇒ xb==0`） | **PASS** | `:275` `seg=(td.bx>1u)` 未动；`:276` `ignSame=false` 未动 |
| 3 | `j - xb ≥ 0` 恒成立、无越界 | **PASS** | `j` 起于 `xb`（`:125`）；守卫 `:127`/`:165` ⇒ `j ≥ xb` 恒真 |
| 4 | 上传面 / workspace / AIV_ONLY / 禁用词 | **PASS** | 4 文件齐；`op_host/radius.cpp:79-80` workspace=0；`op_kernel/radius.cpp:316` |
| 5 | NOTES 三个数 / "row0=2400 ⇒ 窗口对" | 算术 **PASS**，推断 **FAIL** | 见 §5 |

## 1 改动面（PASS）
- python 逐行 diff 8 个文件：7 个 md5 逐字节相同，仅 `op_kernel/radius.cpp` 变（324→324 行）。
- SequenceMatcher 只报 5 处 replace：行 135/143/151/159/170；字节增量 `+29×4+27 = 143` = 文件大小差 143 ⇒ **不存在第六处改动**（含空白/行尾）。
- `xb` 可见性：形参 `:116` `(i, xb, xe, yb, …)`，调用 `:244` 实参序一致；函数体内对 `xb` 从未赋值（只读）。**独立证据**：抽出 CORE 段（`:36-248`）在临时目录 `g++ -fsyntax-only -std=c++17` 一次通过 ⇒ 不会 `undeclared identifier`。

## 2 用例 1 逐位等价（PASS）
- `seg==false` 时 `xb` 保持 `:218` 的 0（只有 `if (a.seg)` 分支 `:220-228` 会改写）⇒ `(j+δ)-0 == j+δ`，int64 无溢出 ⇒ 与 v84 **逐位**相同。
- 更强一层：即使 case1 的 `bx>1`（`seg=true`），其 `b=0 ⇒ xb=px[0]=0`（契约 `ptr_x[0]≡0`）仍逐位相同 ⇒ case1 回退风险≈0。
- case1 `bx==1` 的外部证据：`ops/radius/v83-fillcount2/NOTES.md:12`、`docs/research/robustness_matrix.md:151`；v84 case1 Pass 47.0 µs（`ops/radius/LEDGER.md:325`）。
- ⚠️ `args_.ignSame = false` 是**硬编码**（`:276`）：host 写了 `tiling->ignoreSame`（host `:64`）但 kernel 不读 ⇒ 上述等价只在"不剔除"语义下成立（v83 记 case2 的 `ign == 0`，本例安全）。

## 3 无负数/越界（PASS）
- 4 点循环守卫 `j + 4 <= xe`（`:127`）⇒ 最大写索引 `j+3 ≤ xe−1`；尾部 `for (; j < xe; ++j)`（`:165`）从 `j ≥ xb` 继续 ⇒ 所有写点满足 `0 ≤ j − xb ≤ n − 1`。
- `b >= bx` 的空窗 `xb=xe=0`（`:225-226`）不发生任何写，尾填充仍 `(-1,-1)`（`:179-182`）。能让 `j < xb` 的路径只有"初始化后改小 xb"，而 `xb` 只读 ⇒ **不存在负数分支**。

## 4 上传面（PASS）
4 个逻辑文件齐：`op_kernel/radius.cpp`、`op_kernel/radius_tiling.h`、`op_kernel/tiling_key_radius.h`、`op_host/radius.cpp`。include 全是框架头（`kernel_operator.h`、`register/op_def_registry.h`、`tiling/platform/platform_ascendc.h`、`ascendc/host_api/tiling/template_argument.h`）+ 上述两个允许头，**无自造头**。workspace 严格 0（host `:79-80`）；`KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY)`（`:316`）；无 `PRINTF`/`getenv`；`SyncAll` 只在注释（`:16`），无实际调用。

## 5 NOTES 算术（算术 PASS / 推断 FAIL）
算术三个数**都对**：`0.39375×4800 = 1890`（占 2400 = 78.75%，75 查询均值 25.2）；`0.66875×4800 = 3210 = 2400 + 810`；`810/1890 = 42.857% ≈ 42.9%`。推断有三个洞：
- **(a) `row0 = 2400` 不是读数，是分摊假设。** 平台只给 matched 总数 3210；约束仅 `row0 ≤ 2400`、`row1 ≤ F_g = 1890` ⇒ 只能推出 `row0 ∈ [1320, 2400]`。(2400, 810) 只是其中一种分法，却被当作已知量继续下推。
- **(b) 即便 `row0 = 2400`，"计数相等 ⇒ 窗口对"也有反例。** first-K 截断（`:137`/`:172`）使命中数 ≥ K=32 时 `cnt` 恒为 32 ⇒ **饱和查询的填槽数对窗口完全不敏感**；均值 25.2 < 32 只否掉"整体饱和"，不排除个别查询饱和、也不排除两侧都 0 命中的查询。"窗口再窄一点计数就会掉"只在**非饱和**查询上成立。
- **(c) 跨提交混算。** 1890 取自 v83、3210 取自 v84，而 case2 数据**每次提交都重随机**（`ops/radius/LEDGER.md:319`、`:391`）⇒ 810 与 42.9% 不是同一数据集上的量，只能作巧合性旁证，不能当独立校验。

**结论**："窗口已定、残差只剩一个自由度"是**过度断言**。本枪仍是有效单变量探针，但读数失败时**不能**据此判"局部号轴死"。

## 风险
- **R1（继承 v84，最该盯）**：`b` 由 `py` 二分/前进得到（`:190-207`），却用它索引 `px[b]`（`:222`）；而 v42/v43 探针记 case2 是 `bx≠by`（`robustness_matrix.md:81`）⇒ **窗口左端来源本身可疑**。若本枪不涨，先怀疑窗口再怀疑坐标系。
- **R2（性能）**：5 个写点各多一条 int64 `sub`（命中路径），用例 1 也吃到（case1 是唯一 Pass、47.0 µs）⇒ 属 AGENTS §5.5"加代码惩罚没碰的 shape"，须与同夜基线逐格比时间，别用"无依赖链"推断 <1 µs。
- **R3（读表）**：NOTES 观察表用 `0.60~0.72` 等数值档位定位，但 case2 重随机 ⇒ 跨提交只认 Pass/不认档位。
- **R4（未独立复现的声明）**：hostsim 的 `--policy suffixlj` 确实存在（`tools/radius_hostsim.py` policy 表 = 17），但其 BUILD=`ROOT/build` 会写仓库 ⇒ 本次守"零改动"**未运行**，"519/519 全绿"仍是转述。

## 复核方法
只读 + 临时目录：python 逐行/逐字节 diff、md5、`g++ -fsyntax-only`。未做：真机编译、8 用例读数、hostsim 复跑。除本文件外未改动任何文件。
