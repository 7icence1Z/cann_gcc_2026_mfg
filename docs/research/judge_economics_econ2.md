# 判题经济学（econ2 独立版）：time_us 口径、10.893 µs 拆账、投入顺序

> 主文件 `docs/research/judge_economics.md` 由 `judge-economics` 维护；本文是同题独立版（防止互相覆盖），结论可交叉核对。
> 调查时点 **2026-11-16 23:12 之后**（只读；未跑 `cannjudge.py` / `radius_hostsim*.py` / git）。
> tbest 快照取自 `data/rank_6af1ca066bd0f9be379a6c84.json`（文件 mtime **2026-11-16 15:08**，下称 `rank.json`）。
> 所有结论给 `file:line`；没有原文的一律写 **未核实**，不猜。

## 0. 六条结论

1. `time_us` = 算子 kernel 执行耗时，µs；题目配置 `iterations=5`（`build/api/p_api_problems_6af1ca066bd0f9be379a6c84.json`，2026-11-16 19:32 快照），但 tbest 尾数分母是 3/6（`9.163333=54.98/6`、`6.566666=19.70/3`、`586.7215=1760.1645/3`，`rank.json:2895,2903,2919`）⇒ **实际参与平均的样本不是 5 个；3 还是 6 未核实**。
2. 计分只认 Pass（`refs/cannjudge-platform/功能参考-04-提交与评测.md:113`），但 **WA 的 time 仍会出现在结果里**：v04 是 WA 却读到 `10.893 µs`（`ops/radius/LEDGER.md:13`）。所以 WA 探针能测时间，但不能当速度点（`AGENTS.md:104`）。
3. `10.893` 是 v04 零扫描探针（2026-11-16 首轮；文件 mtime 16:41，同轮 v11 定论记于 17:47，`LEDGER.md:55`）：launch + 40 块调度 + tiling 读 + 2400 槽×2 个 int64 刷 `-1` + 每查询二分 `py`/读 `px`/读 `y`，不扫 x（`ops/radius/v04/op_kernel/radius.cpp:253,121,176,186-229`）。
4. `10.893` **不是平台地板**，是 v04 形态的地板。唯一确定"没人使用却付了钱"的是每查询 `py` 二分 + `px` 读（`v04/op_kernel/radius.cpp:186-213`），v102/v103 已删（`ops/radius/v103-fixedcost/op_kernel/radius.cpp:201-203`）；其余 fill 是契约、tiling 只有 44 B、`SyncAll` 本来就是 0。
5. 固定开销可砍区间只有 **1.7~5 µs**：只追平 tbest 9.1633 最多砍 1.73；若冠军扫描 3~4 µs，其固定约 5~6 µs，则我们最多砍 ~5.2（§2.4）。**要 100 分（t≤9.1633）必须同时向量化扫描**。
6. 投入顺序：**先修语义（case2 Pass，打开 case3–8）→ 再向量提速 → 最后抠固定开销**。case2 不过则后面全 Skipped（`LEDGER.md:3-4,303`），未全通榜单按 0 计（`LEDGER.md:305-306`）。

## 1. `time_us` 里到底含什么

| 项 | 结论 | 证据 |
|---|---|---|
| 采集方式 | 昇腾 Profiling（`msprof op`）采 kernel 执行耗时；每测试点多次取平均；单位 µs | `功能参考-04:112-115` |
| 运行次数 | 配置 **5 次**，但实际样本数不是 5（读数分母 3/6）；具体 3 还是 6 **未核实** | `build/api/p_api_problems_6af1ca066bd0f9be379a6c84.json`（`iterations:5`）；`rank.json:2895` |
| 计分范围 | 只有精度 Pass 的测试点才记录耗时并计入分数 | `功能参考-04:113`；`refs/cannjudge-platform/场景化指南-CANNJudge开发者指南.md:347-349` |
| WA 的时间 | 文档说只 Pass 记录，但实测 WA 的 v04 仍有 `10.893 µs` ⇒ WA 也可能带 time，只是不计分 | `LEDGER.md:13` vs `功能参考-04:113` |
| kernel 内 tiling 拷贝 | **计入**：`GET_TILING_DATA_WITH_STRUCT` 把结构体从 GM 拷到栈，这段在 kernel 里执行 | `docs/research/us_engineering.md:52-61`；`docs/speedup-playbook.md:36` |
| host 侧 tiling 计算 | **未核实**。按 `msprof op` 口径推断"不计"；本仓没有 A/B | `us_engineering.md:87-90,309` |
| workspace `aclrtMalloc` | 上届 C 号提交称"线上计时含 aclrtMalloc，实测 +920~1020 µs"；**原始源码/回执不在本仓**，只有两份转述 | `docs/01-前三名eigh代码研读-20261109.md:157-158`；`refs/eigh-project/研读笔记-前三名eigh代码.md:222-228`；`AGENTS.md:71` |
| 我们自己的包 | `workspace_bytes=0` ⇒ 这一项不付；无 `SyncAll`、无跨核通信 | `ops/radius/v04/NOTES.md:17-18`；`AGENTS.md:71` |

**两件事的正面回答：**

- (a) **host 侧 tiling 计算是否计入：未核实。** 平台口径是 kernel 执行耗时（`功能参考-04:114`），按此不含 host；但上届"含 aclrtMalloc"的实测又说明 host 调用路径可能被算进去。两条证据冲突，本仓无 A/B（`us_engineering.md:90,309`）。**工程上按"会被计入"设计，但别把它当结论。**
- (b) **workspace `aclrtMalloc` 是否计入：上届实测计入（+920~1020 µs），原始出处是 C 号提交（1177525）的头部注释**，本仓只有转述（`docs/01:157-158` 明确写"它自己写在注释里的实测结论"；同文 `:7` 说明 tbest 也来自 C 号注释）。我们全部包 workspace=0（`v04/NOTES.md:17`），所以 `10.893` 里不含这 1 ms。

`tools/legacy-eigh/analyze_result.py` 与计时无关：它只解压远端 `result.tar.gz`，判 `cmake_rc/build_rc/产物`（`tools/legacy-eigh/analyze_result.py:3-19`）。**不要拿它当 `time_us` 的证据。**

## 2. 10.893 µs 的来源、构成、可砍项

### 2.1 探针身份

> 找源注意：`v04/NOTES.md` 没有探针专记（内容仍是 v01 模板，标题都写 v01），`10.893` 的探针事实只能从 kernel 注释与 LEDGER 取。

- **v04（已测，10.893 µs）**：`SetTiling` 里硬写 `args_.r2 = -1.0f`（`v04/op_kernel/radius.cpp:253`）⇒ `RadiusScanQuery` 的 `if (r2 > 0)` 不进（`:121`），直接跳到尾部补槽循环（`:176`），把每条查询 K 个槽全写 `(-1,-1)`。仍做：`py` 二分（`:186-198`）、批边界推进与 `px` 读（`:202-213`）、读 `y[i]` 三坐标（`:214-228`）。
- **环境**：线上 910B4，`blockDim = min(GetCoreNumAiv(), m)`，`num_cores_aiv=40`，**TP1 的 m=75 ⇒ 40 核**（`LEDGER.md:153-157`）；`out` 共 `2·M·K = 4800` 个 int64（`LEDGER.md:24`）⇒ 2400 槽、38.4 KB。
- **v103（未测）**：与 v102 只差"扫描区间 `a.n`→`0`"（`ops/radius/v103-fixedcost/NOTES.md:5-9`）；改成开头整段刷 `-1`（`v103/.../radius.cpp:199-200`；v101 注释称这条 stride-1 紧循环最易被 cec 自动向量化，`:186-188`）+ 读 y + 不扫（`:219`）。v102 已删掉批二分/`px` 读（`v103/...:201-203`），所以 v103 比 v04 **少一块开销**。**没提交过**：配额 50/50 用尽（`LEDGER.md:317,356`），LEDGER 最后更新 22:57、v103 文件 mtime 23:12，00:00 发射清单里也没有它（`LEDGER.md:382-390`）⇒ **读数未知**。

### 2.2 构成拆账

| 组成 | 规模/证据 | 量级 | 能否砍 |
|---|---|---|---|
| kernel 内 tiling 结构体读 | 10×4 B=40 B，补齐 44 B（`us_engineering.md:57`）；`memcpy` 进栈（`:52-56`） | ≈0.05 µs【推断】 | 砍了也测不出（`us_engineering.md:63`） |
| 刷 `-1` | 2400 槽 × 2 个 int64 = 4800 个 = 38.4 KB（`LEDGER.md:24,156`） | 0.1~0.3 µs【推断，`us_engineering.md:110-112`】 | **不能砍**，契约 C2 要求未命中槽为 `(-1,-1)`（`CONTRACT.md:20`） |
| 每查询读 y | 75×3 float（`v04:214-228`） | 忽略 | — |
| **每查询 `py` 二分 + `px` 读** | 每查询 `log2(by)` 次**依赖的** GM 读（`v04:186-213`） | **未测** | **可砍**：v102 已删（`v103:201-203`），v103 就是量它 |
| launch + 40 块调度 | 官方：头开销随核数增加（`us_engineering.md:77-79`） | **未拆，可能主导** | 只能减核/换形态；需空 kernel 探针（`us_engineering.md:276`） |
| `SyncAll` | v04 里 0 处（`us_engineering.md:94`） | 0 | 无需砍 |
| workspace `aclrtMalloc` | `workspace_bytes=0`（`v04/NOTES.md:17`） | 0 | 已归零 |

### 2.3 判断：哪些可砍、哪些是地板

- **确定可砍**：`py` 二分 + `px` 读（v103 已实现，待一发）。这是 `10.893` 里唯一"没人使用却付了钱"的部分（`v103:202-203` 原话"结果无人使用"）。
- **可能可砍**：核数。40 核是 `min(40,75)` 的结果（`LEDGER.md:156`），但纯刷-1 形态下少启核可能更快；官方明说 µs 级算子可减核（`us_engineering.md:77-79`）。**与向量化后的结论相反**：向量扫描要咬住 40（`us_engineering.md:82`），所以核数只能在"固定开销形态"上单独扫，别混进正式包。
- **基本不可砍**：fill（契约）、launch（平台）、tiling（≈0.05）、`SyncAll`（已经是 0）。
- **平台地板未测**：空 kernel（读完 tiling 立即 return）还没做（`us_engineering.md:276` 探针②）⇒ **launch 到底几 µs，现在没人知道**。不要把 `10.893` 叫"平台地板"。

### 2.4 数字边界（为什么说只能砍 1.7~5 µs）

- 追平 tbest：`tbest(c1)=9.1633`（`rank.json:2895`），我们固定地板 10.893 ⇒ 差 **1.73 µs**。若冠军扫描≈0，则 1.73 就是固定开销的全部空间（`docs/speedup-playbook.md:21` 推测 tbest≈零扫描地板）。
- 若要 100 分：`t≤tbest ⇒ 100`（`tools/fetch_contest.py:73-74`）。若向量扫描做到 3.5 µs（`us_engineering.md:258` 的推断），总时间 9.1633 要求固定 ≤ **5.66 µs**，即从 10.893 砍 **5.23 µs**；`us_engineering.md:22` 早前给的 ≤5.2 是同一量级。
- **两个数（1.73 vs 5.23）互斥，现有数据分不出**：需要 v103（去掉 ptr 开销后的固定值）+ 空 kernel（launch 底座）。在拿到这两个读数前，任何"固定开销能砍到 5 µs"都是承诺，不是结论。

## 3. 逐用例账（tbest 与最好读数）

`rank.json` 的 tbest（同一份文件，行号即出处）：

| 用例 | tbest µs | 我方最好读数 | 我方状态 | score_c |
|---|---|---|---|---|
| c1 | 9.1633（`:2895`） | **42.510**（v89，`LEDGER.md:330,391`） | Pass | **20.90** |
| c2 | 6.5667（`:2903`） | 10.660（v22，WA，`LEDGER.md:282`）；精度最好 0.66875（v84，`:391`） | WA | 0（即使按公式也仅 45.56，**无效**） |
| c3 | 59.3643（`:2911`） | 无 | Skipped | 0 |
| c4 | 586.7215（`:2919`） | 无 | Skipped | 0 |
| c5 | 284.7352（`:2927`） | 无 | Skipped | 0 |
| c6 | 237.6642（`:2935`） | 无 | Skipped | 0 |
| c7 | 9.1667（`:2943`） | 无 | Skipped | 0 |
| c8 | 6.2233（`:2951`） | 无 | Skipped | 0 |

（`ops/radius/CONTRACT.md:53-60` 是同一组 tbest 的四舍五入版：9.16/6.57/59.36/586.7/284.7/237.7/9.17/6.22，可交叉核对。c3 有人写 59.4，以文件内 59.3643 为准。）

**c1 算术**：`ln(42.510/9.1633)=1.5346`，`/ln1.5=3.7848`，`score=100/4.7848=20.90`；总分 `20.90/8=2.613`。公式与残差口径见 `AGENTS.md:34-35`、`fetch_contest.py:67-75`。**但榜单实测 0**（`LEDGER.md:305-306`），2.613 只是算术外推，不能拿去做计划。

**c1 三个假设场景（其余 7 格按 0 不动）：**

| c1 降到 | score_c1 | 8 格总分 | 相对现状 |
|---|---|---|---|
| 20 µs | 34.19 | 4.273 | **+1.66** |
| 13 µs | 53.69 | 6.711 | **+4.10** |
| 10.9 µs（=固定地板，扫描归零） | 70.03 | 8.753 | **+6.14** |

即使 c1 追平 tbest（100 分），单格也只值 `12.5`（`LEDGER.md:4`）。c7 与 c1 同 shape（`CONTRACT.md:55`），若同一改法生效会翻倍，但本期只按 c1 单格算。

**可比性警告**：tbest 是 15:08 快照，我们的读数是 17:47–23:20 之间；tbest 十几分钟能掉 13%（`AGENTS.md:37-42`），所以上表只能"同快照内自洽"，不能跨日引用。c2 数据每次提交重随机，跨提交只比是否 Pass（`LEDGER.md:319`）；c1 同一逻辑换布局可漂 43–52 µs（`LEDGER.md:295-297`）。

## 4. “某用例 WA 后其余 Skipped” 与 best 模式的真实语义

- **规则原文**：判题逐用例，**任何一个用例非 Pass，后面全部 Skipped**（`ops/radius/LEDGER.md:3-4`）。平台定义 `Skipped = 因前置测试点失败而跳过`（`refs/cannjudge-platform/功能参考-04-提交与评测.md:52`）。
- **WA 这一格记什么**：该用例自身不叫 Skipped，它按"加速比 0"计入（`refs/cannjudge-platform/场景化指南-CANNJudge开发者指南.md:315`："未通过的测试点不计入分数（加速比为 0）"）；只有 Pass 才记录耗时并计分（`功能参考-04:113`）。
- **分母**：本仓口径是 **8 格等权、未过格记 0**（`LEDGER.md:4`；v12 的算法 `18.9/8=2.36`，`LEDGER.md:109-110`）。平台文档"不计入"三个字有歧义（`功能参考-05:56` 只写"未通过的测试点不计入分数"），但 `LEDGER.md:305-306` 的实测更硬：**未全通时榜单按 0 计**。⇒ 计划时按"0 分"算，不要按"剔除分母"算。
- **best 模式**：`ranking_submission_mode = "best"` ⇒ 差提交不拉低已记录分，试错只耗配额（`LEDGER.md:243`；`v103-fixedcost/NOTES.md:15-16`）；队伍榜按"最优/最新"提交选代表（`refs/cannjudge-platform/功能参考-05-排行榜与计分.md:90-93`）。
- **实际后果**：v04/v103 这种全 `-1` 的 WA 探针是"免费测时间"（只耗一次配额），但 case3–8 会在它后面全 Skipped，拿不到任何时间/分数（`LEDGER.md:303-304`）。

**⇒ 语义优先级高于速度**：case2 不 Pass，后面 7 格既看不到也拿不到分；c1 再快，单格上限 12.5 且榜单仍是 0（`LEDGER.md:305-306`）。

## 5. 提交节奏（配额 / 冷却 / 429）

| 事实 | 数值 | 证据 |
|---|---|---|
| 官方配额 | 每天每题 **50 次**，次日自动重置 | `功能参考-04:58`；`功能参考-11-常见问题.md:45`；`开发者指南.md:547` |
| 线上返回体 | `{"limit":50,"used":18,"remaining":32,"reset_at":"…T16:00:00.000Z","reason":"cooldown","retry_after_seconds":12→85}` | `LEDGER.md:240`（2026-11-16 晚） |
| 重置时刻 | `reset_at` = UTC 16:00 = 北京 0 点 ⇒ **按日重置** | `LEDGER.md:240` |
| 最小间隔 | 首轮冷却 **12 s**，用多了自适应涨到 **85 s**（实测） | `LEDGER.md:242` |
| 我们用尽 | 22:30 已 **50/50**，00:00 后连射 | `LEDGER.md:317,356` |
| 429 | 平台文档有频率限制 `429`，响应含 `retryAfter` 秒，应退避；**本仓没有实测 429** | `refs/cannjudge-platform/API接口参考.md:19,194` |

**一处自相矛盾要挑明**：`LEDGER.md:242` 写"**每小时** 50 次"，但同一条 raw body 的 `reset_at` 是北京 0 点（日界），平台文档也写"每天 50 次"（`功能参考-04:58`）⇒ **按"每天 50"理解，LEDGER 的"每小时"是误读**。实操建议：两次提交间隔 ≥ 90 s（留出 85 s 自适应冷却余量，推断），别拿 12 s 当常态。

## 6. 坑：工具、字段、可信度

1. **凭据来源**：`CANNJUDGE_AUTH` 环境变量，或仓库根 `.secret/auth.txt`（`tools/cannjudge.py:40-55`）；可带 `cookie:` 前缀，缺 `=` 会自动补 `cannjudge_auth=`（`:51-54`）。脚本 docstring 说"只从环境变量读、不落盘"（`:3`），与代码不符——**以代码为准**。
2. **只上传 4 个文件**：`op_kernel/*_tiling.h`、`op_kernel/tiling_key_*.h`、`op_host/*.cpp`、`op_kernel/*.cpp`，各自必须唯一，缺一个直接退出（`cannjudge.py:133-160`）；与 `AGENTS.md:65-70` 一致。
3. **`--wait` 是"最长等多少秒"，不是"一定等到完成"**：`query` 每 10 s 轮询，到 deadline 就打印当前快照返回（`cannjudge.py:197-206`）；`submit --wait 0` 立即返回 sid（`:177-179`）。没跑完就读 ⇒ 字段可能缺失。
4. **权威字段**：总分只认 API `score`（`docs/02-入队与提交流程-20261019.md:38`；`AGENTS.md:168`）；单格性能只认 `time`（工具印成 `time_us`，`cannjudge.py:189`），且只在 Pass 时才是速度点（`功能参考-04:113`）。工具打印的字段就这些：`score / verdict / result[].time / tbest / testcase_status / precision_ratio`（`cannjudge.py:182-194`），没有别的隐藏读数。`tbest` 是快照，会跑（`fetch_contest.py:21-23`）。
5. **没有 `cpu_time` 字段**：全仓只有超时状态里的 `cpu_timeout`（`AGENTS.md:84`；`docs/01:161`），没有任何 `cpu_time` 读数。谁引用 `cpu_time`，**未核实**。
6. **不要用 `refs/cannjudge-platform` 的线性公式**：那些文档写"加速比 = tbest/我的耗时×100、再平均"（`功能参考-05:39-41`；`开发者指南.md:299-315`），本赛事实际是 `log1.5` 压缩式（`AGENTS.md:34-35`，残差 ≤0.005；`fetch_contest.py:18,75`）。**两套公式在深坑里差一个量级**，只认后者。
7. **WA 时间不是速度点**：`AGENTS.md:104`；`LEDGER.md:295-297` 记录同一逻辑因代码布局/缓存漂 43–52 µs，5% 的差不能当结论。
8. **max 100 封顶、t≤tbest 记 100**（`fetch_contest.py:73-74`），所以"比 tbest 快"不再加分，别为 100 分之后的余量烧配额。
9. **c2 的数据每发重随机**（`LEDGER.md:319`）⇒ 只能比"是否 Pass"，不能拿 precision 的数值趋势做优化目标。
10. **HTTP 错误会整段退出**：`request()` 捕获 `HTTPError` 后打印 `HTTP <code> <method> <path>` + body 前 2000 字（`cannjudge.py:100-102`），429 时能看到 `retry_after`；不会静默重试。

## 7. 250 字结论

**先修语义，再向量提速，固定开销最后。** 任一用例非 Pass 后续全 Skipped（`LEDGER.md:3-4`）；case2 不过，case3–8 全拿不到。c1 42.51→20/13/10.9 只值 +1.66/+4.10/+6.14。10.893 是 v04 零扫描地板，非平台地板：可砍的只有 py 二分/px 读（v103 待测），fill 属契约、SyncAll=0、workspace=0，launch/40 核未拆。最多砍 1.7–5 µs；100 分必须靠向量扫描压掉 31.6 µs。
