# stagetimer_REPORT —— c4 六阶段计时仪器：**不可行**

> 结论先行：**不建包。** `ops/radius/v2385-stagetimer/` **未创建**（v2385 是空号，最大已用编号 2382）。
> 两条**互相独立**的理由，任一条单独成立就足以否掉"一发把 6 个阶段 cycle 带回来"：
> **(A)** 周期计数 API 在本仓**没有任何判题机使用先例**（唯一先例在 devlab 免费机上，且其 tick→cycle 标定已被自己判 `void`）；
> **(B)** 即使 API 可用，判题机也**没有把 6 个整数带回本地的通道**——唯一活通道是逐格墙钟 µs，**一发一格只能载 1 个标量**。
>
> 本文件只写结论 + 证据。按任务书「不可行就只写结论 + 证据，不要造半成品包」执行。

---

## 1. ① 通道机制：判题机上的数**只能以"时间"的形式回来**

### 1.1 四条候选数据通道，逐条被既有包证伪

出处：`ops/radius/v1710-idrow2/NOTES.md` L29–L34（该表是"插桩怎么把计数带回本地"这个问题在本仓最完整的一次回答）：

| 候选通道 | 原文否决理由（L29–L34） |
|---|---|
| 调试打印 / 读环境变量 | 「提交面禁令（`AGENTS.md` §3④）」 |
| 写进 `out`（`o0`/`o1`） | 「`out` 是唯一可写 GM 输出，插桩不得改变输出（A/B 要逐 token 对拍）」 |
| `workspace` | 「必须严格 `= 0`（`op_host/radius.cpp` L154–156），没有第二块 GM 可借」 |
| 给 `RadiusTilingData` 加字段 | 「要同时改 `radius_tiling.h` + `op_host`……**内核侧仍需一个写入目标**，问题回到上一条」 |

同文件 L36–L39 给出唯一"能带数"的形态，并**明确它只在本地成立**：

> 「落点只能由**调用方**给……加一个带 NSDMI 的指针成员后 `SetTiling` 不赋值 ⇒ 恒 `nullptr`……
> **⇒ 判题机上每个计数点只多一次空指针比较，一次 GM 访问都不发**；tiling ABI 一字未动。
> 只有 `build/idrow2/drv2.cpp`（编 `-DIDROW2_DBG`）显式喂一块独立 GM 计数数组。」

⇒ **判题机上没有任何 GM 落点。** 判题回执本身暴露的量只有：逐格 `time`(µs)、`precision_ratio`、`testcase_status`（`build/_read_shot.py` L7–L9 的字段表）。

### 1.2 唯一活通道 = 把被测值**编码成时间**

先例（全部是**判题机实测**，不是本机）：

| 包 | 编码器（逐字行号） | 回读 |
|---|---|---|
| `v2337-shape-ruler-m` | `NOTES.md` L56–L68：`iters = rl_m * 32LL;` → 串行 `acc = acc*6364136223846793005ULL + t` → 保活谓词 `acc == 0x5DEECE66DULL` | 判题机 sid `6b115ef085ad43bbe0ac1514`，8/8 Pass，逐格 µs 反解出 `m` 表（L8–L14） |
| `v2372-nkprobe` | `NOTES.md` L36–L47：同一段 LCG，三段循环（标定 65536 / `n` / `k`） | sid `6b11ba3285ad43bbe00bd5c0`，8/8 Pass，反解 `P = 1.77 ns/point`（L141–L149） |
| `v2347-lat4` | `NOTES.md` L42–L60：`VC_K = 256` 次真 V→S 往返注入 | sid `6b11886785ad43bbe04e650f`，Δµs 12.1 µs×4 格（L253–L270） |

保活/线性的本地证据：`v2337` L105–L107 —— 「`-O2` 下 `m=65536` 耗时是 `m=1` 的 **17 548×** ⇒ 循环真的执行、且线性」；
反例坑也写了：第一版探针「缓冲区没人读 ⇒ 编译器判 dead store 把整条链折掉」（同 L106–L107）。

### 1.3 这条通道的**量化上限：一发一格 ≤ 1 个标量**

这不是工程细节，是算术阻断：

- 回执时间分辨率：`c1 ±0.05 / c7 ±0.15 / c8 ±0.05 / c2 ±0.18 µs`（`AGENTS.md` §0.6 实测重复性），取 **0.05 µs ≈ 90 cycle @1.8 GHz**；
- 编码器单价：**2.333 ns/迭代 ≈ 4.2 cycle/迭代**（`v2337` L124–L125，由 `v534` 判题机三点实测反解）；
- ⇒ 一次读数的不确定度 = **≈ 21 次迭代**。

若想一发装 6 个数字（混合进制 `Σ d_i·W_i`），最低位数字的权重 `W_0 = 1`，而噪声就是 **21 个单位的低位** ⇒
**最低位数字（分辨率 1 单位）永远读不出来**；把进制抬到 > 21 又会让总迭代数按 `21^5` 爆炸（远超任何可接受 µs 预算）。
`v2372` L91–L104 已经踩过同一堵墙并写进项目口径：**「三通道共用单价 ⇒ 一发只能读出 `n+k` 方程，解不出 `k` 本身」**——
它用的是"3 段"就已经只能解 1 个未知量。6 个未知量在一发里**没有解**。

⇒ **要 6 个数，最少 6 发。** 这是"仪器包"这个词在这里失效的根本原因：**一个包只能产生 1 个标量/格**，
6 阶段占比需要 6 个包（或 1 个包改 6 次编译期常量再各发一次）。

### 1.4 附带证伪：tiling 字段不能当载波

`v2347` L62–L77 记录了两次判题机实测：把 `RadiusTilingData` 第 13 格（offset 48）写成 1，
**输出仍与父包逐位相同**（sid `6b11730d85ad43bbe0f982e7`）⇒「**平台只搬 offset 0–47**（最可能：tiling 长度按 32 B 取整，52 → 48）」。
⇒ 连"用 tiling 传一个 32 位选择器，让一个包按格切换阶段"这条路也断了。

---

## 2. ② 周期计数 API：**无判题机先例 ⇒ 按纪律判不可用**

### 2.1 `GetSystemCycle` —— 有**真机**先例，但没有**判题机**先例

`build/devlab/notes/INDEX_RIG.md` L55–L60 逐字：

> 「## 5. ✅ 核内 `SYS_CNT` 结果（2026-11-21，devlab 换容器后）
> **仪器**：`GetSystemCycle()`（`__aicore__ inline int64_t`，逐字抄自
> `asc/include/basic_api/kernel_operator_sys_var_intf.h:57`；dav_c220 实现读 `MOV %0, SYS_CNT`），编得过、读得到。
> 做法：**同一 launch 内** `M=1` 与 `M=100` 各取一次 `GetSystemCycle` 差，`per_unit=(c100−c1)/99`。」

用法先例：`build/devlab/c2ub/q8_k.cpp` L171 / L193（`const int64_t t0 = (int64_t)GetSystemCycle();` … 再做差）。
这是 **devlab 免费机（910B2）**，不是判题机；且它能把值读出来靠的是 devlab 自己的 driver。

**判题机先例 = 0**，四条独立证据：

1. `git log --oneline -S "GetSystemCycle" --all -- ops` ⇒ **0 个提交**；
2. `git log --oneline -S "GetSystemCycle" --all` 命中的提交全部是 devlab 语境（如 `5168c989` "A8 cycle-stamp arm"、`a1274636` "devlab 11 arms"），**没有一发是判题包**；
3. 全仓 `ops/radius/*/op_kernel/radius.cpp`（1304 个包）grep `GetSystemCycle|SYS_CNT` ⇒ **0 命中**（只有注释里的 "cycle" 单价字样）；
4. `refs/others/code/op_kernel/*`（真实提交过的算子）grep `GetSystemCycle|GetSystemTick|SYS_CNT` ⇒ **0 命中**。

A8 打点臂的现状：`build/devlab/entry_arms.sh` L17 / L105–L116 有完整 patch（进核 `__cyc_in`，出核写 `out[m*k]`），
dry-run 产物是 `build/devlab/_dryrun/A8_radius.cpp`；`build/devlab/queue_reprio.md` L37 把它列为「A8（新，**最高优先**）！」
——即**列入待跑、尚未有读数**。而且它的回读依赖 devlab driver 的 `R0 i0 / R1 i0` 行（`entry_arms.sh` L242），
**判题机没有这个 driver**。它的注释自己写明来源是上届 910B（`build/_patch_arms_a8.py` L6–L8）。

### 2.2 `GetSystemTick` / 其它候选

| 候选 | 全仓命中 | 判题机先例 |
|---|---|---|
| `GetSystemTick` | `git log -S` **0**、grep **0** | 无 |
| `AscendC::Get*` | `build/_t30.py` L16 只是在**扫源码禁忌串**，不是使用 | 无 |
| `GetBlockIdx` | 2786 处（正常业务 API） | 有，但它是核号，不是时间 |
| `SetAtomicAdd` | `FACTS.md` L639：「`SetAtomicAdd` 只能**加**（适合直方图计数，不适合落位）」 | 有写入、**无读回通道**；原子累加进 `out` 会改输出 ⇒ WA |

### 2.3 更致命的一条：**单位本身没标定**

`git log` 里两次自证（逐字摘 commit message）：

- `4f8df616`：「fusion only buys 1.59x (real-machine SYS_CNT M=1 vs M=100: I1=54 tick, I4=34)…… **Calibrating ns/tick now.**」
- `4b29e718`：「…… measured 55.3 tick => 1 tick >= 11 cyc…… **the tick/cycle reading in S12.2 is void**」

⇒ 连"一个 tick 等于几个 cycle"都被判 `void`。`INDEX_RIG.md` L89–L93 的收口是：
「**今天唯一可信的仪器 = 核内 `SYS_CNT` 做差 + 物理下界交叉验证**」——注意措辞是"唯一可信"，也是"**唯一**"：
在那个环境里，driver 的 event-pair 计时对所有 cell 都读 102.7 µs（L89）⇒ 没有第二种校验手段。

**结论**：按任务书口径「找出有判题机使用先例的那一个；没有就报不可行，不许硬编一个没先例的 API」——
`GetSystemCycle` **不能**进判题包。它既没有判题机先例，单位也未标定，而且即使编过也**无法把值送出核**
（§1.1）。

---

## 3. ③ 包设计：**不建**（连备用形态也不是"单包"）

为了不让"不可行"落成一句空话，这里记下**如果**仍要量占比，唯一形态是什么、以及它为什么不是任务书要的那个包。

c4 的阶段边界（`ops/radius/v2335-us4-fma/op_kernel/radius.cpp`，本文件 340 492 B / 6103 行 / md5 `6c4387b2b496c7750af718932ce9b9d9`）：

| 段 | 行号（段头注释，逐字核过） |
|---|---|
| 函数 `RadiusGlobalCSR` 定义 | **L4198** |
| 阶段 1 bbox | **L4427** `// ================= 阶段 1：本核点集 bbox（**8 段 × 16 点抽样**）→ bbox[bid] → sync#1` |
| 阶段 2 点/查询直方图 | **L4538** `// ================= 阶段 2：点直方图 + 查询直方图 → sync#2` |
| 阶段 3 直方图归约 | **L4579** `// ================= 阶段 3：直方图归约 → 全局格表 + 本核偏移（40 核同值）` |
| 阶段 4 点重排 + 查询重排 | **L4764** `// ================= 阶段 4：点重排 + 查询重排 → sync#3` |
| 阶段 5 按格处理 | **L4880** `// ================= 阶段 5：按格处理（本核拥有 S/40 个实格）→ 出 out1 行 + cnt → sync#4` |
| 阶段 6 写回 | **L5508** `// ================= 阶段 6：读本核行区间的 cnt → sync#5 → 写 out0 行` |
| `D=2,false` 实例化 | **L5665** `template bool RadiusGlobalCSR<2, false, RadiusCsrNoSync>(...)` |
| c4 路由 | **L5777** `if (RadiusGlobalCSR<2, false>(args_, DevSyncAll{})) { return; }` |

**唯一可行的形态**：6 发「截断扫描」（cut ablation）——每发在**一个阶段边界之后** `return`，
用判题回执的 µs 做相邻差。它**不需要任何周期 API**，用的是 §1.2 那条已证通道。但：

1. 它是 **6 次提交**（T1…T5 + 全量），不是"一个仪器包"；每个 cut 是一个编译期常量（`constexpr int CUT = 2..6;`），
   开关关掉（`CUT = 0`）时才与父包逐字节同构。
2. 早退会**改语义**：`RadiusGlobalCSR` 返回 `false` ⇒ 掉进 L5779 起的下一条臂（`<3,false>`、`<2,true>`…）⇒ 时序被污染；
   要 `return true` 才停，但那样**输出没写** ⇒ 该格 WA。WA 本身还能读出 µs（`AGENTS.md` §0.1 记 `v623-entryfloor`：
   cell1 `5.090` WA、cells 2–8 `Skipped`，sid `6b03e80a85ad43bbe001b2cb`；**这是二手引用，我未亲自核原始回执**），
   但"c4 是第 4 格"这一点决定了：**前 3 格必须保持正确**，只有 c4 允许 WA。要做到这点，cut 必须挂在"只对 c4 成立"的形状门上，
   而 c4 的可识别指纹（`n∈[16384,24576)`、`m≈7585`、`D=2`、fp32）里**没有一个被单独验证过是稳定的** ⇒ 形状门本身是新增风险。
3. 收益不确定：`sync#1..#5` 的屏障与流水排在早退点之后的代码被删掉了，**早退点的"时间"不等于"阶段时间"**
   （屏障价 ≈1.04 cycle/道，`AGENTS` §0.5 第 3 条；但依赖链 op 价 143 cycle 的 drain 无法从早退形态里分离）。
   `v2347` L236–L243 已经吃过一次这个亏：ms 四格的窗口漂移（c5 +12.11 µs）恰好撞上注入量，必须靠"同实例内对照"排除。

⇒ 这条备用形态**不是**任务书要的"单包仪器"，且它把"不确定性"从"API 能不能用"换成了"形状门 + 早退 drain"，
**在 20 分钟预算内无法把它的门禁做完**（本地 shim 对早退分支零覆盖：`run_suite.py` 只编 `[CORE-BEGIN]..[CORE-END]`，
见 `v2372` L236–L245 的同类盲点）。按"不许造半成品包"，**不建**。

---

## 4. ④ 本地门禁读数

**未建包 ⇒ 没有可跑的门禁。** 为避免"省了一步"，这里给出的是**本报告实际执行的测量**（全部当场跑）：

| 项 | 读数 |
|---|---|
| 血统包 `v2335-us4-fma/op_kernel/radius.cpp` | **340 492 B / 6103 行 / md5 `6c4387b2b496c7750af718932ce9b9d9`** |
| `ops/radius/` 已用最大编号 | **2382**（共 1304 个 `vNNN` 目录）⇒ `v2385-stagetimer` 是**空号** |
| `v2385-stagetimer` 是否已存在 | **否**（`v2385*` 无任何目录） |
| 本报告自身 | 见 §7 字节体检 |

命令留痕：

```
python -X utf8 -B -c "... md5/行数/v2385 占用检查 ..."
git log --oneline -S "GetSystemCycle" --all -- ops          -> 空
git log --oneline -S "GetSystemTick"  --all                 -> 空
grep GetSystemCycle  ops/radius/*/op_kernel/radius.cpp      -> 0
grep GetSystemCycle  refs/others/code/op_kernel/*           -> 0
```

---

## 5. ⑤ 预登记判据（**只对 §3 那条被否掉的备用方案有效**，本次不适用）

写在这里是为了"如果有人以后重启这条线，判据先写死"。**它已经不属于本次交付，也不是单包。**

锚（全部来自用户给定、且与既有实测自洽的数）：c4 = 424 µs、`m = 7585`、40 AIV ⇒ 每核 ≈ 189.6 条查询。
总预算 = `424 µs × 1800 = 763 200 cycle/核` ⇒ **`763 200 / 189.6 = 4 025 cycle/查询`**。

| 编号 | 判据 | 类型 |
|---|---|---|
| P0 | **任何阶段份额的绝对值必须先除以 4 025 cycle/查询**；任务书举例的「阶段 2–4 合计 ≥ 1 500 cycle/查询」= **37.3%**，是**可行的量级**（我核过，不是 1500/4025 的反例） | 硬（量级） |
| P1 | 6 个截断时间**单调不减**（`T1 ≤ T2 ≤ … ≤ T_end`）；任一逆序 ⇒ 该发作废，不许解释成"阶段为负" | 硬 |
| P2 | 相邻差必须 **> 3×0.05 µs = 0.15 µs**；小于此值 ⇒ 该阶段占比 **≤ 0.15/424 = 0.035%（判"不可测"）**，不许报成 0 | 硬 |
| P3 | `Σ 相邻差` 与 `T_end − T1` 的偏差 **≤ 3%**；超了 ⇒ 早退改变了流水，整组作废 | 硬 |
| P4 | 只有 c4 WA；c1/c2/c3 与 c5–c8 必须仍 Pass（若平台在 WA 后 Skipped，则 c5–c8 允许 Skipped，但 c4 的 µs 必须在） | 硬（先决条件） |
| P5 | `c1` 与 `c7` 的读数相对父包变化 **≤ 0.2 µs**（形状门没漏到 µs 四格） | 硬（隔离） |

反证条件（出现即判负，不许事后放宽）：
1. 任一发 `c4` 无 `time` 字段 ⇒ 通道不成立，整组作废；
2. `T_end` 与父包同窗口基线差 **> 2%** ⇒ 窗口漂了，先背靠背重发，不许直接相减；
3. 阶段 2–4 合计解出 **> 4 025 cycle/查询**（即 > 100%）⇒ 说明早退点不是我以为的边界，整组作废。

---

## 6. ⑥ 已知风险与**未核事项**（诚实边界）

| # | 项 | 状态 |
|---|---|---|
| 1 | 判题机 CANN 版本是否导出 `GetSystemCycle` | **未核**。本机无 CANN（`AGENTS` §7：`_devlab.py ping` 恒坏），**无法编译验证**；devlab 的 CANN 9.0.0 只是"另一个容器" |
| 2 | WA 格是否仍给 µs、后续格是否 Skipped | **二手**：`AGENTS.md` §0.1 记 `v623`（sid `6b03e80a85ad43bbe001b2cb`）。我**没有**去 API 核原始回执（避免任何网络/提交动作） |
| 3 | `RadiusProbeHook` 的定义 | 交付的 4 个文件里**没有**；它只在 `build/` 生成的**本地** TU 里被定义（例：`build/research/2dtile/_csrgap2/_tu_v2335-us4-fma.cpp` **L529–L541**：`static long long g_ph[64];` + `static inline void RadiusProbeHook(int id, int v) { ... g_ph[id] += 1; ... }`，回读用 `std::fprintf(stderr, ...)` L543）⇒ 判题机上 `RADIUS_PROBE` 不会定义、该符号不存在，`fprintf` 本身也违禁 ⇒ **仓内没有可用于判题机的打印后门**。`v2335` 内核里的调用点见 L4105–4106、L4184、L4307、L4379 |
| 4 | 早期"时间探针"包 | 未逐个复核（`v157-timeprobe` 等）；但 §1.2 的三发已覆盖通道，且 §1.1 的四条否决与包名无关 |
| 5 | tick→cycle 换算 | **被判 void**（commit `4b29e718` 原文）⇒ 即使拿到 tick 也不能换算成 cycle 占比 |
| 6 | 时间预算 | 本报告在约 18 分钟内完成；第 1 步（通道）在第 8 分钟前定案，之后只做 API 证据核对与写作 |

---

## 7. 交付与字节体检

- 本文件：`build/stagetimer_REPORT.md`（**新建**，LF）
- 未创建：`ops/radius/v2385-stagetimer/**`（按不可行结论，不造半成品包）
- 未改动：`ops/radius/v2335-us4-fma/**` 与任何既有包、`build/` 既有脚本
- 未执行：`git add/commit/push`、任何提交/发炮动作

体检项（下文由脚本当场写入实际读数）：`CRLF = 0`、`U+FFFD = 0`、控制字符（`<0x20` 且非 `\n`/`\t`）`= 0`、BOM = 无。

```
file              = build/stagetimer_REPORT.md
newline           = LF (CRLF count = 00)
U+FFFD count      = 00
control-char count= 00   (ord<0x20 and not \n/\t)
BOM               = none
body_bytes        = 00017005   (everything above this block)
body_md5          = e5759e96b937da09cd0801a23809ae58
total_bytes       = 00017364   (body + this block)
```
