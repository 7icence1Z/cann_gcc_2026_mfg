# cann_gcc_2026_mfg —— 2026 制造行业算子专场（预赛）参赛工作区

> 赛事：昇腾AI行业创新大赛——2026制造行业算子专场（预赛）
> 判题平台：<https://cannjudge.cn/public/gcc_2026_mfg>
> 报名平台：<https://competition.gitcode.com/competition/2118537324714082306/intro>
> 赛期：2026-11-09 23:00 ~ **2026-12-07 12:00**（北京时间），报名制（gitcode 队伍 1–3 人）
> 本文件末尾"数据新鲜度"一节写明每个数字是哪个时刻拉下来的。

---

## 0. 一句话现状（**2026-11-19 19:3x 破局更新**；§0.1 起是 11-17 的历史原文，别再引用）

**04 Radius 已连跑 124 炮。第 124 炮 `v313-headfirst` 让「用例 2」和「用例 3」同时读到 `precision = 1`（Pass）**
（用例 1 `47.592 µs`／用例 2 `11.600 µs`／用例 3 `4479.935 µs` 全 Pass；**用例 4 `WA 0.996575`**，`135.75 ms`；用例 5–8 `Skipped`）
⇒ 整表仍 `Wrong Answer`，**唯一原因就是用例 4**。
台账 [`build/shotlog.tsv`](build/shotlog.tsv)（**124 行**，`python tools/shots_verify.py` ⇒ `OK 124 / 124`）；
额度：11-19 已用 **33** 次（含 1 次 `cooldown` 计额），**剩 17**。

**定案语义（用例 2/3 双证）**：批号查 `ptr_y`（`py[b] <= i` 的最大 `b`）；`bx>1 ∧ b<bx` 才扫，`xb = px[b]`、`xbe = px[b+1]`；
`c` = 本批 `[xb,xbe)` 命中数；**头 = 全量升序 `F` 的前 `min(c,K)` 个**、**尾 = 从 `xbe` 回绕写满 `K`**；空槽 `(-1,-1)`。
等价 = 「前 `c` 槽取 `F`、其余槽取 `L`」——这才是第 119/120 炮 `r1(F) + r1(L) = E` 的真义（上界被取满的逐槽混用）。

**为什么 110 多炮打不到**：`±0.2` 噪声垫只属于 `v273` **之前**的多核共享缓存行时代；`v273` 之后同输入读数确定
（三个逐字节相同的包三发同读 `0.18125`），分辨率是**每槽 1 个元素** ⇒ 逐槽探针可裁决
⇒ [`build/overnight/SETTLE_1119.md`](build/overnight/SETTLE_1119.md) 的"分辨率定理 / 结构性死锁 / 终局停炮"**已撤销**（该文件顶部有声明）。

| 项 | 现状 | 依据 |
|---|---|---|
| 用例 2 | **Pass，`precision = 1`**（`11.600 µs`）← 2026-11-19 19:29 | 第 124 炮 `v313-headfirst` |
| 用例 3 | **Pass，`precision = 1`**（`4479.935 µs`） | 同上（第二份独立输入） |
| 用例 4 | `WA 0.996575` ⇒ `w/(2E) = 1/292` ⇒ `2E` 是 292 的倍数 | 同上 |
| 扫描序 | **定案**：`F` 前 `c` 个 + 从 `px[b+1]` 回绕 | [`BREAKTHROUGH_1119.md`](build/overnight/BREAKTHROUGH_1119.md) §1 |
| 批号来源 | **`ptr_y`**（换查 `ptr_x` 立刻掉到 `0.50625`） | 第 123 炮 `v311-xbatch` |
| 空槽标记 | `(-1,-1)`；用例 2/3 的 golden 是**满填**（我们这版一个空槽都没有也能读 `1`） | `v180` + 第 124 炮 |
| 下一步 | **`v314-padempty`**：空槽改 `(-1,-1)`（用例 2/3 逐字节 no-op） | 正本 §4.1 |
| `±0.2` 噪声垫 | ⛔ **只对 pre-`v273` 的包成立**，别再引用 | 正本 §3 |

⇒ **现行依据（四处，别再加第五处）**：[`build/overnight/BREAKTHROUGH_1119.md`](build/overnight/BREAKTHROUGH_1119.md)（正本）·
[`AGENTS.md`](AGENTS.md) 顶部 🚀 块（纪律 + 现状）· [`build/shotlog.tsv`](build/shotlog.tsv)（唯一台账）·
[`build/overnight/FIRE_1119.md`](build/overnight/FIRE_1119.md)（11-19 逐炮）。
⇒ **③（ASK / 官方回放）已永久不可用**（用户 11-18 23:5x：所有询问通道和选手交流都关闭）⇒ [`build/asks/`](build/asks/README.md) 只作存档。
⇒ **哪些文档是活的、哪些只是历史**：[`build/DOCS_INDEX.md`](build/DOCS_INDEX.md)·全仓体检 [`build/audit/DOC_AUDIT_1119.md`](build/audit/DOC_AUDIT_1119.md)。

### 0.1 以下为 2026-11-17 10:30 的原文（保留作历史，**读数与结论均已过时**）

**04 Radius 已连跑 17 炮：用例 1 已 Pass（36.637 µs，tbest 9.16 ⇒ 4.0×），用例 2 卡在 0.70 ——
索引类输出只有 precision = 1.0 算 Pass，所以用例 3–8 全部 `Skipped`，总分被第一处失败压死。**
最佳交付物 = [`ops/radius/v115-suffixlocal/`](ops/radius/v115-suffixlocal)；今日剩余提交额度 **33 炮**（每天 50）。

用例 2 的死结**不是性能，是语义**：后缀窗 `[px[b], N)` 读到 0.70，全量窗 `[0,N)` 0.41~0.49，
**但「闭合窗很差」这个反证只有一炮（v151 = 0.169，且它同时带着全局剔除）**——v125/v134 曾被记成"闭合窗读数"，
实际门控是 `ignoreSame != 0`、很可能跑的是全量窗。⇒ 题面字面语义（闭合窗 + 全局剔除）**还没被干净地证伪**，
官方族 golden（`cann/ops-gnn`）恰好就是这套写法。核对请看
[`ops/radius/LEDGER.md`](ops/radius/LEDGER.md) 的「10:20 台账对账」A/D 节（含逐炮门控审计表）。
题面 ↔ golden 的偏差登记在 [`ops/radius/CONTRACT.md`](ops/radius/CONTRACT.md) §7，
逐炮读数与复盘在同一份 LEDGER 里（含 09:55 收尾页）。

选题的依据（为什么不换题）仍然成立：判据不是"榜单空不空"，而是——**洞必须落在我们证明过能做的那一档量级上**：
上一届实测能力边界是"小 shape 距世界最快 1.3–1.6×（能做到），大 shape 差 17–49×（做不到）"，
所以只碰 **µs 级**的洞，不碰 ms 级的洞。完整推演见
[`docs/00-赛题研判-16题画像与选题-20261116.md`](docs/00-赛题研判-16题画像与选题-20261116.md)
与 [`ops/README.md`](ops/README.md) §1。

---

## 1. 赛制与计分口径（已被数据反演坐实，不是猜的）

| 项 | 值 | 依据 |
|---|---|---|
| 题数 | 16 | `data/contest.json` |
| 每题计分用例 | **8 个**（`ranking_testcase_count=8`，总用例 18 个里只有 8 个计分） | `data/problems_of_contest.json` |
| 迭代 | `iterations=5`（单用例跑 5 次取均值） | 同上 |
| 提交保留 | `ranking_submission_mode=**best**` ⇒ 每队只保留历史最高分 | 同上，16 题全部 `best` |
| 计分 | `score_c = clamp(100 / (1 + ln(t_c / tbest_c) / ln1.5), 0, 100)`，总分 = 8 个用例**等权算术平均** | 实测对账：残差最大 0.005 分，见 §5 |
| 技术栈 | CANN 9.0.0 · Ascend 910B（Atlas A2） | `cann_version` 字段 |

**三条推论（决定战术，全部从上面这张表直接读出来）：**

1. 分数是**相对分**。`tbest_c` 是全榜该用例历史最快，谁甩出一个快 2 倍的提交，**全榜一起塌**。
2. 分数在 100 处封顶 ⇒ "领先"的唯一含义是**比现前沿快一个数量级**；
   在 1.0×–1.3× 上抠毫秒没有名次意义（`1.5×` 就只剩 50 分，`2×` 只剩 36.5 分）。
3. `best` 模式 ⇒ **探路提交不会打掉成绩**（与上一届电力专场 `latest` 模式完全相反，那届一次坏提交立刻归零）。
   这是本届最大的操作红利：**可以放心用小包试探，但每次仍要记下 SID 与逐用例时间。**

---

## 2. 目录导览

```
.
├── README.md                  本文件：赛制口径 + 导览 + 下一步
├── AGENTS.md                  ★ 交接纪律：开工先读，22 条红线都在里面
├── data/                      平台原始数据（可随时用 tools/fetch_contest.py 全量刷新）
│   ├── contest.json           赛事元信息
│   ├── problems_of_contest.json  16 题简表（含每题 8 个 tbest）
│   ├── prob_<problemid>.json  单题元信息；**题面正文全在 desc 字段里**
│   ├── rank_<problemid>.json  单题榜单（合并全部分页；rows 内含逐用例 time / precision_ratio）
│   ├── statements.md          16 题题面汇编（人读版）
│   ├── gapmap.md              差距地图：逐用例耗时 × 榜首/tbest 倍数
│   ├── metrics.md / verdict.md / summary.md / fit.md / fit2.md / rows_detail.txt
│   │                          赛题画像与选题推演的中间表
│   └── hist/                  榜单历史与官方 tbest 真值（见其中 README.md）
│       ├── official_tbest.json     ★ tools/fetch_tbest_hist.py 现拉，唯一该引用的
│       ├── 真值gap.md / 合并前沿.md / 推进.md / 稳定性.md / 动态.md
│       │                          上一轮分析用的一次性脚本产出（只读快照，会过期）
│       └── monitors.json / tbest.json / summary.json
├── docs/                      结论型文档（人写的，按编号读）
│   ├── 00-赛题研判-16题画像与选题-20261116.md   ← 选题依据，先读这个
│   ├── 01-前三名eigh代码研读-20261109.md        ← 上届前三名代码的 24 条手法 + 4 条失效归因
│   ├── 02-入队与提交流程-20261019.md            ← 账号/报名/入队/提交限额（平台通用）
│   ├── 03-平台账号与FAQ-20261019.md
│   └── 04-评分与榜单反推方法-20261019.md
├── ops/                       目标题的战场资料
│   ├── README.md              为什么是这三题、洞在哪、怎么排期
│   ├── radius/CONTRACT.md     ★ 04 Radius 契约卡（把题面读死的那张表）
│   ├── complexdiv/CONTRACT.md ★ 12 ComplexDiv 契约卡
│   └── segmentmincsr/CONTRACT.md  已撤回，契约仍保留（首遇 tie-break / 空段哨兵）
├── templates/custom_op/       判题提交面骨架（4 个源文件 + 3 个 CMakeLists，取自组织方模板）
├── tools/
│   ├── fetch_contest.py       ★ 拉赛制/题面/榜单 + 反解核验计分公式
│   ├── fetch_tbest_hist.py    ★ 拉官方 tbest 时间序列 + 每队逐用例耗时（gap/合并前沿/活跃度）
│   ├── radius_hostsim.py      ★ Radius 语义参考模拟器（519 用例，按 policy 复刻 golden 的各种猜法）
│   ├── pre_submit.py          ★ 五段式提交前检查（pack_gate / 8 文件 / diff / 519 语义 / 预期）
│   ├── cannjudge.py           提交/查询 CLI（template / submit / query --sid / rank）
│   └── legacy-eigh/           上届自建工具（static_check / pack_upload / analyze_result / score_model）
└── refs/                      只读参考，不要改
    ├── eigh-project/          上届项目的 AGENTS 全文（纪律来源）、前三名代码研读笔记、文档地图
    ├── cannjudge-platform/    CANNJudge 平台文档 11 份（API / 提交评测 / 排行计分 / 常见问题）
    ├── ascendc-example-celu/  一个完整、规范的自定义算子实现（op_host 三段式 + op_kernel + UT）
    └── ascendc-ub/            UB bank 布局、地址分配、msopprof 使用手册、nd2nz
```

---

### 2.1 2026-11-17 新增（不在上面的树里）

```
ops/radius/v*/                  50+ 个可提交变体，每个 = 4 文件包 + NOTES.md
  ├─ v115-suffixlocal/          ★ 当前最佳：用例 1 Pass @36.637 µs + 用例 2 = 0.70
  ├─ v134-closedlocal/           最后一炮（用例 2 = 0.4375）
  └─ v152-slots/                 已建但本地语义门禁红，NOTES 顶部标了"不可提交"
ops/radius/SHOTS.md             发炮台账（时间 / 包 / rc）；分数索引见 LEDGER 收尾页
ops/radius/LEDGER.md            ★ 973 行主台账：逐炮读数、复盘、被否假设全表
tools/radius_hostsim.py         ★ 语义参考模拟器（519 用例，policy 20–31 复刻各种"golden 猜法"）
tools/radius_hostsim_vec.py     向量版模拟器（收窄 / 边界用）
tools/pre_submit.py             ★ 五段式提交前检查
tools/contract_oracle.py        契约 oracle：把题面 8 条契约写成 CPU 参考
tools/cannjudge.py              提交/查询 CLI
docs/research/                  14 篇研究笔记（向量 API / 判题经济学 / robustness / 变体 review）
refs/others/                    别人的提交与代码原样归档（provenance 见其 README）
build/                          （gitignore）炮台 fire.py + 一次性构造/检查脚本
```

---

## 3. 怎么用（四条命令）

```bash
# ① 刷新全量数据 + 打印 16 题画像 + 核验计分公式（联网，约 1 分钟）
python tools/fetch_contest.py

# ② 不联网，只用手上的 data/ 出报表
python tools/fetch_contest.py --report-only

# ③ 拉官方 tbest 真值 + 榜单历史，出 gap / 合并前沿 / 活跃度 / 稳定性四张表（联网，约 5 分钟）
python tools/fetch_tbest_hist.py            # 想比 24h 就加 --pages 24

# ④ 不联网，用已存的 data/hist/official_tbest.json 重出四张表
python tools/fetch_tbest_hist.py --report-only
```

① 的两张表是**16 题画像**（Pass 队数 / 榜首 / 第2 / 第3 / ≥80 区人数 / 榜首离 tbest 的最坏倍数）
与 **计分公式核验**（逐队残差）。第二张表任何一题残差 ≥ 3 分，说明那题另有口径，不要用公式外推。

③ 的四张表是**真值 gap**（洞在哪个用例、多大量级）、**合并前沿**（全榜拼装能到多少分）、
**活跃度**（窗口内最快被刷几次）、**稳定性**（换更早的 tbest 重算）。

> 中文在 Windows 控制台可能显示成乱码：先 `chcp 65001` 再跑，或把输出重定向到文件用编辑器看。

---

## 4. 战场态势（2026-11-16 15:18，`python tools/fetch_tbest_hist.py` 现拉）

"洞" = 榜首耗时 ÷ 官方 tbest ≥ 1.15；"合并前沿" = 把全榜每格最快拼起来能得的分数。

| # | 题 | 榜首 | 合并前沿 | 洞 | 洞的量级 | 判断 |
|---|---|---|---|---|---|---|
| **04** | 点云计算：Radius | **71.45** | **97.32** | 3 | **µs（9–24）** | ✅ **主攻**：大用例已被别人做到 tbest，不做算法突破 |
| **12** | 仿真计算：ComplexDiv | **82.89** | 90.94 | 3 | **µs（4–7）** | ✅ **并攻**：8 格全 µs，零算法风险 |
| **06** | 图计算：GatherCoo | 79.07 | 96.90 | 3 | µs（5–70） | ⭕ 备选：量级对，但 6 队挤 60–77，解法已扩散 |
| 07 | 图计算：SegmentMinCsr | 72.16 | 91.33 | 6 | µs + **0.46/1.5/1.5 ms** | ❌ **撤回**：一半是带宽与幂律负载均衡，墙是真的 |
| 09 | 图计算：Spspmm | 82.31 | 99.34 | 2 | 数十 µs | ❌ 不碰：SpGEMM 交集是算法族，全榜最热（24h 被刷 11–46 次） |
| 14 | 仿真计算：FusedPropStep | 91.97 | 91.97 | 1 | 371 µs | ❌ 一枝独秀，且前沿 = 榜首 |
| 10 | 图计算：RandomWalk | 89.65 | 94.04 | 1 | 13 µs | ⭕ 留观（难度 5） |
| 01 | 机器人抓取：CylinderQuery | 92.84 | 95.81 | 0 | — | ❌ 无洞 |
| 03 | 点云计算：BallQuery | 97.42 | 99.55 | 0 | — | ❌ 无洞 |
| 02 | 点云计算：FurthestPointSample | 90.34 | 98.50 | 0 | — | ❌ 无洞 |
| 05 | 点云计算：GridCluster | 91.14 | 97.69 | 0 | — | ❌ 无洞 |
| 08 | 图计算：SpmmSum | 95.63 | 95.63 | 0 | — | ❌ 一人全占（zjw24） |
| 11 | 仿真计算：ComplexAbs | 96.92 | 98.68 | 0 | — | ❌ 无洞 |
| 13 | 仿真计算：ComplexExp | 92.92 | 96.37 | 0 | — | ❌ 无洞 |
| 15 | 仿真计算：FourierTransform2D | 91.03 | 94.50 | 0 | — | ❌ 无洞 |
| 16 | 仿真计算：ComplexExp（v2） | 96.47 | 98.09 | 0 | — | ❌ 无洞 |

**04 Radius 的关键事实：榜单是碎的，没人两头都占。** 现榜首（71.45）把大用例（TP3–TP6：59/615/291/240 µs）
全做成全场最快（TP3 就是 tbest），但两个小用例 TP1/TP7 **是同一个 shape**，他跑 23.6 µs、比 tbest（9.16 µs）慢 2.57×；
而做出 9.16 µs 的那支队（54.78，第 3 名）在大用例上慢到 2886/2132 µs。于是：

- **补平 TP1+TP7 ⇒ 88.90**（第 2 名只有 58.49）；再补平 TP8 ⇒ **94.86**；再补 TP2 ⇒ 97.75。
- 小用例 ≈ **启动开销游戏**（9.16 / 6.27 µs 已被证明可达）；大用例 ≈ **O(M·N) 分块游戏**（1.01–1.05× 已到顶）。
- 这两件事**必须分开立项**，不要用一个 kernel 同时迁就两头。

⚠️ 数字天天在动：`segmentmincsr` 的榜首在 15:05→15:09 之间就从 54.92 跳到 72.16。
**任何结论都要用当次拉到的数据现场重算**，不要抄这张表。

**我们自己的位置（2026-11-17 10:00）**：用例 1 Pass @36.637 µs（榜首 23.58 / tbest 9.16 ⇒ 我们仍比榜首慢 1.55×），
用例 2 最好 0.70。⇒ **两条线都没到位**：小 shape 的启动开销没打下来（36.6 vs 9.16 = 4.0×），
用例 2 的语义根本还没对上。`best` 模式保证这些炮都不伤名次。

---

## 5. 数据新鲜度与口径声明

| 内容 | 时刻 | 备注 |
|---|---|---|
| `data/*.json`、`data/problems_of_contest.json`、`data/statements.md` | 2026-11-16 15:0x | `python tools/fetch_contest.py` 全量覆盖 |
| `data/hist/official_tbest.json` | 2026-11-16 15:1x | `python tools/fetch_tbest_hist.py`，**唯一该引用的 tbest 真值** |
| `data/hist/{真值gap,合并前沿,推进,稳定性,动态}.md` | 2026-11-16 15:10–15:13 | 上一轮分析的一次性脚本产出，只读快照，数字会过期 |
| `data/hist/{monitors,tbest,summary}.json` | 2026-11-16 15:05–15:09 | 同上，仅作格式样例与兜底 |
| `data/metrics.md`、`data/gapmap.md`、`data/verdict.md`、`data/研判.md`、`data/fit*.md` | 2026-11-16 14:2x–15:0x | 上一轮分析的中间产物，题面文本不会变，榜单类数字会过期 |
| `docs/00` 研判 | 2026-11-16 15:13 | §2 的榜首分是 14:20 快照，与 §4 表不一致，以 §4 / 现拉为准；**§7 用的是 aw4w 编号，见 `data/hist/README.md` §3 对照表** |
| `docs/01` 前三名研读 | 2026-11-09 | 上一届（eigh）赛后复盘，纯方法沉淀，不过期 |
| `ops/radius/{LEDGER,SHOTS}.md`、`tools/radius_hostsim.py` | 2026-11-17 10:30 | 本夜 **17** 炮的全部读数与结论（含 v153 = 第 17 炮）；**用例 2 的 golden 每次提交都重新随机**，单次 <1.0 的读数不可外推 |
| `ops/radius/CONTRACT.md` §7 | 2026-11-17 10:10 | 题面 ↔ golden 实测偏差登记（D2「fp32 累加」仍硬；D3/D5 的"跨批扫"已降级为未知，见 LEDGER 10:20 对账 A） |

**不要再引用"文档里的分数"当现状。** 唯一合法来源是当次 `fetch_contest.py` 拉的 `score` 字段，
或当次 `fetch_tbest_hist.py` 拉的官方 `tbest`。

---

## 6. 下一步（2026-11-17 10:00 改排，依据 `ops/radius/LEDGER.md` 收尾页）

⚠️ **先认清一件事：用例 2 的 precision 只要不是 1.0，用例 3–8 就全部 `Skipped`，总分被压在那里不动。
所以"补性能"在用例 2 语义打通之前几乎没有收益** —— 别再去磨用例 1 的 36.6 µs。

1. **用例 2 语义（唯一阻塞项）**。已锁死的零近似事实：`Σy_golden = 1830 槽 = 24.4/查询`（v142 全填探针）；
   我方后缀窗的填充总数几乎相同（24.7）；但真 kernel 的 0.70 反解 ⇒ 已填槽里只有约 **2/3** 的 `j` 对得上。
   ⇒ 不是"填多填少"，而是**有 1/3 的条目 `j` 值不同**。窗口族 + 剔除族 12 种组合已全试，最好 0.70。
   还剩三个没被干净否掉的方向（详见 `ops/radius/CONTRACT.md` §7 与 LEDGER 收尾 §三）：
   - ① `searchsorted(px, i)` 定窗：查询落进哪个 x 批就用哪个批的起点。v85 的版本（`i∈[px[b],px[b+1])`，
     直接丢掉落在区间外的查询）已否 = 0.34375，但"落进哪个批用哪个起点"没试过；
   - ② row0 也写批内号 `i - py[b]`（row1 写批内号已否，v116 = 0.43125；row0 从未单独试过）；
   - ③ 槽位基址批内化 `(i - py[b]) * K`：包已建（`v152-slots`），但本地门禁红（48/519 FAIL），
     kernel 需先全局填 `-1` 才自洽；
   - 三者**都必须用 `by > 1` 门控**，否则会打掉用例 1 的 Pass（v142 已证明该门控对用例 1 逐位无损）。
2. **用例 1 的 4.0× 是第二个已知洞**（36.637 vs tbest 9.163）。这条线是"启动开销"：块数 / `SyncAll` /
   host 侧取参 / 无谓 UB 清零。但在用例 2 打通前它只值 ~+8 分，优先级低于 ①。
3. **大用例（TP3–TP6）暂时别碰**：榜首已做到 1.01–1.05×，而且用例 2 不 Pass 时它们根本不会被执行。
4. **判断门照旧**：只认绝对时间 / roofline 百分比，不认"分数没涨就回滚"（`AGENTS.md` §5.1）。
5. **12 ComplexDiv 继续搁置**：04 的语义墙没翻过去之前，开第二题只会摊薄提交额度。
6. **额度纪律**：每天 50 炮；00:00–09:00 相邻两炮间隔 ≥30 min。用例 2 的 golden **每次提交都重新随机**
   （同族两炮差 0.02–0.31）⇒ **只有 1.0 可信，任何 <1.0 的单次读数都不能用来证明"方向对"**。

## 7. 这个仓里没有的东西（有意为之）

- **没有上届的 190 MB 变体目录与 140 篇逐日调试文档**：那些是 eigh 的特征值数学，与本题无关。
  要查纪律/手法，看 `refs/eigh-project/AGENTS-旧项目交接全文.md`（635 行，唯一权威）与 `docs/01`。
- **没有"最终稿"式单文件 kernel**：kernel 代码在 `ops/radius/v*/`（50+ 个变体，每个都是完整可提交的 4 文件包 + NOTES）。
  本次迭代的产物形态就是"变体 + 台账"，不是"一份定稿"；哪一版最好由 `ops/radius/SHOTS.md` / `LEDGER.md` 的读数决定。
- **没有旧仓的绝对路径**：所有引用都是本仓相对路径，换机/换盘不需要改文档（唯一例外是 `refs/` 下的**原样归档**，
  那是别人的文档，里面写着他们自己的盘符与旧路径，**不要按它去找文件**）。
- **`refs/` 下的部分相对链接是断的**：那些是华为官方文档集的节选，交叉引用指向我们没下载的章节与配图，
  属于归档原样保留，不是本仓的链接质量问题。
