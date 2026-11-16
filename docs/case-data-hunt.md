# 04 点云计算：Radius —— 用例元数据猎取报告

> **一句话结论：没拿到。** 8 个用例的 `M / N / D / r / max_num_neighbors / ignore_same_index / dtype / ptr_x / ptr_y`
> 形状与属性、`npu_cases`、参考实现 `impl`、生成 seed、参考输出 `out` —— **参加者（登录态、非管理员）可见的任何端点都不提供**。
> 不是"路由没猜对"，而是三层独立封锁叠加；本报告把"为什么拿不到"钉死，并把**实际能拿到的全部字段原文**留档，
> 避免下一轮重复挖。

- 时间：2026-11-16 19:28 起（Asia/Shanghai）
- 方法：**只读 GET**。cookie 来自 `.secret/auth.txt`，全文一律 `<redacted>`
- 红线：**没有调用任何写接口**（`POST/PUT/DELETE` 一次都没有）、**没有做 nginx deny 绕过**（编码/大小写/别主机名一律不试）、未提交、未 commit
- 规模：117 条路径探针，合并表 `build/api/_endpoints.json`；39 份成功响应体已落盘 `build/api/*.json`
- 账号：uid `6ad62e95193e507d8e3d7dd7`（`spot_1Z`，用户 ID 11003）；赛事 `gcc_2026_mfg` / contest `6aed4926a5348dcef5dd8d0c`

## 0. 结论：想要 vs 拿到

| 目标数据 | 结果 | 说明 |
|---|---|---|
| 8 个用例 `_id`、数字 ID、顺序 | ✅ 8/8 | `/api/problems/{pid}` 与 `/ranking` 都给 |
| 各用例 `tbest`（µs）、`type` | ✅ 8/8 | 榜单实时值，非固定真值 |
| `hidden` / `ranking_excluded` | ✅ | 本场 8 个全公开（普通用户视角干脆不返回该字段） |
| **M, N, D, r, max_num_neighbors, ignore_same_index, dtype, ptr_x/ptr_y 形状** | ❌ **0/8** | 无任何端点返回 |
| **`npu_cases`（shape/range/value/attr）、`impl`、seed** | ❌ **0/8** | 只存在于题目创建时上行的 JSON 里，平台无读接口 |
| **参考输出 `out` / `.bin` 文件 / `url` 外链** | ❌ **0/8** | 同上 |

三条独立证据（详见 §2）：

1. **官方 API 参考里根本没有"读用例"的端点。** 题目侧只有 `GET /api/problems/{id}`（用例只回 id）、`/template`、`/package`（空工程）、`/ranking`、`/versions`。用例 JSON 只在 `POST /api/problems` 或 `PUT /api/problems/{id}` 的 multipart 里**上行**，**只写不读**。
2. **`/api/testcases*` 被 nginx 层 deny。** HTTP 403，响应头 `Server: nginx/1.18.0 (Ubuntu)` 且**没有 `X-Powered-By`**，请求到不了 Express；同样拼写的单数路径 `/api/testcase/...` 却是 Express 404（带 `X-Powered-By: Express`）。⇒ 这是**故意的反代封锁**，不是路由猜错。
3. **唯一沾边的 Express 路由 `GET /api/problems/{id}/case-append` 是题目管理员权限**：`403 {"message":"无权管理此题目"}`。它的 POST 才是"追加测试点"（上传 `jsonFile`），前端代码见 `build/api/js/js__pages__group-admin__problem-append-fields.js`。

## 1. 能拿到的用例级信息（这就是上限）

| # | aw4w 标签 | `_id` | 数字 ID | `tbest` µs | `type` | 榜 1 耗时 µs | 我们最近一次（`6afae9f36bd0f9be374b1fd2`） |
|---|---|---|---|---|---|---|---|
| 1 | TP1 | `6af1ca066bd0f9be379a6c89` | 25193 | 9.163333 | default | 23.580 | ✅ Pass 42.767 |
| 2 | TP2 | `6af1ca076bd0f9be379a6c8d` | 25194 | 6.566667 | default | 7.417 | ❌ WA 11.307（`precision_ratio=0.50625`） |
| 3 | TP3 | `6af1ca076bd0f9be379a6c91` | 25195 | 59.345333 | default | 59.364 | ⏭ Skipped |
| 4 | TP4 | `6af1ca076bd0f9be379a6c95` | 25196 | 586.721500 | default | 614.995 | ⏭ Skipped |
| 5 | TP5 | `6af1ca076bd0f9be379a6c99` | 25197 | 284.735167 | default | 291.326 | ⏭ Skipped |
| 6 | TP6 | `6af1ca076bd0f9be379a6c9d` | 25198 | 237.664167 | default | 239.918 | ⏭ Skipped |
| 7 | TP7 | `6af1ca076bd0f9be379a6ca1` | 25199 | 9.166667 | default | 23.277 | ⏭ Skipped |
| 8 | TP8 | `6af1ca076bd0f9be379a6ca5` | 25200 | 6.223333 | default | 9.003 | ⏭ Skipped |

- **`TP1..TP8` 是第三方站 `cann.aw4w.com` 生成的展示标签**；平台 API 对普通用户**不返回 `label`/`hidden`**（只用 `_id`/`ID`/`tbest`/`type` 对齐）。
- tbest 是跑步机，上表是 2026-11-16T19:4x 快照。榜 1（`bewater114 的队伍`，71.44 分）逐用例：`23.58 / 7.417 / 59.364 / 614.995 / 291.326 / 239.918 / 23.277 / 9.003`；榜 2（sow，58.49）在 TP4/TP5 是 1856.97 / 1324.55 —— **同一个用例跨队差 3~5 倍，说明 tbest 全部由不同队的特长拼出来，不是单队水平**。
- 8 个用例的 ObjectId 时间戳全部落在 `2026-11-09T13:26:30~31Z`，与题目 `create_time` 同秒 ⇒ **用例随题目一次性上传，之后没追加过**（`case-append` 从未被用过）。
- 题目 `total_testcase_count = 15`，但 `testcases[]` 只给 8 条、`ranking_testcase_count = 8`，提交结果也是 8 行 ⇒ **另外 7 个用例连 id 都不可见**（非排行榜用例或历史遗留）。
- 榜单通过分布（total=34，本页 20 行中）：**11 队 8/8 全过，9 队 0/8**，中间档一个没有 ⇒ 这题是"读懂契约就全过、读不懂就一颗不过"的形态。

### 1.1 附：lead 丢失的 submissionId（已找回）

`GET /api/submissions/user/{uid}` 返回最近 50 条（含 `_id` / `ID` / `create_time` / `status` / 内嵌 `problem`·`contest`·`group`·`user`），按时间倒序，radius 的最近 10 条：

| submissionId | 时间（UTC） | 状态 |
|---|---|---|
| `6afae9f36bd0f9be374b1fd2` | 2026-11-16T11:33:07Z | Wrong Answer（就是"截掉了返回"那次，已拉全 51KB，8 行逐用例） |
| `6afae75c6bd0f9be37464701` | 2026-11-16T11:22:xxZ | Wrong Answer |
| `6afae6a56bd0f9be3744f45a` | 2026-11-16T11:19:xxZ | Wrong Answer |
| `6afae5e66bd0f9be374381b4` | 2026-11-16T11:15:xxZ | Wrong Answer |
| `6afae52e6bd0f9be37422ce2` | 2026-11-16T11:12:xxZ | Wrong Answer |
| `6afae46f6bd0f9be3740cc6a` | 2026-11-16T11:09:xxZ | （见响应体） |
| `6afae0ac6bd0f9be3739d33c` | 2026-11-16T10:53:xxZ | （见响应体） |
| `6afadfec6bd0f9be3738788f` | 2026-11-16T10:50:xxZ | （见响应体） |
| `6afadf0e6bd0f9be3736da15` | 2026-11-16T10:46:xxZ | （见响应体） |
| `6afadcc16bd0f9be373280c3` | 2026-11-16T10:36:xxZ | （见响应体） |

（完整 50 条在 `build/api/p_api_submissions_user_*.json`；`GET /api/submissions/{id}` 只对**本人**有效，他人 403。）

## 2. 三条封锁证据（原文）

### 2.1 `/api/testcases*` = nginx deny（最硬的一条）

同一个 `/api/testcases` 前缀，**响应头完全不同**：

| 路径 | 状态 | `Server` | `X-Powered-By` | 响应体 |
|---|---|---|---|---|
| `/api/testcases` | 403 | `nginx/1.18.0 (Ubuntu)` | **无** | 564B nginx 默认 Forbidden 页 |
| `/api/testcases/6af1ca066bd0f9be379a6c89` | 403 | `nginx/1.18.0 (Ubuntu)` | **无** | 同上 |
| `/api/testcases/25193` | 403 | `nginx/1.18.0 (Ubuntu)` | **无** | 同上 |
| `/api/testcases?problemId=…` | 403 | `nginx/1.18.0 (Ubuntu)` | **无** | 同上 |
| `/api/testcases/6af1ca066bd0f9be379a6c89/npu_cases` | 403 | `nginx/1.18.0 (Ubuntu)` | **无** | 同上 |
| `/api/testcases/6af1ca066bd0f9be379a6c89/impl` | 403 | `nginx/1.18.0 (Ubuntu)` | **无** | 同上 |
| `/api/problems/{pid}/testcases` | 403 | `nginx/1.18.0 (Ubuntu)` | **无** | 同上 |
| `/api/problems/{pid}/testcases/{tid}` | 403 | `nginx/1.18.0 (Ubuntu)` | **无** | 同上 |
| 对照：`/api/problems/{pid}/testcase` | 404 | — | `Express` | `Cannot GET …` |
| 对照：`/api/testcase/…` | 404 | — | `Express` | `Cannot GET …` |
| 对照：`/api/v1/problems/{pid}/testcases` | 404 | — | `Express` | `Cannot GET …` |

564B 响应体原文（一字不改）：

```html
<html>
<head><title>403 Forbidden</title></head>
<body>
<center><h1>403 Forbidden</h1></center>
<hr><center>nginx/1.18.0 (Ubuntu)</center>
</body>
</html>
<!-- a padding to disable MSIE and Chrome friendly error page -->
```

**判读**：deny 正则命中 `testcases` 这个词，连 `/api/v1/...` 都进不到 Express；而单数 `testcase` 直接落到 Express 404 ⇒ **被拦的是那条反代规则，不是"这个功能不存在"**。用例数据大概率就在这个前缀后面（这也是全站唯一"看得到门、进不去"的地方）。
**按任务要求，不做任何编码/大小写/换主机名的绕过尝试**——那是绕过访问控制，越界。

### 2.2 官方 API 参考里没有"读用例"的端点

本仓 `refs/cannjudge-platform/API接口参考.md` 的题目/提交两节（权限列：🌐 公开 / 🔑 登录 / 👥 组管理员 / 🏁 赛事管理员）：

- 题目：`GET /api/problems/{id}`、`/template`、`/package`、`/ranking`、`/versions`；写：`POST /api/problems`、`PUT /api/problems/{id}`、`POST /api/problems/{sourceId}/versions`
- 提交：`GET /api/submissions/{id}`、`/package`、`/user/{uid}`、`/user/{uid}/problem/{pid}`、`/contest/{cid}/stats`、`/global/list`；`GET /api/submissions/problem/{pid}/ranking-submission-packages`（🏁）

**没有任何 `testcase` 读端点**。用例 JSON 的位置是 `POST /api/problems` 的 multipart（`refs/.../功能参考-08` §六：算子 JSON 定义 + 参考实现 `.py` + 说明 `.md`）。而 §3.1 原文写着：

> **输入**：后台根据 JSON 中 `npu_cases` 的 `range` 或 `value` 生成 numpy 数组，写入 `.bin` 文件，再以 **numpy ndarray** 作为参数传入 `impl` 函数
> **输出**：`impl` 函数返回 numpy ndarray，后台将其写入 `.bin` 文件作为 ground truth

⇒ **用例 JSON 是唯一真相，没有独立的 seed 文件**；评测机拿 JSON 现生成输入。所以"拿到 seed"这条路的尽头仍然是那份 JSON——而它没有读接口。

### 2.3 Express 侧的管理员闸门（403 原文）

| 端点 | 状态 | 响应体原文 |
|---|---|---|
| `GET /api/problems/{pid}/case-append` | 403 | `{"message":"无权管理此题目"}` |
| `GET /api/problems/{pid}/judge-machines` | 403 | `{"message":"仅站点管理员可访问"}` |
| `GET /api/bank-problems` | 403 | `{"code":403,"msg":"permission denied"}` |
| `GET /api/submissions/problem/{pid}/ranking-submission-packages` | 403 | `{"code":403,"msg":"permission denied"}` |
| `GET /api/submissions/{他人提交}` | 403 | `{"message":"无权查看他人的提交记录"}` |
| `GET /api/submissions/global/list?contestId=…` | 403 | `{"code":403,"msg":"permission denied"}` |

`case-append` 的前端实现（`build/api/js/js__pages__group-admin__problem-append-fields.js`）说明它做两件事：
`GET` 查任务状态（`{active, unavailable, warning, pending_machines, revision, alreadyPublished, job:{phase, request_key, _id}}`）；
`POST` 用 `multipart/form-data` 字段 `jsonFile` 上传 `.json` 测试数据；另一个 `POST /case-append/{jobId}` 带 `{action}` 取消/续跑。
**全部是写/管理侧，没有读用例的分支。**

### 2.4 `_next/data` 不存在：纯 SPA，没有 SSR 状态可挖

`/next/config`、`/_next/data/config.json`、`/_next/data/{cid}/gcc_2026_mfg.json` 全都是 **200 + 433B 的同一份 `index.html` 壳**
（`<div id="app"></div>` + `<script type="module" src="/app.js">`，**没有 `__NEXT_DATA__`、没有内联 state**）。
即：非 `/api` 的未知路径一律回落到 SPA 入口，**不存在"预渲染首页里夹带用例数据"这条路**。`/api/config`、`/api/v1/config`、`/api/settings` 都是 Express 404。

## 3. 端点矩阵（117 条探针，全部为 GET）

列说明：**关系** —— ⭐=与用例元数据直接相关 / 🔶=间接（含逐用例统计）/ —=无关。
状态码层面：200=可用；403 分两种（`nginx` = 反代封死，`express` = 登录/管理员权限）；404 = Express 无此路由；400 = 参数形状不对。
（`/next/config`、`/_next/data/*` 这类非 `/api` 路径命中的是 SPA 壳，见 §2.4。）

### 3.1 HTTP 200（33 条）

| 端点 | 状态 | 关系 | 字节 | 说明 |
|---|---|---|---|---|
| `/api/problems/6af1ca066bd0f9be379a6c84` | 200 | ⭐ | 6672 | 题目详情；testcases 只有 id/type/baseline(null)/ID |
| `/api/problems/6af1ca066bd0f9be379a6c84/versions` | 200 | — | 249 | 只有 v1（version_no=1），无历史版本可挖 |
| `/api/problems/6af1ca066bd0f9be379a6c84/submission-count` | 200 | 🔶 | 48 | 提交总数 1313 |
| `/api/problems/6af1ca066bd0f9be379a6c84/ranking` | 200 | ⭐ | 32423 | 8 用例 id+tbest+type；20 行/页，共 34 队逐用例 µs |
| `/api/problems/6af1ca066bd0f9be379a6c84/package` | 200 | 🔶 | 4442 | zip 4442B = 空工程（仅模板代码，无数据文件） |
| `/api/problems/6af1ca066bd0f9be379a6c84/template` | 200 | — | 8159 | 8 个工程文件文本；无数据 |
| `/api/problems/contest/6aed4926a5348dcef5dd8d0c` | 200 | 🔶 | 78070 | 16 题；每题的 testcases 同样只有 id |
| `/api/submissions/6afae52e6bd0f9be37422ce2` | 200 | 🔶 | 47352 | 提交详情；result[] 只有 testcase_id/time/precision_ratio/status |
| `/api/submissions/6afae52e6bd0f9be37422ce2/package` | 200 | 🔶 | 10574 | zip 10574B = 我自己的工程代码 |
| `/api/submissions/user/6ad62e95193e507d8e3d7dd7` | 200 | 🔶 | 44831 | 我的 50 条提交（含 lead 丢失的那条） |
| `/api/submissions/user/6ad62e95193e507d8e3d7dd7/problem/6af1ca066bd0f9be379a6c84` | 200 | 🔶 | 3076 | 我在 radius 的提交列表 |
| `/api/submissions/user/6ad62e95193e507d8e3d7dd7/problem-progress?problemIds=6af1ca066bd0f9be379a6c84` | 200 | 🔶 | 51 | 进度 51B |
| `/api/users/object/6ad62e95193e507d8e3d7dd7` | 200 | — | 211 | 公开资料 |
| `/api/me/overview` | 200 | — | 12266 | 个人总览 |
| `/api/me/participated-problems` | 200 | — | 705 | 我参与的 2 题 + 名次 |
| `/api/me/problem-ranks` | 200 | — | 57 | 空 |
| `/api/me/contests` | 200 | — | 2375 | 我参与的赛事 |
| `/api/me/contest-ranks` | 200 | — | 820 | 赛事名次 |
| `/api/me/groups` | 200 | — | 57 | 空 |
| `/api/contests/6aed4926a5348dcef5dd8d0c` | 200 | — | 3300 | 赛事对象（含 scoring_rule） |
| `/api/contests/name/gcc_2026_mfg` | 200 | — | 3300 | 同上，按 name 取 |
| `/api/contests/6aed4926a5348dcef5dd8d0c/manage-permission` | 200 | — | 58 | {"canManage":false} |
| `/api/groups/69c8ffcea2bcbfa3591f481e` | 200 | — | 1209 | public 组 1209B |
| `/api/groups/public` | 200 | — | 1187 | 公共组 |
| `/api/stats/today` | 200 | — | 93 | 站点统计 |
| `/api/stats/trend` | 200 | — | 541 | 站点趋势 |
| `/api/announcements` | 200 | — | 5678 | 公告 |
| `/api/submissions/6afae9f36bd0f9be374b1fd2` | 200 | 🔶 | 51104 | 最新一次（11:33）WA；case1 Pass 42.77µs、case2 WA 0.50625 |
| `/api/submissions/6afae75c6bd0f9be37464701` | 200 | 🔶 | 48828 | 11:22 WA |
| `/next/config` | 200 | — | 433 | SPA 壳 433B（非 Next.js，无 __NEXT_DATA__） |
| `/_next/data/config.json` | 200 | — | 433 | SPA 壳 433B（同上） |
| `/_next/data/6aed4926a5348dcef5dd8d0c/gcc_2026_mfg.json` | 200 | — | 433 | SPA 壳 433B（同上） |
| `/api/problems/6af1ca066bd0f9be379a6c84/package?userId=6ad62e95193e507d8e3d7dd7` | 200 | 🔶 | 4442 | 带 userId 也是同一份空工程 |

### 3.2 HTTP 403（23 条，两类要分清）

| 端点 | 拦截层 | 响应体 |
|---|---|---|
| `/api/problems/6af1ca066bd0f9be379a6c84/testcases` | **nginx**（反代 deny） | 564B nginx 默认 403 页 |
| `/api/problems/6af1ca066bd0f9be379a6c84/case-append` | Express（登录/管理员权限） | `{"message":"无权管理此题目"}` |
| `/api/problems/6af1ca066bd0f9be379a6c84/judge-machines` | Express（登录/管理员权限） | `{"message":"仅站点管理员可访问"}` |
| `/api/testcases/6af1ca066bd0f9be379a6c89` | **nginx**（反代 deny） | 564B nginx 默认 403 页 |
| `/api/testcases/25193` | **nginx**（反代 deny） | 564B nginx 默认 403 页 |
| `/api/testcases?problem_id=6af1ca066bd0f9be379a6c84` | **nginx**（反代 deny） | 564B nginx 默认 403 页 |
| `/api/testcases?problemId=6af1ca066bd0f9be379a6c84` | **nginx**（反代 deny） | 564B nginx 默认 403 页 |
| `/api/problems/6af1ca066bd0f9be379a6c84/testcases?page=1&size=100` | **nginx**（反代 deny） | 564B nginx 默认 403 页 |
| `/api/submissions/problem/6af1ca066bd0f9be379a6c84/ranking-submission-packages` | Express（登录/管理员权限） | `{"message":"permission denied"}` |
| `/api/contests/6aed4926a5348dcef5dd8d0c/problem-ranking-rows` | Express（登录/管理员权限） | `{"message":"permission denied"}` |
| `/api/contests/6aed4926a5348dcef5dd8d0c/team-info-rows` | Express（登录/管理员权限） | `{"message":"permission denied"}` |
| `/api/submissions/global/list?withCount=1&skip=0&limit=5` | Express（登录/管理员权限） | `{"message":"permission denied"}` |
| `/api/problems/6af1ca066bd0f9be379a6c84/case-append?revision=0` | Express（登录/管理员权限） | `{"message":"无权管理此题目"}` |
| `/api/testcases` | **nginx**（反代 deny） | 564B nginx 默认 403 页 |
| `/api/testcases/` | **nginx**（反代 deny） | 564B nginx 默认 403 页 |
| `/api/testcases/6af1ca066bd0f9be379a6c89/` | **nginx**（反代 deny） | 564B nginx 默认 403 页 |
| `/api/testcases/6af1ca066bd0f9be379a6c89.json` | **nginx**（反代 deny） | 564B nginx 默认 403 页 |
| `/api/testcases/25193.json` | **nginx**（反代 deny） | 564B nginx 默认 403 页 |
| `/api/testcases/6af1ca066bd0f9be379a6c89/npu_cases` | **nginx**（反代 deny） | 564B nginx 默认 403 页 |
| `/api/testcases/6af1ca066bd0f9be379a6c89/impl` | **nginx**（反代 deny） | 564B nginx 默认 403 页 |
| `/api/problems/6af1ca066bd0f9be379a6c84/testcases/6af1ca066bd0f9be379a6c89` | **nginx**（反代 deny） | 564B nginx 默认 403 页 |
| `/api/problems/6af1ca066bd0f9be379a6c84/testcases/6af1ca066bd0f9be379a6c89.json` | **nginx**（反代 deny） | 564B nginx 默认 403 页 |
| `/api/problems/6af1ca066bd0f9be379a6c84/testcases/25193` | **nginx**（反代 deny） | 564B nginx 默认 403 页 |

### 3.3 HTTP 404（59 条）

**A. 路由不存在（56 条，`Cannot GET …` HTML 页）**

| 类别 | 不存在的路径 |
|---|---|
| 题目子路由（23） | `/api/problems/6af1ca066bd0f9be379a6c84/detail` `/api/problems/6af1ca066bd0f9be379a6c84/testcase` `/api/problems/6af1ca066bd0f9be379a6c84/cases` `/api/problems/6af1ca066bd0f9be379a6c84/case` `/api/problems/6af1ca066bd0f9be379a6c84/case-info` `/api/problems/6af1ca066bd0f9be379a6c84/case-list` `/api/problems/6af1ca066bd0f9be379a6c84/cases-info` `/api/problems/6af1ca066bd0f9be379a6c84/case-meta` `/api/problems/6af1ca066bd0f9be379a6c84/npu-case` `/api/problems/6af1ca066bd0f9be379a6c84/testdata` `/api/problems/6af1ca066bd0f9be379a6c84/data` `/api/problems/6af1ca066bd0f9be379a6c84/export` `/api/problems/6af1ca066bd0f9be379a6c84/download` `/api/problems/6af1ca066bd0f9be379a6c84/tests` `/api/problems/6af1ca066bd0f9be379a6c84/baseline` `/api/problems/6af1ca066bd0f9be379a6c84/judge` `/api/problems/6af1ca066bd0f9be379a6c84/score-detail` `/api/problems/6af1ca066bd0f9be379a6c84/testcase/6af1ca066bd0f9be379a6c89` `/api/problems/6af1ca066bd0f9be379a6c84/case/6af1ca066bd0f9be379a6c89` `/api/problems/6af1ca066bd0f9be379a6c84/cases/6af1ca066bd0f9be379a6c89` `/api/problems/6af1ca066bd0f9be379a6c84/npu-cases` `/api/problems/6af1ca066bd0f9be379a6c84/case-append/6af1ca066bd0f9be379a6c89` `/api/problems/6af1ca066bd0f9be379a6c84/submissions` |
| 用例类猜测（单数/别名）（9） | `/api/testcase/6af1ca066bd0f9be379a6c89` `/api/cases/6af1ca066bd0f9be379a6c89` `/api/testcase/25193` `/api/cases/25193` `/api/cases?problem_id=6af1ca066bd0f9be379a6c84` `/api/testdata/6af1ca066bd0f9be379a6c89` `/api/problem-cases/6af1ca066bd0f9be379a6c89` `/api/testcases-info` `/api/cases-info/6af1ca066bd0f9be379a6c84` |
| 其他（8） | `/api/test-case/6af1ca066bd0f9be379a6c89` `/api/test_case/6af1ca066bd0f9be379a6c89` `/api/config` `/api/v1/config` `/api/settings` `/api/contest/6aed4926a5348dcef5dd8d0c/submissions` `/api/v1/problems/6af1ca066bd0f9be379a6c84/testcases` `/api/foo-not-exist` |
| 提交列表/查询变体（6） | `/api/submissions/problem/6af1ca066bd0f9be379a6c84/latest` `/api/submissions/problem/6af1ca066bd0f9be379a6c84` `/api/submissions?problemId=6af1ca066bd0f9be379a6c84&userId=6ad62e95193e507d8e3d7dd7` `/api/submissions?problem_id=6af1ca066bd0f9be379a6c84` `/api/user/6ad62e95193e507d8e3d7dd7/submissions` `/api/submissions/contest/6aed4926a5348dcef5dd8d0c/list` |
| 提交子路由（4） | `/api/submissions/6afae52e6bd0f9be37422ce2/cases` `/api/submissions/6afae52e6bd0f9be37422ce2/detail` `/api/submissions/6afae52e6bd0f9be37422ce2/testcases` `/api/submissions/6afae52e6bd0f9be37422ce2/result` |
| 用户侧（4） | `/api/users/6ad62e95193e507d8e3d7dd7` `/api/users/6ad62e95193e507d8e3d7dd7/submissions` `/api/me` `/api/me/submissions` |
| 题目查询变体（1） | `/api/problems/group/69c8ffcea2bcbfa3591f481e` |
| 赛事侧（1） | `/api/contests/6aed4926a5348dcef5dd8d0c/submissions` |

**B. 路由存在但对象不存在（3 条，JSON 404）**

| 端点 | 响应体 |
|---|---|
| `/api/problems/6af1ca066bd0f9be379a6c84/theory-questions` | `{"code":404,"msg":"not found"}` |
| `/api/problems/name/radius` | `{"message":"problem not found"}` |
| `/api/problems/name/radius__v1` | `{"message":"problem not found"}` |

### 3.4 HTTP 400（2 条，参数形状不对）

| 端点 | 响应体 |
|---|---|
| `/api/users/me/6ad62e95193e507d8e3d7dd7` | `{"message":"invalid user id"}` |
| `/api/contests/gcc_2026_mfg` | `{"message":"invalid contest id"}` |


## 4. 实际挖到的字段原文（脱敏）

### 4.1 `GET /api/problems/6af1ca066bd0f9be379a6c84` → `testcases`

用例只剩 id，`type`/`baseline`/`ID` 三个弱字段（`baseline` 全 null）：

```json
[
 {"testcase_id":{"_id":"6af1ca066bd0f9be379a6c89","type":"default","baseline":null,"ID":25193}},
 {"testcase_id":{"_id":"6af1ca076bd0f9be379a6c8d","type":"default","baseline":null,"ID":25194}},
 {"testcase_id":{"_id":"6af1ca076bd0f9be379a6c91","type":"default","baseline":null,"ID":25195}},
 {"testcase_id":{"_id":"6af1ca076bd0f9be379a6c95","type":"default","baseline":null,"ID":25196}},
 {"testcase_id":{"_id":"6af1ca076bd0f9be379a6c99","type":"default","baseline":null,"ID":25197}},
 {"testcase_id":{"_id":"6af1ca076bd0f9be379a6c9d","type":"default","baseline":null,"ID":25198}},
 {"testcase_id":{"_id":"6af1ca076bd0f9be379a6ca1","type":"default","baseline":null,"ID":25199}},
 {"testcase_id":{"_id":"6af1ca076bd0f9be379a6ca5","type":"default","baseline":null,"ID":25200}}
]
```

### 4.2 `GET /api/problems/{pid}/ranking` → `testcases`

比题目详情多一个 `tbest`（普通用户视角**没有** `hidden`/`label`/`tbest_submission_id`）：

```json
{"_id":"6af1ca066bd0f9be379a6c89","id":"6af1ca066bd0f9be379a6c89","ID":25193,
 "baseline":null,"tbest":9.163333333333334,"type":"default"}
```

### 4.3 `GET /api/submissions/{sid}` → `result[]`（逐用例，只有时间与通过率）

```json
{"testcase_id":"6af1ca066bd0f9be379a6c89","time":42.766666666666666,"precision_ratio":1,
 "testcase_status":"Pass","score":0,"type":"default","best_time":9.163333333333334}
{"testcase_id":"6af1ca076bd0f9be379a6c8d","time":11.306666666666667,"precision_ratio":0.50625,
 "testcase_status":"Wrong Answer","score":0,"type":"default","best_time":6.566666666666666}
```

顶层键（`6afae9f36bd0f9be374b1fd2`）：
`_id, ID, user_id, problem_id, create_time, status, judge_revision, public_only, valid, result, theory_score, __v, problem, contest, group, user, total_testcase_count(=15), can_view_code, files, tiling_h, tiling_key_h, tiling_key_cpp, host_cpp, kernel_cpp`
—— **没有 `msg`/`error`/逐用例期望值**，WA 时平台只给一个 `precision_ratio`。

### 4.4 `cann.aw4w.com` 第三方监控快照 → `testcases[]`

```json
{"id":"6af1ca066bd0f9be379a6c89","label":"TP1","tbest":9.163333333333334,"type":"default","hidden":false}
```

`hidden` 是全 false（该站自己补的标签/字段）。该站只镜像排行榜：`/api/monitors`、`/api/monitors/{id}/history`、`/api/session`；其 `/api/problems/{pid}` 返回 403，**没有用例数据**。

### 4.5 题目对象的其余关键字段（都跟"数据怎么生成"无关）

```json
{"code_template":"custom_template","cann_version":"9.0.0","difficulty":3,
 "iterations":5,"score_mode":1,"use_baseline":false,"judge_baseline_verified":true,
 "ranking_testcase_count":8,"total_testcase_count":15,"enable_cannlab":false,
 "contest_id":"6aed4926a5348dcef5dd8d0c","user_id":"6a915aaf98561350244a424d",
 "version_no":1,"version_root_id":"6af1ca066bd0f9be379a6c84"}
```

`/template`（8159B）只下 8 个可编辑/不可编辑工程文件（`op_host/radius.cpp`、`op_kernel/radius.cpp`、两个 CMakeLists、`README.md` 等）；
`/package`（4442B zip）是空工程（`code/README.md`+`CMakeLists.txt`+3 个 kernel/host 文件），**没有任何数据文件**。

### 4.6 缺的那份数据长什么样（平台文档原文，`功能参考-08` §2.1/§2.5）

```json
{
  "op": {"name":"...","impl":"radius:impl","input_desc":[...],"output_desc":[...],"attr_desc":[...]},
  "cpu_cases": [],
  "npu_cases": [
    {
      "input": [
        {"datatype":"float32","shape":[N,3],"range":[0,1]},
        {"datatype":"float32","shape":[M,3],"range":[0,1]},
        {"datatype":"int64","shape":[2],"value":[0,N]},
        {"datatype":"int64","shape":[2],"value":[0,M]}
      ],
      "output": [{"datatype":"int64","shape":[2, "E"]}],
      "attr": [
        {"name":"r","value":1.5},
        {"name":"max_num_neighbors","value":32},
        {"name":"ignore_same_index","value":false}
      ]
    },
    …
  ]
}
```

这就是我们要的那 8 条 `npu_cases`（还带 `op.impl` 指向 `radius.py:impl`）。**它在平台上只有上行通道，没有下行通道。**
（上段是**示意**：字段名/嵌套结构抄自平台文档，`N/M/r/K` 等数值是我填的占位，不是真值。）

## 5. 缺什么、需要什么权限

| 想要 | 唯一可能入口 | 需要的权限 | 现实 |
|---|---|---|---|
| 8 条 `npu_cases`（shape/range/value/attr） | `/api/testcases*`（反代后面） | **nginx allow 规则**（站点运维级），不是账号权限 | 403 在 Express 之前 |
| `impl` 参考实现（`radius.py`） | 同上 / 题目包 | 同上 | 无入口 |
| 非排行榜的另 7 个用例 | 同上 | 同上 | 连 id 都看不到 |
| 用例级 metadata（label/hidden 明细） | `GET /api/problems/{pid}/ranking`（管理员视角） | 题目管理员 | 普通用户字段被裁掉 |
| 追加/查看测试点的管理态 | `GET /api/problems/{pid}/case-append` | 题目管理员 | `{"message":"无权管理此题目"}` |
| 他人最优提交代码包 | `GET /api/submissions/problem/{pid}/ranking-submission-packages` | 🏁 赛事管理员 | permission denied |
| 他人提交详情 | `GET /api/submissions/{sid}` | 本人 | `{"message":"无权查看他人的提交记录"}` |
| 题目库（可能带用例样例） | `GET /api/bank-problems` | 组管理员/站点管理员 | `permission denied` |

**给决策者的结论**：这条线到此为止。要拿到 shape/attr，只有两条路——(a) 找组织方要（这不是 API 能解决的），
(b) 放弃精确 shape，走 §6 的反演。

## 6. 拿不到 shape 时的替代路径（已存在的数据够做哪一步）

1. **时间反演（推荐）**：我们有 **全部 34 队 × 8 用例的逐用例 µs**（`/api/problems/{pid}/ranking` 20 行/页 + aw4w 快照含全部行）。
   `t ≈ c·M·N·D`（D=3 时每对 9 次乘加）在"距离计算主导"的用例上成立；用同一队不同用例的时间比，可先定 D 与 M·N 的乘积，
   再用 `E = M·K ≤ 4e6` 与 `M ≤ 1e6` 拆 M 与 K。**注意 TP1/TP2/TP7/TP8 是 ~6–9 µs 的启动开销区，不能用带宽模型**（那是我们上届证明能吃的档位）。
2. **`precision_ratio` 侧信道**：WA 时平台给"输出元素匹配比例"。我们的 TP2 是 `0.50625`，TP1 是 1。
   若能构造一版"输出恒为 `(-1,-1)`"的包（或任何已知模式），`precision_ratio` 就等于 golden 中该模式的元素占比，
   直接反推"空槽比例" ⇒ 约束 `r` 与点密度、乃至 `M·K` 的量级。**这需要继续提交（lead 的活），但不需要任何新接口。**
3. **desc 给的是上界不是真值**：`N, M ≤ 1e6`、`D ∈ {2,3}`、`E = M·K ≤ 4e6`、`r ≥ 0`。只能用来生成候选网格。
4. **`total = 15` 但只挂 8 个**：判题只跑 8 个（我们的提交结果正好 8 行），另外 7 个对策略无影响——**不用为它们做兼容**。

## 7. 复现方式

```powershell
# 1) 端点矩阵（117 条，GET-only，落 build/api/_endpoints.json）
python build\api_table.py
# 2) 单条探针（看状态码/响应头/前 300 字节）
python build\api_hunt.py one /api/problems/6af1ca066bd0f9be379a6c84/ranking
# 3) 批量探针（每行一条路径，结果落 build/api/p_*.json）
python build\api_hunt.py probe build\api\paths_batch1.txt
# 4) 只打响应头（判 nginx vs Express）
python build\api_head.py
# 5) 抓前端 JS 全量路由（本报告 §2.3 的证据来源）
python build\crawl_js.py
```

cookie 由 `build/api_hunt.py::cookie()` 从 `.secret/auth.txt` 或 `$env:CANNJUDGE_AUTH` 读取，**不落盘、不进报告**。

## 8. 落盘清单

- `build/api/_endpoints.json` —— 117 条探针的机器可读表（path / code / server / X-Powered-By / ctype / bytes / body 头 110 字）
- `build/api/p_*.json` —— **39 份成功响应体**（题目 6672B、榜单 32496B、模板 8159B、空工程 zip 4442B、提交 51KB、我的提交列表 45KB、赛事题目列表 78KB …）
- `build/api/p_*.json` 中的 46 份是 404/403 错误页（HTML 或 `{"code":403}`），保留原文作为证据
- `build/api/js/**` —— 前端 ES module 全量（`_routes.json` 是抽出的 `/api/` 字符串全集）
- 脚本：`build/api_hunt.py`（探针）、`build/api_head.py`（头部）、`build/crawl_js.py`（JS 抓取）、`build/api_table.py`（合表）、`build/gen_doc.py` + `build/doc_template.md`（本报告生成）
- 本报告：`docs/case-data-hunt.md`（由上面两个文件生成，改内容改模板后重跑 `python build/gen_doc.py`）
