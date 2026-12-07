# 2026 电力行业算子专场（决赛）仓库蒸馏

- 仓库：`https://gitcode.com/cann/elec-ops-inspection`，`git clone` 全量落盘于 `build/elecops/_repo`
  （commit `cba7961 CI 添加StaticCheck_md_check检查项`，14.3 MB / 1511 文件，**未删除，保留复查**）。
- 方式：**只克隆 + 只读**。未执行仓内任何脚本，未跑 `fire_pkg.py` / `cannjudge.py submit`，未对仓做任何 git 写操作。
- 原文副本：`build/elecops/ref/<算子>_<队>/`（整目录原样拷贝，含 `op_host` / `op_kernel` / `tiling_key_*.h`）。
  本文所有引用写成 `ref/...:行号`，同时给出仓内相对路径；**引用一律逐字，未取到原文的条目不写**。
- 一句话结论（先看这个）：**全仓没有任何「点云 / kNN / voxel / 半径查询」算子**；离我们 `04 Radius` 最近的
  是 `treelinemindistance`（查询球半径剪枝 + 64 查询 × 段块向量化 + `GatherMask` 解交错 + 掩码只在块级回读一次），
  它的**结构**正是 §0.2 里「query-tile 向量化 + 把 V→S 从每查询一次降到每批一次」的完整真机实现。

---

## §1 仓库总览

顶层（`_repo/`）：

| 目录/文件 | 内容 |
|---|---|
| `2026_elec_operator_competition/` | 专场本体：`preliminary/`（预赛）+ `final/`（决赛），各含 `problems/` 与 `submissioins/`（**原文拼写如此**，`i` 多一个） |
| `operators/` | 只有一行 README：新算子统一放这里 |
| `docs/` | 3 个模板：`operator-readme-template.md` / `operator-test-plan-template.md` / `operator-change-note-template.md` |
| `.agents/` | `knowledge/`（`registry.yaml` + `tools/validate_kb.py`）、`skills/`（6 个 skill） |
| `.gitcode/workflows/` | `elec-ops-inspection_action.yml`（PR 流水：PreBuild → CodeCheck → …）、`staticcheck_action.yml` |
| `optimized_transducer/`、`unique_v3/` | 仓库自带两个**已发布**算子（语音 RNN-T loss/softmax、UniqueV3 排序） |

**规模与目录实况（实测）**

- 预赛 `submissioins/`：**34 队**；决赛 `submissioins/`：**14 队**。
- `problems/` 两个目录里**都只有一个单行 README**（`决赛problem算子目录` / `预赛problem算子目录`）——
  **没有题面、没有测试用例、没有判分脚本**。
- 决赛 14 队**全部**只提交同一个算子，目录名大小写不一：
  `fuseddisconnectorkptsoftargmax` / `FusedDisconnectorKeypointSoftArgmax` / `fuseddisconnectorkeypointsoftargmax`
  ⇒ **决赛题 = FusedDisconnectorKeypointSoftArgmax（3×3 卷积 + 温度 Softmax + 2D Soft-Argmax 融合）**，不是我们的 Radius。
- 预赛 34 队出现过的算子（去重）：`pinv`、`det`/`linalgdet`、`eigh`、`lstsq`、`solve`、`swiglu`、
  `firecandidatedecodefusion`、`safetybeltviolationgeometry`、`splineconv`、`treelinemindistance`。
  其中 `jnu_operators-selling` 的 `code/` 直接就是 `op_host|op_kernel|CMakeLists.txt`（少一层算子目录）。

---

## §2 ★ 点云 / 邻域类算子：**全仓无此类算子**（给检索证据）

**结论**：仓库里**没有**任何实现「n 点 + m 查询 + 半径/最近邻/K 邻居」的算子。
与几何/空间沾边的只有两个，语义都不是点-点邻域查询：

| 算子 | 实际语义 | 为什么不是我们的题 |
|---|---|---|
| `treelinemindistance` | 点到**线段**最小距离（树/线段集合 + 查询点），带 Hilbert 空间键、球半径剪枝、区间认证 | 点是**查询**、候选是线段；但只要把"线段"换成"点"，**它的剪枝/压实/解交错骨架可以整套搬** ⇒ 见 §5、§8 |
| `safetybeltviolationgeometry` | 人体框 × 锚点框的几何关系（阈值判定、folded 宽表） | 框-框，不是点集 |

**关键词命中计数（`_repo` 全仓 `grep -c`，文件数/命中数）**

| 关键词 | 文件 | 命中 | 说明 |
|---|---|---|---|
| `knn` / `KNN` | 0 | 0 | **零** |
| `topk` / `TopK` | 0 | 0 | **零**（`unique_v3` 里也没有 topk 命名） |
| `voxel` / `Voxel` | 0 | 0 | **零** |
| `radius` / `Radius` | 5 | 5 | 全在 `treelinemindistance`（`queryRadius` 变量 + `Sqrt(queryRadius,...)`） |
| `ball` | 7 | 7 | 同上，注释里的"球" |
| `neighbor` | 8 | 8 | `splineconv` 里 2 处是注释；其余在 `optimized_transducer` |
| `point` / `Point` | 303 | — | 绝大多数是 `Endpoint`/`pointSegment` 等标识符 |
| `cloud` | 8 | 8 | 无点云算子，全是 `Cloud` 无关词 |
| `grid` | 31 | — | 无栅格索引算子 |
| `dist2` | 1 | 1 | 唯一一处，在 `treelinemindistance` |
| `distance` | 94 | — | `treelinemindistance` 为主 |

⇒ 本节按约定**空手**：没有可直接抄的"真实通过判题机的点云半径算子"。
可抄的是 `treelinemindistance` 的**空间剪枝 + 批量压实骨架**（§5 全是它的原文）。

---

## §3 ★ Host tiling 横表（`算子 | 轴数 | 轴 | blockDim 公式 | workspace | 特化判据`）

> 全部逐字取自 host `.cpp`；"轴数"= `ASCENDC_TPL_SEL_PARAM(...)` 实参个数，轴名= `tiling_key_*.h` 里
> `ASCENDC_TPL_*_DECL` 的名字。**这是本仓最值钱的一张表：19 份提交各自的编译期切法。**

| 算子（队） | 轴数 | 轴 | blockDim 公式（原文） | workspace（原文） | 特化判据 |
|---|---|---|---|---|---|
| `pinv`（whu_hyosungsink） | **10** | `DT_A, COMPACT, TAIL, WAVE, LOCAL, GROUP, PIPELINE, WINDOW, CUBE, RECT` | `std::min<uint64_t>(batch,platform.GetCoreNumAiv())`（L42）；`COMPACT⇒platform.GetCoreNumAiv()`（L181）、`PIPELINE⇒launchCores + batch`（L227）、`WINDOW⇒(windowWorkers+1)*batch`（L241）、`CUBE⇒pairedTotal/2`（L282）、另 `(t->batch*13+1)/2`（L308） | `GetLibApiWorkSpaceSize()+pinv::RectWorkspaceFloats(batch,rows,cols)*sizeof(float)`（L43-44） | `rows/cols/batch`、`r8=(rows+7)/8*8`、`k8`、`rtol=max(m,n)*1.1920928955078125e-7f`；COMPACT 路径 `ws[0]=0` |
| `det`（ecjtu_dihidao） | 2+2 | `(dtype, selectedRoute)`（L162）；另一处 `(DT_A, LD_BATCH)`（L622/L652） | `std::min<int32_t>(platform.GetCoreNumAiv(), 40)`（L228）；`SetBlockDim(18U)`（L348）、`SetBlockDim(12U)`（L354）、`(useColumnGroups?columnGroup:4U)*batch`（L507）、`selectedGroup*(pad11?12U:groups)`（L610）、`SetBlockDim(8U)`（L636）、`SetBlockDim(2U)`（L746） | `std::max<size_t>(GetLibApiWorkSpaceSize(),16U*1024U*1024U)+batch*(32U*208U+72U)*8U`（L272-273）；某路 `+= 1048576U`，trace 路 `+= 4194304U` | **shape 阶梯 + 每 case 一个 `LD_BATCH` 常量**（56/58/39/38/35/41/63/108/60）；`s.n == 200 && s.batch >= 13U && s.batch <= 20U`；`s.batch==3U && s.numCoresAiv>=18U` |
| `det`（zju_liantian） | 3 | `DT_A, KERNEL_PATH, ORDER` | `c->SetBlockDim(t->blocks)`（L82） | 有用户区 ⇒ `GetLibApiWorkSpaceSize()+user_ws_floats*sizeof(float)`；否则 `workspaces[0]=0u` | `N/BATCH` 决定 `KERNEL_PATH`、`ORDER` |
| `eigh`（xdInternet） | 2 | `dt_a, tpl_mode` | `uint32_t num_aiv = platform.GetCoreNumAiv()`（L224） | **`workspaces[0] = 0u;`（纯 UB 路）** | `GetCoreMemSize(CoreMemType::UB, ub_bytes)` 算 UB 预算；`stride=(n+7u)&~7u` |
| `lstsq`（qunzhongjia） | 2 | `DT_A, CASE_ID`（L124）／`(0U, caseId)`（L80-94） | `batches*coresPerBatch`，其中 `coresPerBatch = caseId==3U?8U:(caseId==6U?10U:1U)`；另一路 `groups` | `coresPerBatch==1U ⇒ [0]=0`（L88）；否则 `LibApi+batches*(32768U+matrixSize)*sizeof(float)`，`matrixSize = caseId==3U?256U*264U:200U*200U` | `caseId 0/3/6/7` + `m==n && batches<=cores`；`PAR=true ⇒ CASE_ID=7U` |
| `solve`（snnu） | — | — | — | 「workspace = 系统保护区 + 用户区」（L17-27 头注释逐字） | 头注释还写了 `GetInputShape/GetOutputShape` 返回 `StorageShape*`、`ASCENDC_TPL_SEL_PARAM` 必须在 kernel 为 `template<typename DT_A>` 时补回 |
| `swiglu`（ceprei_Tnx） | 4 | `DT_INPUT_X, CUBE_MODE, ACTIVE_BLOCKS, STATIC_D` | `tiling->blockDim`（多处）与 `used` | **`workspace[0]=0`**，注释原文：`Pure Vector has no Cube or intermediate GM planes.` | 数字 `SetTilingKey(vectorKey)` + `if (m==…&&n==…)` 阶梯；**`EnvI()` 读 getenv（本项目禁用）** |
| `swiglu`（jnu_operators-selling） | **6** | `DT_INPUT_X, CALC_MODE, DIM_TAG, TAIL_CODE, PAD_BLOCKS, ROW_WAVES` | `context->SetBlockDim(tiling->cores)` | 三分支：`[0]=0` / `[0]=32` / `LibApi+cores*tileRows*tileCols*((DIM_TAG==14\|\|17\|\|26\|\|27)?8:4)`（L516 起） | `DIM_TAG` 0..31 枚举 + 每分支 ladder；`SetTilingKey(5)`/`(4U)`/`GetTilingKey()==4U` |
| `swiglu`（cuhksz_op-Lesem） | 4 | `DT_INPUT_X, CUBE_MODE, ACTIVE_BLOCKS, STATIC_D` | — | — | — |
| `firecandidatedecodefusion`（nju） | 2 | `DT_RAW_PRED, compiledReuse` | `c->SetBlockDim(cores)` | **`c->GetWorkspaceSizes(1)[0] = 0;`（L59）** | **硬编码 shape→魔数 key**：`0xc300U/0xc380U/0xb300U/0xb500U/0xb501U/0xb280U/0x7b2eU/0x7b34U/0xb240U`；`batches==4 && n==4097U && actualAvailable>=20U` ⇒ `{16388U,4097U,832U}` |
| `safetybeltviolationgeometry`（xjtu_delicate02） | **8** | `DT_PERSON_BOXES, DT_OUTPUT, THRESHOLD_KIND, TILE_CLASS, ADDRESS_PLAN, BROADCAST_PLAN, FLOAT_METADATA_PLAN, REPEAT_ADDRESS_PLAN` | `launchCores`（L128）/`foldedLaunch`（L165）/`8U`（L289,295,320,323）/`genericWorkers`（L302） | **`context->GetWorkspaceSizes(1)[0]=0;`（L425）** | **`tileClass=62U+t->batch/64U`（L323，把 batch 按 64 分桶变成编译期常量）**；`if(platform.GetCoreNumAiv()>=8U)` |
| `splineconv`（jnu_op-dhltat） | **8** | `MODE, DIM, DEG, CI, CO, ES, NN, INPUT_T` | `context->SetBlockDim(launchWorkerCount)`（L497），`launchWorkerCount = GroupedLaunchWorkerCount(dispatch.requestedBlockCount, vectorCoreCount)` | 仅 `dispatch.mode == kDirectOutputMode && data->usePrivateEdgeBuckets` 时 `entriesPerOwner*sizeof(int64_t)*data->workerCount` | `MODE`∈{`kGeneralSingleMode`,`kCachedFloatSingleMode`,`kCachedCoordinateSingleMode`,`kDirectOutputMode`}；`DIM = MODE==kGeneralSingleMode?2:dimensionCount`；`NN = (hintFamily? (inputBytes+63)/64 : inputBytes/kUbAlignmentBytes)`；注释原文 `// Keep original resource/workspace/launch decisions; specialize only the key.` |
| `splineconv`（xjtu_qingmeng） | **8** | `DT_X, SCHEDULE, PADDED_ROWS, EDGE_MODE, NODE_LOG, FULL_WORKERS, HALF_WORKERS, HALF_MEAN_MODE` | `context->SetBlockDim(data->blocks)`（L311） | `LibApi + …`（L312 起） | `SCHEDULE` 策略枚举 + `PADDED_ROWS`/`NODE_LOG` 量化 |
| `treelinemindistance`（xjtu_qingmeng） | 3 | `DT_TREE_POINTS, SCHEDULE(1..32), RESIDENT_OWNERS(0..8)` | `std::min(cores,(tiling->blocks+7U)/8U*8U)`（L223） | 按 case 分支（见 L224 起） | `SelectSmallTiles` 设 `schedule=1, segmentLog=3, paddedSegments=8` 并按 2 的幂加宽；`tiling->pointTile` |
| `fuseddisconnectorkptsoftargmax`（nju） | 2 | `dtype, route` | `route==3 ? std::min({40u, available, t->batch*4u}) : …`（L173） | `route==3 ? 0 : LibApi + user` | 4 条 route（含 FP32 兜底） |
| `fuseddisconnectorkptsoftargmax`（xdInternet） | 2 | `dt, out.modeCode` | `context->SetBlockDim(td->activeCores)`（L439） | `userWsBytes`（按 mode 可为 0） | `modeCode` + `activeCores` 由 host 算 |
| `fuseddisconnectorkptsoftargmax`（SZKT_SZKT） | 3 | `DT_FEAT, SHAPE_ID, UNIT_TAU` | — | — | **`SHAPE_ID` 直接把 shape 编成轴**（本仓最露骨的"shape 当编译期常量"） |
| `fuseddisconnectorkptsoftargmax`（zju_liantian） | 2 | `ROUTE, DT_FEAT` | — | — | ROUTE 0 通用 FP32 兜底 + 1 零权重快检 + 2/3 双 FP16 重组，**异常数值自动回退 ROUTE 0** |
| `pinv`（beizhi） | 3 | `DT_A, LARGE, WIDTH` | — | — | — |
| `det`（NCEPU_jiejiejie） | 6 | `DT_A, USE_CUBE, PADDED_N, ONE_ROUND, STATIC_BATCH` | — | — | — |
| `solve`（zju_ruby0451） | 3 | `dt, taskMode, nValue` | — | — | `nValue` = n 当轴 |
| `pinv`（zju_FalseShare） | 2 | `DT_A, KERNEL_PATH` | `c->SetBlockDim(t->blocks)`（L126） | — | — |

**三个可直接搬到我们身上的读法**

1. **轴数不是罪**：`pinv` 10 轴、4 个队 6~8 轴，都在判题机上跑过；但 `safetybelt` 的 8 轴里
   有 4 个是"打包标志位"（`ADDRESS_PLAN/BROADCAST_PLAN/FLOAT_METADATA_PLAN/REPEAT_ADDRESS_PLAN`），
   而 `treeline` 只用 3 轴（dtype + 策略 + 驻留 owner 数）就拿到 1.31 MB 的 kernel。
   ⇒ **轴要选"改变算法形状"的量**（策略、行块、owner 数、K 档、D），不要选"实现细节开关"。
2. **`workspace=0` 在真机上是常态而不是例外**：`eigh`(xdInternet)、`lstsq`(PAR/单核路)、`firedecode`(nju 恒 0)、
   `swiglu`(ceprei 纯 Vector)、`swiglu`(jnu 静态小向量)、`safetybelt`(xjtu 恒 0)、`splineconv`(非 direct-output 路)
   **都有显式 `[0]=0` 分支**。⇒ 我们"workspace 严格 = 0"不是畸形要求，本仓 7 处先例支持。
   （反例：`det`(ecjtu) 把 `max(LibApi, 16 MB)` 当前缀，那是他们自己的口径，**不能拿来质疑我们自己的 1.1 ms 惩罚事实**。）
3. **`blockDim` 的真机上限口径一致**：`det`(ecjtu) 写 `std::min<int32_t>(GetCoreNumAiv(), 40)` ⇒ 判题平台 AIV = 40，
   与我们 `blockDim=40(ms)/20(µs)` 的拓扑假设**对得上**。

---

## §4 ★ Tiling key 多轴原文（≥3 个不同算子，逐字）

原文整份已拷到 `ref/<算子>_<队>/op_kernel/tiling_key_*.h`。下面按"轴数"从少到多各引一份**完整文件**，
再补一份"最大枚举量"的头部。

### §4.1 三轴 + 每行一个 Kernel 类型 + 条件编译筛轴 —— `treelinemindistance`（xjtu_qingmengyaxinghe）

路径：`ref/treeline_xjtu_qingmeng/op_kernel/tiling_key_tree_line_min_distance.h`（140 行，6 122 B）

```cpp
20: ASCENDC_TPL_ARGS_DECL(TreeLineMinDistance,
21:     ASCENDC_TPL_DATATYPE_DECL(DT_TREE_POINTS, C_DT_FLOAT, C_DT_FLOAT16),
22:     ASCENDC_TPL_UINT_DECL(SCHEDULE, 5, ASCENDC_TPL_UI_LIST, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32),
23:     ASCENDC_TPL_UINT_DECL(RESIDENT_OWNERS, 4, ASCENDC_TPL_UI_LIST, 0, 1, 2, 3, 4, 5, 6, 7, 8),
24: );
```

```cpp
38: ASCENDC_TPL_SEL(
39:     ASCENDC_TPL_ARGS_SEL(
40: #if TREE_FILTER_NATIVE_DTYPE
41: #if TREE_BUILD_M1_LEAF_ENTRY
42:         ASCENDC_TPL_DATATYPE_SEL(DT_TREE_POINTS, C_DT_FLOAT),
43: #else
44:         ASCENDC_TPL_DATATYPE_SEL(DT_TREE_POINTS, C_DT_FLOAT16),
45: #endif
46: #else
47:         ASCENDC_TPL_DATATYPE_SEL(DT_TREE_POINTS, C_DT_FLOAT, C_DT_FLOAT16),
48: #endif
49:         ASCENDC_TPL_UINT_SEL(SCHEDULE, ASCENDC_TPL_UI_LIST, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20),
50:         ASCENDC_TPL_UINT_SEL(RESIDENT_OWNERS, ASCENDC_TPL_UI_LIST, 0),
51:         ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY),
52:     ),
53: #if !TREE_FILTER_NATIVE_DTYPE || TREE_BUILD_M1_LEAF_ENTRY
54:     ASCENDC_TPL_ARGS_SEL(
55:         ASCENDC_TPL_DATATYPE_SEL(DT_TREE_POINTS, C_DT_FLOAT),
56:         ASCENDC_TPL_UINT_SEL(SCHEDULE, ASCENDC_TPL_UI_LIST, 21),
57:         ASCENDC_TPL_UINT_SEL(RESIDENT_OWNERS, ASCENDC_TPL_UI_LIST, 0),
58:         ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_MIX_AIV_1_0),
59:     ),
60: #endif
```

```cpp
95: #if TREE_BUILD_M1_LEAF_ENTRY
96:     ASCENDC_TPL_ARGS_SEL(
97:         ASCENDC_TPL_DATATYPE_SEL(DT_TREE_POINTS, C_DT_FLOAT),
98:         ASCENDC_TPL_UINT_SEL(SCHEDULE, ASCENDC_TPL_UI_LIST, 20),
99:         ASCENDC_TPL_UINT_SEL(RESIDENT_OWNERS, ASCENDC_TPL_UI_LIST, 1, 2, 3, 4, 5, 6, 7, 8),
100:         ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY),
101:     ),
```

文件尾的注释就是"策略表"本身（逐字）：

```
126: // Schedule 8 handles the full single-point reduction domain.
128: // Schedule 9 gives one point tile to each active vector core.
130: // Schedules 10/11 pack one residual segment; 12/13 pack 2..8 residual segments.
132: // Schedule14 handles native Half single-point batches with multiple segments.
134: // Schedule15 handles native FP32 single-segment four-row point tiles.
136: // Schedules16/17 retain the small and bounded-cache resources.
137: // Float schedules18/19/22 isolate the576-coefficient prefix cache and its tail layouts.
138: // Half schedules18/19 hold resident8x32 and32x64 pair arenas.
140: // Schedule20 pairs the two FP32 single-point error-free differences.
```

**可搬的四点**：① `ASCENDC_TPL_KERNEL_TYPE_SEL(...)` 必须是 `ASCENDC_TPL_ARGS_SEL(...)` 的**最后一个参数**——这
是本仓被真实提交过的写法（我们 AGENTS.md §4(a) 引的 `pinv` 先例，这里是第二个独立先例，且**同一文件里
`AIV_ONLY` 与 `MIX_AIV_1_0` 混用**）；② **一个 ARGS_SEL 行可以同时列多个取值**（L49 列了 20 个 SCHEDULE），
即"20 个 key 共享一行"；③ **`RESIDENT_OWNERS` 这种"形状派生的量"可以直接当编译期轴**（0..8）；
④ 用 `#if` 在 key 表里做筛选是为了**压编译时间**（`TREE_FILTER_NATIVE_DTYPE`），这是"轴很多但不想全展开"的解法。

### §4.2 十轴全 BOOL + 三种 Kernel 类型混排 —— `pinv`（whu_hyosungsink）

路径：`ref/pinv_whu_hyosungsink/op_kernel/tiling_key_linalg_pinv.h`（26 行，4 712 B，**全文**）

```cpp
1: #pragma once
2: #include "ascendc/host_api/tiling/template_argument.h"
3: ASCENDC_TPL_ARGS_DECL(LinalgPinv,
4:     ASCENDC_TPL_DATATYPE_DECL(DT_A, C_DT_FLOAT),
5:     ASCENDC_TPL_BOOL_DECL(COMPACT, 0, 1),
6:     ASCENDC_TPL_BOOL_DECL(TAIL, 0, 1),
7:     ASCENDC_TPL_BOOL_DECL(WAVE, 0, 1),
8:     ASCENDC_TPL_BOOL_DECL(LOCAL, 0, 1),
9:     ASCENDC_TPL_BOOL_DECL(GROUP, 0, 1),
10:     ASCENDC_TPL_BOOL_DECL(PIPELINE, 0, 1),
11:     ASCENDC_TPL_BOOL_DECL(WINDOW, 0, 1),
12:     ASCENDC_TPL_BOOL_DECL(CUBE, 0, 1),
13:     ASCENDC_TPL_BOOL_DECL(RECT, 0, 1),
14: );
15: ASCENDC_TPL_SEL(
16:     ASCENDC_TPL_ARGS_SEL(ASCENDC_TPL_DATATYPE_SEL(DT_A, C_DT_FLOAT), ASCENDC_TPL_BOOL_SEL(COMPACT, 0), ASCENDC_TPL_BOOL_SEL(TAIL, 0), ASCENDC_TPL_BOOL_SEL(WAVE, 0, 1), ASCENDC_TPL_BOOL_SEL(LOCAL, 0), ASCENDC_TPL_BOOL_SEL(GROUP, 0), ASCENDC_TPL_BOOL_SEL(PIPELINE, 0), ASCENDC_TPL_BOOL_SEL(WINDOW, 0), ASCENDC_TPL_BOOL_SEL(CUBE, 0), ASCENDC_TPL_BOOL_SEL(RECT, 0), ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_MIX_AIV_1_0),),
17:     ASCENDC_TPL_ARGS_SEL(... ASCENDC_TPL_BOOL_SEL(LOCAL, 1) ... ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY),),
18:     ASCENDC_TPL_ARGS_SEL(... ASCENDC_TPL_BOOL_SEL(TAIL, 1) ... ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY),),
19:     ASCENDC_TPL_ARGS_SEL(... ASCENDC_TPL_BOOL_SEL(COMPACT, 1), ASCENDC_TPL_BOOL_SEL(TAIL, 0, 1) ... ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY),),
20:     ASCENDC_TPL_ARGS_SEL(... ASCENDC_TPL_BOOL_SEL(GROUP, 1), ASCENDC_TPL_BOOL_SEL(PIPELINE, 0, 1) ... ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_MIX_AIV_1_0),),
21:     ASCENDC_TPL_ARGS_SEL(... ASCENDC_TPL_BOOL_SEL(GROUP, 1), ASCENDC_TPL_BOOL_SEL(PIPELINE, 1), ASCENDC_TPL_BOOL_SEL(WINDOW, 1) ... ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_MIX_AIV_1_0),),
22:     ASCENDC_TPL_ARGS_SEL(... ASCENDC_TPL_BOOL_SEL(CUBE, 1) ... ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_MIX_AIC_1_2),),
23:     ASCENDC_TPL_ARGS_SEL(... ASCENDC_TPL_BOOL_SEL(PIPELINE, 1), ASCENDC_TPL_BOOL_SEL(CUBE, 1) ... ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_MIX_AIC_1_2),),
24:     ASCENDC_TPL_ARGS_SEL(... ASCENDC_TPL_BOOL_SEL(RECT, 1) ... ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY),),
25:     ASCENDC_TPL_ARGS_SEL(... ASCENDC_TPL_BOOL_SEL(WAVE, 1) ... ASCENDC_TPL_BOOL_SEL(CUBE, 1) ... ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_MIX_AIC_1_2),),
26: );
```

（L17-25 只省写了与前一行相同的 `...` 段，**它省掉的是逐字重复的同一串 `ASCENDC_TPL_BOOL_SEL(轴, 值)`**；
完整逐字在 `ref/pinv_whu_hyosungsink/op_kernel/tiling_key_linalg_pinv.h`。）

**可搬的点**：**10 个 BOOL 轴 + 10 行 SELECT + 每行自带 kernel type**，是全仓最干净的"多轴 = 多策略"范本；
而且它证明 **BOOL 轴 + `AIV_ONLY` 混排可以真实提交**（第 15/17/18/19/24 行都是 `AIV_ONLY`）。

### §4.3 六轴、564 行纯 key 枚举（一轴一个 bit 宽度） —— `swiglu`（jnu_operators-selling）

路径：`ref/swiglu_jnu_operators-selling/op_kernel/tiling_key_swi_glu.h`（564 行，29 697 B，**全仓最大**）

```cpp
17: ASCENDC_TPL_ARGS_DECL(SwiGlu,
18:     ASCENDC_TPL_DATATYPE_DECL(DT_INPUT_X, C_DT_FLOAT16),
19:     ASCENDC_TPL_UINT_DECL(CALC_MODE, 3, ASCENDC_TPL_UI_LIST, 0, 1, 2, 3, 4, 5, 6, 7),
20:     ASCENDC_TPL_UINT_DECL(DIM_TAG, 5, ASCENDC_TPL_UI_LIST,
21:         0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31),
22:     ASCENDC_TPL_UINT_DECL(TAIL_CODE, 4, ASCENDC_TPL_UI_LIST, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11),
23:     ASCENDC_TPL_UINT_DECL(PAD_BLOCKS, 4, ASCENDC_TPL_UI_LIST, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15),
24:     ASCENDC_TPL_UINT_DECL(ROW_WAVES, 4, ASCENDC_TPL_UI_LIST, 0, 4, 5, 6, 7, 8),
25: );
26:
27: ASCENDC_TPL_SEL(
28:     ASCENDC_TPL_ARGS_SEL(
29:         ASCENDC_TPL_DATATYPE_SEL(DT_INPUT_X, C_DT_FLOAT16),
30:         ASCENDC_TPL_UINT_SEL(CALC_MODE, ASCENDC_TPL_UI_LIST, 3),
31:         ASCENDC_TPL_UINT_SEL(DIM_TAG, ASCENDC_TPL_UI_LIST, 18),
32:         ASCENDC_TPL_UINT_SEL(TAIL_CODE, ASCENDC_TPL_UI_LIST, 10, 11),
33:         ASCENDC_TPL_UINT_SEL(PAD_BLOCKS, ASCENDC_TPL_UI_LIST, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10),
34:         ASCENDC_TPL_UINT_SEL(ROW_WAVES, ASCENDC_TPL_UI_LIST, 4, 5, 6, 7, 8),
35:         ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_MIX_AIC_1_2),
36:     ),
```

**可搬的点**：**轴的 bit 宽度必须写**（`CALC_MODE, 3` = 3 bit 装 0..7；`DIM_TAG, 5` 装 0..31）；
一行的多个 `UI_LIST` 值是**笛卡尔积**——L30-34 那一行 = 5×2×11×5 = 550 个实例，
这就是它为什么 29 697 B：**它是"我想要 550 个特化"，不是"我写了 550 次"**。
我们的 `tiling_key_radius.h` 只有 1 轴（`DT_X`），这段是本仓"怎么合法地把 K 档 / D / 命中密度做成轴"的模板。

---

## §5 ★ Kernel 技法逐字原文（全部来自 `treelinemindistance`，xjtu_qingmengyaxinghe）

> 选它的唯一理由：它是全仓**唯一**一个"半径 + 空间剪枝 + 批量压实 + 取下标"的完整实现，
> 而且结构上就是我们要的"64 查询铺进向量宽度、V→S 只在块级发生一次"。
> 原文整目录：`ref/treeline_xjtu_qingmeng/`（1.31 MB / 62 文件）。

### §5.1 ★★★ 用 `ORDER_VALUE_INDEX` 一次拿到「值+下标」对，**不必回读标量**

`op_kernel/batch/tree_batch_certify_refined_body_return.h:142`

```cpp
142: WholeReduceMin(record_,FixedFewW(0),8,1,1,1,8,ReduceOrder::ORDER_VALUE_INDEX);PipeBarrier<PIPE_V>();
143:             Gather(offset_,record_.template ReinterpretCast<int32_t>(),outputOffset_.template ReinterpretCast<uint32_t>(),4U,1);PipeBarrier<PIPE_V>();
144:             Muls(offset_,offset_,int32_t(4),1);PipeBarrier<PIPE_V>();
145:             Gather(tileIdx_.template ReinterpretCast<float>(),record2_,offset_.template ReinterpretCast<uint32_t>(),0U,1);PipeBarrier<PIPE_V>();
```

`ORDER_VALUE_INDEX` 把 `(min值, 其下标)` **交错**写进 `dst` 的相邻 lane ⇒ 后面用 `Gather` 按计算出的偏移去取对，
**全程没有 `GetValue`**。对照 `tree_batch_batch_few_compensated_add2.h:461` 同一写法接 `Gather`+`Brcb`+`Compare`。

### §5.2 ★★★ `GatherMask` 用 `src1Pattern = 1 / 2` 做**无代价解交错**（奇偶拆分）

`op_kernel/batch/tree_batch_process_abs.h:450-451`（`tree_batch_search_spatial_static_state.h:219-220` 逐字相同）

```cpp
450: GatherMask(tileLo_,record_,uint8_t(1),GatherMaskParams(1,2,8,0));
451: GatherMask(tileIdx_.template ReinterpretCast<float>(),record_,uint8_t(2),GatherMaskParams(1,2,8,0));PipeBarrier<PIPE_V>();
```

语义：`record_` 里是**交错**的 `(lo, idx)` 对；`src1Pattern=1` 取偶位 lane ⇒ 全是 `lo`，`2` 取奇位 ⇒ 全是 `idx`。
**两条指令把 64 lane 的交错对拆成两个 32 lane 的连续向量，零标量、零 `GetValue`。**
这正是我们 `(i, id)` 跨行重排（AGENTS §0.7 第 (d) 条说 `v838` 死在这里）的现成解法。

**配套：tensor 掩码压实 + `rsvdCnt` 回读计数**（一个块只回读一次标量）

`op_kernel/batch/tree_batch_packed_process.h:332`

```cpp
332: GatherMask(refined_,work_,mask_[chunkBegin*8].template ReinterpretCast<uint32_t>(),true,groupChunks*64,GatherMaskParams(1,1,8,1),kept);PipeBarrier<PIPE_V>();
```

`op_kernel/batch/tree_batch_prune_spatial_static_state_set_mask_norm2.h:81`

```cpp
81: GatherMask(packed,SpatialPruneW(1),predicate.template ReinterpretCast<uint32_t>(),true,COEFFICIENTS,GatherMaskParams(1,1,8,1),kept);PipeBarrier<PIPE_V>();
```

（`true` = reduceMode/压缩模式，第 7 参 `kept` = `rsvdCnt`。⇒ **压实 + 取个数一条指令，标量回读 1/块**。）

### §5.3 ★★★ 剪枝不改 winner 语义：**被剪掉的置 `+inf`**

`op_kernel/batch/tree_batch_search_spatial_static_state.h:515-516`

```cpp
515: CompareScalar(predicate,SpatialPruneW(1),float(int32_t(segments)),CMPMODE::LT,COEFFICIENTS);PipeBarrier<PIPE_V>();
516: Select(SpatialPruneW(1),predicate,SpatialPruneW(4),__builtin_inff(),SELMODE::VSEL_TENSOR_SCALAR_MODE,COEFFICIENTS);PipeBarrier<PIPE_V>();
```

⇒ **不许"把被剪的删掉再重排"，而是"把它变成 +inf 留在原位"** ⇒ 扫描序、下标、first-K 契约全不变。
这是我们 `04 Radius`「按 x 升序取前 K」唯一安全的剪枝表达方式。

### §5.4 ★★ 一个标量 vs 32/64 lane：`Brcb` 广播 + **`RepeatStride = 0`**（不回读、不重播）

`op_kernel/batch/tree_batch_search_spatial_static_state.h:337-356`（半径/包围盒下界的完整算法）

```cpp
337:         Duplicate(SpatialPruneW(4),0.0F,64);Duplicate(SpatialPruneW(3),0.0F,64);PipeBarrier<PIPE_V>();
340:         Brcb(broadcast,center,6,BrcbRepeatParams(1,8));PipeBarrier<PIPE_V>();
341:         SetMaskNorm();SetVectorMask<float,MaskMode::NORMAL>(uint64_t(32));
342:         Sub<float,false>(SpatialPruneW(0),compactP_,broadcast,uint64_t(64),6,BinaryRepeatParams{1,1,0,8,4,8});
343:         Abs<float,false>(SpatialPruneW(1),compactP_,uint64_t(64),6,UnaryRepeatParams{1,1,8,4});PipeBarrier<PIPE_V>();
344:         SetVectorMask<float,MaskMode::NORMAL>(uint64_t(8));
345:         Abs<float,false>(broadcast,broadcast,uint64_t(64),6,UnaryRepeatParams{1,1,8,8});PipeBarrier<PIPE_V>();
346:         SetVectorMask<float,MaskMode::NORMAL>(uint64_t(32));
347:         Add<float,false>(SpatialPruneW(1),SpatialPruneW(1),broadcast,uint64_t(64),6,BinaryRepeatParams{1,1,0,8,8,8});PipeBarrier<PIPE_V>();
348:         for(uint32_t axis=0;axis<3;++axis) {
349:             MulAddDst<float,float,false>(SpatialPruneW(4),SpatialPruneW(0)[axis*128],SpatialPruneW(0)[axis*128],uint64_t(64),2,BinaryRepeatParams{1,1,1,4,8,8});
350:             MulAddDst<float,float,false>(SpatialPruneW(3),SpatialPruneW(1)[axis*128],SpatialPruneW(1)[axis*128],uint64_t(64),2,BinaryRepeatParams{1,1,1,4,8,8});PipeBarrier<PIPE_V>();
351:         }
352:         // Radius covers the exact input coordinates around the rounded center.
353:         Muls(SpatialPruneW(3),SpatialPruneW(3),1.5258847270160913e-5F,64);PipeBarrier<PIPE_V>();
354:         Add(SpatialPruneW(4),SpatialPruneW(4),SpatialPruneW(3),64);PipeBarrier<PIPE_V>();
355:         Maxs(SpatialPruneW(4),SpatialPruneW(4),0.0F,64);PipeBarrier<PIPE_V>();
356:         Muls(SpatialPruneW(4),SpatialPruneW(4),1.0000152587890625F,64);return PruneSpatialStaticStateDefinedStage(spatialIndices, segments, pruned, logicalSegments, work_, compactP_, record_, tileHi_, center, threshold, broadcast);
```

三条可搬的硬事实：
1. **`BinaryRepeatParams` 的 src1 块步长写 `0`**（L342 的 `{1,1,0,8,4,8}` 第 3 位）⇒ 6 次 repeat 复用**同一份 broadcast**，
   即"1 个标量 × 32 lane × 6 组"全一次过，**不需要每查询重发标量、也不需要回读**。
2. **`SetVectorMask<float,MaskMode::NORMAL>(32)`**（L341/L346）⇒ 只开 32 lane 算，**用 mask 省 lane**，不是补齐到 64。
3. **剪枝界必须"外扩"而不是"收紧"**：L353 加 `1.5258847270160913e-5F` 级补偿、L356 再乘 `1.0000152587890625F`（= 1+2⁻¹⁶）。
   注释 L352 逐字：`// Radius covers the exact input coordinates around the rounded center.`
   ⇒ **任何用近似/量化算出来的剪枝界，必须乘 (1+2⁻¹⁶) 之后再比；宁可少剪，不可错剪。**

### §5.5 ★★ 索引表倍长构建（不需要 `CreateVecIndex`）

`op_kernel/batch/tree_batch_search_spatial_static_state.h:277-287`

```cpp
277:     __aicore__ __attribute__((always_inline)) inline void KernelTreeBatch<...>::SpatialPruneIndices(const LocalTensor<int32_t>& values,int32_t first,uint32_t count) {
280:         const uint32_t seed=count<64U?count:64U;
281:         ShiftRight(values,rowBase,int32_t(8),seed);PipeBarrier<PIPE_V>();
282:         if(first!=0) {Adds(values,values,first,seed);PipeBarrier<PIPE_V>();}
283:         for(uint32_t filled=64U;filled<count;filled*=2U) {
284:             const uint32_t n=count-filled<filled?count-filled:filled;
285:             Adds(values[filled],values,static_cast<int32_t>(filled),n);PipeBarrier<PIPE_V>();
286:         }
287:     }
```

⇒ **造下标表只用 `ShiftRight` + `Adds` 的倍长复制**，与 AGENTS §0.5 第 1 条"造表向量化 4/4 RE、只有
`Adds<int32>` 是活的"完全一致。**不要再试 `CreateVecIndex` / `Arange`**（本仓 22 个 kernel 文件里
`CreateVecIndex` 命中 **0**、`Arange` 命中 **0**——34 支队没有一个用它造表）。

### §5.6 ★ 手动流水 / 屏障纪律（口径校对，不是新技巧）

- `WaitFlag<HardEvent::MTE3_V>(EVENT_ID2)` 用例：`...static_state.h:201-204`
  ```cpp
  201:         if(pendingSpatialMap) {
  202:             WaitFlag<HardEvent::MTE3_V>(EVENT_ID2);
  203:             pendingSpatialMap=false;
  204:         }
  ```
- 全 op 计数（`ref/treeline_xjtu_qingmeng/op_kernel` 全目录）：`PipeBarrier` **2 533** 处 / 44 文件、
  `SetFlag` 216、`WaitFlag` 220 ⇒ **"相邻 UB 读写必插 `PipeBarrier<PIPE_V>`"在这支队里是每两条指令一道的密度**，
  与我们 AGENTS §4 第 2 条同口径。
- `SyncAll` 只在最外层：`ref/kptsoftargmax_nju`… 无；`JLU` README L97 逐字
  `释放阶段一对象后调用 AscendC::SyncAll<true>() 等待全部 AIV 完成写入。`

### §5.7 ★ UB 预算：**绝对偏移的 `LocalTensor` 手工布局**

`op_kernel/batch/tree_batch_search_spatial_static_state.h:299-306`

```cpp
299:         LocalTensor<float> work_(TPosition::VECCALC,71808U,25344U);
300:         LocalTensor<float> compactP_(TPosition::VECCALC,178304U,192U);
301:         LocalTensor<float> record_(TPosition::VECCALC,182400U,128U);
302:         LocalTensor<float> tileHi_(TPosition::VECCALC,185280U,64U);
303:         LocalTensor<uint8_t> mask_(TPosition::VECCALC,187072U,512U);
304:         LocalTensor<uint8_t> smallMask_(TPosition::VECCALC,188096U,32U);
306:         GlobalTensor<int32_t> spatialIndices;spatialIndices.SetGlobalBuffer((__gm__ int32_t*)workspace+6*4096+14*1056);
```

⇒ 整块 UB（到 188 096+32 ≈ **188 KB**，与 AGENTS §3② 的 188 KB 预算同量级）**手工按偏移切分**，
`work_` 一个 arena 就 25 344 float = 101 KB；其余是几十/几百字的小 arena。
**这是"不走 TQue/TBuf、直接用绝对 offset 管 UB"的写法**（本目录 `TBuf`/`TQue` 命中 **0**）。
可搬点：`mask_` 用 `uint8_t` + 512 B（足够 64 lane × 8 组掩码），`rsvdCnt`/谓词都住这里。

### §5.8 其它 op 的一条补充（卷积类，但对我们"多通道 × 系数"有参考）

`ref/kptsoftargmax_jnu`（JLU README L93）逐字：
`初始化时使用 Brcb 将 1152 个权重广播为 32 字节对齐块存入 weightStore；遍历 9 个卷积 tap 并以 VectorWidth = 64 切分
Count = 2 * Width，通过 Mul / MulAddDst（repeat = 16）并发完成 16 通道乘累加`。
⇒ **`Brcb` 把标量系数批量广播成对齐块**，是"小系数 × 大向量"的通用前置步骤。

---

## §6 判题 / 计分 / golden / 用例生成：**仓里没有脚本，但有两份"判题回执"原文**

**先说空手**：`_repo` 内 **没有** 判题脚本、**没有** golden 参考实现、**没有** 测试用例生成器、**没有** `.py` 判分逻辑。
全仓 `.py` 只有 4 个：`optimized_transducer/pybind/setup.py`、`only_npu.py`、`test.py`、
`.../xju_aodebiao/code/solve/tests/host/test_singular_pivots.py`、`.agents/knowledge/tools/validate_kb.py`
——最后一个用于校验知识库，与判题无关。

**但决赛两个队提交了 `verification.json`，这是判题平台回执的原文格式**（`ref/` 未拷，路径见下）：

`2026_elec_operator_competition/final/submissioins/Helton/verification.json`

```json
2:   "submission_id": 1348245,
3:   "status": "Pass",
4:   "valid": true,
6:   "official_receipt": "https://cannjudge.cn/submission/6af9635e6bd0f9be37df08c6",
7:   "public_case_times_us": [
8:     17.57,
9:     17.683333333333334,
10:     24.30666666666667,
11:     25.893333333333334,
12:     5.733333333333333,
13:     20.266666666666666,
14:     23.493333333333332,
15:     28.106833333333334
16:   ],
17:   "public_case_precision_ratios": [
18:     1,
...
26:   ],
27:   "hidden_case_count": 7,
29:   "verification": "All 12 archived project files are byte-identical to the current local project and the OJ-downloaded source. All 8 editable files also match the archived dry-run and official receipt SHA-256 values.",
...
86:   "historical_npu_validation": {
87:     "hardware": "Ascend 910B3",
88:     "cann": "9.0.0",
89:     "formal_acl_nn_proxy": {
90:       "passed": 15,
91:       "total": 15
92:     },
93:     "synthetic_correctness_audit": {
94:       "passed": 12,
95:       "total": 12
96:     },
97:     "atol": 0.0001,
98:     "rtol": 0.0001
99:   },
```

`final/submissioins/qunzhongjia/verification.json`

```json
5:   "public_case_times_us": [
6:     20.333333333333332,
7:     20.473333333333333,
8:     23.746666666666666,
9:     25.413333333333334,
10:     3.95,
11:     21.243333333333332,
12:     25.05666666666667,
13:     28.046833333333332
14:   ],
```

**对我们要紧的四条**
1. **判题确实返回"逐 case µs 向量，长度 = 8"** ⇒ 与我们的 8 格一一对应；口径与我们 `cannjudge.py query` 的逐格表同构。
2. **`public_case_precision_ratios` 每格 = 1**：精度比是**逐格**给的独立输出项（不是总分），说明判分侧
   "精度"与"时间"并列展示；一个 `1` 表示该格精度等价（对拍通过）。
3. `atol = rtol = 1e-4` —— 与仓内 skill `electric-inspection-golden-reference/references/golden-case-matrix.md:101-102`
   逐字一致（`| atol | 1e-4 |` / `| rtol | 1e-4 |`）。**注意：这是本仓算子的默认 golden 判据，不是我们 Radius 的判据**
   （我们的 int64 下标是精确比较 + fp32 距离 1e-3/1e-4 档），**不要拿它改我们的判据**。
4. `hidden_case_count: 7`：**决赛公开 8 格 + 隐藏 7 格**。⇒ 决赛是"公开榜 8 格 + 隐藏集"双轨；
   这也解释了 §0.5 第 7 条"别做只认 8 个 shape 的硬编码"——隐藏集就是为此存在。
   我们的制造专场是否也有隐藏格**未知**（我拿不到制造专场的回执），**不许据此推断**。
5. 硬件口径：`Ascend 910B3` / `CANN 9.0.0`（Helton 自测记录），与我们判题机 `CANN 9.0.0` 一致。

---

## §7 榜单 / 排名：**仓里没有**

- 全仓 `*.md`/`*.json` 里 `排行榜|排名|得分|成绩|冠军|一等奖` 命中的 8 个文件，全部是各队 README 的
  自述文字，**没有任何榜单表格、没有分数、没有名次**。
- `problems/` 两侧都只有一行 README ⇒ 连"题号-题名"对照都没有。
- ⇒ §7 **空手**。我们 19 名 / 38.66 分这条事实**只能来自我们自己的台账**（AGENTS §0），仓里查不到旁证。

---

## §8 ★ 最多 8 条动作（每条：改哪个文件的哪个函数 → 影响哪几格 → 估多少倍 → 依据 → 能否本地验 → 反证条件）

> 排序 = 我建议的执行顺序。**全部 `[UNVERIFIED]`**（我在远端，没有 NPU、没有判题额度）。
> "影响哪格"用 AGENTS §0.3 的 8 格编号（c1..c8）。倍数 = 对**该格 `t`** 的预期降低。

### A1 用 `ORDER_VALUE_INDEX` + `GatherMask(1/2)` 替掉"逐查询 `GetValue` 取命中下标"

- **改哪里**：`ops/radius/<new>/op_kernel/radius.cpp` 里**取命中 → 写行**的那一段
  （现行在 `RadiusScanQuery` 尾段与 `RadiusCellRows` 内；`v626-vecfill` 的"逐命中标量取下标"就是它）。
- **影响**：全部 8 格；µs 四格（c1/c2/c7/c8）为大头（AGENTS §0.1：逐命中取出 ≈0.7 µs，是 c1 的 7.5%）。
- **估**：**1.05–1.20×**（µs 四格）；ms 三格 1.01–1.05×。若真能整段删掉"每查询一次 V→S"，µs 四格上限接近 1.3×。
- **依据（原文）**：`ref/treeline_xjtu_qingmeng/op_kernel/batch/tree_batch_certify_refined_body_return.h:142-145`（§5.1）、
  `.../batch/tree_batch_process_abs.h:450-451`（§5.2）。
- **能否本地验**：**能验语义**（`build\_suite_vec.py` 29 用例逐字节对拍；下标是 int64 精确比较，1 bit 都不能错）。
  性能**不能**本地验。
- **反证条件**：① 若 `ORDER_VALUE_INDEX` 的"下标"在 fp16 路径上按 32 位截断/饱和 ⇒ 命中顺序错 ⇒ 立即回滚；
  ② 若 `GatherMask` pattern 1/2 的奇偶语义与本仓实测不符（我们 `v653-bitscan` 只证了 `CompareScalar` 掩码是 LSB-first，
  **没有**证过 `GatherMask` 的 `src1Pattern` 语义）⇒ 本地 29 用例会直接红，别往真机发；
  ③ 若整段改写后 c1 **不变而 c2 变**（+18% 窗口）⇒ 按 AGENTS §0.6 判为窗口漂移，不算兑现。

### A2 每块一次 `GatherMask(tensor-mask, reduceMode=true, rsvdCnt=kept)` 压实 + 一次 `DataCopyPad` 写 int64

- **改哪里**：同一文件里 `RadiusCellRows` / 写回段；把"逐命中标量 GM 存"换成"压实到前段 + `Duplicate(int32)`+`Cast(int64)`+`DataCopyPad`"。
- **影响**：8 格；对"命中率 10~20%"的判题数据，c3/c6（命中少）收益小，c4/c5（命中多）收益大。
- **估**：1.03–1.15×。注意 AGENTS §0.7 第 (d) 条已判 `v838` 的 `D1+D2` 形态 **+8.4 µs**（c4 `667.473`），
  **本条与 `v838` 的差别只在"不跨行重排 `(i,id)` 对"**——A1 的解交错正是为了满足这一点，所以 A1 必须先于 A2。
- **依据（原文）**：`.../batch/tree_batch_packed_process.h:332`、`..._set_mask_norm2.h:81`（§5.2 后半）。
- **能否本地验**：语义能（29 用例 + 8 格 golden）。
- **反证条件**：① `kept > k` 的截断逻辑错 ⇒ 输出顺序错（first-K 契约）；② 写块基址非 32 B 对齐 ⇒ 真机 `ACL error 507035`
  （AGENTS §4 第 1 条，本地 hostsim 查不出来 ⇒ **只能真机证伪**）；③ c4 反而变慢 ⇒ 命中率高时压实代价 > 标量存收益（`v838` 同型）。

### A3 ★ query-tile 向量化：64 查询 × 一点块，`Brcb` + `RepeatStride=0` 广播，距离用 `Sub/Mul/MulAddDst`

- **改哪里**：`RadiusGridScan`（`radius.cpp` L1792/L1840/L1857 三条入口共用的内层）——把"逐查询串行扫点块"
  改成"块内 64 lane = 64 查询、`repeat` = 点块行数"（或反之），**候选顺序不变**。
- **影响**：8 格；ms 三格（c4/c5/c6）为大头 —— 这是 AGENTS §0.2 明确"仍然开着、最值钱"的两条之一。
- **估**：**ms 三格 2–3×**（深坑 c4 13.8×/c6 10.6× 靠这一条），µs 四格 1.1–1.3×（受 `t0+prep=6.471` 地板限制）。
  均分意义上：c4 13.8×→5× ≈ +1.5 分/格（按 `score=100/(1+ln(t/tbest)/ln1.5)` 两端各算一遍）。
- **依据（原文）**：`.../batch/tree_batch_search_spatial_static_state.h:188-213`（`searchRows` 作 repeat 的完整
  距离/投影链）、同文件 `337-356`（§5.4 的 `Brcb`+`RepeatStride 0`+`SetVectorMask(32)`）。
- **能否本地验**：**语义能，性能不能**；且必须另跑 `bn=40`（AGENTS 速查红线 ⑳：五门默认 `bn=1`，对"每核工作量"零覆盖），
  并报"每核 `ok=0/1` 计数 + `Σnq == m`"。
- **反证条件**：① `repeat`/`stride` 超硬件上限 ⇒ 判题机编译错（`no matching function` 通常是级联，见 AGENTS §4 第 7 条末）；
  ② c6 每核工作集贴顶 ⇒ **c6 Runtime Error**（`v1702` 已有先例：抬 c6 每核工作集谁先崩在 c6）；
  ③ 若 64 查询里 lane 利用率 <50%（半径筛掉大半）⇒ 收益被空 lane 吃掉 ⇒ 该格不变或变慢。

### A4 剪枝一律"置 `+inf`"，绝不删元素

- **改哪里**：`RadiusVecGateScan` / `RadiusVecGateScanHalf` 的谓词段；任何剪完还要"取前 K"的地方。
- **影响**：c1/c2/c3/c7/c8（走 `GridScan`→`VecGateScan` 的格）；c4/c5 走 cells 臂，另算。
- **估**：**1.0–1.3×**；这是"防 WA"优先级高于提速的一条（first-K 扫描序是契约）。
- **依据（原文）**：`...static_state.h:515-516`（§5.3）。
- **能否本地验**：能（`_suite_vec` + 8 格 golden，含 `v202` 的全局号 / `(-1,-1)` 空槽用例）。
- **反证条件**：① fp16 下 `__builtin_inff()` 落成 `65504` 而被真命中 ⇒ 顺序错（**必须用 `half` 的 inf 或 fp32 工作域**）；
  ② 若剪枝本来就"不删元素、只在比较时短路"，本条是 no-op ⇒ 别占额度。

### A5 所有近似剪枝界**外扩**：上界 ×`1.0000152587890625F`，下界 −`1.5258847270160913e-5F`

- **改哪里**：`RadiusCellUB`/`RadiusGridScan` 里由"量化坐标/格中心"算出的任何上下界；以及 cells 臂的 `h`/`C` 关系式。
- **影响**：正确性（防"漏命中"WA），速度影响 ≈0（两条 `Muls`/`Adds`/块）。
- **估**：1.00×（价值在"少一次 WA"）。
- **依据（原文）**：`...static_state.h:352-356`（§5.4 第 3 条）。
- **能否本地验**：能（构造"点恰在 `r²` 边界"的用例：`d² == r²` 必须算命中；`d² = r²(1+2⁻¹⁶)` 必须算不命中）。
- **反证条件**：若我们的 `d² ≤ r²` 用的是**同一条乘加链**（无量化）⇒ 不需要外扩，加了只是白花两条指令。

### A6 用 `SetVectorMask` 开**窄 lane**、而不是补齐到 64

- **改哪里**：任何"32/16 条有效数据"的向量段（c1 每核 ≈3.75 条查询、c3 的 320 次迭代里只 1 次过门）。
- **影响**：c1/c3/c7（lane 利用率低的格）。
- **估**：1.05–1.4×（**只在 lane 利用率真的低时**）。
- **依据（原文）**：`...static_state.h:341,344,346`（`SetVectorMask<float,MaskMode::NORMAL>(32)` / `(8)` 来回切）。
- **能否本地验**：语义能（mask 外的 lane 是垃圾值，必须确认没被读）；性能不能。
- **反证条件**：我们的 tile 本来就是 64/8 的整数倍 ⇒ 无收益；或窄 lane 触发两次 `SetVectorMask` 反超 ⇒ 负。

### A7 tiling key 加**形状轴**（`K_LOG` + `D` + `HALF`），每行尾部 `ASCENDC_TPL_KERNEL_TYPE_SEL(AIV_ONLY)`

- **改哪里**：`op_kernel/tiling_key_radius.h`（`ASCENDC_TPL_ARGS_DECL` 加 3 轴 + `ASCENDC_TPL_SEL` 枚举）与
  `op_host/radius.cpp` 的 `ASCENDC_TPL_SEL_PARAM(context, DT_X)` 补实参；kernel 里把 `k`/`D` 从 TilingData 改成模板常量
  （这样 `slots` 循环、`8 槽行写`的边界都变编译期常量）。
- **影响**：8 格；c4/c5（`k=64` 档）与 c3/c6 最大。
- **估**：**1.05–1.5×**（编译期 K 常量能把内层循环完全展开/常量化边界）。**同时是"能力缺口"的补法**（评审看泛化性）。
- **依据（原文）**：`ref/pinv_whu_hyosungsink/op_kernel/tiling_key_linalg_pinv.h:3-26`（10 轴 + 每行 kernel type，§4.2）、
  `ref/treeline_xjtu_qingmeng/.../tiling_key_tree_line_min_distance.h:20-24,49-51`（形状派生轴 `RESIDENT_OWNERS`，§4.1）、
  `ref/swiglu_jnu_operators-selling/.../tiling_key_swi_glu.h:17-36`（bit 宽度 + 一行 550 实例，§4.3）、
  `final/submissioins/SZKT_SZKT/code/.../op_host/fused_disconnector_keypoint_soft_argmax.cpp:74`
  逐字 `uint32_t SHAPE_ID = height == 48 ? 1 : (height == 64 ? 2 : 3);` + L76
  `ASCENDC_TPL_SEL_PARAM(context, DT_FEAT, SHAPE_ID, UNIT_TAU);`（**把 shape 直接编成轴**；
  其 decl 用 `ASCENDC_TPL_UINT_DECL(SHAPE_ID, ASCENDC_TPL_2_BW, ASCENDC_TPL_UI_LIST, 1, 2, 3)`
  即 **bit 宽度也可以写成 `ASCENDC_TPL_<n>_BW` 宏**，不是只能写字面量）。
- **能否本地验**：**不能**。`_suite_vec` 对 `tiling_key_*.h` **零校验**（AGENTS §4(d)：stub 里是
  `#define ASCENDC_TPL_ARGS_SEL(...) static_assert(true,"")`，吞掉一切）⇒ 五门全绿不证明那行能编译。
  唯一硬约束（官方）：**每个 tiling key 都必须被某个 `ARGS_SEL` 覆盖**，否则"算子 kernel 编译报错"。
- **反证条件**：① 源码 > 390 KB 或 8 格编译超时（404 KB 的先例是全 8 格超时，AGENTS §3③）；
  ② `v385-onekey` 的教训：**减少枚举**（单 key）是 −0.70 分 ⇒ 加轴必须"真的被用到"，不能只加不用；
  ③ 若 8 格形状里 `K`/`D` 只有 2~3 种组合 ⇒ 轴的收益上限就是那 2~3 条的展开。

### A8 发掉已建的 `v970-tplkt`（只加 `ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY)`）

- **改哪里**：**不改新代码**——`ops/radius/v970-tplkt` 已建待发（AGENTS §"2026-11-25 当前战线"）。
  唯一改动就是 `tiling_key_radius.h` 里每个 `ASCENDC_TPL_ARGS_SEL(...)` 的**最后一个参数**加
  `ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY),`，host **不动**。
- **影响**：8 格（固定启动税）。
- **估**：**1.00×（预期 0~1%）**。价值不在时间，在"堵住官方点名的浪费"：纯 Vector 算子被自动识别成
  `AIC:AIV=1:2` 混合下发 ⇒ 一批**没有指令**的 Cube 核白付头开销（AGENTS §4(f) 官方原文）。
- **依据（原文）**：本仓**两个**独立真机先例——`ref/pinv_whu_hyosungsink/.../tiling_key_linalg_pinv.h:17,18,19,24`
  （`AIV_ONLY` 4 次）与 `ref/treeline_xjtu_qingmeng/.../tiling_key_tree_line_min_distance.h:51,92,100,106,112,118`
  （`AIV_ONLY` 6 次，逐行核对过），且同文件 `:58` 用 `MIX_AIV_1_0` ⇒ **同一算子里两种 kernel type 混排是合法且被用过的**。
- **能否本地验**：不能（同上，`tiling_key_*.h` 零校验）。且我们 `v983-kt` 已测过"8/8 Pass、逐格全在噪声内"
  ⇒ **它与 A7 是同一文件的两次改动，不要合成一发**（一个变量一炮）。
- **反证条件**：`v983` 的零读数就是预登记的反证结果 ⇒ 若这次仍全在噪声内，**就永久关闭这条线**，别再花额度。

---

## §9 空手清单（每条给出该目录的实测大小）

| 期望的东西 | 实测 | 大小/规模 |
|---|---|---|
| 决赛题面 / 预赛题面 | **不存在**。`final/problems/` 与 `preliminary/problems/` **各只有一个单行 README**（`决赛problem算子目录` / `预赛problem算子目录`） | 各 < 100 B |
| 测试用例 / fixture | **不存在**（全仓无 `*.bin`/`*.npy`/输入数据） | — |
| 判题脚本 / 计分脚本 | **不存在**（全仓 `.py` 4 个，均与判题无关） | — |
| golden 参考实现 | **不存在** | — |
| 榜单 / 排名 / 分数表 | **不存在**（8 个 md 命中全是队伍自述） | — |
| **点云 / kNN / voxel / 半径查询算子** | **不存在**（`knn`/`topk`/`voxel` 全仓命中 **0**） | — |
| 决赛 op（softargmax）对我们的直接价值 | 14 队同一算子，逐队 `code/` **0.02–0.16 MB**，改法（Cube 投影、双 FP16 重组、温度稳定化）与 Radius 无关 | 0.02–0.16 MB ×14 |
| 可搬的几何/空间骨架 | `treelinemindistance`（xjtu_qingmengyaxinghe） | **1.31 MB / 62 文件**（含 `op_kernel/tree_line_min_distance.cpp` **154 209 B** 单文件） |
| 可搬的 host tiling 写法 | `pinv`(whu) **0.94 MB/28**、`det`(ecjtu) **1.11 MB/218**、`splineconv`(xjtu) **0.12 MB/8**、`splineconv`(jnu) **0.22 MB/19**、`swiglu`(ceprei) **0.47 MB/8**、`swiglu`(jnu) **0.19 MB/7**、`safetybelt`(xjtu) **0.27 MB/22** | 见左 |
| 判题回执格式 | **有 2 份**（`final/submissioins/{Helton,qunzhongjia}/verification.json`） | 4.2 KB / 5.0 KB |
| 全仓规模 | `_repo` | **14.3 MB / 1511 文件** |

**缩小后的真结论**：这个仓对 `04 Radius` 的直接价值 = **一份空间剪枝 kernel 骨架**（§5 全部）+ **一张编译期切法表**（§3/§4），
**没有**任何"同题竞品代码"。决赛全部 14 队都在解另一道题（softargmax），**回不了我们这题的分**。

---

## 附：本次落盘清单

```
build/elecops/
├── ELEC_DISTILL.md                     ← 本文件
├── _repo/                              ← 完整克隆（14.3 MB / 1511 文件，保留复查，勿删）
├── scan_host.py                        ← 我写的只读扫描脚本（正则抽 blockDim/workspace/TPL）
├── _scan_host.txt                      ← 2 491 行扫描结果（15 个 op×队 的 host 原文窗口）
└── ref/                                ← 逐字原文副本（整目录拷贝）
    ├── treeline_xjtu_qingmeng/         1.31 MB / 62 文件   ★ §5 全部出处
    ├── det_ecjtu_dihidao/              1.11 MB / 218 文件
    ├── pinv_whu_hyosungsink/           0.94 MB / 28 文件   ★ §4.2 十轴原文
    ├── swiglu_ceprei_Tnx/              0.47 MB / 8 文件
    ├── safetybelt_xjtu_delicate02/     0.27 MB / 22 文件   （8 轴 / tileClass=62+batch/64）
    ├── splineconv_jnu_dhltat/          0.22 MB / 19 文件   （8 轴 / MODE 枚举）
    ├── swiglu_jnu_operators-selling/   0.19 MB / 7 文件    ★ §4.3 六轴 564 行 key
    ├── kptsoftargmax_xdInternet/       0.13 MB / 15 文件
    ├── splineconv_xjtu_qingmeng/       0.12 MB / 8 文件    （8 轴）
    └── kptsoftargmax_nju/              0.10 MB / 8 文件
```

**未做的事（诚实交代）**：没能在本机编译或运行任何一份原文（本项目无 NPU/CANN，且任务明令不许执行克隆脚本）；
§7 榜单、§6 判题脚本在本仓客观不存在，已按约定写"空手"而不是编造。
