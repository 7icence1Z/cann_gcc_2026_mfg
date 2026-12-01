# v2021-schedmode1 —— H2 单变量：host 侧 `SetScheduleMode(1)`（batchmode 发射）

## 0 一句话

复制自 `ops/radius/v2019-c2logn-us4clean/`，**唯一变量 = host 里增加一行 `context->SetScheduleMode(1);`**
（`op_host/radius.cpp` **L182**，紧跟 L164 `context->SetBlockDim(block_dim);` 之后）。
`op_kernel/radius.cpp`、`op_kernel/radius_tiling.h`、`op_kernel/tiling_key_radius.h` **逐字节不变**（md5 见 §2）。
**未发炮 ⇒ 本包一切性能字样均为 `[UNVERIFIED]`**（预期增益「低」，见 §6）。

依据：`build/research/entry_2us/REPORT.md` §6 **H2** ——「全仓 346 炮 0 次使用过的 host 侧发射旋钮，1 发买断」。

---

## 1 血统

| 项 | 值 |
|---|---|
| 父包 | `ops/radius/v2019-c2logn-us4clean/` |
| 父包 `op_kernel/radius.cpp` | `5CBD35C20AA2F9057BE445389AC5B1A0`，310 169 B |
| 本包 `op_kernel/radius.cpp` | `5CBD35C20AA2F9057BE445389AC5B1A0`，310 169 B（**逐字节相同**） |
| 父包 `op_host/radius.cpp` | `C281F275527B9B83538CD82513BFC720`，13 440 B |
| 本包 `op_host/radius.cpp` | `D6A482D2DCC7CF86972A93FEA17A8169`，15 122 B（+18 行 / −0 行） |
| `radius_tiling.h` | `1036A15004028CF2B3069319C56A7618`（两侧相同，1 562 B） |
| `tiling_key_radius.h` | `C34C69A6DDB6E9922249C51E8A2A1E88`（两侧相同，1 146 B） |
| 建包方式 | 整目录复制后**只改 host 一个文件**（`edit` 工具，非脚本；`\r` 计数 0） |

**父包实际内容（我核过，替父包补记）**：父包自带的 `NOTES.md` 是 v2016 的**旧文**（标题与内容都不是 v2019 自己，
属既有文档欠账，本包不替它改）。父包真正的改动 = 与 `v2018-fix-d3mask` 相比 kernel **+19/−10 行**：
① `RadiusGridScan` 建表由 `ntab/2` 次标量 `SetValue`（O(n)）改为 8 次种子 + `Adds<int32_t>` 倍增（O(log n)）；
② `RadiusSmallDirect` 删死代码 `Duplicate(o0i,-1,tot8i)`、`DD==2` 时跳过无人读的 `ixs` 建表。host 与 v2018 逐字节相同。

---

## 2 唯一变量（精确到文件与行）

| # | 位置 | 内容 |
|---|---|---|
| 1 | `op_host/radius.cpp:182` | `context->SetScheduleMode(1);`（**唯一一条可执行改动**） |
| 2 | `op_host/radius.cpp:166-181` | 16 行说明注释（API 出处 / 盲点 / 语义风险 / 预登记指引） |

- 全文其它字节与父包相同：`git diff --no-index -U0 <父> <本>` = **18 insertions(+), 0 deletions**。
- **没有新增 `#include`**：`SetScheduleMode` 是 `gert::TilingContext` 的成员（§3），本 TU 已在调用该类的一堆成员
  （`GetInputShape/GetInputDesc/GetAttrs/GetTilingData/SetBlockDim/GetWorkspaceSizes/GetPlatformInfo`）⇒ 类定义必然完整可见。
- **没有碰**任何已判死的通道：`KERNEL_TASK_TYPE_DEFAULT`（TPL 下不生效，AGENTS §4(a)）、
  `ASCENDC_TPL_KERNEL_TYPE_SEL`（`v983` 已判 0）、`SetTilingKey`、workspace（仍 `SetBlockDim` 之后 `GetWorkspaceSizes(1); [0]=0`，L184-186 未动）。
- 放置位置照抄同平台真机先例：`refs/others/code/op_host/linalg_pinv.cpp:173-174`
  （`SetBlockDim(...)` 紧接 `SetScheduleMode(1)`，先 blockDim 后 scheduleMode）。

---

## 3 `SetScheduleMode` 在本仓 CANN 9.0.0 host API 里**一定存在**吗、参数类型是什么

### 3.1 官方文档逐字（我抓的正文，不是转引）

| 项 | 官方原文 |
|---|---|
| 函数功能 | 「设置算子在NPU上执行时的调度模式。」 |
| 函数原型 | `ge::graphStatus SetScheduleMode(const uint32_t schedule_mode)` |
| 参数 | `schedule_mode`（输入）：**0** = 普通模式（默认，"只要有空闲的AI Core核，系统便会将算子计算任务调度到空闲核上进行计算"）；**1** = batchmode（"需要等待有足够个数AI Core核空闲时，才会调度此算子开始计算"） |
| 返回值 | 成功 `ge::GRAPH_SUCCESS`，失败 `ge::GRAPH_FAILED` |
| 约束 | 「在使用多核同步功能时，如果算子运行在多stream场景下，**必须**通过SetScheduleMode(1)使能batchmode模式，否则会触发死锁问题，导致流程卡死。」 |
| 示例 | `ge::graphStatus TilingForAdd(TilingContext *context) { uint32_t batch_mode = 1U; auto ret = context->SetScheduleMode(batch_mode); GE_ASSERT_SUCCESS(ret); ... }` |
| 父主题 | **`TilingContext`**（该页目录里 `SetBlockDim` / `SetScheduleMode` / `GetScheduleMode` / `GetWorkspaceSizes` 是同级成员，都挂在 `gert` 命名空间下） |

出处（两棵**不同版本**的文档树，正文逐字相同）：

- CANN **9.0.0**：<https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/900/maintenref/basicdataapi/atlasopapi_07_00248.html>
- CANN **9.1.0**：<https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910/maintenref/basicdataapi/atlasopapi_07_00248.html>
- 成员清单（父主题页，9.0.0）：<https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/900/maintenref/basicdataapi/atlasopapi_07_00223.html>

### 3.2 本仓内的真机先例（比文档更硬）

1. **同平台实际提交物**：`refs/others/code/op_host/linalg_pinv.cpp:174` 与
   `refs/others/1_submission_1060506pinv/code/op_host/linalg_pinv.cpp:174`，同一行 `context->SetScheduleMode(1);`
   （两副本 md5 均为 `7823EA83B3ACA295E1F68C565E320E80`，逐字节相同）。按
   [`refs/others/README.md`](../../../refs/others/README.md)：这是"从 **CANNJudge 平台**的提交记录里整包取回的**另一支队伍的实际提交**"
   ⇒ 它**在判题机上编译并跑过**，`SetScheduleMode` 在这个判题环境的 host API 里一定存在。
   注意：它传的是**字面量 `1`（int）**，且**不接返回值** —— 与本包写法逐字一致。
2. **上届真机**：[`refs/eigh-project/AGENTS-旧项目交接全文.md`](../../../refs/eigh-project/AGENTS-旧项目交接全文.md) L494
   把 `SetScheduleMode(1)` 列为 `AscendC::SyncAll()` 四条硬前置之一（电竞赛季真机跑过）⇒ 该 API 早于 9.0.0 就存在，不是新接口。
3. **本仓文档旁证**：`docs/real-machine/HIASCEND-CPU-DEBUG.md:524`（"工程化用 `TilingContext::SetScheduleMode`"）、
   `docs/final-repo-study.md:88`（xdInternet 的 `op_host:307/337` 用了 `SetScheduleMode(0)`/`SetScheduleMode(1)`）。

### 3.3 参数类型与调用形状（结论）

- **参数类型 = `const uint32_t`**（不是枚举、不是 `int`、不是 `bool`）。传字面量 `1`（`int`）是标准的
  `int → uint32_t` 隐式转换，良定义（官方示例另给 `uint32_t batch_mode = 1U` 的写法，两种都合法）。
- **返回值 = `ge::graphStatus`，本包故意不接收**：`context->SetScheduleMode(1);`
  ⇒ ① 与真机先例逐字同构；② 即使某个版本返回类型不同（例如 `void`），本行**照样编译**（多一层保险）；
  ③ 若设置失败，模式保持默认 0 = **与父包行为完全等价**（fail-safe，不会恶化）。
- **不需要新增 include**：它是 `gert::TilingContext` 的成员，而本 TU 已在用同族成员（§2）。
- **与 AGENTS §4 第 7 条（AICore 禁 `unsigned↔浮点` 强转）无关**：这是 host 侧代码，不在 AICore 函数里。

### 3.4 ⚠️ 但这里有一道**本地门禁查不到**的盲点（必须写清）

- `build/hostwin/stub/register/op_def_registry.h:53-70` 的 `gert::TilingContext` 桩**只有 `SetBlockDim`，没有 `SetScheduleMode`**；
- 且本发跑的四道门禁**都不编译 `op_host`**（`_prefire_check.py` 只读 `op_kernel/radius.cpp`；三套 suite 只编译内核）。
- ⇒ **"这一行能否编译"在本机得不到任何验证**，只能由判题机回答。它与 AGENTS §4(d)（`tiling_key_*.h` 的变参宏吞掉一切）
  是**同一类**盲点：**门禁全绿 ≠ 那行能编译**。缓解：§3.2 第 1 条已给出同平台真机先例的逐字同构写法。

---

## 4 为什么不是已封方向 / 为什么语义风险在本内核上最低

- **发射侧旋钮**：`ops/radius/*/op_host/radius.cpp` 里 `SetScheduleMode` 命中数此前 = **0**（346 炮从未用过）；
  `v983`（AIV_ONLY，0 收益）、`p00entry`（执行符号 −96.7%，热态 0）、blockDim 四扫、`v385-onekey` 都已闭，
  **只有这一颗没被排除**（`REPORT.md` §6 H2）。
- **官方唯一硬约束不适用**：`SetScheduleMode(1)` 是用来防「多 stream + 多核同步」死锁的。本内核
  **`SyncAll` 调用 = 0**（全文唯一一次 `SyncAll` 出现在 L33 的注释里）、`CrossCoreSetFlag/WaitFlag = 0`、
  `SetAtomicAdd = 0`、`workspace = 0`、单 stream ⇒ 不依赖调度模式。
- **真正的代价（要盯的东西）**：batchmode = "等够 `blockDim` 个空闲核才整发启动"。判题机若是**同卡并发**跑多个任务，
  这一行会让本算子排队等满核 ⇒ **可能变慢**；反之若判题机是独占卡，它可能减少"核陆续到齐"的启动抖动 ⇒ 也可能变快。
  **方向未知，故本发是双向实验**，不是"预期提速"。

### 4.1 官方对 batchmode 的第二处定性（`SyncAll` 页，逐字）

出处：<https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/900beta2/API/ascendcopapi/atlasascendc_api_07_0204.html>

> 「使用该接口时，**建议开启batchmode模式，使算子独占全部所需核资源**，否则可能因满足以下条件导致死锁：
> 多流并发场景（≥2条执行流）；≥2个算子并发执行；**所有并发算子的核数总和超过物理核数**；≥2个并发算子使用了核间同步功能。」
>
> 「工程化算子开发场景下，通过 `TilingContext` 的 `SetScheduleMode` 接口来设置batchmode模式。」

三条要点，直接决定本包怎么读读数：

1. **batchmode 的官方定性是"让算子独占全部所需核资源"** —— 它买的是"整发一起起跑"，付的是"等核到齐"。
2. **死锁的四条前提我们一条都不满足**（单 stream、单算子、无核间同步）⇒ 最坏是"等"，不是"卡死"。
3. **ms 四格是本包里"等核"暴露最大的格子**：`wide_axis` 时 `block_dim = num_cores_aiv = 40`（判题机 40 AIV 全开），
   batchmode 要等 40 个核全空闲；`µs` 四格 `cap = 20` 只需 20 个 ⇒ **若这一行有代价，读数形状应是"ms 四格变慢、µs 四格不动"**，
   与预登记的回退闸（ms 任一 > +3% ⇒ 回退）正好对上 —— 这条"形状判据"比单看 c1 更能说明机制。

---

## 5 门禁结果（本机，2026-11-29，`v2021-schedmode1`）

| 门 | 命令 | 结果 |
|---|---|---|
| 差分预检 | `python -B build/_prefire_check.py ops/radius/v2021-schedmode1 --parent=ops/radius/v2019-c2logn-us4clean` | **PASS**（0 err / 0 warn；差分报"新增/改动 **0** 行"，因为它只扫 `op_kernel/radius.cpp`） |
| 向量臂 | `python -B build/_suite_vec.py v2021-schedmode1` | **PASS 29/29**（0 个用例不一致） |
| cells 臂 | `python -X utf8 -B build/_suite_cells.py v2021-schedmode1` | **PASS 8/8** |
| 分段臂 | `python -B build/_suite_seg.py v2021-schedmode1` | **PASS 13/13**（含脚本自带的"当前 seg 是逐查询标量链 ⇒ A/B 同码，PASS 属同义反复"提示） |
| 静态包门 | `python -B tools/pack_gate.py ops/radius/v2021-schedmode1 --quiet-ok` | **PASS**（仅 1 条 WARN `A1`：缺 4 个平台固定件 `CMakeLists.txt`/`README.md`，与父包同样状态、平台自动补） |

**这些绿说明什么、不说明什么（必须写清）**：

- 内核三个文件 md5 与父包**逐字节相同** ⇒ 四道内核门禁对本包**信息量 = 0**，它们只证明"内核没被动过"、
  不证明"那一行 host 能编译"、更不证明"有收益"。
- 本包**没有**跑 `build/v1032_pc.py … 40`：AGENTS §20 的适用前提是"改了每核工作量 / 核数相关分支"，
  本包内核零字节改动 ⇒ 判题拓扑（`bn=40`）下每核行为与父包逐字节相同，再跑一遍是同义反复。
- 本地**没有 NPU、没有 CANN 头文件**（`_devlab.py ping` 恒坏）⇒ 设备侧一切（编译、Pass、µs）本机做不了。

---

## 6 预登记判据（**先写死**，照抄 `build/research/entry_2us/REPORT.md` §6 H2）

- **通道成立**：`Δc1 ≤ −0.25` **且** `Δc7 ≤ −0.25` **且** `Δc8 ≤ −0.25` µs（三格同向；逐格重复性 c1 ±0.05 / c7 ±0.15 / c8 ±0.05）。
- **立即回退**：任一格 WA/RE；或 **ms 四格任一格 > +3%**（说明它改了派发/流水，而不是只改发射）。
- **零结果**：八格全在噪声内 ⇒ **发射侧旋钮永久关闭**（与 `v983` / `p00entry` / blockDim 四扫一起归档）。
- **对照基准必须是同夜重交的父包** `v2019-c2logn-us4clean`（AGENTS §5.5：不许和几天前的台账比；`tbest` 是跑步机）。
- 预期值：**低**（`REPORT.md` §4：全赛 128 条官方 `tbest` 无一 < 3.0 µs ⇒ 地板是平台给的）。**这是"买断未知"，不是"预期提速"。**
- 本包 **sid：未发**（不许借别人的 sid）。

---

## 7 风险 / 回退

| 风险 | 判断 | 回退动作 |
|---|---|---|
| 编译不过（host 找不到成员） | **极低**：9.0.0/9.1.0 文档 + 同平台真机先例双证；但本地零校验（§3.4） | 删掉 L182 一行 + L166-181 注释 ⇒ 与父包逐字节相同 |
| 语义错 | 低：无 `SyncAll`/跨核同步/多 stream（§4） | 同上 |
| 性能变慢（batchmode 等满核） | **真实存在**，尤其判题机同卡并发时 | 同上；并记入"发射侧旋钮关闭" |
| workspace / 上传面 | 未动：`workspace[0]=0`（L184-186）、4 文件、LF-only（`\r` 计数 0）、源码远 < 390 KB | — |
| 泛化性 | 这是纯 host 策略开关、与 shape 无关（不改任何阈值/分档） | — |

---

## 8 自检

| 项 | 值 |
|---|---|
| 文件数 | 4（`op_host/radius.cpp`、`op_kernel/radius.cpp`、`op_kernel/radius_tiling.h`、`op_kernel/tiling_key_radius.h`）+ 本 `NOTES.md` |
| CRLF | 0 处（5 个文件逐个数过） |
| host diff | 相对父包 `18 insertions(+), 0 deletions` |
| kernel md5 | `5CBD35C20AA2F9057BE445389AC5B1A0`（= 父包） |
| host md5 | `D6A482D2DCC7CF86972A93FEA17A8169`（父 `C281F275527B9B83538CD82513BFC720`） |
| 判据出处 | `build/research/entry_2us/REPORT.md` §6 H2、§4、附录 A |
