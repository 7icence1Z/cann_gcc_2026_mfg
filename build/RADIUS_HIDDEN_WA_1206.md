# Radius 隐藏 WA：判题记录、可复现错位和修复指令

**停改 `small2d` 门。问题代码在 `SetTiling` 和 `RadiusRunRange`：前者把输入的 batch 拓扑改写成性能分档，后者把本批扫描改写成跨批补齐。** 具体到最新目录，是 [v2624 kernel:532–555](../ops/radius/v2624-mb-full/op_kernel/radius.cpp#L532-L555)、[v2624 kernel:392–417](../ops/radius/v2624-mb-full/op_kernel/radius.cpp#L392-L417) 和 [v2624 kernel:250–295](../ops/radius/v2624-mb-full/op_kernel/radius.cpp#L250-L295)。更早的一份同类错误已绑定到真实隐藏阶段 WA：`v2614`，sid `6b15218d85ad43bbe0b4aa07`。

## 1. 哪个包确实进了隐藏判题，哪个结论不能记账

| 记录 | 读到的结果 | 用来裁决什么 |
|---|---|---|
| [v2614 原始回执:2–16、73–125](v2614-hidden-clean.raw.json#L2-L16) | `public_only=false`、`judge_revision=0`、c1–c8 都 `Pass/1`、顶层 `Wrong Answer`，c9–c15 条目为 `Hidden`，精度和耗时均为 `null` | 本发公开点未失败；失败发生在隐藏阶段。回执中的 `host_cpp/kernel_cpp` 与本地 v2614 两份对应源码逐字节相同。 |
| [v2613 原始回执:2–43](v2613-hidden-bundle.raw.json#L2-L43) | c2 `Wrong Answer / 0.36250000000000004`，c3–c8 `Skipped` | 这发不是“隐藏仍 WA”的对照。它改了多个条件，且在 c2 就失败。回执源码与本地 v2613 相同。 |
| [v2619 记录:4–20](../ops/radius/v2619-mb-closed/NOTES.md#L4-L20) | sid `6b153db085ad43bbe01708d9`，公开 8/8，顶层 WA | 它只把**非** `small2d` 多批改成闭窗，仍留下 `small2d` 跨批分支。不是全域闭窗对照。 |
| [v2620 记录:3–14](../ops/radius/v2620-v313-nomiss/NOTES.md#L3-L14) | sid `6b15446785ad43bbe02fc6f4`，公开 8/8，顶层 WA | 第三段补扫本批，没有删除第一段跨批头；因此只验证“补扫不足以清掉整单 WA”。 |
| [v2622](../ops/radius/v2622-p0-dynd/NOTES.md#L1-L10)、[v2623](../ops/radius/v2623-mb-dtype/NOTES.md#L1-L10)、[v2624](../ops/radius/v2624-mb-full/NOTES.md#L1-L10) | 三份说明逐字节一样，都自称 v2622，都填 sid `6b15495785ad43bbe041ff86`；三份 kernel 的 SHA-256 前缀分别为 `c08687f110cd69c4`、`511a3637ba147073`、`11b36217120f9d8f` | 这是三份不同代码、一个被复制的回执引用。**不得记成 H1（按 dtype）与 H2（全量扫描）各自判负。** 要给任何一份归档独立结论，按回执里的两份源码与对应四文件绑定。 |

原始回执没有失败点的实际输出、参考输出或槽号。它裁决了**隐藏阶段失败**，没有裁决“c9–c15 哪一格由哪一行触发”。下面的逐槽错误由源码与合法输入直接证实，不冒充隐藏点明细。

## 2. 为什么连改几轮仍然 WA：三套逻辑都没修同一个缺陷

题面 [252–258](../data/statements.md#L252-L258)、[265–279](../data/statements.md#L265-L279)、[308–310](../data/statements.md#L308-L310) 定义的是：`ptr_y` 定查询批，`ptr_x` 定同号参考批，只在该批按全局 `j` 升序取 first-K；两列空槽均填 `-1`。`D`、`K`、`N`、dtype 不决定能否跨批。

| 错误路径 | 代码怎么走 | 为什么一定能算错 |
|---|---|---|
| **真实 WA 包 v2614：fp32 的头从批外取** | [v2614 kernel:505–513](../ops/radius/v2614-hidden-clean/op_kernel/radius.cpp#L505-L513) 按 fp16 关 `probe`；fp32 多批进 [246–279](../ops/radius/v2614-hidden-clean/op_kernel/radius.cpp#L246-L279)。在 `[xb,xbe)` 数出 `ch`，却从 `[0,N)` 先写 `ch` 个命中。 | `ch` 是数，不是合法索引集合。只要前一批有更小的命中，第一槽就能写成前批 `j`。批内命中完全不漏也照样错。 |
| **真实 WA 包 v2614：fp16 把同一点写两次** | [v2614 kernel:281–289](../ops/radius/v2614-hidden-clean/op_kernel/radius.cpp#L281-L289) 的 `bhead` 先扫本批，再扫 `[0,N)`；[387–412](../ops/radius/v2614-hidden-clean/op_kernel/radius.cpp#L387-L412) 缺参考批时还把 `b` 钳到最后一批。 | 本批只有一个命中且 `K≥2` 时，同一个 `j` 能占两个槽；缺批查询还能获得别批的点。单核与多核计算出的是同一个错误列表。 |
| **v2622：修了补扫，保留错头和跨批尾** | [v2622 kernel:547–560](../ops/radius/v2622-p0-dynd/op_kernel/radius.cpp#L547-L560) 只对 `!small2d` 开闭窗。`small2d` 的 fp32 仍写全数组头，fp16 去重后仍扫描 `B→A→C`。 | 去重只修“同一 `j` 写两遍”，没有修“另一批的 `j` 写一遍”。因此这次合龙从未实现全域题面规则。 |
| **v2623：把同一错误扩大到全部多批** | [v2623 kernel:547–558](../ops/radius/v2623-mb-dtype/op_kernel/radius.cpp#L547-L558) 设 `closedWin=false`，用 dtype 选上述两类扫描。 | 合法批边界不因 fp32 转为 fp16 而变化。这个改动把原本可走闭窗的 D3、大 K 和大 N 也改成了跨批。 |
| **v2624：直接关闭 batch** | [v2624 kernel:532–535](../ops/radius/v2624-mb-full/op_kernel/radius.cpp#L532-L535) 设置 `seg = isSeg && small2d`，而 [550–555](../ops/radius/v2624-mb-full/op_kernel/radius.cpp#L550-L555) 把 `closedWin` 写死为 `false`。随即 [392–417](../ops/radius/v2624-mb-full/op_kernel/radius.cpp#L392-L417) 保留 `xb=0,xe=N`，跳过所有 `ptr_x` 定窗；[452–468](../ops/radius/v2624-mb-full/op_kernel/radius.cpp#L452-L468) 的闭窗返回不可达。 | `D=3`、`K≥64`、`N≥10000`、`By>Bx` 四个条件任一成立，就把多批输入改成 `[0,N)`。剩余小形状仍走 `probe/bhead`，没有一条普适的多批同批路径。 |

**空批是独立漏口。** 在 [v2624 kernel:408–412](../ops/radius/v2624-mb-full/op_kernel/radius.cpp#L408-L412)，空批只令 `xbe==xb`，`xe` 仍然是 `N`。fp32 的 [250](../ops/radius/v2624-mb-full/op_kernel/radius.cpp#L250) 因空批关闭 `v313`，落到 [290–295](../ops/radius/v2624-mb-full/op_kernel/radius.cpp#L290-L295) 的 `[xb,N)→[0,xb)`；fp16 的 `B` 为空却继续扫 `A,C`。空批并没有填空，而是借别批填满。

**这不是重试次数的问题。** `v2618` [单变量记录:5–15](../ops/radius/v2618-gate-noncap/NOTES.md#L5-L15) 去掉 `N<131072`、`v2616` [记录:3–15](../ops/radius/v2616-ign-local/NOTES.md#L3-L15) 把全局序号剔除改成批内偏移，两者都保留候选池错误。顶层 WA 只能判定各自的改动**未使整单通过**；不能据此宣布各自的输入条件在隐藏集中不存在。`D!=2,3` 的通用循环也不处理上述任何一个合法 D2/D3 反例；题面本身仅支持 D2/D3。

## 3. 五个反例：改前写什么，改后必须写什么

以下不是隐藏数据。输入均取 `r=1`、`ignore_same_index=false`、所有坐标为 0；用读到的分支和区间在内存逐查询演算。`row1` 按查询切开；凡 `row1=-1`，对应 `row0` 也必须为 `-1`，其余 `row0=i`。这是索引错误，不涉及误差容限或距离边界。

| 输入与检查槽 | 目标输出 row1 | v2614 | v2622 | v2624 |
|---|---|---|---|---|
| **D3/fp32**, `px=py=[0,1,2]`, K=1；查询 1 的参考批为 `[1,2)` | `[0] / [1]` | `[0] / [0]` | `[0] / [1]` | `[0] / [0]` |
| **D2/fp32**, 其余同上；专查 `probe` | `[0] / [1]` | `[0] / [0]` | `[0] / [0]` | `[0] / [0]` |
| **D2/fp16**, `px=py=[0,1,2]`, K=2；每批仅一个命中 | `[0,-1] / [1,-1]` | `[0,0] / [1,0]` | `[0,1] / [1,0]` | `[0,1] / [1,0]` |
| **D2/fp32 空批**, `px=[0,0,2]`, `py=[0,1,2]`, K=1；查询 0 没有本批参考点 | `[-1] / [0]` | `[0] / [0]` | `[0] / [0]` | `[0] / [0]` |
| **D2/fp32 缺批**, `px=[0,1]`, `py=[0,1,2]`, K=1；查询 1 无同号 x 批 | `[0] / [-1]` | `[0] / [0]` | `[0] / [-1]` | `[0] / [0]` |

**不变量回归：只往远处追加一个不命中的点，原查询结果不得改变。** 用 D2/fp32、`K=1`、`py=[0,0,1]`、`y[0]=(0,0)`；原本 `N=9999`、`px=[0,1,9999]`，`x[0]=(0,0)`、`x[1]=(0,0)`，其余 `x=(8,0)`。v2622 的 `probe` 输出 `j=0`。在末尾只增一个 `(8,0)` 并把 `px.back()` 改为 `10000`，v2622 跨过 [549–552](../ops/radius/v2622-p0-dynd/op_kernel/radius.cpp#L549-L552) 的门，输出变 `j=1`；题面两个输入都给 `j=1`。这就是 `N<10000` 决定答案的直接反例，不是性能分支。

## 4. 公开 c2 的判题冲突，不能再靠新门槛遮住

- [v202-faithful 判题:115–135](../ops/radius/v202-faithful/NOTES.md#L115-L135) 记录：闭窗版本 sid `6afc81646bd0f9be370449ac`，c1 Pass，**c2 `0.16875` WA**，后续 Skipped；其 [实际窗口:222–235](../ops/radius/v202-faithful/op_kernel/radius.cpp#L222-L235) 将 `xe` 设成 `px[b+1]`。本仓同页还记录另一闭窗版本同值。相反， [c2 读数:69–79](C2_TRUTH.md#L69-L79) 记录 `v313` 的跨批头尾方案为 `1.0`。
- 这两类公开读数的冲突需要平台用同一 `judge_revision`、同一公开输入和同一 `radius.py` 复核。当前不能拿历史闭窗包当成“严格题面全域实现、已过公开点”的参照；也不能把 c2 的逐槽匹配反推成隐藏点应该跟着 `D/K/N/dtype` 切语义。
- 应提交给出题方的最小可核问题：**请对问题 `6af1ca066bd0f9be379a6c84` 的公开 c2 核对参考输出中每个非 `-1` 的 `j` 是否满足 `ptr_x[b] <= j < ptr_x[b+1]`，`b` 以 `ptr_y` 定义；若满足，请给出闭窗包第一个错误槽的 `(i,j_expected,j_actual)`；若不满足，统一 `radius.py`、公开/隐藏点和题面后重判。** 对 c8 再明确 `By>Bx` 时应判非法输入还是缺批输出全 `(-1,-1)`；不能默认为复用末批或全量扫。

## 5. 联网核对：哪份资料支持哪一条修改

| 外部原文 | 已核对的内容 | 对本题的具体约束 |
|---|---|---|
| [CANNJudge 本题公开 URL](https://cannjudge.cn/public/gcc_2026_mfg/radius) / [平台开发指南](https://gitcode.com/fuyangchenghu/cann-judge/blob/master/docs/%E5%9C%BA%E6%99%AF%E5%8C%96%E6%8C%87%E5%8D%97/CANNJudge%E5%BC%80%E5%8F%91%E8%80%85%E6%8C%87%E5%8D%97.md) | 本轮可读网页没有本题 `radius.py`、隐藏点输入/输出或本题可见/隐藏版本差异。 | 用本仓题面与实际回执判责，不用搜索摘要给隐藏点填 shape。 |
| [CANN 社区 8 月 Radius 原文](https://gitcode.com/cann/cann-ops-competitions/blob/master/04_tasks/01_community-task-2026/docs/202608/radius_task_doc.md) §2、§5、§8 | 明定同 batch 内搜索；它是 950PR 社区任务，严格 `<r`、动态 `[2,E]`、集合验收。 | 支持“batch 不应由 dtype/大小改变”；不把社区任务的严格 `<`、动态输出或超限随机采样移入本题。 |
| [PyG 官方 Radius wrapper](https://pyg-lib.readthedocs.io/en/stable/_modules/pyg_lib/ops.html#radius) | 两个 CSR 批指针作为独立参数传给 `torch.ops.pyg.radius`；返回动态边索引。 | 它不是本题 NumPy golden；不以 PyG 的返回顺序替代本题 first-K 扫描序。 |
| [昇腾 CANN 9.0 GetStorageShape 原文](https://www.hiascend.com/doc_center/source/en/CANNCommunityEdition/900/maintenref/basicdataapi/atlasopapi_07_00206.html) | 原始 shape 和底层 storage shape 可以不同。 | [v2624 host:32–41](../ops/radius/v2624-mb-full/op_host/radius.cpp#L32-L41) 的逻辑批指针长度与物理存储区分是独立问题；即使批数正确，kernel 的 `small2d` 还会亲手把 `seg` 关掉。 |

## 6. 改哪里，按什么顺序验收

**第一处：替换 [v2624 `SetTiling`:532–562](../ops/radius/v2624-mb-full/op_kernel/radius.cpp#L532-L562)。** 删除用于决定答案的 `small2d0/small2d/gate322/closedWin/probe/bhead`。`Bx/By` 从语义上是批拓扑，不能被 `D/K/N/dtype` 覆盖。最简正确性基线连单批也按指针处理；确认 `Bx=By=1`、端点符合题面后，才可省去查询批搜索。性能门粘在数据搬运与 kernel 选择上，禁止粘在邻居成员规则上。

**第二处：替换 [v2624 `RadiusRunRange`:392–418、452–470](../ops/radius/v2624-mb-full/op_kernel/radius.cpp#L392-L418)。** 保留 [365–382](../ops/radius/v2624-mb-full/op_kernel/radius.cpp#L365-L382) 的二分起点和右边界游标。对每条查询：

1. `r==0`：直接填本查询的 `K` 对 `(-1,-1)`。
2. `b>=Bx`：若平台接受该输入，填本行 `(-1,-1)`；不得改写 `b`，不得借末批。
3. 其余：`lo=px[b]`、`hi=px[b+1]`；`lo==hi` 整行填空。只在 `[lo,hi)` 做升序精确扫描，`ignore_same_index && j==i` 跳过；`d2<=r²` 记 `(i,j)`，收满 K 停止，其余槽位填 `(-1,-1)`。
4. 保存现有 `RadiusPut` 两行所有权守卫与 [613–710](../ops/radius/v2624-mb-full/op_kernel/radius.cpp#L613-L710) 接缝分区。改的是每个槽写什么，不是哪些核写这个槽。尾写统一走现有守卫。

**第三处：移除 [v2624 `RadiusScanQuery`:250–295](../ops/radius/v2624-mb-full/op_kernel/radius.cpp#L250-L295) 的全量头、回绕和补批结构。** 若保留 4 点展开，只保留有界的条件 `j+4<=hi` 与尾段 `j<hi`；使用同一 `hi`，避免入口闭窗而内层又打开窗口。可直接复用 [v2624 现有单窗循环:452–468](../ops/radius/v2624-mb-full/op_kernel/radius.cpp#L452-L468) 的循环体，不需要另做任意维度、位图、缓存行或性能改造来修这组错位。

**验收**：五个反例及 `N=9999→10000` 不变量必须两面 int64 逐槽全等；再加 `d²==r²`、`r=0` 重合点、`ignore=true` 且 `px[b]!=py[b]`、奇数 K 非对齐接缝四个独立例子。只有本轮文件绑定的实际判题回执才能把“通过本地反例”升级为“公开 8/8 + 整单 Pass”；若公开 c2 再次先失败，按 §4 核对参考输出，不把合法规则再拆成公开形状门。

**最终落点：改 kernel 的 batch 窗口和 first-K 候选来源；要求平台对齐 c2 的参考输出。不要再加 `N<10000`、dtype 分流、空批跨批补齐或末批钳位。** 本次只读源码、核对回执、联网和内存演算；未改现有文件、未运行设备、未提交判题。
