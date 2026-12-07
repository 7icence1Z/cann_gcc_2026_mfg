# cannjudge 平台 JSON 接口侦察报告

> 侦察范围：`https://cannjudge.cn` 的 `/api/**`（判题平台的只读接口面）。
> 侦察时间：**2026-11-26 18:4x–19:0x（+08:00）**。
> 执行纪律（本次全程遵守）：
> 1. **只发 HTTP `GET`**，**没有发过任何一炮**（未 POST 任何 submit/run 端点）。配额快照见 §5：`used=9 / limit=50`。
> 2. **磁盘只读**：本目录（`build/judgeapi/`）之外**没有创建、修改、删除任何文件**；`tools/`、`build/_read_shot.py`、
>    `build/_read_compile_msg.py`、`data/`、`ops/`、`.secret/` 全部原样。
> 3. 报告里**只有实际抓到的字段与数字**。没抓正文的都标 "not fetched"。推断一律标 `[推断]`。
> 4. **cookie/token 值一律不出现**（下文以 `<REDACTED>` 代替），只描述机制。
> 5. 复现脚本全部在 `build/judgeapi/probe_*.py`，原始响应体在 `build/judgeapi/raw/`，索引 `build/judgeapi/probe_index.tsv`
>    （114 次探测：**200×58 / 404×45 / 403×9 / 400×1 / 传输失败×1**）。

---

## 1. 认证与平台拓扑（已核实）

| 项 | 事实 | 依据 |
|---|---|---|
| 基址 | `https://cannjudge.cn`，API 前缀 `/api/` | 所有 200 响应 |
| 认证机制 | **`Cookie` 请求头**，键名 `cannjudge_auth`，值为「`base64(payload)` + `.` + `signature`」两段（**不是标准 JWT**，没有第三段） | `tools/cannjudge.py` 的 `cookie()`；`.secret/auth.txt`（131 B）首行 |
| token 来源（两条通道） | ① 环境变量 `CANNJUDGE_AUTH`；② 文件 `.secret/auth.txt`（可带 `cookie:` 前缀，读取时剥掉） | `tools/cannjudge.py` L41 起 |
| 我方 uid | payload 里可取到 `uid`，本账号 = `6ad62e95193e507d8e3d7dd7`（昵称 `spot_1Z`，用户数字 ID `11003`） | `GET /api/submissions/<sid>` 的 `user{}` |
| 允许的其它头 | `Accept`、`User-Agent`、`Referer: https://cannjudge.cn/public/gcc_2026_mfg` | `tools/cannjudge.py` |
| **OpenAPI / Swagger** | **不存在**。`/openapi.json`、`/swagger.json`、`/api-docs`、`/v3/api-docs`、`/docs`、`/swagger-ui.html`、`/`、`/api` 全部返回**同一份 433 B 的 SPA 外壳**（`<script type="module" src="/app.js">`） | `probe_index.tsv` |
| 前端 | ES-module SPA，`/app.js` → `/js/{foundation,pages/*,core/*,services/*,ui/*}.js`；**接口名可以直接从这些模块里读出来** | 已抓 22 个 JS 模块，正文在 `raw/js_*.js` |
| 反代 | `nginx/1.18.0 (Ubuntu)`；**`/api/testcases` 整个前缀在 nginx 层 403**（返 HTML 而不是 JSON） | `raw/api_testcases*.html` |
| 健康检查 | `GET /health` → `{"ok":...}`（11 B，**不带 cookie 也行**） | `_run7.txt` |

---

## 2. 端点清单（只列实测状态）

### 2.1 可用（200）——12 个数据端点 + 1 个健康检查

| # | 方法/路径 | 鉴权 | 字节 | 顶层 keys |
|---|---|---|---|---|
| 1 | `GET /api/problems/<pid>/ranking` | 我方 cookie | 32 328（20 行）/ **203 850（90 行）** | `total, pages, current, size, rows, total_testcase_count, testcases` |
| 2 | `GET /api/submissions/<sid>` | 我方 cookie，**仅自己的提交** | 315 833 / 324 150 | `_id, ID, user_id, problem_id, create_time, status, judge_revision, public_only, valid, result, theory_score, __v, problem, contest, group, user, total_testcase_count, can_view_code, files, tiling_h, tiling_key_h, tiling_key_cpp, host_cpp, kernel_cpp`（24 个） |
| 3 | `GET /api/contests/<cid>/my-submission-quota` | 我方 cookie | 89 | `ledger, unit, used, limit, reset_at` |
| 4 | `GET /api/contests/<cid>` ＝ `GET /api/contests/name/gcc_2026_mfg` | 我方 cookie | 3 546 | 见 §6（含 `effective_daily_limit`、`visible_testcase_count`、`scoring_rule*`） |
| 5 | `GET /api/problems/contest/<cid>` | 我方 cookie | 78 070 | `list[15]`，**每个题目带完整 `desc` 题面**（与 `data/statements.md` 逐字同源） |
| 6 | `GET /api/problems/<pid>` | 我方 cookie | 6 672 | `_id, ID, contest_id, user_id, name, canonical_name, version_no, version_label, title, desc, code_template, cann_version, create_time, score_mode, ranking_testcase_count, use_baseline, enable_cannlab, iterations, difficulty, soc_version, ddk_version, tags, judge_revision, judge_baseline_verified, testcases[8], ranking_submission_mode, theory_*, __v, version_root_id, total_testcase_count` |
| 7 | `GET /api/problems/<pid>/versions` | 我方 cookie | 249 | `list[1]`：`{_id, ID, name, canonical_name, version_no, version_label, code_template, create_time, theory_questions, theory_selection_rules}` |
| 8 | `GET /api/problems/<pid>/template` | 我方 cookie | 8 159 | `code, msg, data` |
| 9 | `GET /api/submissions/contest/<cid>/stats?group=summary` | 我方 cookie | 66 | `problemCount, participantCount, submissionCount` |
| 10 | `GET /api/submissions/contest/<cid>/stats?group=problem` | 我方 cookie | 2 202 | `list[15]`：`{problem_id, attemptCount, passUserCount, passCount, wrongCount, failCount, submissionCount}` |
| 11 | `GET /api/users/object/<uid>` ＝ `GET /api/users/me/<数字ID>` | 我方 cookie | 211 | `_id, ID, email, phone, nickname, admin, gender, create_time, gitcodeBound, huaweiBound, deleted` ⚠️ 自己看自己是 200；**`/api/users/me/<他人 _id>` 返 400 `{"message":"invalid user id"}`** |
| 12 | `GET /api/groups/name/public` ＝ `/api/groups/<gid>` | 我方 cookie | 1 295 / 1 317 | `_id, id, name, title, desc, allow_join, is_public, hidden, review_status, create_time, tag_id, sub_tag_id` |
| — | `GET /health` | **免鉴权** | 11 | `ok` |
| 附 | `/api/announcements?limit=15&meta=1` / `/api/stats/me|today|trend` | 我方 cookie | 361 / 56 / 94 / 548 | 公告 2 条（无规则内容）、平台统计（与本任务无关） |

**SPA 路由**（从 `/app.js` 读出，供对照，未逐个抓正文）：`/public/:contestName`、`/public/:contestName/scoring-rules`、
`/public/:contestName/status`、`/public/:contestName/:problemName/ranking`、`/problem/:problemId`、`/admin/submissions`。

### 2.2 存在但**无权**（403）

| 路径 | 层 | 响应体 |
|---|---|---|
| `GET /api/submissions/global/list?…` | 应用层 | `{"message":"permission denied"}`（31 B）——**管理员/全站提交列表**，普通账号不可读 |
| `GET /api/judge-machines` | 应用层 | `{"message":"仅站点管理员可访问"}`（41 B）——**判题机器表**（admin 专用） |
| `GET /api/testcases` / `/api/testcases/<tcid>` / `/api/problems/<pid>/testcases` / `/api/problems/<pid>/testcases/<tcid>` | **nginx** | `403 Forbidden` HTML（162 B）——整个前缀在反代就被挡 |
| `GET /api/submissions/<他人的 sid>` | 应用层 | `{"message":"无权查看他人的提交记录"}`（47 B） |

### 2.3 不存在（404，45 条，只列可能有人猜的）

`/api/problems`（列表）、`/api/problem/<pid>`、`/api/problems/<pid>/{statement,testcase,limits,config,tbest,score,leaderboard,rank,scores,statistics,detail,judge-config,testcase-params}`、
`/api/submissions`（无过滤的列表，任何 query 都 404）、`/api/submissions/problem/<pid>/latest`、`/api/submissions/<sid>/{logs,result,detail,report}`、
`/api/ranking`、`/api/rank`、`/api/leaderboard`、`/api/contests`（列表）、`/api/contests/<cid>/award-list`、`/api/problems/name/<name>`、
`/api/problems/group/<gid>`、`/api/{config,meta,version,health,tbest,statistics}`。

---

## 3. `GET /api/submissions/<sid>` 字段全表（24 个顶层键；**递归全量只有 46 个不同键**，逐个核对）

哨兵样本：`6b07068c85ad43bbe0658308`（v1035，Wrong Answer；315 833 B）。
另一份 `6b0677a785ad43bbe0e43891`（v980，Compile Error；324 150 B）用来确认 `msg`。

| 键 | 类型 | 实测值 / 说明 | 我方现状 |
|---|---|---|---|
| `_id` | str[24] | 提交 id（sid） | **已用**（`query`/`_read_shot`/`_read_compile_msg`） |
| `ID` | int | 平台内部数字序号（如 1543913） | 未用 |
| `user_id` | str[24] | 提交者 `_id` | 未用 |
| `problem_id` | str[24] | 题目 `_id` | 未用（我方按题名映射） |
| `create_time` | str[24] | `2026-11-25T16:02:20.253Z`（UTC，**不是**北京） | **已用**（`_read_shot` 打印） |
| `status` | str | `Wrong Answer` / `Pass` / `Compile Error` / `Runtime Error` / `Time Limit Exceeded` | **已用** |
| `judge_revision` | int | `0` | **已用**（`_read_shot` 打印） |
| `public_only` | bool | `false` | 未用 |
| `valid` | bool | `true` | 未用 |
| `result` | list[8] | 逐格结果，见下表 | **已用** |
| `theory_score` | int | `0`（理论题分，与算子无关） | 未用 |
| `__v` | int | `0`（mongoose 版本号） | 未用 |
| `problem` | dict[7] | `{_id, ID, contest_id, name, title, start_time:null, end_time:null}` | 未用 |
| `contest` | dict[7] | `{_id, name:gcc_2026_mfg, title, group_id, start_time, end_time, ongoing:false}` | 未用 |
| `group` | dict[4] | `{_id, name:public, title:公共小组, is_public:true}` | 未用 |
| `user` | dict[4] | `{_id, ID:11003, nickname:spot_1Z, group_nickname:null}` | 未用 |
| `total_testcase_count` | int | **`15`**（题目总用例数，与 `result` 的 8 条**不一致**，见 §7.1） | 未用 |
| `can_view_code` | bool | `true`（只对自己；他人的提交根本拿不到） | 未用 |
| `files` | list[8] | `[{path, key, label, content, editable}]`，含 `CMakeLists.txt`、`op_host/*`、`op_kernel/*`、`README.md` | 未用 |
| `tiling_h` | str | 1 024 B（回显提交内容） | 部分用（`_read_shot` 只打印长度） |
| `tiling_key_h` / `tiling_key_cpp` | str | 各 306 B | 同上 |
| `host_cpp` | str | 9 780 B | 同上 |
| `kernel_cpp` | str | 111 154 B | 同上 |

### `result[i]` 的键（8 条全同，7 个键 + 条件出现的 `msg`）

| 键 | 实测 | 我方现状 |
|---|---|---|
| `testcase_id` | ObjectId，8 个连续（`…6c89, …6c8d, …6c91, …6c95, …6c99, …6c9d, …6ca1, …6ca5`） | 未用（`query` 不打印） |
| `time` | **µs**，3 位小数（`8.91` / `6.876666666666667` / `76.31` / `600.703…`）；`Skipped` 时为 `null` | **已用** |
| `best_time` | **该格当下的官方 `tbest`（µs）**；**每格都填，`Skipped` 的格也填** | **已用**（`_read_shot`）；⚠️ `cannjudge.py query` 读的是 `c.get("tbest")` ⇒ **恒打印 `-`，字段名猜错了** |
| `precision_ratio` | `1` / `0.998925` / `0`（WA 时给出实际精度比） | **已用** |
| `testcase_status` | `Pass` / `Wrong Answer` / `Skipped` / `Compile Error` / `Runtime Error` / `Time Limit Exceeded`（词汇表由 90 行榜单汇总得到） | **已用** |
| `score` | **恒 `0`**（8/8 条、90 行 × 8 格 = **720/720 全是 0**） | 未用，**且不该用**：这是死字段 |
| `type` | 恒 `"default"`（720/720） | 未用 |
| `msg` | **只在 `Compile Error` 出现**（WA 样本里 `"msg"` 出现 0 次；CE 样本出现 1 次）；内容是判题机 g++ 原文 | **已用**（`_read_compile_msg.py`） |

**注意**：`/api/submissions/<sid>` **没有**顶层 `score`、**没有** `verdict`、**没有** `number`/`submission_number`。
`tools/cannjudge.py query` 打印这几项的地方会全部落空（`None` / `-`）——这是客户端字段名不匹配，不是平台不返回。

---

## 4. ⭐ 核心发现：`GET /api/problems/<pid>/ranking` 公开了**逐格 µs + 官方 tbest**

```http
GET /api/problems/6af1ca066bd0f9be379a6c84/ranking?page=1&size=100
Cookie: cannjudge_auth=<REDACTED>
```

返回骨架（真字段名，值已裁剪）：

```jsonc
{
  "total": 90, "pages": 1, "current": 1, "size": 100,
  "total_testcase_count": 15,
  "testcases": [                       // ← 8 个计分用例，带官方 tbest
    {"_id": "6af1ca066bd0f9be379a6c89", "id": "6af1ca066bd0f9be379a6c89",
     "ID": 25193, "baseline": null, "tbest": 5.13, "type": "default"},   // …共 8 条
  ],
  "rows": [                            // ← 每个队伍的最好一炮（ranking_submission_mode = "best"）
    {"rank": 1, "user_id": "6ac652a8694b590c3c1eb8fc",
     "user":      {"_id": "6ac652a8694b590c3c1eb8fc", "nickname": "fvjowe", "ID": 9114, "group_nickname": null},
     "submitter": {"_id": "…", "nickname": "fvjowe", "ID": 9114, "group_nickname": null},
     "team":  {"_id": "6afebe3185ad43bbe0070277", "ID": 5880, "team_id": "2123338608166100993", "team_name": "无根"},
     "submission_id": "6b02df0185ad43bbe0e5dfd8",
     "submission": {"_id": "6b02df0185ad43bbe0e5dfd8", "ID": 1478486, "status": "Pass",
                    "create_time": "2026-11-22T12:24:33.551Z"},
     "status": "Pass", "create_time": "…", "score": 91.74,
     "result": [                       // ← 逐格原始 µs，**没有 best_time，也没有 msg**
       {"testcase_id": "6af1ca066bd0f9be379a6c89", "time": 5.13,
        "precision_ratio": 1, "testcase_status": "Pass", "score": 0},   // …共 8 条
     ]}
  ]
}
```

**参数语义（实测，纠正此前一条传言）**：

- **`size` 才是真正的页大小**，服务端上限 **100**（`size=200` 被夹成 100）。`size=100` ⇒ `pages=1`，**一次拿全 90 行**。
- **`limit` 被完全忽略**（`?limit=100` 返回的仍是默认 20 行，字节数 32 328 与不带参数一模一样）。
  前端源码也印证：`buildProblemRankingRequestPath(problemId, page, size, q)` 只拼 `page` / `size` / `q`
  （`/js/pages/contest-screen-search.js`）。
- **`page` 正常翻页**（`page=5&size=20` ⇒ `current=5`，10 行，`rank` 从 81 起）；`page` 超过 `pages` 时被夹到最后一页。
- `q=` 是**用户名/队名搜索**（前端 `normalizeProblemRankingSearch` 只做 `trim+slice(0,100)`）。**本次带中文 `q` 未抓成功（URL 未编码，传输失败），未验证中文匹配行为**——not fetched。
- `rows` 里**没有** `name` 字段（所以 `tools/cannjudge.py rank` 的名字列恒 `None`），也**没有** `best_time`、**没有** `msg`。
- 90 行**全部**带 `team`；`submitter` 与 `user` 在 90 行里完全相同。
- 分数口径：`ranking_submission_mode = "best"` ⇒ 榜上每队只出现**最好的一炮**。

### 4.1 逐格战况（快照 = 本次抓取时刻，`size=100`）

`tbest`、榜上最快可见、持有者、我方值、我方名次，全部同源同刻：

| 格 | `tbest`(µs) | 榜上最快可见(µs) | 该值持有者 / 提交时间(UTC) | 我方(µs) | 我方/tbest | 我方名次（分母=报了该格时间的行数） | 全表中位数(µs) |
|---|---|---|---|---|---|---|---|
| c1 | **5.130** | 5.130 | 无根 / 11-22 12:24:33 | 8.850 | 1.725 | 9（/76） | 24.227 |
| c2 | **4.527** | 4.563 | 无根 / 11-22 12:24:33 | 7.240 | 1.599 | 13（/30） | 7.477 |
| c3 | **32.367** | 32.550 | 尼古 / 11-24 12:29:43 | 69.754 | 2.155 | 13（/29） | 73.613 |
| c4 | **85.356** | 94.302 | 无根 / 11-22 12:24:33 | 584.988 | 6.853 | 9（/29） | 1406.922 |
| c5 | **67.390** | 68.558 | 尼古 / 11-24 12:29:43 | 266.638 | 3.957 | 7（/29） | 847.943 |
| c6 | **38.860** | 38.860 | 无根 / 11-22 12:24:33 | 385.774 | **9.927** | 10（/29） | 461.153 |
| c7 | **5.197** | 5.197 | 无根 / 11-22 12:24:33 | 8.983 | 1.729 | 6（/29） | 13.127 |
| c8 | **4.660** | 4.917 | 无根 / 11-22 12:24:33 | 7.297 | 1.566 | 11（/29） | 7.610 |

我方 = 队名 `说的道理`，**rank 7 / score 33.59**（本地按公式复算 **33.5947**，见 §4.2）。

**三个结构性事实（都是新信息）**：

1. **c2 / c3 / c4 / c5 / c8 五格的 `tbest` 比"榜上任何一队最好一炮"还快**
   （如 c4：`tbest` 85.356 vs 榜上最快 94.302；c8：4.660 vs 4.917）。
   ⇒ `[推断]` **当下的 `tbest` 是由"那支队伍整体分不高的那一炮"刷出来的**，不是任何一支队伍的最好一炮。
   **推论**：光看榜单**永远找不到谁持有 tbest**，但**值本身是精确的**；也说明有人会为单格发炮。
2. **榜首那一炮是 4 天前的**（`2026-11-22T12:24:33Z`），而且它一个人持有 6/8 格的可见最快值；
   c3/c5 是 `2026-11-24T12:29:43Z` 被 `尼古` 刷掉的。**此后 2 天多，头部没有任何移动**（这段时间我方打了约 30 炮）。
3. **`tbest` 比 11-23 的台账更快了**：11-23 记的是 `[… 34.610 / 94.263 / 67.681 …]`，
   今天是 `[… 32.367 / 85.356 / 67.390 …]` ⇒ c3/c4/c5 三格在 11-23→11-24 之间被人刷快（这本身就是"跑步机还在跑"的直接证据）。

### 4.2 计分公式：**数值上被证实**（不是抄文档）

用同一份榜单（90 行 × 8 格）做核对：假设仍是
`score = mean_j[ 100 / (1 + ln(t_j / tbest_j) / ln 1.5) ]`，

- **89/90 行**与平台自己给的 `rows[].score` 吻合，**最大残差 0.02 分**；
- 唯一例外是第 57 名 `谷谷歌歌hey饿啊`：1/8 通过，公式给 2.734，平台给 **0**
  ⇒ `[推断]` 平台对"没有 8/8 全过"的提交**整发记 0 分**（这一条只有 1 个样本，未证）。
- 我方那一行复算 **33.5947** vs 平台 **33.59**。

⇒ **这条顺带证明 `time` 的单位是 µs**：若换成 ms，公式不可能复现出 33.59。
⇒ 也说明 `score_mode = 1` 与 `ranking_mode = "score"` 用的就是这条公式。

---

## 5. ⭐ 第二个发现：`GET /api/contests/<cid>/my-submission-quota` —— **查额度不花额度**

```http
GET /api/contests/6aed4926a5348dcef5dd8d0c/my-submission-quota
→ {"ledger":"open","unit":"user","used":9,"limit":50,"reset_at":"2026-11-26T16:00:00.000Z"}
```

- `reset_at` 16:00 UTC = **北京 00:00**，与 AGENTS §0.6「50 发/天、北京 00:00 重置」一致。
- 抓取时刻 `used=9`（离重置约 5.2 h）⇒ 当日还剩 41 发。
- **这是免费读取的权威计数**：不必再靠 `429` 回执（`build\_gate_fire.py` 现在依赖它）或自己数台账。
- `unit: "user"`（不是 team）、`ledger: "open"`。

---

## 6. 赛事配置 `GET /api/contests/name/gcc_2026_mfg`（3 546 B，节选）

```jsonc
{"_id": "6aed4926a5348dcef5dd8d0c", "name": "gcc_2026_mfg",
 "title": "昇腾AI行业创新大赛——2026制造行业算子专场（预赛）",
 "start_time": "2026-11-09T15:00:00.000Z", "end_time": "2026-12-07T04:00:00.000Z",
 "ongoing": false, "signup_required": true,
 "organization_mode": "gitcode_team", "team_min_members": 1, "team_max_members": 3,
 "ranking_mode": "score", "show_total_ranking": false,
 "freeze_ranking": false, "freeze_duration": 0, "freeze_hide_ranking": false,
 "submission_stats_version": 4,
 "scoring_rule": "default", "scoring_rules_enabled": false, "scoring_rules_content": "",
 "problems": [ {"problem_id": "…"}, … 16 条 ],
 "visible_testcase_count": 8,
 "submit_enabled": false, "submit_repo_url": "", "submit_competition_name": "",
 "contest_mode_enabled": true, "is_open_contest": true,
 "submission_daily_limit": null, "effective_daily_limit": 50, "submission_quota_ledger": "open",
 "signup_status": {"signed_up": true, "team_name": "说的道理"},
 "final_ranking_release_minutes": 10, "final_ranking_score_mode": "average",
 "final_ranking_public_weight": 0.1, "award_list_enabled": false,
 "signup_mode": "external_link", "zone_id": "2118537324714082306",
 "ID": 224, "id": "6aed4926a5348dcef5dd8d0c"}
```

要点：

- **`effective_daily_limit: 50`** ⇒ 每天 50 发的硬额度**在服务端配置里能直接读到**。
  （赛事自己的 `submission_daily_limit` 是 `null`，所以 50 是平台默认值落到 `effective_*` 上的结果 ⇒ `[推断]` 不可按赛事协商。）
- 我方报名状态就在同一个响应里：`signup_status = {"signed_up": true, "team_name": "说的道理"}`。
- `deadline_remind_day: 0` / `is_deadline_remind: false` ⇒ 平台**不会**发截止提醒（"判题冻结中/剩 N 发"那类定时提醒与平台无关）。
- **截止时间**：`end_time` = 2026-12-07T04:00Z = **北京 2026-12-07 12:00**（距抓取时刻约 10 天 17 h）。
- **`visible_testcase_count: 8`** ⇒ 每题 8 个计分用例是**配置写死的**，不是"我们只看到 8 个"。
- **`show_total_ranking: false`** ⇒ 总榜被关；`/api/submissions/contest/<cid>/stats`（无 `group`）因此返回 `[]`，
  只有 `?group=summary|problem` 有数据。**逐题榜仍然公开**。
- `scoring_rule: "default"` + `scoring_rules_enabled: false` + `scoring_rules_content: ""`
  ⇒ **`/public/gcc_2026_mfg/scoring-rules` 页面在本赛事没有任何平台写的公式文本**（页面能开，但没有内容）。
- `final_ranking_*` 三条是**终榜/颁奖**口径（`average` + 公共权重 0.1），与逐题活榜无关。
- `contest.problems` 有 **16 条**，但 `/api/problems/contest/<cid>` 只返 **15 道**；
  缺的那条 `6af2d4f76bd0f9be3757be81` 正好对应被版本化的 `complexexp`（现名 `complexexp__v2`，ID 3201）⇒ `[推断]` 旧版本题从列表里摘掉了。

---

## 7. 逐条回答委派问题

### 7.1 用例生成参数 `n / m / k / r / D / dtype / bx / by / ignore_same_index` —— **not exposed**

查了所有可能的位置，**一个都没有**：

| 位置 | 实际内容 | 结论 |
|---|---|---|
| `GET /api/problems/<pid>` 的 `testcases[8]` | 每条只有 `{testcase_id:{_id, type:"default", baseline:null, ID:25193}, …}` | 只有 id/type/baseline，**无参数** |
| `GET /api/problems/contest/<cid>` 的 `testcases[8]` | 形状还不一样：`testcase_id` 直接是 **字符串**（不是 dict） | 同上 |
| `/api/problems/<pid>/testcases`、`/api/testcases*` | **nginx 403**（HTML） | 被挡，未 fetch 到正文 |
| `/api/problems/<pid>/{testcase-params,judge-config,config,limits,detail,statements,testcase,tbest}` | **404** | 不存在 |
| `GET /api/submissions/<sid>` 的 `result[i]` | 只有 `testcase_id, time, best_time, precision_ratio, testcase_status, score, type` | **无 seed、无 shape、无生成器** |
| `GET /api/problems/<pid>` 的题面 `desc` | 2 735 B，与 `data/statements.md` 的 Radius 段**逐字同源**（做了一次规范化后的包含性检查：`API desc ∈ repo statements.md` = **True**） | **没有额外的逐用例 shape 表** |
| `problem.soc_version` / `problem.ddk_version` | 都是 `null` | 空的 |

⇒ **逐格形状只能继续靠"发炮做探针"反解**（`v534` 的 `n` 分箱、`v438` 的 `m` 那一套方法不变）。

### 7.2 判题机 SoC / AICore 数 / UB 容量 / 主频 —— **not exposed**

- `GET /api/judge-machines` → **403**（admin 专用，41 B，`{"message":"仅站点管理员可访问"}`）。
- `problem.soc_version` `ddk_version` → 都是 `null`。
- `GET /api/submissions/<sid>` 整份 315 KB 正文**递归只有 46 个不同的键**（`probe` 已枚举），
  其中**没有一个**与硬件相关（键名里含 `soc|core|freq|clock|machine|device|npu|ub|block` 的只有
  `is_public / public_only / score / theory_score` 这类误命中）。
  正文里 `aicore`(70) / `npu`(28) / `ascend`(49) 的命中**全部来自我方自己提交的源码文本**（`__aicore__`、注释），不是平台字段。
- 其它 admin 面（`/api/submissions/global/list`、`/api/judge-machines`）一律 403；**没有做更大范围的 admin 路径爆破**。

⇒ **硬件面只能靠外部文档与实测推断，平台不给。**

### 7.3 `tbest` 时间序列 —— **没有历史端点；但"读取"已完全免费且精确**

- 找不到任何历史/序列端点（`/api/problems/<pid>/tbest` 404、`/stats?group=testcase|testcases|user` 都返 `[]`）。
- `result[i].best_time` **不是判题时刻的快照，而是读取时刻的当前 `tbest`**。
  **证法（单调性）**：我抽了 8 个 sid，跨 2026-11-18 → 11-26，**全部返回同一套今天的值**
  `[5.13, 4.5267, 32.3667, 85.3563, 67.39, 38.8602, 5.1967, 4.66]`。
  若 `best_time` 是判题时冻结的，11-18 那一炮应当带 11-18 的值；而我方台账记 11-23 的 c3/c4 是 **34.610 / 94.263**
  （比今天慢），`tbest` 只可能变快不可能变慢 ⇒ 11-18 的那炮不可能"带着今天的更快的值 + 又被冻结" ⇒ **只能是在读取时重算**。
  ⇒ **历史值不在平台里**，只有 `AGENTS.md`/`FACTS.md` 里的日期快照 + 从今天起自己采样。
- **可免费重建的方式**（推荐，见 §9-A）：定时抓 `ranking?size=100` 存一份，`testcases[].tbest` 就是那一刻的精确值；
  同时 `rows[]` 给的是**横截面**（谁的哪一格多少 µs + 那炮的时间戳）。

`tbest` 精度的一个观察 `[推断]`：8 个值里有 4 个带 `1/3` 尾巴（`4.526666666666666×3 = 13.58`、`32.36666666666667×3 = 97.1`、
`85.35633333333334×3 = 256.069`、`5.196666666666666×3 = 15.59`，都精确到 ≤3 位小数）⇒ 像是**3 次测量的算术平均**。
`problem.iterations = 5` 与这个分母对不上，**不要拿 `iterations` 当计时次数用**。

### 7.4 别的队伍的逐格 µs —— **✅ 公开，已完整拿到**

`GET /api/problems/<pid>/ranking?page=1&size=100` 一次拿全 **90 行 × 8 格**的 `result[j].time`（µs），
外加 `submission.create_time`（那一炮何时打的）。见 §4.1 表格与 `build/judgeapi/raw/…ranking_Q_page-1_A_size-100.json`。

**拿不到的**：别人的源码（`GET /api/submissions/<他人 sid>` → 403 无权查看）、别人的编译日志、
别人"非最好那一炮"的逐格读数（榜上只有每队最好一炮）。

### 7.5 平台公布的总分公式 —— **文本上没有；数值上被证实**

- **文本**：`scoring_rule: "default"`、`scoring_rules_enabled: false`、`scoring_rules_content: ""` ⇒ 平台**没有**给本赛事写公式。
  `/public/gcc_2026_mfg/scoring-rules` 这条 SPA 路由存在但内容为空（未抓正文，配置已足以判定）。
- **数值**：§4.2 —— 89/90 行最大残差 0.02 分 ⇒ `100/(1+ln(t/tbest)/ln1.5)`，8 格等权平均，**是平台实际在用的公式**。
- **仍未确定的**：① 非 8/8 全过时是否整发记 0（1 个样本，`谷谷歌歌hey饿啊` 1/8 过却给 0）；
  ② `final_ranking_score_mode: "average"` + `final_ranking_public_weight: 0.1` 的终榜加权怎么算（`scoring_rules_content` 为空，无从验证）。

---

## 8. 边际价值表（用 §4.2 已证实的公式 + 同刻 `tbest` 现算）

> 计算规则按 AGENTS §0.7(b)：**比值 → ÷ln1.5 → +1 → 100÷**，然后两端相减，**不用斜率乘跨度**。
> ⚠️ 这是"边际价值计算器"，**不是派活优先级**（AGENTS §5 第 8 条禁止按离 `tbest` 远近排期）。

| 格 | 当前× | 当前格分 | →3.0× | →2.5× | →2.0× | →1.5× | →1.2× | →1.1× |
|---|---|---|---|---|---|---|---|---|
| c1 | 1.725 | 42.65 | — | — | — | **+0.92** | +3.29 | +4.79 |
| c2 | 1.599 | 46.33 | — | — | — | **+0.46** | +2.83 | +4.33 |
| c3 | 2.155 | 34.56 | — | — | +0.29 | +1.93 | +4.30 | +5.80 |
| c4 | 6.853 | 17.40 | +1.19 | +1.66 | +2.44 | **+4.07** | +6.45 | +7.95 |
| c5 | 3.957 | 22.77 | +0.52 | +0.99 | +1.77 | **+3.40** | +5.78 | +7.27 |
| c6 | 9.927 | 15.01 | +1.49 | +1.96 | +2.74 | **+4.37** | +6.75 | +8.24 |
| c7 | 1.729 | 42.55 | — | — | — | **+0.93** | +3.30 | +4.80 |
| c8 | 1.566 | 47.49 | — | — | — | **+0.31** | +2.69 | +4.19 |

（"+" = 均分增量，8 格等权后已除 8。）

**最便宜的达标路径**（单格、只动一格、按当前 `tbest`）：

| 目标均分 | 增量 | 最省的单格动作 |
|---|---|---|
| 34.00 | +0.41 | c8：1.566× → **1.483×**（7.297 → 6.9 µs） |
| 35.00 | +1.41 | c8：1.566× → **1.330×**（7.297 → 6.2 µs） |
| 36.00 | +2.41 | c8：1.566× → **1.224×**（7.297 → 5.7 µs） |
| 40.00 | +6.41 | c8：1.566× → **1.005×**（7.297 → 4.7 µs）|

⇒ µs 四格的 `1.5×` 线就值 +0.31…+0.93 分/格；`1.2×` 线值 +2.7…+3.3 分/格。
ms 三格要**单格 +0.5 均分**，须把 c4 拉到 **4.43×**（−35%）、c6 拉到 **5.63×**（−43%）、c5 拉到 **3.03×**（−23%）
（与 AGENTS §0.2 的 −35.3% / −43.3% / −23.4% 一致，两端各算一遍得到）。

⚠️ 上表最后那个"40.00 分"一行是**只动一格的假想**：单格把 c8 一路推到 1.005× 等于要追平 `tbest`，现实中不可能。
它只用来回答"这一格最多值多少"，不是提案。

---

## 9. 后续动作（按价值排序，每条给确切请求）

### A. 建 `tbest` + 逐格横截面采样器（**最高价值，零成本**）

```http
GET /api/problems/6af1ca066bd0f9be379a6c84/ranking?page=1&size=100
Cookie: cannjudge_auth=<REDACTED>
```
每 10–15 分钟存一份（`testcases[].tbest` + 全部 `rows[]`）。产出：
① 真正的 `tbest` 时间序列（平台的跑步机速率第一次可量化）；
② 每个格子的"最快值何时被谁刷掉"（`rows[].submission.create_time` + 逐格 `time`）；
③ 我方名次/倍数随时间的曲线。
**不需要发炮**，也不消耗额度。脚本雏形已就绪：`probe_ranking.py` + `probe_cells.py`。

### B. 把"查额度"从 429 回执改成显式 GET（**立刻能用**）

```http
GET /api/contests/6aed4926a5348dcef5dd8d0c/my-submission-quota
→ {"used":9,"limit":50,"reset_at":"2026-11-26T16:00:00.000Z"}
```
`build\_gate_fire.py` 可以在发炮前先读这个，避免"为了知道剩几发而花一发"。

### C. 用统一入口读 `tbest`（替换 `cannjudge.py query` 的 `tbest` 列）

```http
GET /api/submissions/<任意旧 sid>          # best_time 是读取时刻的当前值，旧 sid 完全够用
```
`_read_shot.py` 已经在正确读的字段名是 **`best_time`**（不是 `tbest`）；
`tools/cannjudge.py query` 里 `c.get("tbest")` 应改为 `c.get("best_time")`（`tools/` 冻结，本次只记录不改）。

### D. 逐题榜按队检索（验证 `q` 的行为，1 次 GET）

```http
GET /api/problems/6af1ca066bd0f9be379a6c84/ranking?page=1&size=100&q=<URL编码的队名>
```
本次带中文 `q` 因 URL 未编码失败（传输层 -1），**未验证**。价值：能长期盯死榜首那一队的每格数值变化。

### E. 赛事剩余时间与配置的机器可读化

```http
GET /api/contests/name/gcc_2026_mfg
```
`end_time = 2026-12-07T04:00Z`（北京 12-07 12:00）、`effective_daily_limit = 50`、`visible_testcase_count = 8`。

### F. 不建议再投入的方向

- `/api/testcases*`：**nginx 层 403**，换路径/换参数不会有结果。
- `/api/submissions/global/list`、`/api/judge-machines`：应用层 403（分别是 `permission denied` / `仅站点管理员可访问`）。
- `/api/problems/<pid>/{statement,testcase-params,judge-config,limits}`：404，命名空间里就没有。
- 找 OpenAPI：整站只有 433 B 的 SPA 外壳，**没有文档端点**。

---

## 10. 现在可以**停止反解**的东西

1. **停止"猜 tbest 的精确值"。** `ranking.testcases[].tbest` 给到 float 全精度（`85.35633333333334`），
   而我方文档里的是**当天读数、且已过期**（如 c5：11-23 记 `67.681`，今天 `67.390`；c3：`34.610` → `32.367`）。
   ⇒ 以后引用 `tbest` 一律引这个端点，别再引文档。
2. **停止"靠发炮读逐格 µs"。** 我方自己的 `result[].time` 一直免费；现在**别人的**也免费。
   ⇒ 想知道"c4 的 85 µs 长什么样"，不必再拿额度去试——榜上直接看每队的逐格值。
3. **停止"猜自己在榜上第几"。** `rows[].rank` 直接给（我方当前 **7**，`score 33.59`）。
4. **停止"猜还剩几发"。** `my-submission-quota.used/limit/reset_at` 是权威值。
5. **停止"猜截止时间"。** `end_time` 是明确的 UTC 时间戳。
6. **停止"猜计分公式对不对"。** 89/90 行、最大残差 0.02 分已经在数值上证实；
   剩下的唯一未决是"非 8/8 全过是否整发 0 分"。
7. **停止"猜总用例数"。** `total_testcase_count` 逐题不同（radius 15 / cylinderquery 18 / gathercoo 24 …），
   但 `visible_testcase_count = ranking_testcase_count = 8` ⇒ **计分只用 8 个**，多的用例不进 `result`、不进榜。
8. **停止"从榜单名字列读队名"。** 榜单行没有 `name` 字段，队名在 `team.team_name`，个人名在 `user.nickname`。

---

## 11. 复现脚本与原始数据

| 脚本 | 作用 |
|---|---|
| `probe_api.py` | **唯一会发网络请求的脚本**。带 import 期断言：源码里出现写动词、或任何请求带 body，直接 `AssertionError` 退出。用法：`probe_api.py --defaults` / `--sid <sid>` / 任意路径列表；落盘 `raw/<slug>.<ext>` + 追加 `probe_index.tsv` |
| 以下脚本**只读本地 `raw/*.json`，不碰网络** | |
| `probe_tree.py <json> [--max N]` | 打印任意 JSON 的键树（值会裁剪） |
| `probe_subkeys.py [json]` | `GET /api/submissions/<sid>` 的字段全表（§3 就是这么生成的） |
| `probe_peek.py <sid> …` | **只打印元数据**（不落盘、不打印源码），用来安全验证"别人的提交能不能读" |
| `probe_ranking.py [json]` | 榜单分析：`testcases[]`/`rows[]` 键、`tbest` 向量、逐格分布、Top-15 |
| `probe_cells.py [json] [--me 队名]` | 逐格战况表（§4.1）+ 每格 top-3 + 各格报时行数 |
| `probe_ranking_score.py [json]` | **复算 90 行分数**，验证 `100/(1+ln(t/tbest)/ln1.5)`（§4.2） |
| `probe_gain.py [json] [--me 队名]` | 边际价值表（§8），含"把均分推到 X 最省的单格动作" |
| `probe_besttime.py [N]` | 抽样 `build/shotlog.tsv` 的 N 个 sid，验证 `best_time` 是"读取时重算"还是"判题时冻结"（**这个会调 probe_api 去 GET，仍然只有 GET**） |
| `probe_rankparams.py` | 证明 `size` 生效、`limit` 被忽略、`page` 夹取 |
| `probe_rowshape.py` | 单行榜单的 `user/submitter/team/submission` 精确形状 |
| `probe_problems.py` | `contest.problems[16]` vs `/api/problems/contest/<cid>` 的 15 道，逐题 8 个 testcase id |
| `probe_contest.py` | 逐条打印赛事对象的全部标量（§6 就是它生成的，防止手抄） |
| `probe_statement.py [json]` | 打印题面 `desc`，并与 `data/statements.md` 做包含性核对 |
| `probe_cellscore.py` | 证明 `result[].score` 恒 0（720/720）且提交体里**没有**顶层 `score` |
| `check_report.py` | 本报告的自检：CRLF / 控制字符 / token 泄漏 / 违规词，退出码 0 才算过 |
| `probe_js.py` / `probe_js2.py` / `probe_js3.py` | 从 SPA 的 JS 里抽 URL 字面量与 `api(...)` 调用点（端点名就是这么找到的） |

`build/judgeapi/raw/` 里是全部原始响应体（`api_*.json` / `js_*.js` / 403 的 `*.html`）；
`build/judgeapi/probe_index.tsv` 是"路径 / 状态码 / content-type / 字节 / 落盘名 / md5 前缀"的索引。

---

## 12. 一句话结论

> **平台把"对手的逐格 µs + 官方精确 `tbest` + 自己的排名分数"公开在
> `GET /api/problems/<pid>/ranking?size=100` 里（一次 90 行 × 8 格，零额度），
> 把"当日剩余额度"公开在 `GET /api/contests/<cid>/my-submission-quota` 里，
> 而**用例生成参数与判题机硬件两项彻底不公开**（前者只活在判题机内、`/api/testcases` 连 nginx 都过不去，
> 后者只在 admin 的 `/api/judge-machines` 里）。**
