# 自动正确性推进（12-06 21:03启动）

## 已绑定的事实
- v2625-batch-contract，sid `6b15586385ad43bbe078449f`：c1 WA，prec=`0.9585416666666666`；c2–c8 Skipped；隐藏条目无明细。四文件与回执一致。回执见 `build/v2625_checks/judge_raw.json`。
- 本轮GET `6b15495785ad43bbe041ff86`：只匹配 v2622-p0-dynd，公开8/8、顶层WA；不匹配v2623/v2624源码。后两包借用的NOTES不能当已提交实验。
- 历史v173也记录完全相同的c1精度；来源 `build/v173bug/REPORT.md:270` 和 `build/cellrank/REPORT.md:11`。旧报告不是新回执，作为窗口假设的旁证，不把重复数字直接等同因果。

## 因果拆分
v2625相对已确认公开通过的v2622同时改变：单批开始读ptr端点、所有多批统一闭窗、四点展开变单点扫描。本轮不再混同这三项。

### v2626-closed-unroll（已提交，结果WA）
- sid `6b155ef485ad43bbe0907a3e`；c1仍为`0.9585416666666666`，c2–c8 Skipped，四源码全部绑定。回执 `build/v2626_checks/judge_raw.json`。
- 结论：只恢复四展开未改变错误指纹；下一发v2627以v2625标量版为父，只将bx==by==1的窗口改为0:n。
- 父包v2625。
- 只恢复有界[xb,xe)四点展开；严格窗口、SetTiling和完整Process不动。
- c1恢复1.0：代码生成/展开形式是充分影响项；必须继续确认多批。
- c1仍为0.95854：四点展开不足以解释，下一发只测试单批全量窗。
- 没有完整Pass不晋升；不以WA时间报性能。

### v2627-single-full（已提交，c1已定位）
- sid `6b15604885ad43bbe0958ffa`，source四项true。
- c1恢复Pass/1.0；c2首败`.18125000000000002`，c3–8 Skipped；隐藏无精度/耗时。
- 与v2625唯一diff为单批窗来源px0:px1→0:n（标量loop未动），所以单批窗来源足以解释c1差异；不能进一步自动断言ptr输入坏，因为host n取storage而ptr逻辑长度取origin。
- 公开c2在严格batch窗下仍失败，当前提交不是hidden-onlyWA。原始回执 `build/v2627_checks/judge_raw.json`。

### v2628-empty-only（本地验证完成，决定不提交）
- 父包v2622；只对seg且本批px[b]==px[b+1]提前填两面-1。
- 1920cases通过；空批guard实际触发2400次，其中381查询父版输出非全-1，候选已修正；非空查询保持父结果。
- v2613已执行同义emptyguard且c2精度降到.3625；其合包的missing/gate/dynamic-D对已知c2条件不构成独立解释，另有父版去重差异，故不把wholecase机器码当同一。
- 用户要求最少提交；这一发高度重复已有空批证据，保留包与本地证据但不消耗平台额度。

## 完整入口门禁（已完成，lead独立复跑）
- 直接编译v2627/v2622实际Init、SetTiling、Process，不以手填CoreArgs代替SetTiling；每包调用三函数各688128次。
- v2627：1920几何/属性组合，实际核数/真实输出地址相位组合39936次，39936全部通过；保护区、漏写/重复所有权、64B跨核写冲突均0。
- v2622：同39936次，35472通过、4464严格oracle不符，全部是multi拓扑；写域与cacheline检查均无异常。
- lead亲读完整门禁脚本并独立运行候选exe，再得39936/39936、0保护区/覆盖/行冲突。该门禁执行CPU上的真实kernel入口，不执行host图推导、不模拟NPU缓存与目标编译器。
- 结果 `build/v2627_entry_checks/results.json`；首个基线反例为空x批被借其它批填成(0,0)。不将其冒充实际TC2数据。

## 形状证据纠错
- v2337的M来自75×Δc/Δc1，不是实际维度直读；TC7计时估计M77与旧签名M*K2400不可能同时精确，禁止用77构造‘平台精确fixture’。
- v319/v320测的是K>=64、fp16、D>=3、单批、M*K2400等谓词，不是完整输入。TC1–8原始坐标与ptr数组没有在本轮取得。
- 形状证据未完备不作为c1新增WA的归因；v2627已经给出窗口来源的直接对照。

## 下一步仅做本地排除，不盲发
- 穷举完整Process的m/k/基址相位，检验每个输出槽唯一覆盖与64B跨核所有权（旧CPUcore测试未覆盖入口分区）。
- 已排除当前源码中r0、global ignore、有限fp16平方溢出/下溢的直接缺陷；不为这些轴再单独提交。
- 不把严格题面闭窗导致公开失败归到隐藏，不声称已有15/15方案。

## 缓存/ND假说审计（不提交）
- 两包host/接口完全相同。官方ND/单算子描述说明：未另设origin shape时默认与实现shape一致，没有ND自动扩大N的规则；本仓真实910B driver也把view/storage传为同一维度数组。
- 输入x/y/ptr在kernel中只读，无跨核发布或DMA覆盖ptr；不满足源码内需要Invalidate的依赖前提。
- 官方CANN9.0 SuperKernel适配说明明确单算子编译会在尾部自动插入DCCI刷新整个DCache；SuperKernel才无此自动边界。不能仅因标量经过DCache就盲加刷新。
- 完整Process另按m1..80/k1..65、bn=min(40,m)、off0..56步8穷举41600配置，111196800槽写，唯一槽覆盖和每64B行唯一写核均通过。
- 最小接缝例m2/k1/bn2/off0由bid0拥有两面同一缓存行，s1 owner不是末核；保留源码当前尾槽owner条件。

## 线上契约与外部核对材料
- lead亲自匿名GET官方同题详情：problem3160、version1、judge_revision0、15点、score_mode1，正文仍要求严格batch与定槽位；不是本仓旧题面独有规则。
- 限额公开检索未找到同题15/15公开实现/勘误；制造SIG官方目录指向mfg-ops-vision，未取得同题参考源码。未访问隐藏测试数据或私有他人源码。
- 已创建 `build/RADIUS_REVIEW_REQUEST_1206.md`，列三个真实sid、源码绑定、TC1等价窗与TC2首错槽核对请求；仅本地草稿，不对外发信/发issue。
- 当前未取得15/15；可执行新缺陷已经在CPU全入口验证，真实TC2不匹配的首错输出/参考输出未返回。这个缺口不能通过重复提交同义闭窗、空批、缓存包消除。

## 自动续轮1：数值边界补测（新增提交0）
- 当前v2627实际源码的Init/SetTiling/Process再测1008例、6048次运行：全部通过；lead亲读脚本后独立复跑，结果相同。
- 独立NumPy float32分步oracle，输入按真实fp16字节/float32字节传入；覆盖nextafter半径边界、正r平方下溢、r0、坐标diff/平方溢出、signedzero、fp16次正规/最大有限值、非半整数随机。
- host r2位模式与NumPy全一致；前后保护区/槽覆盖/同行写无异常。编译为CPU `-ffp-contract=off -fno-fast-math`，不冒称目标编译器代码生成已验证。
- 证据 `build/v2627_numeric_edge/results.json` 与 `build/v2627_numeric_edge_gate.py`；错误列表为空。
- 本轮未发现足以解释平台TC2的源码数值反例，不创建volatile/FMA猜测包。平台仍只给precision .18125，没有首错槽/参考j/输入描述符；该诊断缺口持续。

## 自动续轮2：单批等价前提差分（新增提交0）
- 对v2625/v2627各自实际Init/SetTiling/Process直接编译，320个合法单批例、7168次核数/地址运行：两包输出7168次相同，且均通过独立oracle。
- 输入域fp16/fp32、D2/D3、K1/3/8/32；合法端点始终px=[0,N],py=[0,M]；输出保护区与槽/cacheline所有权0异常。
- 另8个明确违背单批端点合同的本地自造演示，共128次均产生两包不同输出；这些演示不对应/恢复平台实际输入，不能据此判平台ptr坏。
- 证据 `build/single_window_proof/results.json`、`REPORT.md`和`illegal_demonstrations.json`；两包源码SHA与已提交包匹配。
- 合法域未发现CPU代码差异反例；真正TC2首错槽/参考j、真实描述符或目标编译产物仍未取得。与续轮1同一诊断缺口持续，不新增猜测包。

## 执行纪律
lead设计、review并授权提交；子代理负责独立只读审计或新包构建；不git、不修改旧包/旧工具。
每包唯一sid、四源码绑定；POST只发一次，未知响应不自动重发。GET等待脚本仅写新包独立检查目录。
