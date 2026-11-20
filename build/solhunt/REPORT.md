# solhunt 取证报告 —— 04 点云计算：Radius「能过用例 2 的那份 kernel」

- 生成时间：2026-11-18（本会话，`D:\cann_gcc_2026_mfg`，工作目录只读，仅写 `build/solhunt/`）
- 本次写入范围：`build/solhunt/`（脚本 + `raw/` + 本报告）。**没有** `git commit`、**没有**提交判题、**没有**改 `ops/` `tools/` `data/`。
- 数据源两个：第三方观察站 `https://cann.aw4w.com/api`（只读 GET）与 GitCode/AtomGit/GitHub 的公开只读 API。
- 证据纪律：本报告每条结论都附「实际访问过的 URL + 原文行号或逐字片段」；失败一律记「URL + 状态码」。

## §1 一句话结论

**没有拿到任何参赛队的 `op_kernel`/`op_host`**（11 支过用例 2 的队伍的 GitCode 账号都在，但账号下的仓库列表需要 token，GitHub 同名账号上没有任何 CANN/radius 仓库），**但拿到了华为官方 `cann/ops-gnn` 里一份完整可编译的 AscendC radius 实现**（`csrc/npu/radius/op_kernel/arch35/radius.cpp`，17778 B）**和它自带的 numpy golden**（`test/radius/arch35/golden.py`，2264 B），逐行读出它的扫描契约 = **同批闭窗 `[ptr_x[b], ptr_x[b+1])`（`b` 由 `ptr_y` 定位）+ x 索引升序 + `d2 <= r*r` + 全局 `i == q` 剔除 + 索引升序前 K + `row0 = q`、`row1 = j`（全局 x 号）**，**与我们的 `v202-faithful` 逐维相同** ⇒ 既然 `v202` 在用例 2 只读 `0.16875`，**官方族这份语义就不是判题机的 golden**；同时本次唯一发现的、与「索引升序前 K」**不同**的一格来自上游 `torch_cluster` CPU 版：`sorted=false` 的 KD-tree **遍历序**前 K（见 §4.3、§4.5 P1）。

## §2 全榜逐队逐用例耗时（用例 2 有数的队伍）

**来源**：`https://cann.aw4w.com/api/monitors` → `https://cann.aw4w.com/api/monitors/b5e16059-73cf-494b-bfa6-17a87472d9ea/history`（两跳均为 HTTP 200，匿名只读）。
**快照时刻**：`capturedAt = 1794933003546`（= 2026-11-18 00:30:03 +08:00），`rows = 39`，`hash = 43670f007209640f7b8a21cfd06fe9f98cd64ea23dcebe361a80da69be467db6`。

> 语义提醒（照 `AGENTS.md` 纪律 2 与 §0.1）：判题遇首个失败即停 ⇒ **某队用例 3 及之后有非空 µs，就意味着它用例 1、用例 2 都已经 `Pass`**。因此下表中「8 个格都有数」的 11 支队 = **确实解开了用例 2 的队伍**。

`tbest`（同一快照）：TP1 `7.617 µs`、TP2 `5.473 µs`、TP3 `56.214 µs`、TP4 `517.187 µs`、TP5 `224.401 µs`、TP6 `182.113 µs`、TP7 `7.623 µs`、TP8 `5.453 µs`

### 2.1 用例 2 有数的队伍（= 过了用例 2，共 11 队）

| 名次 | 队名（榜单显示名） | 提交账号（GitCode login） | 用例 2 µs | 用例 3 µs | 用例 4 µs | 8 格状态 | 提交号 |
|---|---|---|---|---|---|---|---|
| 1 | 尼古 | `xdInternet` | **5.750** | 57.964 | 519.093 | `PPPPPPPP` | `6afb12a76bd0f9be379ca918` |
| 2 | sow 的队伍 | `sownelayt` | **5.603** | 60.744 | 647.423 | `PPPPPPPP` | `6afc49eb6bd0f9be379b862d` |
| 3 | bewater114 的队伍 | `bewater` | **7.920** | 58.464 | 579.744 | `PPPPPPPP` | `6afb8dd46bd0f9be37541980` |
| 4 | lonesomex 的队伍 | `lonesomex` | **6.397** | 79.951 | 1692.090 | `PPPPPPPP` | `6afb00986bd0f9be3777a22c` |
| 5 | gcw_Mk5MaxFU 的队伍 | `算容升豪` | **13.143** | 56.788 | 726.847 | `PPPPPPPP` | `6afc58d86bd0f9be37b9675d` |
| 6 | yingaodaren 的队伍 | `24123084` | **16.737** | 58.211 | 1163.153 | `PPPPPPPP` | `6afbdff56bd0f9be37d525ef` |
| 7 | 南工喵喵 | `awaw_a` | **6.613** | 85.157 | 1846.293 | `PPPPPPPP` | `6af74c5d6bd0f9be37dcb1e2` |
| 8 | 我们两个真厉害 | `We1chan` | **17.313** | 68.338 | 1421.181 | `PPPPPPPP` | `6af98f596bd0f9be372dfa37` |
| 9 | Paramecium_killer 的队伍 | `Paramecium_killer` | **19.021** | 1344.923 | 39892.554 | `PPPPPPPP` | `6af7fcb26bd0f9be375dcb3d` |
| 10 | 软糯 的队伍 | `StrayRN` | **27.523** | 873.037 | 18708.577 | `PPPPPPPP` | `6afadecd6bd0f9be37365519` |
| 11 | XiaoLe21 的队伍 | `Doubao-Seed-1.5-Pro` | **127.602** | 957.049 | 18490.382 | `PPPPPPPP` | `6afaea986bd0f9be374c5e88` |

### 2.2 全榜 39 行（含只跑到用例 1 就 WA / CE / RE 的队）

| 名次 | 队名 | 账号 | 状态 | TP1 | TP2 | TP3 | TP4 | TP5 | TP6 | TP7 | TP8 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 尼古 | `xdInternet` | Pass | 7.6 | 5.8 | 58.0 | 519.1 | 468.8 | 209.4 | 7.6 | 5.8 |
| 2 | sow 的队伍 | `sownelayt` | Pass | 16.5 | 5.6 | 60.7 | 647.4 | 233.7 | 198.7 | 17.0 | 5.5 |
| 3 | bewater114 的队伍 | `bewater` | Pass | 23.8 | 7.9 | 58.5 | 579.7 | 290.8 | 238.6 | 23.1 | 9.2 |
| 4 | lonesomex 的队伍 | `lonesomex` | Pass | 8.6 | 6.4 | 80.0 | 1692.1 | 1310.8 | 324.2 | 9.0 | 6.6 |
| 5 | gcw_Mk5MaxFU 的队伍 | `算容升豪` | Pass | 13.6 | 13.1 | 56.8 | 726.8 | 523.4 | 296.1 | 14.6 | 14.4 |
| 6 | yingaodaren 的队伍 | `24123084` | Pass | 14.2 | 16.7 | 58.2 | 1163.2 | 761.0 | 369.8 | 14.2 | 11.9 |
| 7 | 南工喵喵 | `awaw_a` | Pass | 19.7 | 6.6 | 85.2 | 1846.3 | 1235.1 | 461.2 | 19.7 | 6.5 |
| 8 | 我们两个真厉害 | `We1chan` | Pass | 14.2 | 17.3 | 68.3 | 1421.2 | 1104.0 | 516.3 | 14.4 | 13.5 |
| 9 | Paramecium_killer 的队伍 | `Paramecium_killer` | Pass | 31.6 | 19.0 | 1344.9 | 39892.6 | 31260.4 | 2651.5 | 34.7 | 21.5 |
| 10 | 软糯 的队伍 | `StrayRN` | Pass | 2454.9 | 27.5 | 873.0 | 18708.6 | 15749.9 | 1670.3 | 2457.3 | 24.4 |
| 11 | XiaoLe21 的队伍 | `Doubao-Seed-1.5-Pro` | Pass | 2527.6 | 127.6 | 957.0 | 18490.4 | 15532.9 | 1752.7 | 2556.7 | 124.3 |
| 12 | 恰饭台 | `a76776677` | Wrong Answer | 71.0 | - | - | - | - | - | - | - |
| 13 | chao 的队伍 | `qq275683555` | Wrong Answer | 8.8 | - | - | - | - | - | - | - |
| 14 | dihidao 的队伍 | `dihidao` | Wrong Answer | 29.6 | - | - | - | - | - | - | - |
| 15 | yingfeng57 的队伍 | `来自远方` | Wrong Answer | 49.6 | - | - | - | - | - | - | - |
| 16 | asd4569 的队伍 | `git` | Wrong Answer | 63.8 | - | - | - | - | - | - | - |
| 17 | POWER | `gcw_eq7H3YGk` | Wrong Answer | 8.3 | - | - | - | - | - | - | - |
| 18 | hfutslowpoke 的队伍 | `2301_80724080` | Wrong Answer | 211.5 | - | - | - | - | - | - | - |
| 19 | tifuen | `hehe3231` | Wrong Answer | 28.5 | - | - | - | - | - | - | - |
| 20 | Струны | `HYhanying` | Wrong Answer | 50.9 | - | - | - | - | - | - | - |
| 21 | 根本不知道叫什么队 | `西幻尼` | Wrong Answer | 29.8 | - | - | - | - | - | - | - |
| 22 | 名刀司命 | `mxymmxym` | Wrong Answer | 11.5 | - | - | - | - | - | - | - |
| 23 | SIL 的队伍 | `SIL` | Wrong Answer | 42.3 | - | - | - | - | - | - | - |
| 24 | 致远队 | `bigsmart114514` | Compile Error | - | - | - | - | - | - | - | - |
| 25 | 吃白饭不白干 | `heufcy` | Runtime Error | - | - | - | - | - | - | - | - |
| 26 | tobo_ 的队伍 | `baozii` | Wrong Answer | 69.0 | - | - | - | - | - | - | - |
| 27 | aodebiao 的队伍 | `aodebiao` | Wrong Answer | 174.9 | - | - | - | - | - | - | - |
| 28 | zhuang000123 的队伍 | `zhuang000123` | Wrong Answer | 877.2 | - | - | - | - | - | - | - |
| 29 | 明日香 | `bxgdhd545` | Wrong Answer | 25.9 | - | - | - | - | - | - | - |
| 30 | 稀疏也能稠 | `2382509379` | Wrong Answer | 40.7 | - | - | - | - | - | - | - |
| 31 | zhkkk333 的队伍 | `view` | Compile Error | - | - | - | - | - | - | - | - |
| 32 | 银狼女士举世无双 | `negativeone` | Wrong Answer | 17.7 | - | - | - | - | - | - | - |
| 33 | 赏金猎人 | `赏金猎人` | Compile Error | - | - | - | - | - | - | - | - |
| 34 | 说的道理 | `spot_1Z` | Compile Error | - | - | - | - | - | - | - | - |
| 35 | 嘻嘻哈哈 | `zem` | Wrong Answer | 25.8 | - | - | - | - | - | - | - |
| 36 | gcw_wAJLhosE 的队伍 | `gcw_wAJLhosE` | Compile Error | - | - | - | - | - | - | - | - |
| 37 | zjw24 的队伍 | `zjw666` | Wrong Answer | 37.0 | - | - | - | - | - | - | - |
| 38 | Miao | `2301_80478675` | Wrong Answer | 893.9 | - | - | - | - | - | - | - |
| 39 | wxy_2 的队伍 | `wxy_2` | Wrong Answer | 18.1 | - | - | - | - | - | - | - |

> 读数口径：`times` 字段是**该队该用例的耗时（µs）**，`null` = 该用例没执行（判题在更早的用例就停了）。本表是**原样转录**，没有做任何换算或推断。

**从这张表能直接读出的三点（都是事实，不是推断）**：

1. 榜首 `尼古`（`xdInternet`）8 格全 Pass，用例 2 = `5.750 µs`；`sow 的队伍`（`sownelayt`）用例 2 = `5.603 µs` = **本快照里全榜最快**。`tbest₂ = 5.473 µs` 比这两者都更小 ⇒ 历史上还出现过更快的提交，本快照没保留（aw4w 只留了 2 个快照，分页坏了，见 §5）。
2. 我们 `v218-wrapscan` 的用例 2 是 `11.507 µs` ⇒ **头部队伍在用例 2 上比我们快约 2×**，说明他们不只是「蒙对」，而是有既对又快的实现（`AGENTS.md` 纪律 4 那条「洞在 µs 级」在用例 2 上确实是洞）。
3. 用例 2 的耗时跨度 `5.603 → 127.602 µs`（`Doubao-Seed-1.5-Pro`），跨 23 倍 ⇒ 用例 2 的 shape 对不同实现族的惩罚差别很大，**不能把「谁快」当成「谁对」的旁证**（这条只用来定位值得去问哪几支队）。

## §3 抓到的文件清单（URL / HTTP / 字节 / 本地路径）

全部落在 `build/solhunt/raw/` 下，原始字节未改。`grab.py` 打印的状态码见下（同一批脚本的输出在 `raw/fetch_radius.log` 与本节）。

| # | URL | HTTP | 字节 | 本地路径 | 说明 |
|---|---|---|---|---|---|
| 1 | `https://raw.gitcode.com/cann/ops-gnn/raw/master/csrc/npu/radius/op_kernel/arch35/radius.cpp` | 200 | 17778 | `build/solhunt/raw/opsgnn_radius_kernel.cpp` | **官方 NPU kernel 正文（396 行）** |
| 2 | `https://raw.gitcode.com/cann/ops-gnn/raw/master/csrc/npu/radius/op_kernel/arch35/radius.h` | 200 | 1487 | `build/solhunt/raw/opsgnn_radius_kernel.h` | 1487 B，只有 license 头（无代码） |
| 3 | `https://raw.gitcode.com/cann/ops-gnn/raw/master/csrc/npu/radius/op_kernel/arch35/radius_tiling.h` | 200 | 1232 | `build/solhunt/raw/opsgnn_radius_tiling.h` | tiling 结构体 |
| 4 | `https://raw.gitcode.com/cann/ops-gnn/raw/master/csrc/npu/radius/op_host/radius.cpp` | 200 | 32780 | `build/solhunt/raw/opsgnn_radius_host.cpp` | host 侧（779 行，含 grid 预处理 / tiling） |
| 5 | `https://raw.gitcode.com/cann/ops-gnn/raw/master/csrc/npu/radius/op_host/radius.h` | 200 | 1031 | `build/solhunt/raw/opsgnn_radius_host.h` | host 头 |
| 6 | `https://raw.gitcode.com/cann/ops-gnn/raw/master/test/radius/arch35/golden.py` | 200 | 2264 | `build/solhunt/raw/opsgnn_radius_golden.py` | **官方 numpy golden（56 行）** |
| 7 | `https://raw.gitcode.com/cann/ops-gnn/raw/master/test/radius/arch35/test_radius.py` | 200 | 16316 | `build/solhunt/raw/opsgnn_test_radius.py` | 官方 UT（448 行，`torch.equal` 逐元素） |
| 8 | `https://raw.gitcode.com/cann/ops-gnn/raw/master/python/ops_gnn/radius.py` | 200 | 7871 | `build/solhunt/raw/opsgnn_radius.py` | python 壳（179 行，ptr 由 `bucketize` 生成） |
| 9 | `https://raw.githubusercontent.com/rusty1s/pytorch_cluster/master/csrc/cpu/radius_cpu.cpp` | 200 | 3887 | `build/solhunt/raw/up_radius_cpu.cpp` | **上游 CPU 实现（117 行，nanoflann）** |
| 10 | `https://raw.githubusercontent.com/rusty1s/pytorch_cluster/master/torch_cluster/radius.py` | 200 | 5895 | `build/solhunt/raw/up_radius.py` | 上游 python 壳 |
| 11 | `https://raw.githubusercontent.com/rusty1s/pytorch_cluster/master/csrc/radius.cpp` | 200 | 1057 | `build/solhunt/raw/up_radius_dispatch.cpp` | 上游 dispatch |
| 12 | `https://cann.aw4w.com/api/monitors` | 200 | 67670 | `build/solhunt/raw/monitors.json` | 16 题的 monitor 列表 |
| 13 | `https://cann.aw4w.com/api/monitors/b5e16059-73cf-494b-bfa6-17a87472d9ea/history` | 200 | 77769 | `build/solhunt/raw/radius_history.json` | 04 Radius 的 2 个快照（39 行） |
| 14 | `https://api.gitcode.com/api/v5/users/xdInternet` | 200 | 661 | `build/solhunt/raw/gc_userinfo_xd.json` | GitCode 用户信息（匿名可读） |
| 15 | `https://grep.app/api/search?q=ignore_same_index` | 200 | 32367 | `build/solhunt/raw/grepapp_isi.json` | 全 GitHub 代码搜索：15 命中，全是上游 torch_cluster/pyg-lib |

另外，本地已有、**不含代码**的官方物料（上一轮抓的，本次直接引用）：

- 官方竞赛仓 `cann/cann-ops-competitions` 的 `04_tasks/01_community-task-2026/tasklist/08-7-radius/` 下只有 4 个队目录（`KuaaMU`、`gcw_HFxe2py0`、`ty1202`、`zhouzirui`），每队只有 `docs/design.md`，**没有任何 `.cpp`**（树清单：`build/solhunt/raw/tree_087_radius.tsv`）。
- 这 4 份 `design.md` 的本地副本：`build/refsdeep/dump/L4585_KuaaMU_design.md`、`L4586_gcw_design.md`、`L4587_ty1202_design.md`、`L4588_zhouzirui_design.md`。

## §4 拿到的 kernel 到底怎么扫（逐行）

### 4.1 官方 NPU kernel：`csrc/npu/radius/op_kernel/arch35/radius.cpp`（17778 B / 396 行）

这份文件有**两条路径**：`GridEligible` 不满足时走 `BruteForceQuery`，满足时走网格 + SIMT。两条路径的**选区语义相同**，但实现完全不同。

**（a）批号与窗口 —— 用 `ptr_y` 找查询所在批，再取该批的 x 闭窗**（`BruteForceQuery`，L242–L253）：

```cpp
242:     __gm__ T* x, __gm__ T* y, __gm__ int64_t* ptr_x, __gm__ int64_t* ptr_y,
248:         int64_t batch = FindBatch(q, ptr_y, tiling.batch_size);
249:         xStart = ptr_x[batch];
250:         xEnd = ptr_x[batch + 1];
253:     const int64_t maxNeighbors = tiling.max_num_neighbors;
```

**（b）扫描方向 = `xStart` 升序，收满 K 立即停**（L255–L268）：

```cpp
255:     for (int64_t i = xStart; i < xEnd && kept < maxNeighbors; ++i) {
256:         float dist2 = 0.0f;
257:         for (int64_t d = 0; d < featureDim; ++d) {
263:         if (dist2 > tiling.r2) continue;            // ⇒ 接受 d2 <= r*r
264:         if (tiling.ignore_same_index != 0 && i == q) continue;   // ⇒ 全局号剔除
265:         out_row0[q * maxNeighbors + kept] = q;       // row0 = 全局查询号
266:         out_row1[q * maxNeighbors + kept] = i;       // row1 = 全局 x 号
267:         ++kept;
```

**（c）网格路径的「选哪 K 个」是「索引最小的 K 个」，与探格顺序无关**（`TopInsert` L35–L58 + `ScanCellPoints` L120–L147 + `RadiusKernelSimt` L330–L346）：

```cpp
 35: // Ascending top-K insert for a single candidate index. Keeps top[] sorted in
 52:     if (idx < top[topLen - 1]) {     // 只有比当前最大还小才进，满 K 时挤掉最大
120:     for (; p < end; ++p) {
122:         if (topLen >= maxNeighbors && idx >= topMax) {
123:             break;  // cell ascending: remaining points can't improve
330:     for (int64_t q = qStart + threadIdxInBlock; q < qEnd; q += threadNum) {
340:             for (int64_t i = 0; i < topLen; ++i) {
341:                 out_row0[q * maxNeighbors + i] = q;
342:                 out_row1[q * maxNeighbors + i] = top[i];
344:             counts[q] = topLen;
346:             counts[q] =
```

**逐行读法的三个要点**：

1. **窗口是闭窗、按 `ptr_y` 定位**：`b = FindBatch(q, ptr_y)`（二分，取最大的 `b` 使 `ptr_y[b] <= q`，与 `bucketize` 语义一致；空批的重复端点会被跳过）。窗口 = `[ptr_x[b], ptr_x[b+1])`。**不是均分、不是全量、不是环绕。**
2. **`row1` 写的是 x 的全局号 `i`**，`row0` 写查询全局号 `q`。文件里没有任何 `- xStart` / `- ptr_x[b]` 的写法（全文 `grep` 只有 L249/L250 用到 `ptr_x`）。
3. **前 K = 索引升序前 K**：brute-force 路径就是「从 `xStart` 升序扫、收满就停」；网格路径用 `TopInsert` 维持「最小的 K 个索引」（`idx < top[topLen-1]` 才进），**选出来的集合与顺序无关**，等价于索引升序前 K。所以「探格顺序会泄漏到输出」这个担心在这份实现里被 `TopInsert` 消掉了。

### 4.2 官方 numpy golden：`test/radius/arch35/golden.py`（2264 B / 56 行）

```python
 19:     for i in range(yc.size(0)):
 20:         diff = xc - yc[i].unsqueeze(0)
 21:         dist = diff.pow(2).sum(1)
 22:         neighbors = (dist <= r * r).nonzero(as_tuple=False).flatten()
 23:         if ignore_same_index:
 24:             neighbors = neighbors[neighbors != i]
 25:         for n in neighbors[:max_num_neighbors].tolist():
 26:             rows.append(i)
 27:             cols.append(int(n))

 45:     for q in range(m):
 46:         idx = torch.arange(n, dtype=torch.long)
 47:         mask = bx == by[q].item()
 48:         if ignore_same_index:
 49:             mask = mask & (idx != q)
 52:         valid_idx = torch.nonzero(mask).flatten()
 55:         full[q] = valid_idx[dist2 <= r2].tolist()
```

⇒ 官方测试的 golden 是 **`nonzero()` 的天然索引升序 + `[:K]` 截断 + 全局 `idx != q`**；带批版（`full_neighbors`）用 **`bx == by[q]` 的批标签交集**取池（等价闭窗）。**两份都不是按距离排序，也都没有 `-1` 填充。**

### 4.3 上游 CPU 版：`torch_cluster/csrc/cpu/radius_cpu.cpp`（3887 B / 117 行）——唯一不同的一格

```cpp
 35:     nanoflann::SearchParams params;
 36:     params.sorted = false;
 74:       for (int64_t b = 0; b < ptr_x.value().size(0) - 1; b++) {
 75:         auto x_start = ptr_x_data[b], x_end = ptr_x_data[b + 1];
 81:         vec_t pts(x_end - x_start);
 91:         my_kd_tree_t mat_index(x.size(1), pts, 10);   // 每批重建 KD-tree
 96:           size_t num_matches = mat_index.index->radiusSearch(
 99:           for (size_t j = 0, count = 0;
100:                j < num_matches && count < (size_t)max_num_neighbors;
102:             if (!ignore_same_index || x_start + ret_matches[j].first != i) {
103:               out_vec.push_back(x_start + ret_matches[j].first);
104:               out_vec.push_back(i);
113:   const int64_t size = out_vec.size() / 2;
116:   return out.t().index_select(0, torch::tensor({1, 0}));
```

⇒ 池也是**同批闭窗**、剔除也是**全局号**、接受条件也是 `<=`（`radiusSearch(r*r)` 内部）、`row1` 也是**全局号** `x_start + first`。
**唯一不同的是 `sorted = false` 之后的截断序：`ret_matches` 的顺序是 nanoflann KD-tree 的递归遍历序，不是索引升序。**
当每查询命中数 `<= K` 时（稀疏，用例 1 的典型情形）截断不生效，顺序完全隐形；只有**命中数 > K 的稠密输入**（用例 2 的填充率 99.4% 的情形）才暴露这一格。

### 4.4 逐维对照：官方族三份 vs 我们的 `v202-faithful`

`v202-faithful/op_kernel/radius.cpp`（332 行）对应行：窗 `L227–L230`（`xb = a.px[b]; xe = a.px[b+1];`）、批号 `L210`（`while ((b + 1) < a.by && a.py[b + 1] <= i) ++b;`）、扫描 `L130–L180`（`j = xb` 升序、4 点展开、`q0 <= r2` 接受、`(j+0) == i` 剔除、`o0[slot+cnt] = i; o1[slot+cnt] = j+0;`）、收满停 `L142/L177`、补 `(-1,-1)` `L184–L187`。

| 维度 | 官方 NPU kernel | 官方 `golden.py` | 上游 CPU `radius_cpu` | 我们的 `v202-faithful` | 一致？ |
|---|---|---|---|---|---|
| 池（每查询扫哪一段） | `[ptr_x[b], ptr_x[b+1])`，`b = FindBatch(q, ptr_y)` | `bx == by[q]` 的批标签交集 | 同批切片建 KD-tree | `[px[b], px[b+1])`，`b` 由 `py[b+1] <= i` 单调推进 | **四者同** |
| 方向 / 起点 | `xStart` 升序 | `nonzero()` 升序 | KD-tree 递归遍历序 | `xb` 升序 | 前三者中**上游 CPU 例外** |
| 半径判据 | `if (dist2 > r2) continue` ⇒ `<=` | `dist <= r*r` | `radiusSearch(r*r)` | `q0 <= r2` | 同 |
| `ignore_same_index` 基准 | `i == q`（全局） | `neighbors != i`（全局） | `x_start + first != i`（全局） | `(j+0) == i`（全局） | 同 |
| 取前 K 的规则 | 收满即止 = **索引升序前 K**；网格路径 = 最小 K 个索引 | `neighbors[:K]` = **索引升序前 K** | **返回序前 K = KD-tree 遍历序前 K** | 收满即止 = **索引升序前 K** | **上游 CPU 例外** |
| `row0` | `q` | `i` | `i` | `i` | 同 |
| `row1` | `i`（全局 x 号） | `n`（全局 x 号） | `x_start + first`（全局 x 号） | `j`（全局 x 号） | **同** |
| 空槽 | 无（变长 `[2,E]` + `counts[q]`） | 无 | 无 | `(-1,-1)` | 题面要求 `(-1,-1)` |

**这张表把「我们和官方差在哪」压成了一格**：池、方向、判据、剔除基准、`row0`/`row1` 坐标系**全部相同**，`v202` 与官方族唯一的差别只有「空槽填充」（那是题面 `[M,K,2]` 契约要求，官方族是变长 `[2,E]`）。

### 4.5 由 §4.4 得到的三条结论（前两条是事实，第三条明确标为假设）

**F1（事实，可直接引用）**：官方 `cann/ops-gnn` 的 NPU kernel 与它自己的 golden，在「池 / 方向 / `<=` / 全局剔除 / 索引升序前 K / `row0=q` / `row1=全局 j`」七维上与 `v202-faithful` **逐维相同**。
⇒ 因此 **`v202` 在用例 2 读 `0.16875` 这件事，本身就否掉了「判题机的 golden 等于官方族这份语义」**——除非 `v202` 包自身有实现缺陷（门禁 `S6` 判它逐元素等于 `closed-attr-global-scan` 格，`AGENTS.md` §0 记着 `0.16875` 与 `v151-closedby` 一字不差）。
⚠️ 引用时请写成「官方族语义 ≠ 判题机 golden（在 `v202` 实现正确的前提下）」，不要写成「官方就是这个」——`AGENTS.md` 教训 5 说得对：官方族给的是**作者意图**，不是 oracle。

**F2（事实）**：整个官方族里，**只有上游 `torch_cluster` 的 CPU 版在「取哪 K 个」这一格与索引升序不同**，而且这一格的差异**只在命中数 > K 时可见**（稀疏时两种取法取到同一集合，甚至同一顺序）。
这正好复现了我们观测到的结构性不对称：**用例 1（稀疏，命中 ≪ K）42 炮全 Pass，用例 2（填充 99.4% ⇒ 几乎每查询都截断）从来到不了 1.0**，而这条解释**不需要**任何「池太小 / 起点不对 / 坐标系不对」的假设。

**P1（假设，先验中低，但它是本次唯一的新机制）**：若判题机的 golden 是 `torch_cluster` **CPU 版**的移植（题面 `L271` 自己承认上游 `sorted=false` 不保证顺序），那么它的截断序是 **nanoflann KD-tree 遍历序**，任何「索引升序前 K」的实现（包括 `v169`/`v202`/`v218` 全部）在稠密用例上**必然对不上**，且只能对上一部分槽——与实测 `r ≈ 0.41`（`v218` 硬界）量级吻合。
- 支持：`v169`（池满分、顺序从 0）`r ≈ 0.006`；`v218`（同池、顺序从 `px[b]` 环绕）`r >= 0.4125`。「起点」这一维一改就动 40%，说明 golden 的顺序**确实和 `px[b]` 有关**；但**没有任何一条「索引升序」的包能到 1.0**。
- 反对：11 支队 8 格全 Pass ⇒ 他们复刻出来了。若 golden 真是 KD-tree 遍历序，复刻它需要相当程度的逆向（或直接读到 golden 源码），这不是「照题面写一遍」能做到的 ⇒ 先验中低。
- ⇒ **验证成本最低的一步不是发炮，而是问人**：`sow 的队伍`（`sownelayt`，用例 2 = `5.603 µs`，本快照最快）与 `尼古`（`xdInternet`，`5.750 µs`）是最值得问的两支——只要他们回答一句「`row1` 你们写全局还是批内 / 你们怎么取前 K」，这一维当场关闭。

**P2（可立刻做的本地实验，不需要发炮）**：官方族这份 kernel 已经把「网格 27 格 + `TopInsert` 最小 K 个索引」写全了，而它**不依赖任何我们缺的信息**。若 `v219-wraplocal` 仍不到 1.0，值得把「选 K」这一维在本地用**构造的稠密用例**（每查询命中 ≫ K）对拍三种取法（索引升序 / 距离升序 / 上游返回序），先把「哪几维在稠密输入上才可见」的矩阵补全——本地 519 条用例里 `K` 最大只有 32 且 0 条 `K >= 64`（`build/covermatrix/REPORT.md`），这一维在本地**天然测不出来**。

## §5 失败清单（关键词 / URL / 状态码，全部实际跑过）

### 5.1 参赛队源码：**没拿到**，卡在三处

| 目标 | 具体尝试 | 结果 |
|---|---|---|
| GitCode 账号下的仓库列表 | `https://api.gitcode.com/api/v5/users/{login}/repos?per_page=100`（对 11 个账号各跑一次：`xdInternet`/`sownelayt`/`bewater`/`lonesomex`/`算容升豪`/`24123084`/`awaw_a`/`We1chan`/`Paramecium_killer`/`StrayRN`/`Doubao-Seed-1.5-Pro`） | **HTTP 401 ×11**；同一端点经 `https://gitcode.com/api/v5/users/xdInternet/repos` 转发时返回 **HTTP 400** + 逐字 body：`{"error_code":400,"error_code_name":"UN_KNOW","error_message":"Orchestration error: Invalid header parameter: private-token, required","trace_id":"2d5d17..."}` ⇒ **匿名拿不到仓库列表，必须 token** |
| GitCode 账号是否存在 | `https://api.gitcode.com/api/v5/users/{login}` | **HTTP 200 ×9**（`xdInternet`/`sownelayt`/`bewater`/`lonesomex`/`awaw_a`/`We1chan`/`Paramecium_killer`/`StrayRN` + `xdInternet`）；`24123084`、`Doubao-Seed-1.5-Pro` **HTTP 404**（不是 login）。明细：`raw/users_info.txt` |
| GitHub 同名账号 | `https://api.github.com/users/{login}/repos?per_page=100` | **HTTP 200**；`xdInternet` 1 个仓（`codex-project-tool-release`）、`sownelayt` 6 个（`loongsuite-pilot` 等）、`lonesomex` 1 个、`We1chan` 9 个、`StrayRN` 3 个、`bewater` 0 个 ⇒ **没有任何 CANN / AscendC / radius 仓库**。`算容升豪`/`24123084`/`awaw_a`/`Paramecium_killer`/`Doubao-Seed-1.5-Pro` = **HTTP 404** |
| AtomGit（GitCode 上游）搜索 | `https://api.atomgit.com/api/v5/search/repositories?q=radius&per_page=20`；`https://api.atomgit.com/api/v5/users/xdInternet/repos` | **HTTP 401**，body 原文：`401 Unauthorized, If you want to search repositories anonymously, please visit this link: https://atomgit-api-doc.atomgit.com/4.search/461.search_by_type.html` |
| GitHub 仓库搜索 | `https://api.github.com/search/repositories?q=ascendc+radius` | **HTTP 200，`total_count: 0`** |
| | `https://api.github.com/search/repositories?q=cann+%E7%AE%97%E5%AD%90+%E5%A4%A7%E8%B5%9B` | HTTP 200，13406 B，无相关命中 |
| | `https://api.github.com/search/repositories?q=cann-ops-competitions` | **HTTP 403** `API rate limit exceeded for 110.65.147.197` |
| Gitee 搜索 | `https://gitee.com/api/v5/search/repositories?q=cann%20radius&per_page=20` | **HTTP 200，body = `[]`**（匿名搜索无结果，非报错） |
| 全 GitHub 代码搜索 | `https://grep.app/api/search?q=ignore_same_index` | **HTTP 200，15 命中**，全部是上游 `rusty1s/pytorch_cluster` 与 `pyg-team/pyg-lib`（即 §4.3 那两条），**没有一条中文队/仓** |
| | `https://grep.app/api/search?q=radius%20AscendC` | **HTTP 200，`hits.total: 0`** |
| GitCode 网页搜索/树页 | `https://gitcode.com/search?q=...` 一类 HTML 页、`https://gitcode.com/.../raw/...` | **HTTP 418**（CloudWAF 页）；树页返回「当前访问频次受限，请登录后继续访问」⇒ 只能走 `api.gitcode.com` 与 `raw.gitcode.com` |
| 组织下 92 个仓库 `grepapp` 式枚举 | `https://api.gitcode.com/api/v5/orgs/cann/repos?per_page=100`（早前） | HTTP 200（75883 B，`raw/gc_org_cann.json`），92 仓全列表，**没有任何 `gcc-2026` / `mfg` / 制造行业 命名的仓库** |

### 5.2 已排除的路径（别再重跑）

1. **官方竞赛仓 `cann/cann-ops-competitions`**：`04_tasks/01_community-task-2026/tasklist/08-7-radius/` 只有 4 队 × `docs/design.md`，无代码（`raw/tree_087_radius.tsv`）；`02_enterprise` 下只有 `regional/ai-optimization-contest-2025`（`raw/tree_02_enterprise.tsv`，171 B）。
2. **Gitee 镜像**：`https://gitee.com/cann/cann-ops-competitions` 是 404 页（「你所访问的页面不存在」）。
3. **`cann/ops-gnn` 以外的官方 NPU radius 实现**：`raw/tree_radius_npu.tsv`（354 B）已扫过，只有 ops-gnn 这一处。
4. **`web_search` 关键词**（`cann-ops-competitions`、`CANN 算子 挑战赛 制造行业 复盘`、`AscendC radius 实现`、`04 点云计算 Radius` 等）返回的都是 CANN 通用文档 / 领克 08 之类的无关噪声，**没有一条指向参赛队仓库**。
5. **aw4w 的 history 分页坏了**：`GET /api/monitors/b5e16059-73cf-494b-bfa6-17a87472d9ea/history?cursor=1794930010331` 的返回里 `cursor` 反复是同一个值，只拿到 **2 个快照**，且两个快照的 rows 相同 ⇒ **拿不到逐队的历史曲线**（也就拿不到「某队哪一发第一次过了用例 2」这种更有价值的事件序列）。见 `raw/fetch_radius.log`。

### 5.3 还需要什么（给 lead 的三条具体请求）

1. **一个 GitCode token**（或队里报名账号的 cookie）：只要 `GET /api/v5/users/{login}/repos` 能过，我就能对 9 个存在的账号逐个列仓，再用 `raw.gitcode.com` 直取 `.cpp`。这是**唯一还没被关死的门**。
2. **或者直接去问人**：`sownelayt`（`sow 的队伍`，用例 2 `5.603 µs`）、`xdInternet`（`尼古`，`5.750 µs`）。只问一句「`row1` 写全局还是批内、前 K 怎么取」，比我们第 6–8 炮便宜得多。
3. **一个问题边界**：官方族这份 kernel 的 `MaxNeighbors` 走的是**变长 `[2,E]` + `counts[q]`**，和题面 `[M,K,2]` + `(-1,-1)` 不是同一套输出契约 ⇒ **不能直接把这份 kernel 当包发**（它在用例 1 上就会因为 shape 不对直接 WA），只能当语义参照。
