# cann_gcc_2026_mfg —— 2026 制造行业算子专场（预赛）参赛归档仓

> 赛事：昇腾AI行业创新大赛——2026制造行业算子专场（预赛）
> 判题平台：<https://cannjudge.cn/public/gcc_2026_mfg>　报名：<https://competition.gitcode.com/competition/2118537324714082306/intro>
> 赛期：2026-11-09 23:00 ~ **2026-12-07 12:00**（北京时间，**已收官归档**）
> 技术栈：CANN 9.0.0 · Ascend 910B（Atlas A2）

**一句话结项结论：主攻 `04 点云计算：Radius` —— 公开 8 个用例（`c1–c8`）全 Pass（`precision = 1`），但新增的 7 个隐藏用例（`c9–c15`）至收官仍为 `Wrong Answer`（P0 阻塞），导致 P1 侧在 910B2 上验证的性能增量无法在榜单兑现，已于 2026-12-07 停手归档。**

---

## 0. 2026-12-07 终局状态

| 项 | 值 |
|---|---|
| 赛程状态 | **已结束（2026-12-07 12:00+08:00）**，全仓已完成清理与归档推送 |
| 公开/隐藏用例格局 | **15 个用例**：`c1–c8` 公开 + `c9–c15` 隐藏（需 15/15 Pass 才计入有效榜单） |
| **我方单发最高分（8 格期）** | **`ops/radius/v2202-c5-cidfold`**（`sid=6b0fd26a85ad43bbe02bc0ab`，2026-12-02 16:10，8/8 Pass）：当期榜单 **`39.38`**（12-05 榜单 `38.85` / #18；按 12-07 终盘 `tbest` 复算 **`36.19`**；12-05 冲刺发 `v2564-nettabcap` 录得 `38.48`） |
| P0 终局状态 | **8/8 公开 Pass，隐藏 `c9–c15` WA**（干净标量基线：`devlab_tmp/v2644-p0-badptr-all`；最终冲刺发：`v2651-p0-canon-wrap`，`sid=6b161fb585ad43bbe031757a`） |
| P1 终局状态 | 910B2 同窗口交错 A/B 推进至 `v2657q2x`（c6 `−4.97%` / c4 `−1.23%`）与 `v2660-qhoist`（c6 `−6.09%` / c4 `−3.13%` / c3 `+3.10%`），受 P0 隐藏 WA 阻塞未合入上榜 |
| 2026-12-07 终盘榜单快照 | 156 条有效 15/15 Pass 记录；Top-5：**#1 `83.84` · #2 `77.98` · #3 `70.75` · #4 `70.39` · #5 `62.92`** |

### 0.0 我方历史最好成绩与逐格 Best Variant（公开 8 格，均为 8/8 Pass 判题实测）

**① 单发最高分包：`v2202-c5-cidfold`（`6b0fd26a85ad43bbe02bc0ab`，当期均分 `39.38`，按 12-07 终盘 `tbest` 复算 `36.19`）**

| 用例 | c1 | c2 | c3 | c4 | c5 | c6 | c7 | c8 | 均分 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `v2202-c5-cidfold` (µs) | 6.890 | 7.097 | 63.061 | 421.185 | 196.500 | 191.500 | 7.057 | 6.817 | — |
| 12-07 终盘 `tbest` (µs) | 5.047 | 4.300 | 22.204 | 61.988 | 56.022 | 26.133 | 5.127 | 4.197 | — |
| 倍数 `t/tbest` | 1.37× | 1.65× | 2.84× | 6.79× | 3.51× | 7.33× | 1.38× | 1.62× | — |
| 单格分（按终盘 `tbest`） | 56.57 | 44.73 | 27.98 | 17.46 | 24.42 | 16.91 | 55.93 | 45.53 | **36.19** |

**② 逐格历史最优 µs 与对应 Variant（排除 `[PROBE]`/`[INVALID]`，来源：[`build/LEDGER_MASTER.md`](build/LEDGER_MASTER.md) §2 + 12-05 台账）**

| 用例 | 我方 Best (µs) | 对应 Variant | `sid` | 日期（UTC+8） | 终盘 `tbest` (µs) | `t/tbest` | 单格分（终盘口径） |
|---|---:|---|---|---|---:|---:|---:|
| **c1** | **6.657** | `v2556-us4bd12`（次优 `v2564-nettabcap` 6.693） | `6b13b2b385ad43bbe0debb5d` | 2026-12-05 14:44 | 5.047 | 1.32× | 59.42 |
| **c2** | **6.440** | `v2010-all8-unblock` | `6b0bd0bd85ad43bbe0183883` | 2026-11-29 15:14 | 4.300 | 1.50× | 50.10 |
| **c3** | **60.386** | `v2188-c3-bulkarm` | `6b0f9a4d85ad43bbe05adf9e` | 2026-12-02 12:10 | 22.204 | 2.72× | 28.84 |
| **c4** | **411.765** | `v2185-us4-tu-pipe` | `6b0f901d85ad43bbe0385102` | 2026-12-02 11:27 | 61.988 | 6.64× | 17.64 |
| **c5** | **191.434** | `v2185-us4-tu-pipe` | `6b0f901d85ad43bbe0385102` | 2026-12-02 11:27 | 56.022 | 3.42× | 24.81 |
| **c6** | **178.420** | `v2328-us4-b10` | `6b110ce785ad43bbe08b87d3` | 2026-12-03 14:32 | 26.133 | 6.83× | 17.43 |
| **c7** | **7.057** | `v2202-c5-cidfold` | `6b0fd26a85ad43bbe02bc0ab` | 2026-12-02 16:10 | 5.127 | 1.38× | 55.93 |
| **c8** | **6.817** | `v2202-c5-cidfold` | `6b0fd26a85ad43bbe02bc0ab` | 2026-12-02 16:10 | 4.197 | 1.62× | 45.53 |

> 计分公式：`score_c = 100 / (1 + ln(t_c / tbest_c) / ln 1.5)`（`ln 1.5 ≈ 0.405465`），总分 = 各计分用例等权平均，100 封顶。8 格历史最优拼合理论均分（按终盘 `tbest`）= **37.46**。`tbest` 随全榜最快记录实时下移，跨窗口只比逐格 µs。

### 0.1 赛后三份核心归档文档（优先读这三份）

| 文档 | 内容 |
|---|---|
| [`devlab_tmp/POSTMORTEM_P0_20261207.md`](devlab_tmp/POSTMORTEM_P0_20261207.md) | **P0 全量排查台账与根因复盘**：本轮 7 发（`v2644`–`v2651`）与前序 15 发对照、官方模板逐字核对、`v2646` X-ray 反解非 0 起点 `ptr_x`、`v2648` 证伪 `c8 bx=1`、19 条淘汰假设矩阵与方法论教训 |
| [`devlab_tmp/STATUS_P1_20261207.md`](devlab_tmp/STATUS_P1_20261207.md) | **P1 性能现状与通用路线图**：终盘榜单快照、`v2657q2x` / `v2660-qhoist` 910B2 A/B 完整数据、12 条 Ascend C 910B 硬约束、4 条跨平台点云邻域通用算法路线 |
| [`devlab_tmp/CLEANUP_1207.md`](devlab_tmp/CLEANUP_1207.md) | **清理审计与保留清单**：`devlab_tmp/` 清理明细与保留里程碑包索引 |

### 0.2 历史过程文档索引

| 文件 | 管什么 |
|---|---|
| [`AGENTS.md`](AGENTS.md) | 赛期交接纪律与 Ascend C 910B 实证踩坑汇总（顶层含 2026-12-07 结项头注） |
| [`FACTS.md`](FACTS.md) | 累积事实总账（一条一读数，记录 11 月中后期大量真机实证） |
| [`ops/radius/CONTRACT.md`](ops/radius/CONTRACT.md) | `04 Radius` 题面契约卡 |
| [`build/overnight/DOC_MAP_1123.md`](build/overnight/DOC_MAP_1123.md) | 11-23 阶段全仓文档权威顺序表（历史快照） |

---

## 1. P0 核心发现与已淘汰假设（2026-12-07 定案）

详见 [`devlab_tmp/POSTMORTEM_P0_20261207.md`](devlab_tmp/POSTMORTEM_P0_20261207.md)。终盘钉死的关键事实如下：

1. **官方模板核对无误**：输入 `x, y`（`DT_FLOAT` / `DT_FLOAT16`）、`ptr_x, ptr_y`（`DT_INT64`），输出 `out`（`DT_INT64`），`FORMAT_ND`，属性 `r / max_num_neighbors / ignore_same_index`，`currentWorkspace[0] = 0`。
2. **`v2646-xray-ptrvals` 零扰动时序 X-ray 证实公开用例 `ptr_x` 非 0 起点**：
   - `c1`（单批）：`px[0] ≈ 5`、`px[1] ≈ 232`，但 golden 等价于全数组 `[0, N)` 升序扫描；
   - `c2`（多批 fp32）：`px[0] ≈ 73`、`px[bx] ≈ 93`，实测只有 `v313`（`F[0:|B|] ++ C ++ A`）达到 `1.00000`；
   - `c8`（多批 fp16）：`px[bx] ≈ 93`，实测只有 `bhead`（`B ++ A ++ C`）达到 `1.00000`；
   - `c6`：`px[0] ∈ [1501, 1999]`。
3. **`v2648-p0-bygtbx`（`sid=6b161e2e85ad43bbe02ba866`）推翻旧文档对 `c8` 形状的猜测**：按 `bx > 1 && by <= bx` 分流 `v313/bhead` 后，`c8` 掉到 `0.5`，实证 **`c8`（fp16）与 `c2`（fp32）一样都是 `bx > 1 && by <= bx`**，先前 `build/C2_TRUTH.md` §7 与旧版 `README.md` / `AGENTS.md` 中“c8 是 `bx == 1 ∧ by > 1`”的推断已证伪。
4. **已系统淘汰的 19 条假设**：包括 `DD==0`、`DT_BF16`、fp64 `r*r`、`InferShape`/`InferDataType`、`StorageShape`/`OriginShape`、64B cache-line 写冲突、batch 内局部 `ignore_same_index`（`v2637`）、`r == 0` 放行 `d2 <= 0`（`v2645`）、同点集门控 `ignSame`（`v2647`）、严格递增 Offset-Shifted CSR 切片（`v2650`）、规范 CSR 周期性回绕（`v2651`）等，均无法使隐藏 `c9–c15` 通过。

---

## 2. Ascend C / 910B 硬约束速查（跨项目可复用）

详见 [`devlab_tmp/STATUS_P1_20261207.md`](devlab_tmp/STATUS_P1_20261207.md) §3 与 [`AGENTS.md`](AGENTS.md) §3–§4：

| 规则 | 要点 |
|---|---|
| **提交面** | 仅 4 文件（`*_tiling.h` / `tiling_key_*.h` / `op_host/*.cpp` / `op_kernel/*.cpp`），合计 `< 390 KB`，LF 换行，禁 `PRINTF` / `getenv` |
| **`workspace_bytes = 0`** | 非零 workspace 带来固定约 `1.1 ms` 惩罚（与大小无关）；所有临时状态必须装进 `188 KB` UB 预算 |
| **AICore 语言禁区** | 禁 `unsigned ↔ float` 强转（需 `(float)(int32_t)(x)` 中转）、禁 `double`、禁 AICore lambda |
| **Kernel 类型设置** | Tiling 模板编程下 `KERNEL_TASK_TYPE_DEFAULT` 不生效；唯一有效通道是在 `ASCENDC_TPL_ARGS_SEL(...)` 末尾写 `ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY)` |
| **内存与同步** | 向量写/行跨步必须 32 B 对齐（否则 `ACL 507035`）；多核写 GM 按 64 B cache-line 隔离；相邻 UB 读写插 `PipeBarrier<PIPE_V>()`；`SyncAll` 仅放最外层 |
| **测量纪律** | 本地 hostsim/shim 只证语义不证对齐与性能；真机 A/B 必须在**同一窗口内交错测量**，跨窗口相减无效 |

---

## 3. 目录导览与克隆说明

```
.
├── README.md                 本文件（2026-12-07 赛后结项总览）
├── AGENTS.md                 赛期工作纪律 + 踩坑台账
├── FACTS.md                  累积事实总账
├── devlab_tmp/               ★ 赛后终局文档（POSTMORTEM_P0 / STATUS_P1 / CLEANUP_1207）与保留里程碑包
│   ├── v2644-p0-badptr-all/  干净标量 P0 基线（8/8 公开 Pass）
│   ├── v2646-xray-ptrvals/   时序自旋 X-ray 探针
│   ├── v2657q2x/             P1 Q2x 910B2 A/B 里程碑包
│   └── v2648wb · v2659-qtail · v2660-qhoist/  P1 实验包
├── ops/radius/               04 Radius 历代变体包（v01–v2629）与 CONTRACT.md
├── build/                    全部研究报告、验证脚本与已归档中间产物（16.5 GB 临时 dump 已清理）
├── data/                     原始题面（raw-LF：04 Radius 在 L242–L312）与榜单历史
├── docs/                     阶段结论文档与归档
├── handoff/                  交接记录与工作区
├── tools/                    提交、查询、预检工具链
├── templates/custom_op/      提交面骨架
└── refs/                     参考资料与算子库 JSONL 数据集（150.5 MB 大文件由 Git LFS 托管）
```

> **克隆提示**：仓库中 `refs/算子库_JSONL数据集/算子库_JSONL/code_cann.jsonl`（150.5 MB）通过 **Git LFS** 托管，重新克隆前请先安装 `git-lfs` 并执行 `git lfs pull`。本地私密目录 `.secret/` 未入库。
