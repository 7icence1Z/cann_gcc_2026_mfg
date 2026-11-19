# 文档索引与时效声明（2026-11-18 14:1x 建立；**2026-11-19 22:45 收口更新：8/8 全 Pass**）

> **为什么需要这份文件**：仓里 580+ 份 Markdown，其中一大半是"某个时刻的快照"。
> 已经多次发生"读到一份过期文档里的旧结论，把它当现状去推新包"——最贵的一次是拿
> `v169 ⇒ row0 命中 159/159` 去推语义，而锚点尺后来实测 `row0` 只在 **85%** 的槽上成立。
> ⇒ **改任何文档、引用任何结论之前，先看这张表。**
>
> 三类，别混：
> **🟢 活的**（可以直接引用、应当持续维护）／**🔒 只读**（冻结，不许改）／**🟡 历史快照**（顶部有时效声明，引用必须带日期）／**⛔ 已作废**（只留教训）。

---

## 0. 🟢 活的（唯一可信源，出炮与引用只看这几份）

| 文档 | 它是什么 | 更新规则 |
|---|---|---|
| [`AGENTS.md`](../AGENTS.md) | **交接纪律**。顶部 🚀 块 = **现状（第 134/135 炮：8/8 全 Pass + `tbest` 差距表 + `probe` 恒等式）**；下面 20:5x / 19:3x 等块是历史截面 | 只有**跨赛事可迁移**的纪律与"当前模型结论"进这里 |
| [`build/overnight/BREAKTHROUGH_1119.md`](overnight/BREAKTHROUGH_1119.md) | ⭐ **现状正本**：§1 定案语义、§2 12 炮证据链、§3 方法论更正、§4 用例 4 的残差算术、§5 台账；**§6 = 8/8 收口（两条并列分支 A/B + 三发证据）、§7 = 性能起点** | 每有新炮就追加；语义再变时 §6 整段重写 |
| [`build/overnight/SETTLE_1119.md`](overnight/SETTLE_1119.md) | ⛔ **只读存档**（11-19 15:5x 停炮时写的结算）：§3 分辨率定理与"结构性死锁"**已被第 124 炮推翻**（顶部有声明） | **不再改**；可引用的只有 §1 仪器数学、§2 已闭轴全表（当历史）、§4 记账方式 |
| [`build/overnight/FIRE_1119.md`](overnight/FIRE_1119.md) | **11-19 逐炮台账**（§4.59–§4.105；**§4.101–§4.105 = 第 131–135 炮：形状普查 → 投毒 → 写序 → 8/8 → 真基线**） | **§4 只追加、不改历史**；新炮另起 `§4.x` |
| [`build/overnight/FIRE_1118.md`](overnight/FIRE_1118.md) | **11-18 逐炮台账 + 历史发射计划**（§4 每发一节） | 只追加、不改历史 |
| `build/shotlog.tsv` | **唯一台账**（**135 行**，机器可校验；`shots_verify.py` ⇒ `135 / 135`；第 7 列 `cases3to8` 记用例 3–8） | 只由 `python tools/shots.py sync` 写（结果要等判题结束，必要时 `--force`）；**禁止手改**；改完必跑 `python tools/shots_verify.py` 与 `shots.py table --tsv` |
| [`build/ut218/REPORT.md`](ut218/REPORT.md) | **CPU UT 逐槽对拍报告** + §6 两处**撤回订正**（剔除 bug 动不了已填槽的 `row0`；`1/160` 只给 `160 \| D`） | 快照：正文不改写，**订正只追加** |
| [`docs/05-radius-复盘-1of8到7of8-20261120.md`](../docs/05-radius-复盘-1of8到7of8-20261120.md) | **本轮复盘正本**（1/8 → 7/8 的过程账，炮 1–129）+ **新增 §⑨「收口：8/8」（炮 131–135）** | 正文冻结；**§⑨ 这类"后续收口"只追加** |
| [`build/fillaudit/REPORT.md`](fillaudit/REPORT.md) | **"我们确实把每个槽都写了"的代码级正本**（`kcap=0` 两支填槽循环逐字相同、90000 组 `(m,bn)` 块端点零缺口） | 填槽逻辑改动时重跑 |
| [`ops/radius/CONTRACT.md`](../ops/radius/CONTRACT.md) | 契约卡（题面 20 条逐条落成可检验行为）。**§1.1 = 8/8 定案的两条并列分支（真机验证过的语义）；§7.1 D5/D6 = 题面↔golden 的两处实测冲突** | 题面读出新东西、或 golden 行为被新炮改写时才改 |
| [`data/STATEMENT_MAP.md`](../data/STATEMENT_MAP.md) | 题面逐条合同（raw-LF 行号）+ 复核脚本 `build/_lead_stmtmap_check.py` | 冻结口径；改前先跑复核脚本 |
| [`tools/shots.py`](../tools/shots.py)／[`tools/shots_verify.py`](../tools/shots_verify.py)／[`tools/pre_submit.py`](../tools/pre_submit.py) | 台账 / 校验 / 门禁（S1–S6） | 口径变了才改，改完立刻回归 |

## 1. 🔒 只读（冻结，改动要单独评估）

| 文档/文件 | 为什么冻 |
|---|---|
| [`tools/radius_ref.py`](../tools/radius_ref.py) | 语义矩阵参考机（md5 `3a8af7ea…`）。**门禁 S6 的唯一口径**；改它等于改判据，必须以一次真机 `1.0` 或一条零差对照为前提 |
| [`data/statements.md`](../data/statements.md) | 题面原文。**只读不写**（换行是 `\r\r\n`，见 AGENTS.md §0 行号口径） |
| [`refs/`](../refs/) 全树 | 外部参考（官方族源码、他人设计文档、上届纪律）。**能给"作者意图"，不能当 oracle** |

## 2. 🟡 历史快照（顶部都加了时效声明；引用必须带日期）

| 文档 | 是什么 | 仍有效的部分 |
|---|---|---|
| [`build/anchor/ANCHOR_REPORT.md`](anchor/ANCHOR_REPORT.md) | 曾是"用例 2 覆盖模型的正本"；锚点尺（`v255`–`v271`，17 炮）判定为**不可裁决**（三发互斥、`F` 跨炮不稳）⇒ 只作现场记录，**不许再当模型来源**；死槽形状一律不许用（除 `0.85E` 这个总量） |
| [`build/overnight/REPORT_1118_MORNING.md`](overnight/REPORT_1118_MORNING.md) | 11-18 09:0x 夜间收口报告（18 炮） | §2 的 18 炮三要素台账 |
| [`build/overnight/HANDOVER_1118_MORNING.md`](overnight/HANDOVER_1118_MORNING.md) | 11-18 06:3x 清晨交接 | 过夜炮次与判题规则（TLE 作废整次、429 计额） |
| [`build/overnight/TABLE_1118.md`](overnight/TABLE_1118.md) | 11-18 05:4x 的 54 炮事实表 | 逐炮三要素的中间态全表（现以 `shotlog.tsv` 为准） |
| [`build/overnight/PRE_REG_1118.md`](overnight/PRE_REG_1118.md) | 11-17 23:3x 的 12 格判别表 | "哪些格可判/零信息"的方法论 |
| [`build/overnight/VOID_1118.md`](overnight/VOID_1118.md) | 11-18 05:2x 用例 2 读数的可解释边界 | `v218` vs `v219/221/222` 的算术矛盾（后由"数据每炮重随机"定案） |
| [`build/overnight/CORRECTION_1118.md`](overnight/CORRECTION_1118.md) | 11-17 17:3x 三处自我更正 | §5 刻度结清（`D=2E`、`159/160` 是比例）—— **AGENTS.md §0.1 仍在引用它** |
| [`build/overnight/PREFLIGHT_CHECKLIST.md`](overnight/PREFLIGHT_CHECKLIST.md) | 11-17 18:3x 发射前一页纸 | 发射前固定动作（S1–S6）；**队列部分已死** |
| [`build/overnight/DERIVE_1118.md`](overnight/DERIVE_1118.md) | 11-17 16:0x 用例 2 读数换算 | 只有"两个存活模型"的对比思想；**换算口径已废**（分母当时未验证） |
| [`build/overnight/PLAN_1117.md`](overnight/PLAN_1117.md) | 11-17 下午攻坚计划 | 无（决定树已被锚点尺取代） |
| [`build/golden_hypo_156.md`](golden_hypo_156.md) | 11-17 11:2x 的 18 骨架反推 | "精确分数探针"这个手法 |
| [`build/grid_table.md`](grid_table.md)／[`build/matrix_tables.md`](matrix_tables.md)／[`build/doc_template.md`](doc_template.md) | 11-16 的早期语义网格 / 用例元数据 | 用例元数据（shape、填充数） |
| [`build/v248_notes_v218_inherited.md`](v248_notes_v218_inherited.md) | `v218` 的完整设计说明 | 整份（`v218` 的语义就是现在 ledger 里那一发） |
| [`ops/radius/LEDGER.md`](../ops/radius/LEDGER.md) | 11-17 13:4x 前的变体台账（到 `v153`） | 10:20 那节"逐炮实际跑了哪个窗"的 `args_.seg` 审计表 —— **教训 1 的原始出处** |
| [`ops/radius/SHOTS.md`](../ops/radius/SHOTS.md) | 发射日志。`<!-- AUTO-SHOTS -->` 自动块**由 `python tools/shots.py table --md` 生成**（现 **135 炮**全量表，到 `v324-nospin`，2026-11-19 22:30；该命令会**就地重写**该块） | 表体可直接查；**但三要素正本仍是 `build/shotlog.tsv`**。自动块禁止手改；手写部分（源码字节数 / 备注）只到 11-18 11:3x |
| [`ops/radius/VARIANT_AUDIT_2026-11-17.md`](../ops/radius/VARIANT_AUDIT_2026-11-17.md) | 11-17 11:1x 的变体审计 | 无（被 `shotlog.tsv` 取代） |

## 3. ⛔ 已整体作废（只当教训读）

| 文档 | 怎么废的 |
|---|---|
| [`build/overnight/ARCHIVE_1117_S04.md`](overnight/ARCHIVE_1117_S04.md) | 旧的 §0.4 决定树：四条论据全建立在"`v115` 是合规实现"上，而它三处偏离题面 |
| [`build/overnight/ARCHIVE_AGENTS_1118.md`](overnight/ARCHIVE_AGENTS_1118.md) | AGENTS.md 里被取代的 9 个历史块（2026-11-18 14:0x 为腾预算而移出，**内容逐字保留**） |
| [`build/overnight/ARCHIVE_AGENTS_1118.md` 里 §6](overnight/ARCHIVE_AGENTS_1118.md) | 11-17 夜间的 7 位队列（`v215`→`v198`→…）—— 已全部执行或作废 |

## 4. 引用的三条硬规矩（比索引本身更重要）

1. **引用任何中间值读数，必须同时写"这是哪一炮、哪一天、哪个 sid"。** 用例 2 每炮重随机，
   同 kernel 两次读数能差 `±0.106`（`v218` = `0.7125` vs `v247` = `0.81875`，kernel 逐字节相同）。
   **只有结构量（锚点尺读数）可以跨炮比。**
2. **绝对槽数一律禁止换算**（`E₂` 至今未知，只知道是 `160` 的整数倍）。说"多少槽"必须写成比例。
3. **一个数只能出现在一个正本里。** 三要素的正本是 `build/shotlog.tsv`；模型的正本 `ANCHOR_REPORT.md`；
   纪律的正本 `AGENTS.md`。其余文档**只许指过去，不许复制一份再各自漂移**。
