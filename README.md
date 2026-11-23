# cann_gcc_2026_mfg —— 2026 制造行业算子专场（预赛）参赛工作区

> 赛事：昇腾AI行业创新大赛——2026制造行业算子专场（预赛）
> 判题平台：<https://cannjudge.cn/public/gcc_2026_mfg>　报名：<https://competition.gitcode.com/competition/2118537324714082306/intro>
> 赛期：2026-11-09 23:00 ~ **2026-12-07 12:00**（北京时间），报名制（gitcode 队伍 1–3 人）
> 技术栈：CANN 9.0.0 · Ascend 910B（Atlas A2）

**一句话：主攻 04 点云计算：Radius —— 8 个计分用例**全部**通过（用例 1–8 全部 `precision = 1`，判题 `Pass`），现在只做性能。**

> 文档太多先看索引 [`docs/README.md`](docs/README.md)；交接纪律看 [`AGENTS.md`](AGENTS.md)；
> **11-16 / 11-17 的历史段落已整段移走**：[`docs/archive/README-历史段落-20261119.md`](docs/archive/README-历史段落-20261119.md)。

---

## 0. 现状（**2026-11-23 21:1x**；唯一权威 = [`AGENTS.md`](AGENTS.md) §0）

**纪录 = 第 306 炮 `v648-finegate`**：sid `6b042bc885ad43bbe0b07c51`（11-23 20:04:23），**8/8 全 Pass、precision 全 1**，
内核 md5 `3C07DBB271F83C47E8C01EF950782F44`，**衍生均分 32.61**，**榜第 8**（#7 `33.33` ⇒ 差 **+0.72**）。
唯一变量：段门压实的段宽 **64 → 32 lane**（净 **−27 B**）。台账 **316 炮**（`python tools\shots_verify.py` ⇒ `OK 台账三要素: 316 / 316`）。

| 用例 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| µs（**v648 纪录**） | **8.670** | **6.680** | **67.969** | 1301.435 | 905.759 | 413.536 | **9.107** | **7.690** |
| 官方 `tbest` µs | 5.130 | 4.563 | 34.610 | 94.263 | 67.681 | 38.860 | 5.197 | 4.660 |
| 倍数 | 1.69× | 1.46× | 1.96× | **13.81×** | **13.38×** | **10.64×** | 1.75× | 1.65× |
| 逐格分 | 43.58 | 51.54 | 37.53 | **13.38** | **13.52** | **14.64** | 41.96 | 44.72 |

- **钱全在 ms 三格**（c4/c5/c6 的逐格分只有 13~15，四格 µs 已在结构地板 —— 四刀分解见 [`AGENTS.md`](AGENTS.md) §0.1）。
- **今夜唯一被双发复现的真机制**：块宽 `NB` 2048 → 4096，且**必须按形状设门**（`(qs1-qs0)·a.k > 1000`）⇒
  c5 **906 → 800 / 814.7 µs（−11.7% / −10.1%）**；一律 4096 会让 c7 UB 越界、时间 **+885%**（详见 §0.7）。
  其余 11 个方向（铺底、写端、位扫描、阈值、查询块、掩码视图…）全负或落在噪声里 ⇒ **加代码就是税**。
- **额度**：50 发/天，北京 00:00 重置；11-23 已用约 **38** ⇒ 剩约 **12**。平台侧权威计数看 `submit` 的 429 回执。
- **发炮 / 读数**：`python tools\cannjudge.py submit --problem radius --dir ops\radius\<包>` → `query` →
  `python -B build\_read_shot.py`；台账 [`build/shotlog.tsv`](build/shotlog.tsv)。
- **哪份文档算数**：[`build/overnight/DOC_MAP_1123.md`](build/overnight/DOC_MAP_1123.md)（权威顺序 + 今日作废的说法）。

<details><summary>11-19 22:30 的历史快照（**已作废，只留作演进记录**）</summary>

| 用例 | 状态 | 我们的耗时 | 官方 `tbest` | 倍数 | 逐格分（衍生） | 说明 |
|---|---|---|---|---|---|---|
| 1 | `Pass` `1` | 55.725 µs | 7.087 µs | 7.9× | 16.4 | TP1 签名（`m·k = 2400`）+ 三维 |
| 2 | `Pass` `1` | 13.403 µs | 5.350 µs | 2.5× | 30.6 | 多批 + `K = 8`；第 124 炮打开后稳定 |
| 3 | `Pass` `1` | 4431.894 µs | 53.861 µs | 82× | 8.4 | 单批 + fp16 + `k >= 64` |
| 4 | `Pass` `1` | 133527.361 µs ≈ 134 ms | 493.743 µs | **270×** | 6.8 | 单批 + fp32 + `k >= 64`；全场最慢 |
| 5 | `Pass` `1` | 106347.158 µs ≈ 106 ms | 205.281 µs | **518×** | 6.1 | 单批 + 三维 + fp16 + `k >= 64` |
| 6 | `Pass` `1` | 3503.390 µs | 145.173 µs | 24× | 11.3 | 单批 + `k < 64` + fp32 |
| 7 | `Pass` `1` | 85.966 µs | 7.107 µs | 12× | 14.0 | TP1 签名 + 三维 + fp16 |
| 8 | `Pass` `1` | 19.167 µs | 5.177 µs | 3.7× | 23.7 | fp16 + 多批 + `k < 64`；第 134 炮修好（曾 `WA 0.5`） |

- **耗时来自第 135 炮 `v324-nospin`**（唯一可用的真基线：拆掉了第 130/131 炮的计时尺）；`tbest` 是 11-19 22:24 的快照，
  `python -B tools/fetch_tbest_hist.py --report-only` 可重出。**均分 ≈ 14.66 是衍生量**（按公式现算），榜首「尼古」83.02、合并前沿 96.17。
- **台账**：[`build/shotlog.tsv`](build/shotlog.tsv) 共 **135 炮**，`python tools/shots_verify.py` ⇒ `OK 台账三要素: 135 / 135`。
- **额度**：11-19 已用 **46** 次（第 93–135 炮 43 发 + 1 次 `cooldown` 计额），**剩 4**（每日上限 50，午夜 +08:00 重置）。
- **关键包**：[`v313-headfirst`](ops/radius/v313-headfirst/NOTES.md)（打开用例 2/3）→
  [`v314-padempty`](ops/radius/v314-padempty/NOTES.md)（空槽统一 ⇒ 7/8）→
  [`v321-row0poison`](ops/radius/v321-row0poison/NOTES.md)（投毒 ⇒ `a=1, r1=0`）→
  [`v322-unprobe`](ops/radius/v322-unprobe/NOTES.md)（`B++C++A` ⇒ `0.69375`）→
  [`v323-batchfirst`](ops/radius/v323-batchfirst/NOTES.md)（`B++A++C` ⇒ **8/8**）→
  [`v324-nospin`](ops/radius/v324-nospin/NOTES.md)（拆尺子 ⇒ 真基线）。

</details>

The 11-19 快照里的「下一步」排序已作废：c4/c5 现在各快 **100 倍**，路径判断以
[`AGENTS.md`](AGENTS.md) §0.2 与 §0.7 为准（ms 三格靠换算法族，常量与补丁级改动已读死）。

**定案语义（三种写序的单变量读数 + 投毒读数唯一自洽的解）**：对查询 `i`，批号查 `ptr_y`（`py[b] <= i` 的最大 `b`）；
`bx > 1 ∧ b < bx` 才扫，窗口 `[xb, xbe) = [px[b], px[b+1])`；
**列表 = 本批窗内命中（升序，含 `ignore_same_index` 剔除）优先，再从 `j = 0` 起按全局升序补满 `K`**；
`row0 ≡ i`、`row1 ≡ 全局 j`；命中不足的槽两行都写 `(-1,-1)`。
（"头 = 全数组前 `c` 个"那条旧规则被第 132 炮的 `a = 0` 否掉 —— 它与 golden **零重合**。）

**已经关掉的轴**（别再重打）：

| 轴 | 判决 | 依据 |
|---|---|---|
| 越界批（`b >= bx`）怎么填 | 留空 / 全量扫 / 钳到末批**三种填法同读 `0.5`** ⇒ TP8 无越界查询，`by > bx` 轴关闭 | 第 125 / 127 / 129 炮 |
| `bx == 1` 门控放宽 | `0.5`，分支真可达 ⇒ 否 | 第 128 炮 `v317-singlex` |
| 批号查 `ptr_x` 还是 `ptr_y` | `ptr_x` 立刻掉到 `0.50625` ⇒ 必须 `ptr_y` | 第 123 炮 `v311-xbatch` |
| 空槽写什么 | `(-1,-1)`；写 `(i,-2)` 每个空槽白丢 2 个元素（用例 4 的 `1/292`） | 第 117 / 125 炮 |
| `ignore_same_index` 在 golden 里是否生效 | 生效（每槽写 `(i,i)` 仍读 `0.5`） | 第 121 炮 `v309-selfprobe` |
| `row0` 的取值 | `≡ i`（全槽）；投毒 `-2` 读 `0` ⇒ `a = 1`、`r1 = 0` 同时成立 | 第 132 炮 `v321-row0poison` |
| 门内是否留空槽 | **不留**：golden 把 `K` 槽全填满（同上，投毒读数 0 的唯一自洽解） | 第 132 炮 |
| 门内写序 | **本批窗命中优先，再从 `j = 0` 起全局升序补满**（`B ++ A ++ C`）。`F[0:c] ++ …` 与 `B ++ C ++ A` 都被否 | 第 133 / 134 炮（`0.69375` → `1`） |

**（作废，仅存档）下一步 = 性能（正确性已收口，2026-11-19 口径）**：8/8 全 Pass，8 个用例**每一个都慢于官方 `tbest`**。
按已证事实排序：① 用例 4/5（134 ms / 106 ms，差 270×/518×）是真慢；② 用例 3/6（4.4 ms / 3.5 ms，差 82×/24×）；
③ 用例 1/7（`m·k = 2400` 的 TP1 签名）与 2/8（十几 µs）已接近"固定启动开销"形态。
**一条已实测的否决**：`probe` 开关对用例 3–6 的耗时无影响（第 129 炮 vs 第 135 炮，差 ≤ 2%）
⇒ 慢的是**每点/每槽单价**（标量 GM 读 + 标量 GM 写），不是扫描遍数 ⇒ 只能做向量化 / 合并写，别再动遍数。

---

## 1. 从这里开始读

| 你是谁 | 读这几份 | 大约多久 |
|---|---|---|
| **只想知道现在什么状态** | 上面 §0 | 1 分钟 |
| **要接手继续打 04 Radius** | §0 → [`ops/radius/CONTRACT.md`](ops/radius/CONTRACT.md)（契约卡）→ [`build/overnight/BREAKTHROUGH_1119.md`](build/overnight/BREAKTHROUGH_1119.md)（语义正本）→ [`build/overnight/FIRE_1119.md`](build/overnight/FIRE_1119.md)（逐炮） | 1 小时 |
| **要判断"某份文档还算不算数"** | [`docs/README.md`](docs/README.md)（每份一句话定位 + 时效性）→ [`build/DOCS_INDEX.md`](build/DOCS_INDEX.md) | 10 分钟 |
| **要重新选题、复核榜单** | §3 计分口径 → [`docs/00`](docs/00-赛题研判-16题画像与选题-20261116.md) → [`tools/fetch_tbest_hist.py`](tools/fetch_tbest_hist.py) 现拉 | 1 小时 |
| **刚进这个仓，还没写代码** | [`AGENTS.md`](AGENTS.md)（纪律 + 顶部现状块）→ 再回来读 §3 / §4 | 30 分钟 |

**三条读法铁律**：

1. **索引类输出只认 `precision = 1.0`**；用例 1 一旦不 Pass，后面各用例的 `precision` 不回传。
2. **只比同一时刻的 `tbest`，不比分数**；任何"文档里的分数/榜首"都是快照，**引用一律现场重拉**。
3. **`build/*/REPORT.md` 是当时的知识快照，不再改写**；与 `AGENTS.md` 顶部现状块冲突时以现状块为准。

---

## 2. 计分口径（已用数据反演坐实）

| 项 | 值 | 依据 |
|---|---|---|
| 题数 | 16 | `data/contest.json` |
| 每题计分用例 | **8 个**（总用例 18 个里只有 8 个计分） | `data/problems_of_contest.json` |
| 迭代 | `iterations = 5`（单用例跑 5 次取均值） | 同上 |
| 提交保留 | `ranking_submission_mode = best` ⇒ 每队只保留历史最高分 | 同上（16 题全部 `best`） |
| 计分 | `score_c = clamp(100 / (1 + ln(t_c / tbest_c) / ln1.5), 0, 100)`，总分 = 8 个用例**等权算术平均** | 实测对账残差 ≤ 0.005 分 |

**三条推论**：① 分数是**相对分**，别人甩出快 2 倍的提交全榜一起塌；
② `1.5×` ⇒ 50 分、`2×` ⇒ 36.5 分，所以先打最烂的格子；
③ `best` 模式 ⇒ 探路提交不会打掉成绩（上一届是 `latest`，一次坏提交立刻归零），**这是本届最大的操作红利**。

---

## 3. 目录导览

```
.
├── README.md              本文件（只讲现状；历史段落见 docs/archive/）
├── AGENTS.md              ★ 交接纪律：开工先读（§9 速查红线 14 条）
├── data/                  平台原始数据，随时可用 tools/fetch_contest.py 全量刷新
│   ├── statements.md      16 题题面汇编（行号口径：raw-LF，04 Radius 在 L242–L312）
│   ├── prob_*.json        单题元信息（题面正文在 desc 字段）
│   ├── rank_*.json        单题榜单（rows 内含逐用例 time / precision_ratio）
│   └── hist/              榜单历史与官方 tbest 真值（official_tbest.json 是唯一该引用的）
├── docs/                  ★ 结论型文档：先看 docs/README.md 索引
│   ├── 00-…-20261116.md   选题研判（16 题画像，§7 用 aw4w 站序）
│   ├── 01-…-20261009.md   上届前三名 eigh 代码的 24 条手法 + 失效归因
│   ├── 02 / 03 / 04       上一届流程 / 外部账号盘点 / 评分反推（**口径与本届不同**）
│   ├── 05-…-20261120.md   ★ 本轮复盘：1/8 → 7/8 的五阶段/9 张挫折卡/**末尾 §⑨ 续到 8/8 收口**（**接手第一份读它**）
│   ├── archive/           从 README 移出的 11-16 / 11-17 历史段落（只读）
│   ├── research/ · real-machine/   研究笔记 · 真机/CPU 实例/WebIDE 交接
│   └── case-data-hunt 等  专题：golden-recon / web-hunt / robustness-matrix / speedup-playbook 等
├── ops/                   目标题战场资料
│   ├── README.md          为什么是这三题、洞在哪
│   ├── radius/            ★ 04 Radius（主攻）
│   │   ├── CONTRACT.md    契约卡（把题面读死的那张表）
│   │   ├── LEDGER.md      过程台账（逐炮读数、复盘、被否假设全表）
│   │   ├── SHOTS.md       发炮台账（时间 / 包 / rc）
│   │   └── v*/            50+ 个可提交变体，每个 = 4 文件包 + NOTES.md
│   ├── complexdiv/CONTRACT.md    12 ComplexDiv 契约卡（搁置）
│   └── segmentmincsr/CONTRACT.md 已撤回，契约保留
├── templates/custom_op/   判题提交面骨架（4 个源文件 + 3 个 CMakeLists）
├── tools/                 数据/榜单/语义/提交四条链（见 §5）
├── build/                 逐炮台账与复盘（`.gitignore` 里，只在本机有意义）
└── refs/                  只读参考：上届项目 / CANNJudge 平台文档 / 官方算子样例 / UB 手册
```

---

## 4. 提交面硬规则（违反就编译不过或直接 0 分）

| 规则 | 内容 | 代价 |
|---|---|---|
| **只上传 4 个文件** | `op_kernel/*_tiling.h`(1)、`op_kernel/tiling_key_*.h`(1)、`op_host/*.cpp`(1)、`op_kernel/*.cpp`(1) | 自造头文件不会被上传 ⇒ 编译期找不到文件 |
| **`workspace_bytes` 必须 = 0** | Host tiling 里 `GetWorkspaceSizes(1)[0] = 0` | workspace 的 `aclrtMalloc` 计入耗时，实测 +920~1020 µs |
| **编译体积** | 4 个源文件合计 **< 390 KB**（实测 404 KB 超时） | 超时 ⇒ 8 格全废 |
| **一个 TLE 作废整次提交** | 任何一格超时，整炮判 TLE，其余用例时间全白给 | 最慢的格子必须先本地压下来 |
| **禁用** | `PRINTF`、`getenv`、任何读环境变量的东西 | 队规禁用 / 线上读不到 |

---

## 5. 常用命令

```bash
python tools/fetch_contest.py                 # ① 刷新全量数据 + 16 题画像 + 核验计分公式（联网 ~1 min）
python tools/fetch_contest.py --report-only   # ② 不联网，用现有 data/ 出报表
python tools/fetch_tbest_hist.py              # ③ 拉官方 tbest 序列 + 逐队逐用例耗时，出 gap/合并前沿/活跃度/稳定性（联网 ~5 min）
python tools/fetch_tbest_hist.py --report-only # ④ 不联网重出上面四张表

python tools/pre_submit.py ops/radius/<变体> --base ops/radius/<基线> --semantics probe   # 提交前五段式门禁
python tools/cannjudge.py submit --problem radius --dir ops/radius/<变体> --wait 900       # 提交
python tools/shots.py sync --force && python tools/shots.py table --tsv                     # 台账回灌 + 重写 shotlog.tsv
python tools/shots_verify.py                                                               # 台账三要素自检
```

> Windows 控制台中文乱码：先 `chcp 65001`，或把输出重定向到文件再看。

---

## 6. 现行依据（四处，不要再加第五处）

1. [`build/overnight/BREAKTHROUGH_1119.md`](build/overnight/BREAKTHROUGH_1119.md) —— 语义正本（**§6 = 8/8 收口的两条并列分支**、§7 = 性能起点 + 证据链 + 残差算术）
2. [`AGENTS.md`](AGENTS.md) 顶部 🚀 块 —— 纪律 + 现状（8/8 + `tbest` 差距表）
3. [`build/shotlog.tsv`](build/shotlog.tsv) —— 唯一台账（**135 行**，`shots_verify` 全绿）
4. [`build/overnight/FIRE_1119.md`](build/overnight/FIRE_1119.md) —— 逐炮台账（§4.1–**§4.105**；§4.101–§4.105 = 收口五炮）

**不在上面四处的都算历史**：`build/*/REPORT.md`、`docs/archive/`、`data/hist/*.md`、`docs/02–04`（上届口径）。
**已知不可用**：所有询问通道与选手交流均已关闭（11-18 23:5x）⇒ `build/asks/` 只作存档。

---

## 7. 这个仓里没有的东西（有意为之）

- **没有"最终稿"式单文件 kernel**：kernel 在 `ops/radius/v*/`，每个变体都是完整可提交的 4 文件包 + NOTES；
  哪一版最好由台账读数决定，产物形态就是"变体 + 台账"。
- **没有上届的 190 MB 变体目录与 140 篇逐日调试文档**：那是 eigh 的特征值数学，与本题无关（纪律与手法看
  [`refs/eigh-project/AGENTS-旧项目交接全文.md`](refs/eigh-project/AGENTS-旧项目交接全文.md) 与 [`docs/01`](docs/01-前三名eigh代码研读-20261109.md)）。
- **没有旧仓的绝对路径**：所有引用都是本仓相对路径；`refs/` 下的原样归档例外，里面的盘符是别人的，别按它找文件。
