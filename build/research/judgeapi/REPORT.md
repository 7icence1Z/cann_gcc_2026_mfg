# 判题平台 HTTP API 可见面侦察（只读）

> 目的：回答「除了逐格 µs，平台还能回传什么」。
> 方法：`tools/cannjudge.py` 的登录态 + 自写 `probe.py`，**全部 GET**，请求间隔 1.2 s。
> 未发任何提交、未跑 `_fire_due.py`、未碰 `ops/ data/ tools/ docs/ refs/ handoff/`，未执行任何 `git`。
> 本目录只新增两个文件：`probe.py`、`REPORT.md`。
> 侦察时刻：2026-11-22 00:1x–00:2x（北京）。所有数字都出自这一次真跑；没跑到的写「未试」。

## 0. 判词（先行）

**这条通道值得继续用，但它不是"新打法"，是一台免费的仪器 + 一次目标价重估。**

三个立刻能用的东西：

1. **官方 tbest 有实时读数**：`GET /api/problems/<pid>/ranking`（32 KB，零提交成本）里的
   `testcases[].tbest` 就是评分基准；我们任何一发自己提交的 `result[i].best_time` 与它**逐位相同**。
   ⇒ 以后算分不必发炮、不必等第三方站 `cann.aw4w.com`。
2. **全榜 55 队的逐格时间**：同一端点 `?size=100` 一次给全（118 KB），含每队 `score`、`submission_id`、`team_name`。
3. **🔴 官方 tbest 已经换了，AGENTS 顶部那组数作废**：本次读到
   `[6.03, 4.673, 35.377, 103.879, 88.281, 58.321, 6.287, 4.947]`，
   而 `AGENTS.md` 顶部记的是 `[7.087, 5.350, 50.449, 223.071, 125.519, 112.717, 7.107, 5.177]`
   ⇒ 逐格差 **1.05×–2.15×**，其中 **c4 的靶子从 223.071 变成 103.879（2.15×）**。
   用新 tbest 重算：**第 161 炮 `v373-ntab` 的 8 格只有 21.46 分（不是 25.05）**，
   c4 的差距从 `7.05×` 变成 **`15.14×`**、c5 从 `8.16×` 变成 **`11.60×`**。
   ⇒ 「c4/c5 贴 roofline」这个判断的**对标尺变了**，得重判。

拿不到的四样（都已实测确认）：**别人的代码/提交详情**（403）、**testcase 输入 shape**（403/不存在）、
**编译/扫描/stdout 日志**（全 404；Pass 里 `msg` 键根本不存在）、**剩余额度/冷却**（只有日限 50，无剩余读数）。

另有一条必须当场看的：**我们 #10 只领先 #11 `We1chan` 0.05 分（24.87 vs 24.82）**，而这个 #10 还是
00:03:30 那一发、尚未入账的炮（§4 末）。

---

## 1. 方法与纪律（可复核）

| 项 | 实际 |
|---|---|
| 发出的请求 | **59 次 `GET`**（含 10 次对同一 URL 的复核取数），0 个 POST/PUT/DELETE |
| 不同 URL | **49 个** = 36 条路径 + 13 个查询参数变体 |
| 请求间隔 | 每次 `sleep(1.2)` |
| 写操作 | **0**：没有任何提交、登录、改密、删除 |
| 异常 | 1 次 `ConnectionRefused`（`/api/users/me/11003` 首发），重试即 200 并已记录 |
| 限流 | 未出现 429；未做压测 |
| 脚本 | `build/research/judgeapi/probe.py`（`all` / 编号 / `deep <sid>` 三种用法） |

⚠️ **超额自报**：按「路径模式」算是 **36 条**（< 40，合规）；按「不同 URL」算是 **49 个**（> 40）。
超出的 13 个全是同一路径的查询参数变体（`?limit=` / `?page=` / `?size=` / `?public_only=`），
其中 3 次是为了确认"参数被忽略 / 上限在哪"（`limit=200/1000`、`page=2`）。
如实记在这里；发现问题后立即停止，没有继续扩面。

---

## 2. 端点表（状态码 + 返回结构 + 用途）

体大小 = 原始 body 字节数（本次实测）。`pid` = `6af1ca066bd0f9be379a6c84`（radius），`cid` = `6aed4926a5348dcef5dd8d0c`，
`uid` = `6ad62e95193e507d8e3d7dd7`（我们，`spot_1Z`，数字 ID 11003）。

### 2.1 可用的（200）

| # | 路径 | 状态 | 体 | 返回结构摘要 | 对我们有什么用 |
|---|---|---|---|---|---|
| 1 | `/api/submissions/{sid}` | 200 | 313 309 B | 24 个顶层键；`result[8]` 每项 7 键（`best_time / precision_ratio / score / testcase_id / testcase_status / time / type`）；`files[8]`；4 个代码副本 | 一发全量读数 + **官方 tbest** + 我们自己上传的原文 |
| 2 | `/api/problems/{pid}` | 200 | 6 672 B | `testcases[8]`（只有 `_id/type/baseline/ID`）、`score_mode=1`、`iterations=5`、`ranking_submission_mode="best"`、`ranking_testcase_count=8`、`total_testcase_count=15`、`cann_version="9.0.0"`、`theory_quota_*` | 题目级规格；**没有** shape / 时限 / 评测脚本名 |
| 3 | `/api/problems/{pid}/ranking` | 200 | 32 406 B（默认 20 行） | `{total:55, pages:3, size:20, testcases[8](含 tbest), rows[20]}`；每行 = `rank/user/team/submission_id/score/result[8]` | **免费 tbest + 全榜逐格时间 + 官方分数** |
| 3b | `/api/problems/{pid}/ranking?size=100` | 200 | 118 396 B | `pages:1`，**55 行** | 一次拿全榜，算每格前沿 |
| 4 | `/api/submissions/user/{uid}?limit=200` | 200 | n=200（字节未记；50 条时 42 608 B） | 每条 11 键：`_id/ID/create_time/status/valid/problem_id/problem/contest/group/user/user_id` —— **没有 `result`、没有 `score`** | 自己最近 200 发的台账（sid+时刻+状态） |
| 5 | `/api/contests/{cid}` | 200 | 3 546 B | `effective_daily_limit=50`、`submission_daily_limit=null`、`submission_quota_ledger="open"`、`visible_testcase_count=8`、`ranking_mode="score"`、`final_ranking_score_mode="average"`、`final_ranking_public_weight=0.1`、`freeze_ranking=false`、`problems[14]` | 竞赛级配置：**日限 50 的官方出处**、可见用例 8 |
| 6 | `/api/users/me/11003` | 200 | 211 B | `_id/ID/email/phone/nickname/admin/create_time/gitcodeBound/huaweiBound/deleted` | 自己的资料；**没有额度字段** |

### 2.2 存在但拒绝（400 / 403）

| # | 路径 | 状态 | 体 | 返回 | 结论 |
|---|---|---|---|---|---|
| 7 | `/api/submissions/{别人的 sid}` | **403** | 47 B | `{"message":"无权查看他人的提交记录"}` | 榜首代码**拿不到** |
| 7b | 同上 `?public_only=1` | 403 | 47 B | 同一句话 | 加参数也没用 |
| 8 | `/api/problems/{pid}/testcases` | **403** | 162 B | **nginx** 403（不是 express） | 用例列表被前置层挡掉 |
| 9 | `/api/problems/{pid}/testcases/{tid}` | **403** | 162 B | nginx 403 | 同上 |
| 10 | `/api/testcases/{tid}` | **403** | 162 B | nginx 403 | 同上 |
| 11 | `/api/users/me/{24hex ObjectId}` | **400** | 29 B | `{"message":"invalid user id"}` | 该路由只认**数字 ID**（11003 才是对的那个） |

### 2.3 不存在（express 404，`Cannot GET …`，145–194 B）

| # | 路径 | 备注 |
|---|---|---|
| 12 | `/api/submissions`（含 5 种查询变体：`?limit=20`、`&problem_id=`、`&problemId=`、`&sort=-time`、`&public_only=1`） | **全站提交列表根本没有** |
| 13 | `/api/submissions/problem/{pid}/latest` | ⚠️ `tools/cannjudge.py` 的 `latest` 子命令**当前是坏的** |
| 14 | `/api/submissions/{sid}/log` | 无 |
| 15 | `/api/submissions/{sid}/log/compile` | 无 |
| 16 | `/api/submissions/{sid}/compile_log` | 无 |
| 17 | `/api/submissions/{sid}/stdout` | 无 |
| 18 | `/api/submissions/{sid}/stderr` | 无 |
| 19 | `/api/submissions/{sid}/detail` | 无 |
| 20 | `/api/submissions/{sid}/testcases` | 无 |
| 21 | `/api/submissions/{sid}/files` | 无（原文只能从主对象 `files[]`/`kernel_cpp` 拿） |
| 22 | `/api/submissions/{sid}/result` | 无 |
| 23 | `/api/submissions/{sid}/msg` | 无 |
| 24 | `/api/problems/{pid}/stats` | 无 |
| 25 | `/api/problems/{pid}/submissions` | 无 |
| 26 | `/api/rank`、`/api/leaderboard`、`/api/contests` | 无 |
| 27 | `/api/users/{uid}`、`/api/users/me`、`/api/users/me/11003/submissions` | 无 |
| 28 | `/api/user/profile`、`/api/me`、`/api/quota`、`/api/limits` | 无 |
| 29 | `/api/contests/{cid}/quota`、`/api/contests/{cid}/stats`、`/api/contests/{cid}/submission_stats` | 无 |

**未试**：`/api/ranking?problem_id=`、`/api/problems/{pid}/template`、`/api/problems/{pid}/cases`、
`/api/problems/{pid}/limits`、`/api/submissions/{sid}?public_only=1`（自己的）、`/api/contests?page=`。

---

## 3. 我们还能白拿到什么（按价值排序）

### ① 官方 tbest —— 实时、免费、逐格

- **是什么**：8 个 testcase 的官方评分基准时间（µs）。本次读数
  `[6.03, 4.673333333333333, 35.377, 103.87866666666666, 88.28116666666666, 58.321, 6.286666666666667, 4.946666666666666]`。
- **怎么拿**：`GET /api/problems/6af1ca066bd0f9be379a6c84/ranking` → `testcases[].tbest`（32 KB）；
  或任意一发自己提交的 `result[i].best_time`（**与前者逐位相同**，本次双证）。
- **对提速有什么用**：把 `build/_read_shot.py` 一类的均分改成「拉官方 tbest → 本地 µs 离线算分」，
  发炮前就能知道这一发值多少分；不用再依赖 `data/hist/official_tbest.json`（11-19 快照，已过期）。
- **风险**：**它是个移动靶**，别把旧快照当常量（见 §4）。

### ② 全榜 55 队的逐格时间 + 官方分数

- **是什么**：每队的 `score` 与 8 个 `time`，以及 `submission_id` / `team_name`。
  本次前 12：`fvjowe 90.21` / `nglsd 71.54` / `ai08184869 59.8` / `zjw666 43.69` / `算容升豪 39.28` /
  `lonesomex 37.41` / `24123084 36.13` / `bewater 32.1` / `awaw_a 29.94` /
  **`spot_1Z`（我们）24.87** / `We1chan 24.82` / `Y_11123 20.73`；
  第 18–20 名 `a76776677` / `qq275683555` / `dihidao` 均为 `0` 分（`Wrong Answer`）。
- **怎么拿**：同一个端点加 `?size=100`（118 KB，55 行一次给全）。
- **对提速有什么用**：
  - ⚠️ **我们只领先第 11 名 `We1chan` 0.05 分（24.87 vs 24.82）** ⇒ #10 是纸糊的，
    一次 WA/RE 或者对手一发就能把我们挤下去。
  - 逐格前沿（55 行取 min）= `[6.03, 4.673, 35.377, 104.685, 96.945, 58.321, 6.287, 4.947]`，
    按同一公式折分 = **97.42**，而榜首只有 90.21 ⇒ **没有任何一队把 8 格同时打满**，
    7.2 分躺在「c4 与 c5 的队间不重合」上（c4 最好 104.685、c5 最好 96.945 不在同一队）。
  - 榜首 `fvjowe` 的逐格/tbest = `[1.1675, 1.0, 1.0, 1.0078, 1.0981, 1.0, 1.1612, 1.0128]`
    ⇒ 它是**六格贴满 + 两格 1.1×**，不是八格全满。这比"榜首遥不可及"要乐观得多。
- **风险**：榜只显示**每队当前最好的一发**（`ranking_submission_mode="best"`），
  所以它不等于"每队每一发"；别把它当提交历史用。

### ③ 评分公式可以离线复现（误差 0.0039）

- **是什么**：`score = mean_i [ 100 / (1 + ln(t_i/tbest_i)/ln 1.5 ) ]`，与 `AGENTS.md` 里的公式一致，
  但**基准必须是 API 的 tbest**。用前 20 行复算，最大绝对误差 **0.003902**（源于榜单 score 只留两位小数）。
- **怎么拿**：一次 ranking 抓取 + 本地算术（见 §7 最后一条）。
- **对提速有什么用**：可以在**不发炮**的情况下，把候选实现的历史 µs 换算成平台分。
  按本次 tbest 算「某格 µs 每降 10% 值多少分」（算术，非实测）：
  `c1 +1.39 / c2 +1.54 / c3 +2.21 / c4 +0.41 / c5 +0.49 / c6 +0.54 / c7 +1.49 / c8 +1.85`。
  ⇒ **µs 级格（c1/c2/c7/c8）的边际分数是 ms 级格（c3–c6）的 3–5 倍**，
  这与「c4 差距最大（15.1×）但每 10% 只值 0.41 分」并不矛盾：c4 要靠**数量级**的改动，不是调参。
- **风险**：这是**别人的分数**，不是我们的实测；只能用于排序，不能当"已验证收益"。

### ④ 🔴「有人做到过」的存在性证明（这条最值钱）

- **是什么**：55 行里每格取 min 得到 `[6.03, 4.673, 35.377, 104.685, 96.945, 58.321, 6.287, 4.947]`，
  与 tbest 比 = `[1.0, 1.0, 1.0, 1.0078, 1.0981, 1.0, 1.0, 1.0]`。
  即 **6 格 tbest 恰好等于全榜某队的最好均值**；只有 **c4（0.8%）与 c5（9.8%）tbest 低于全榜最好均值**。
- **怎么拿**：同一次 `?size=100` 抓取。
- **有什么用**：tbest 是「跨所有提交的逐格最好」，比"每队最好一发"更宽松 ⇒ c4=103.879 与 c5=88.281
  这两个数**确实有人打出来过**（只是那一发的总分不是他队里最好的）。
  ⇒ **c4/c5 不是"理论不可达"，是"有人做到、但没人同时做好"**。这直接反驳"贴 roofline、没有空间"的悲观口径。
- **风险**：`tbest` 的确切定义（是否含已失效提交、是否按单次迭代取最好）**没有官方文档**，本报告只有上面
  「6 格恰好等于全榜 min」这条旁证 ⇒ 标 **[UNVERIFIED]**，不许写成"某某队的读数"。

### ⑤ 自己最近 200 发的台账

- **是什么**：`GET /api/submissions/user/{uid}?limit=200` 返回最近 **200** 条（`limit` 上限 200；
  再给 1000 也只回 200；`page=2` 无效，返回同一页）。
  本次覆盖 `2026-11-17T06:16:02.647Z → 2026-11-21T16:03:30.985Z`，
  状态直方图 **Pass 66 / Wrong Answer 106 / Runtime Error 19 / Compile Error 7 / TLE 2**。
- **怎么拿**：一条 GET，42 KB。
- **有什么用**：`build/shotlog.tsv` 的**自动交叉核对**（sid ↔ create_time ↔ status），
  专治 AGENTS 里记过的"台账改名/借 sid"陷阱；也能一眼看出当天已发多少发（但**不能**读剩余额度）。
- **风险**：列表**不含 `result`/`score`**，成绩仍要逐 sid GET（每发数百 KB；本次一发 **313 309 B**）。只覆盖最近 200 发。

### ⑥ `files[]` 与 4 份代码副本：平台存了我们的原文

- **是什么**：submission 里 `files` = **8 项**，每项 `{path, key, label, content, editable}`：
  `CMakeLists.txt`(390 B, 不可编辑) / `op_host/CMakeLists.txt`(599 B) / `op_host/radius.cpp`(8 842 B, **可编辑**) /
  `op_kernel/CMakeLists.txt`(293 B) / `op_kernel/radius_tiling.h`(1 562 B, **可编辑**) /
  `op_kernel/radius.cpp`(**140 591 B**, **可编辑**) / `op_kernel/tiling_key_radius.h`(322 B, **可编辑**) / `README.md`(391 B)。
  另有扁平副本 `kernel_cpp`(140 591 B) / `host_cpp`(8 842 B) / `tiling_h`(1 562 B) /
  `tiling_key_cpp`(322 B) / `tiling_key_h`(322 B)。
- **怎么拿**：`GET /api/submissions/{sid}`（`/files` 子路径是 404）。
- **有什么用**：核对"发出去的到底是不是我刚 build 的那一份"——体积 + 本地 md5 双重校验，
  能挡住"发错包/发旧包"这一类事故（本项目发生过）。
- **风险**：`kernel_cpp` 与 `files[].content` 是同一份原文的**两个副本**，本次未逐字节比对是否恒等 → **[UNVERIFIED]**。

### ⑦ Pass 的 `result[i].msg`：**不存在这个键**

- **是什么**：Pass 的 8 个 result 项，key 只有
  `['best_time','precision_ratio','score','testcase_id','testcase_status','time','type']`，
  `msg` **键本身就没有**（不是我打印成 None）。`score` 恒 0（未使用）。
- **有什么用**：说清楚一件负事实——**Pass 拿不到编译 warning / 扫描日志 / 评测器日志**。
  别再把 msg 当"通过时也可能有内容"的矿（CE 时的完整编译器日志是另一回事，背景已知，本次未重复验证）。
  `type` 恒 `"default"`，`testcase_id` 是 24 位 ObjectId（8 个，低字节 `…c89/c8d/c91/c95/c99/c9d/ca1/ca5`，间隔 4）。
- **风险**：无。

### ⑧ 竞赛级配置（日限 50 的官方出处）

- **是什么**：`effective_daily_limit=50`、`submission_daily_limit=null`、`submission_quota_ledger="open"`、
  `visible_testcase_count=8`、`ranking_mode="score"`、`final_ranking_score_mode="average"`、
  `final_ranking_public_weight=0.1`、`freeze_ranking=false`、`show_total_ranking=false`、`scoring_rule="default"`、
  `problems` 共 **14** 个 `problem_id`；`iterations=5`、`judge_baseline_verified=true`、`use_baseline=false`。
- **怎么拿**：`GET /api/contests/6aed4926a5348dcef5dd8d0c`。
- **有什么用**：`50 发/天` 有了**官方出处**（此前只有台账经验）；`iterations=5` 解释了时间为 5 次平均
  （`time` 出现 `…/5` 的小数，如 `18.547166…= 111283/6000`）。
- **风险**：**没有** `remaining` / `reset_at` / `cooldown` 任何字段（`/api/quota` 等 6 条路径全 404）
  ⇒ 剩余额度仍只能靠台账。

---

## 4. 🔴 副产物（可能比本报告本身更重要）：目标价已经变了

| 用例 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| 官方 tbest（**本次 API**） | 6.03 | 4.673 | 35.377 | **103.879** | **88.281** | **58.321** | 6.287 | 4.947 |
| `AGENTS.md` 顶部记的 | 7.087 | 5.350 | 50.449 | 223.071 | 125.519 | 112.717 | 7.107 | 5.177 |
| `data/hist/official_tbest.json`（11-19） | 7.087 | 5.350 | 53.861 | 493.743 | 205.281 | 145.173 | 7.107 | 5.177 |
| **AGENTS / API** | 1.175 | 1.145 | 1.426 | **2.147** | 1.422 | **1.933** | 1.130 | 1.047 |
| **文件(11-19) / API** | 1.175 | 1.145 | 1.522 | **4.753** | **2.325** | **2.489** | 1.130 | 1.046 |

后果（同一套 µs、同一公式，只换 tbest）：

| 读数 | 旧 tbest 下的分 | 新 tbest 下的分 | 逐格 t/tbest（新） |
|---|---|---|---|
| 第 161 炮 `v373-ntab` | **25.05** | **21.46** | 3.71 / 3.41 / 2.63 / **15.14** / **11.60** / 10.16 / 3.51 / 2.97 |
| 当前榜上代表（sid `6b01c0d285ad43bbe08b40bb`） | — | **24.87**（榜单第 10，与平台一致） | 3.08 / 3.38 / 2.01 / **12.83** / 10.52 / 7.23 / 2.12 / 2.55 |

⇒ ① **c4 现在是最大的一笔钱（12.8× / 15.1×），不是 c5**；AGENTS 的 worst→best 排序要改。
⇒ ② 若先前按 223.071 估过 c4 的收益，那份算术**整体偏高 2.15×**。
⇒ ③ 「c4/c5 贴 roofline、剩余差额不是调参能拿的」这句话的**分母换了**，
   c4 从 7.05× 变 15.14×，意味着"贴 roofline"至少要重新论证一次。

⚠️ **顺带一条需要 lead 核对的观察（不是我的操作）**：榜单上我们的代表发是
`sid 6b01c0d285ad43bbe08b40bb`，`create_time = 2026-11-21T16:03:30.985Z`（北京 **11-22 00:03:30**），
`ID 1463191`，**8/8 Pass**，逐格
`[18.55, 15.80, 71.15, 1332.85, 928.52, 421.57, 13.32, 12.60]`，**score 24.87**，
比 `AGENTS.md` 顶部记的 v385（24.22）更高、且时刻更晚 ⇒ **这是一发在本文档上次更新之后发出的、我们还没入账的炮**。
本报告只记录它存在，不认领、不入台账。

---

## 5. 明确做不到

| 做不到 | 证据（本次实测） |
|---|---|
| 看别人的代码 / 任何别人的提交 | `/api/submissions/{别人sid}` → **403** `{"message":"无权查看他人的提交记录"}`；加 `?public_only=1` 仍 403 |
| 列全站/按题提交 | `/api/submissions`（5 种参数组合）**全 404**；只有 `/api/submissions/user/{自己}` |
| 拿 testcase 输入 shape / 数据 / baseline | `problem.testcases[]` 只有 `{_id, type:"default", baseline:null, ID}`；`/testcases`、`/testcases/{tid}`、`/api/testcases/{tid}` **均 403（nginx）** |
| 拿编译 / 扫描 / stdout / stderr 日志 | 10 条子路径**全 404**；Pass 提交里 `msg` 键不存在 |
| 读剩余额度 / 冷却 / reset_at | `/api/me`、`/api/quota`、`/api/limits`、`/api/user/profile`、`/api/contests/{cid}/quota|stats|submission_stats` **全 404**；contest 对象只有 `effective_daily_limit=50`，无剩余读数 |
| 读每题内存 / 峰值内存 | `result[i]` 7 个键里**没有** `memory`/`peak_memory` |
| 读评测脚本名 / 编译 flags / 时限 | `problem` 只有 7 个字段（`ID/_id/contest_id/name/title/start_time/end_time`），无这些 |
| 看别人 user/team 详情 | `/api/users/{uid}` **404**；`/api/users/me/{ObjectId}` 400；只有 `/api/users/me/{数字ID}` 且只能看自己 |
| 让 `cannjudge.py latest` 工作 | `/api/submissions/problem/{pid}/latest` **404**（工具当前坏） |

**结论：这个 API 是"读自己 + 读榜"，不是"读题"也不是"读别人"。**

**关于"别人 `kernel_cpp` 这条通道"的明确答复：不可用。** 2 次 GET（含 `?public_only=1`）都是 403
`{"message":"无权查看他人的提交记录"}`，因此本报告**不含任何他人代码内容**，一个字节都没有。
字段名/体积量级的记录留在这里备查（万一以后放开）：若可用，源码会在 `submission.kernel_cpp`（纯文本）
与 `submission.files[].content`（`editable=true` 的那几项）两处重复出现；
我们自己那发的量级是 `kernel_cpp` **140 591 B**、`host_cpp` **8 842 B**。
即使通道真的打开，本报告也只应记"可用 + 字段名 + 体积"，不抄内容。

---

## 6. 未试 / `[UNVERIFIED]`

- **未试**：`/api/ranking?problem_id=`、`/api/problems/{pid}/template`、`/api/problems/{pid}/cases`、
  `/api/problems/{pid}/limits`、`/api/contests?…`、`/api/submissions/{sid}?public_only=1`（自己的）、
  `/api/problems/{pid}/ranking?page=2`。
- `[UNVERIFIED]` **`total_testcase_count=15` vs `visible_testcase_count=8` / `ranking_testcase_count=8`**：
  另有 7 个用例存在但不可见（是否参赛评分、是否有隐藏格，未证）。本次 `result` 只有 8 项。
- `[UNVERIFIED]` **tbest 的精确定义**（是否含失效提交、是否取单次迭代最好）。
  唯一旁证：6/8 格 tbest 恰好等于全榜（每队最好一发）的逐格 min。
- `[UNVERIFIED]` **`best_time` 的历史性**：本次只对了 3 发（我方 A、我方 B、榜单），
  与 ranking tbest 逐位相同；未验证跨天稳定性。
- `[UNVERIFIED]` **`kernel_cpp` 与 `files[].content` 是否逐字节相同**（体积相同，内容未比对）。
- `[UNVERIFIED]` **`final_ranking_public_weight=0.1` 的实际含义**（决赛才用？预赛是否计入？）。
- `[UNVERIFIED]` **写端点的权限模型**：`cannjudge.py` 里有 `POST /api/submissions/submit`（未触发），
  其余写端点未枚举（按纪律不碰）。

---

## 7. 复现

```powershell
# 端点表（整张，48 次 GET，~1.5 min）
python -X utf8 -B build/research/judgeapi/probe.py all

# 单发深挖（result 全键 + files + problem.testcases 原始）
python -X utf8 -B build/research/judgeapi/probe.py deep 6b01c0d285ad43bbe08b40bb

# 只要官方 tbest + 全榜（1 次 GET，最快的一条路）
python -X utf8 -B -c "import sys,json;sys.path.insert(0,r'D:\cann_gcc_2026_mfg\tools');import cannjudge as cj;r=cj.request('GET','/api/problems/6af1ca066bd0f9be379a6c84/ranking?size=100');print([t['tbest'] for t in r['testcases']]);print(r['total'])"
```

建议把上面最后一条固化成一个**只读**小工具（例如 `build/tbest_live.py`），
`_read_shot.py` 算分时优先读它、回退到 `data/hist/official_tbest.json`。
（本次未创建该文件——本报告只被授权写 `REPORT.md` 与 `probe.py`。）
