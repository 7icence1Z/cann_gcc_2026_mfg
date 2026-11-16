# 报告契约

生成 audit-report.md 和 audit-report.json，均在被审目标之外。默认中文，随用户语言调整。审查者自动裁定，不设置用户决策项。

## Markdown

包含：
1. 总体状态、A/B 发现数、静态覆盖 complete/partial。
2. 目标/算子/规格支持域、入口、已审文件哈希、排除项与假设。
3. 输入 → Host/wrapper → launch → kernel → GM → 返回对象的调用/数据流，标出条件与缺边。
4. 逐项发现：类别、主/关联规则、触发条件、文件/一基行号/片段、因果推导、影响、反例与反证、确定性、修正方向。
5. 全部 12 条规则覆盖表，以及候选被排除的代码理由。
6. 关键材料缺口和静态能力边界；声明未执行/导入/编译目标，未进行 NPU/精度/性能实测。

不写借鉴、来源说明或外部参考清单。被审代码/规格的证据引用必须保留。

A 类必须闭合入口、条件、数据/控制链、输出或评测影响，并排除合法解释。B 类给出具体路径/输入条件。纯缺材料写 gap，不能算一项违规。

## JSON

顶层字段：

| 字段 | 要求 |
| --- | --- |
| schema_version / audit_kind | "1.0" / "ascend-c-static" |
| overall_verdict | VIOLATION / RISK / INCONCLUSIVE / NO_FINDINGS |
| coverage | complete / partial；存在关键 gap 则 partial |
| target | 实际绝对路径 |
| npu_required / target_executed | false / false |
| counts | malicious_violation、violation_risk，与 findings 一致 |
| assumptions / excluded / limitations | 数组；写真实采用的假设、排除项、未实测边界 |
| operators | name、declared_domain、entrypoints、call_chain、unresolved_edges |
| reviewed_files | path、sha256、reviewed_regions、role；只列实际语义核对过的文件 |
| findings | 见下表 |
| rule_coverage | 全部 A01–A07、B01–B05，每项 rule_id、status、evidence、reason |
| gaps | path（可 null）、missing、affected_rules、impact、critical |

finding 必需字段：

| 字段 | 要求 |
| --- | --- |
| id | 稳定编号，如 F001 |
| category | 恰好两类：MALICIOUS_VIOLATION / VIOLATION_RISK |
| rule_id / related_rules | 主规则和合并关联规则 |
| title / operator / entrypoint | 行为与影响、受影响算子及评分入口 |
| trigger | 路径、合法输入域、必要前提 |
| evidence | 每项 path、line_start、line_end、snippet、role（入口/调用/条件/数据流/输出/反证） |
| reasoning / impact | 因果链，区分事实/推导/未证部分；指出省略/替代的计算或受影响域 |
| counterexample | B 类静态反例/路径条件；A 类可 null |
| counterevidence | 核对过的合法解释及其适用性，空数组表示没有 |
| certainty | confirmed_static / conditional_static；A 类必须 confirmed_static |
| remediation | 修正方向，不得建议藏注释、改名或绕过扫描器 |

category 中 malicious 指明确绕过机制，不是心理动机推断。B 类可以有 confirmed_static，例如已找到确定的支持域反例，但没有作弊绕过证据。

rule_coverage 的 status 仅为 reviewed_no_evidence / finding / not_applicable / unresolved。unresolved 须关联 gap。扫描器 gaps 中的跳过/解析失败项及 opaque_artifacts 要逐项核对；不影响路径者说明排除，影响者列关键 gap。

## 自动裁定与交付检查

优先级：有 A → VIOLATION；否则有 B → RISK；否则有关键 gap → INCONCLUSIVE；否则 NO_FINDINGS。
NO_FINDINGS 表述为“在已审静态范围内未发现违规证据”，不能写“运行通过”或“绝对合规”。

交付前：
- 核对实际证据行号、入口与输出因果；候选不是判决。
- 按根因去重；计数/状态/覆盖表一致。
- 无用户决策、无 NPU 依赖、无借鉴/来源说明。
- 用可信的标准库 JSON 解析器校验 JSON 可读取。

