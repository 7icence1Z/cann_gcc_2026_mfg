# data/hist/ —— 榜单历史与官方 tbest 真值

> 这里有两类东西，**来源不同、口径不同，混用会得出错结论**：
> - `official_tbest.json` —— 本仓 `tools/fetch_tbest_hist.py` **现场拉取**的（可复现，唯一应该拿来引用的）
> - 其余文件 —— 上一届遗留的那个工作区（`cann2026` 下的 `work/w800_mfg`）在 2026-11-16 15:04–15:13 之间
>   用一次性脚本产出的**只读快照**（留作证据与措辞参考，**数字会过期**）

## 1. 数据源

| 源 | 地址 | 给什么 | 工具 |
|---|---|---|---|
| 判题平台公开 API | `https://cannjudge.cn/api/contests/name/gcc_2026_mfg` 等 | 赛事元信息、题面、榜单、**逐用例 tbest** | `tools/fetch_contest.py` |
| 第三方观测站 | `https://cann.aw4w.com/api/monitors` → `/api/monitors/{id}/history` | **官方 tbest 的时间序列** + 每队逐用例耗时 + 历史快照 | `tools/fetch_tbest_hist.py` |

观测站每 2 分钟采一次样，把每次榜单状态存成一个 `snapshot`（含 `testcases[].tbest` 与 `rows[].times`）。
这是**唯一能算出"合并前沿"和"tbest 推进速度"的源**——平台 API 只给当下这一帧。

## 2. 文件清单

| 文件 | 大小 | 是什么 | 能不能引数字 |
|---|---|---|---|
| `official_tbest.json` | ~200 KB | 本仓工具拉的全量：16 题的 tbest 序列、最新榜单逐用例耗时、合并前沿、活跃度 | ✅ **只认这个** |
| `monitors.json` | 72 KB | 观测站的 monitor 列表（含旧赛事 `2026_electronic`） | 结构参考 |
| `tbest.json` | 819 KB | 旧工作区导出的 16 题快照序列（`monitors` + `history`），15:08 | ⚠️ 已过期，可当格式样例 |
| `summary.json` | 14 KB | 旧工作区的一次汇总中间件 | ⚠️ 中间产物 |
| `真值gap.md` | 3.8 KB | 用官方 tbest 重算 gap，并标出**洞在哪个用例、多大量级** | ⚠️ 15:10 快照 |
| `合并前沿.md` | 1.9 KB | 各队逐用例最快拼装能得多少分 + 谁贡献了哪块 | ⚠️ 15:11 快照 |
| `推进.md` | 1.5 KB | 每题 tbest 开赛至今总提速、降次、近 24h 降次 | ⚠️ 15:11 快照 |
| `稳定性.md` | 1.6 KB | 同一组耗时换 24h/48h 前的 tbest 重算，看这题是不是被别人推着走 | ⚠️ 15:12 快照 |
| `动态.md` | 12 KB | 15:10 的活动流（谁在什么时候刷新了哪一格） | ⚠️ 15:10 快照 |

## 3. ⚠️ 三套编号并存，引用时必须写算子名

这是本仓最容易出事故的地方：**同一个"#6"，在三套编号里是三道不同的题。**

| 本仓 / 平台顺序（`docs/00` §2、`README.md` §4 用） | 算子名 | aw4w 站编号（`data/hist/*.md` 旧文件与 `docs/00` §7 用） | 题 |
|---|---|---|---|
| 01 | `cylinderquery` | 10 | 机器人抓取：CylinderQuery |
| 02 | `furthestpointsample` | 2 | 点云计算：FurthestPointSample |
| 03 | `ballquery` | 1 | 点云计算：BallQuery |
| **04** | **`radius`** | **4** | **点云计算：Radius** |
| 05 | `gridcluster` | 3 | 点云计算：GridCluster |
| 06 | `gathercoo` | 11 | 图计算：GatherCoo |
| 07 | `segmentmincsr` | 13 | 图计算：SegmentMinCsr |
| 08 | `spmmsum` | 14 | 图计算：SpmmSum |
| 09 | `spspmm` | 15 | 图计算：Spspmm |
| 10 | `randomwalk` | 12 | 图计算：RandomWalk |
| 11 | `complexabs` | 5 | 仿真计算：ComplexAbs |
| **12** | **`complexdiv`** | **6** | **仿真计算：ComplexDiv** |
| 13 | `complexexp` | （archived，无编号） | 仿真计算：ComplexExp |
| 14 | `fusedpropstep` | 9 | 仿真计算：FusedPropStep |
| 15 | `fouriertransform2d` | 8 | 仿真计算：FourierTransform2D |
| 16 | `complexexp__v2` | 7 | 仿真计算：ComplexExp（v2） |

⇒ **本仓以后一律用算子名或 `04`/`12` 这种"平台序 + 名字"双写**，不再单用数字。
`docs/00` §7 里那张"按长处重排"的表用的是 aw4w 编号（`#4` = radius、`#6` = complexdiv、`#11` = gathercoo、
`#13` = segmentmincsr），读的时候对照上表。

## 4. 两条必须记住的读数纪律

1. **`tbest` 是跑步机，不是常数。** 15:05→15:09 之间，`segmentmincsr` 的榜首就从 54.92 变成 72.16（别人提交了）。
   所以任何"我们比榜首快 N 倍"的结论，必须**当场重算**（`python tools/fetch_tbest_hist.py`，或者用 fetch_contest 的实时 tbest）。
2. **`tbest` 可以小于"当前榜面上任何可见耗时"。** 因为 `ranking_submission_mode=best`：
   每队只保留自己**得分最高**的那次提交，而 `tbest` 记的是**全历史**单用例最快。
   ⇒ 榜面拼装（合并前沿）常常到不了 100（如 `complexdiv` 只有 90.94），**这不矛盾**。
