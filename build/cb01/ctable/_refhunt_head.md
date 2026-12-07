1: # refhunt：04 Radius「参考实现 / 金标准源码」取证报告
2: 
3: - 日期：2026-11-18（北京时间）
4: - 角色：subagent `refhunt`（parent = `lead`）
5: - 边界自证：**只读**。未改 `ops/` `tools/` `data/`，未 git commit，**未跑 `tools/cannjudge.py submit`**，未向平台发任何请求。
6:   本目录下唯一交付物就是这份 `REPORT.md`；旁证原文快照放在 `build/refhunt/_driving/`、`build/refhunt/_cann/`、`build/refhunt/_doc48.md`。
7: - 温度口径：题面一律用 **raw-LF** 行号（`04 Radius = data/statements.md L242–L312`）。
8: 
9: ---
10: 
11: ## §1 一句话结论
12: 
13: **判题机那份 `radius.py::impl` 没找到（本轮独立复核确认全网+全 dataset 无此物）；
14: 但找到 3 份「官方族真天书」——其中 1 份是带 `ptr_x/ptr_y` 的 Python golden、1 份是真正的 Ascend C kernel 源码（265 行）、1 份是带注释的 API 文档，
15: 三者在「row0/row1 都是全局号」「按 x 索引升序取前 K」上完全一致，在「窗」上都写「同批闭窗」，
16: 即：`v219-wraplocal` 这一发（`row1 = j - xb`）与**全部三份官方族真源码相反**，唯一支持它的只是别队一份分析文档里的一句断言（`_doc48.md:115`）。**
17: 
18: ---
19: 
20: ## §2 逐条证据（原文照抄，不转述）
21: 
22: 语义维度缩写：**窗**＝扫描区间／**起点**／**映射**＝批→区间／**剔除**／**坐标系**＝全局 or 批内／**选K**／**输出序**／**边界**（`<` vs `<=`）。
23: 
24: ### E1 ★★★★★ `Ascend/DrivingSDK` 仓库内**真 Python golden**：`radius_golden_python`
25: - 文件：`https://raw.gitcode.com/Ascend/DrivingSDK/raw/ed2565107b80fa19c8343b34a08bf52889f244bd/tests/torch/test_radius.py`（PR #1204「新增radius算子」，全文 123 行）
26: - 本地快照：`build/refhunt/_driving/tests__torch__test_radius.py`
27: - 逐字摘录（行号为该文件行号）：
28: 
29: ```
30: 25: def radius_golden_python(x, y, ptr_x, ptr_y, r, max_num_neighbors):
31: 50:         points_x = x[ptr_x_left: ptr_x_right, :]
32: 51:         points_y = y[ptr_y_left: ptr_y_right, :]
33: 52:         for point_idx, point_y in enumerate(points_y):
34: 53:             distance = (point_y[0] - points_x[:, 0])**2 + (point_y[1] - points_x[:, 1])**2
35: 54:             index_x = torch.arange(ptr_x_left, ptr_x_right)
36: 55:             index_x = index_x[distance < r * r][:max_num_neighbors]
37: 56:             index_y = torch.ones_like(index_x) * (ptr_y_left + point_idx)
38: 63:     results = torch.cat([index_y_total, index_x_total], dim=0)
39: ```
40: 
41: - 它定死的维度：
42:   - **窗** = 同批闭窗 `[ptr_x_left, ptr_x_right)`（L50–51），**不是**环绕、不是全量；
43:   - **起点** = `ptr_x[b]`（L54 `arange(ptr_x_left, ptr_x_right)`）；
44:   - **坐标系** = **row1 全局**（`arange(ptr_x_left, …)` 的基址是 `ptr_x_left`）、**row0 全局**（L56 `ptr_y_left + point_idx`）；
45:   - **输出序** = x 索引升序（`arange` 天然升序，`distance<r*r` 做布尔索引保序）；
46:   - **选K** = 先按 `distance < r*r` 过滤，**再** `[:max_num_neighbors]` ⇒ 扫描序前 K、早退；
47:   - **边界** = `<`（L55 `distance < r * r`）。
48: - ⚠️ 但它**没有** `ignore_same_index` 参数、**没有**定槽位、**没有** `(-1,-1)` 填充（L61–63 直接 `cat` 成紧凑 `[2, E]`）。
49: 
50: ### E2 ★★★★★ `Ascend/DrivingSDK` **真 Ascend C kernel 源码**（265 行）
51: - 文件：`https://raw.gitcode.com/Ascend/DrivingSDK/raw/ed2565107b80fa19c8343b34a08bf52889f244bd/kernels/op_kernel/radius.cpp`
52: - 本地快照：`build/refhunt/_driving/kernels__op_kernel__radius.cpp`
53: - 逐字摘录：
54: 
55: ```
56: 121:         DataCopyParams copyParamsX {1, static_cast<uint16_t>(numBatchPointsX * sizeof(float)), 0, 0};
57: 124:         DataCopyPad(pointsXLocal, xGm[ptrXLeft], copyParamsX, padParams);
58: 141:         for (int32_t pointIdx = 0; pointIdx < numBatchPointsY; pointIdx++) {
59: 152:             CompareScalar(maskUint8, distLocal, r, CMPMODE::LT, numBatchPointsAlignedX);
60: 154:             pointIdxAbs = pointIdx + ptrYLeft;
61: 155:             Duplicate(indexYTensor, pointIdxAbs, numBatchPointsAlignedX);
62: 156:             CreateVecIndex(indexXTensor, ptrXLeft, numBatchPointsAlignedX);
63: 157:             GatherMask(indexXTensor, indexXTensor, maskUint32, true, numBatchPointsX, {1, 1, 0, 0}, selectCnt);
64: 160:             if (selectCnt > maxNumNeighbors) {
65: 161:                 selectCnt = maxNumNeighbors;
66: ```
67: 
68: - 它定死的维度（与 E1 完全同构，可当"作者意图"的独立第二源）：
69:   - **窗** = 只把本批 x 搬进 UB（L124 基址 `ptrXLeft`、长度 `numBatchPointsX`）⇒ 同批闭窗；
70:   - **起点/输出序** = `CreateVecIndex(indexXTensor, ptrXLeft, …)` 生成**从 `ptr_x[b]` 起的升序全局号**，`GatherMask` 按掩码压缩**保序** ⇒ 升序前 K；
71:   - **坐标系** = row1 全局（L156 基址 `ptrXLeft`）、row0 全局（L154–155 `pointIdx + ptrYLeft`）；
72:   - **选K** = `GatherMask` 出 `selectCnt` 后**才**截断到 `maxNumNeighbors`（L160–161），且 `ignore` 这套 kernel 压根没有；
73:   - **边界** = `CMPMODE::LT`（L152）严格小于；配套 host `kernels/op_host/radius.cpp:52` 原文
74:     `r = r * r; // Setting the radius to the square of the original radius can save one square root calculation when calculating the distance between two points.`
75:     ⇒ 比较的是 `d2 < r²`。
76: - 附：`docs/api/context/radius.md`（57 行，本地快照 `_driving/docs__api__context__radius.md`）逐字：
77:   - L8 `给定两组点的二维坐标X和Y，对于Y当中每一个点y，求X当中所有与y在同一个batch内，且距离在半径r之内的点的索引。`
78:   - L15 `…如果半径r内的x点数量大于max_num_neighbors，则只按索引顺序返回前max_num_neighbors个x点的索引。`
79:   - L17 `…shape为[2, num_neighbors]。num_neighbors表示所有邻居的总数，只有在算子完成计算之后才能获取它的数值大小。`
80:   ⇒ **同批 + 按索引顺序前 K** 被官方文档明文写出；输出是**紧凑边表**，不是定槽位。
81: 
82: ### E3 ★★★★☆ `cann/ops-gnn` 官方 golden（已由 `goldenhunt` 取回，本轮回读核对）
83: - 本地快照：`build/goldenhunt/ops-gnn-radius-golden.py`（2264 B，sha256 `df63633b…`）
84: - 逐字摘录（`radius_cpu`，无 ptr 版）：
85: 
86: ```
87: 21:         dist = diff.pow(2).sum(1)
88: 22:         neighbors = (dist <= r * r).nonzero(as_tuple=False).flatten()
89: 23:         if ignore_same_index:
90: 24:             neighbors = neighbors[neighbors != i]
91: 25:         for n in neighbors[:max_num_neighbors].tolist():
92: 26:             rows.append(i)
93: 27:             cols.append(int(n))
94: ```
95: 
96: - `full_neighbors`（带 batch 版）逐字：
97: 
98: ```
99: 47:         mask = bx == by[q].item()
100: 49:             mask = mask & (idx != q)
101: 55:         full[q] = valid_idx[dist2 <= r2].tolist()
102: ```
103: 
104: - 它定死的维度：**剔除** = 全局号 `idx != q`（L49）、且**剔除发生在 `[:max_num_neighbors]` 之前**（L23–25）⇒ 被剔除项不占 K 名额；
105:   **窗** = `bx == by[q]`「batch 标签交集」（L47），ptr 连续时**等价于同批闭窗**；
106:   **坐标系** = row0/row1 都全局；**输出序** = `nonzero()` 天然升序；**边界** = `<=`（L22、L55）。
107: - 附 `python/ops_gnn/radius.py`：`batch_x/batch_y` 经 `torch.bucketize` 变 `ptr_x/ptr_y` ⇒ 批标签必连续 ⇒ 闭窗等价。
108: 
109: ### E4 ★★☆☆☆ 8 月社区任务书（同族官方任务书，非本赛题）
110: - 本地快照：`build/refhunt/_cann/radius_task_doc.md`（原 dataset 路径 `cann-ops-competitions/04_tasks/01_community-task-2026/docs/202608/radius_task_doc.md`，177 行）
111: - 逐字：L5 `…对 y 中每点，找 x 中距离 < r 的所有邻居（上限 max_num_neighbors）。`；L11 `- 距离：**欧氏距离**（‖x-y‖ < r）`；L12 `- 超出 max_num_neighbors 时 **随机** 采样邻居（与 GPU 一致，非确定性）`；L13 `- 输出：edge_index [2, E]`
112: 
113: ### E5 ★★☆☆☆ 反证方：别队的"注释口径"断言（**唯一支持批内局部号的外部语句**）
114: - 本地快照：`build/refhunt/_doc48.md`（原 dataset：`docs_analysis.jsonl` 里的 `逐行对照_大佬代码\48_我方radius与poisson逐行.md`，176 行；分析对象是别队自己的 813 行 kernel `cand/hist8788` 与 393 行 `agent/local`）
115: - 逐字（第 115 行，全句）：
116: 
117: > `2. **【注释与代码矛盾①】radius row1 索引口径**（cand:708 vs 714/721）。注释说"row1 写批内局部索引 j - ptr_x[b]"，代码实际写 `jg = p + i`（全局索引）到 dst1。注释描述的是 golden 口径，代码写的是全局 j——二选一是对的，但两者并存说明这段经历过口径摇摆，正式版必须消除歧义。`
118: 
119: - 判读：**这是一条二手断言，不是 golden 原文**——它引用的是"别队 kernel 里的注释"，而那句"注释描述的是 golden 口径"是分析者的推断，没有任何 golden 源码支撑。
120:   同文档 L289 也是同一套说法（`radius 两版关系：agent/local（393 行）→ cand/hist8788（813 行）彻底重写…`）。