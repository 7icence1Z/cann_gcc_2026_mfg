# v2625-batch-contract — 三处语义修复合包

血统：v2624-mb-full。只修改kernel，host与两头文件保持原字节。
唯一机制：所有输入按同一批内升序first-K规则，取消shape/dtype决定邻居成员。
1. SetTiling：seg/closedWin固定启用；probe/bhead固定关闭，移除small2d门。
2. RadiusRunRange：严格读取px[b]、px[b+1]；b>=bx为空窗；不钳末批；空批不借点。
3. RadiusScanQuery：只扫[xb,xe)，r>0，j==i剔除；填(-1,-1)。删除全数组头及跨批补尾。
输出所有权、缓存行接缝分区未改。workspace=0、四文件<390KB。

预登记：15点提交级Pass为通过；任一公开WA或提交级WA均不晋升。
公开c2历史闭窗版曾WA，本包仍提交完整闭窗规则以裁决同一实现；不靠签名恢复跨批。
验证：960例CPU core严格题面oracle逐元素PASS；不是设备/完整入口验证。

sid：`6b15586385ad43bbe078449f`。

平台结果：`Wrong Answer`。原始回执 `build/v2625_checks/judge_raw.json`；逐点摘要 `build/v2625_checks/judge_brief.json`。

- c1 首败：precision_ratio = 0.9585416666666666，time = 41.34466666666667 us。WA时间不作性能成绩。
- c2–c8 = Skipped；c9–c15 = Hidden，time/precision均null。本发未提供任何隐藏点通过/失败的独立证据。
- 回执内四份源文件均与实际提交内容逐字节相同（source_matches四项true）。
- 本发不晋升。严格批窗合包已在公开c1失败；不能继续把所有错误只归结到c2或隐藏batch。新的诊断必须先解释本发c1与父包的差异，再谈隐藏修复。
- 专项补测：10例×bn=1/40 PASS；包含5个批窗反例、r0、边界等号、global ignore、N9999/N10000不变量。Process完整函数与父包逐字节同一，host与两个头文件同一。
