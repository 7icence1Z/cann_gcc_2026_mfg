# API 接口参考

本文档整理 CANNJudge 平台面向开发者与出题人的公开 HTTP 接口，供二次开发与集成参考。

> **范围说明**：仅收录面向开发者/出题人的公开接口（注册登录、个人、小组、赛事、题目、提交、理论题、消息等）；平台内部管理、运维与判题相关端点不在此列。
>
> **来源**：接口路径、参数与行为均与 [https://cannjudge.cn](https://cannjudge.cn) 线上实现一致。
>
> **字段说明**：文中出现的 `oid`/ObjectId、`review_status`、`visible_testcase_count_locked`、`selected_questions_hash` 等为平台内部标识/状态字段，仅供对接参考，请勿对外枚举或依赖其内部含义。

---

## 一、通用约定

| 项 | 说明 |
|----|------|
| Base URL | `https://cannjudge.cn` |
| 认证方式 | 登录后凭会话 Cookie 鉴权，无需额外请求头 |
| 数据格式 | 请求/响应均为 JSON（文件上传用 `multipart/form-data`，文件下载返回文件流） |
| 未认证 | 返回 `401`，body 含 `message`（如 `{"message": "..."}`） |
| 权限不足 | 返回 `403`；参数错误 `400`；冲突 `409`；频率限制 `429` |
| 分页 | 列表接口常用 `page`/`size`（部分用 `skip`/`limit`），带 `withCount=1` 时响应含 `total` |
| 通用参数 | 操作者身份取自登录会话（Cookie），**无需在参数中传 `operatorId`**；仅在需要指定**目标用户**的接口使用 `userId` |
| 权限标记 | 🌐 公开（未登录可调用） · 🔑 登录用户 · 👥 小组管理员 · 🏁 赛事管理员 · 🛡 练习平台管理员 |

---

## 二、认证与账号

| 方法 | 路径 | 权限 | 说明 |
|------|------|------|------|
| GET | `/api/users/captcha` | 🌐 | 获取图形验证码，返回 `{captchaId, image}`（HTML/SVG） |
| POST | `/api/users/register/email/code` | 🌐 | 发送邮箱注册验证码，body：`{email, captchaId, captchaCode}` |
| POST | `/api/users/register/email` | 🌐 | 邮箱注册，body：`{email, nickname, code, password, captchaId, captchaCode}` |
| POST | `/api/users/register/{provider}` | 🌐 | 第三方注册（`gitcode`/`huawei`），body：`{registerTicket, username, password}` |
| POST | `/api/users/login` | 🌐 | 登录，body：`{loginType: email\|phone, account, password, captchaId, captchaCode}` |
| GET | `/api/users/oauth/{provider}/authorize` | 🌐 | 跳转第三方授权（`scene=login`，绑定场景附 `userId`、`returnUrl`） |
| POST | `/api/users/oauth/{provider}/login/exchange` | 🌐 | 用授权 `ticket` 换取登录态，body：`{ticket}` |
| POST | `/api/users/logout` | 🔑 | 退出登录 |
| POST | `/api/users/password/reset/code` | 🌐 | 忘记密码发码，body：`{email, captchaId, captchaCode}` |
| POST | `/api/users/password/reset` | 🌐 | 重置密码，body：`{email, code, newPassword}` |
| GET | `/api/users/me/{userId}` | 🔑 | 获取当前用户资料 |
| PUT | `/api/users/me/{userId}` | 🔑 | 更新资料，body：`{nickname, gender, birthday, introduction}`（`introduction` 即"个人签名"，≤500 字；头像按性别自动生成，暂不支持上传） |
| GET | `/api/users/me/{userId}/bindings` | 🔑 | 获取绑定状态（`emailBound/gitcodeBound/huaweiBound/hasPassword/maskedEmail` 等） |
| POST | `/api/users/me/{userId}/bind/email/code` | 🔑 | 绑定邮箱发码，body：`{email, captchaId, captchaCode}` |
| POST | `/api/users/me/{userId}/bind/email/confirm` | 🔑 | 确认绑定邮箱，body：`{email, code, newPassword?}`（未设密码用户须同时设密码） |
| DELETE | `/api/users/me/{userId}/bind/{provider}` | 🔑 | 解绑第三方账号（`email`/`gitcode`/`huawei`），body：`{password?}` |
| PUT | `/api/users/me/{userId}/password` | 🔑 | 修改密码，body：`{oldPassword?, newPassword}` |
| DELETE | `/api/users/me/{userId}` | 🔑 | 注销账号，body：`{password?, confirm: "注销账号"}` |
| GET | `/api/users/object/{oid}` | 🌐 | 按用户唯一标识 `oid`（由平台返回，仅供开发者集成）查询公开资料 |

---

## 三、小组

| 方法 | 路径 | 权限 | 说明 |
|------|------|------|------|
| GET | `/api/groups` | 🔑 | 小组列表（需登录）。`includeAll=1`、`reviewStatus=pending` 等审核态筛选**仅练习平台管理员可用** |
| POST | `/api/groups` | 🔑 | 创建小组，body：`{name, title, desc, allow_join, creatorUserId}`；普通用户创建返回 `review_status: pending`（`creatorNickname` 已废弃，传了也会被忽略） |
| GET | `/api/groups/public` | 🌐 | 获取公共小组（开放题库/赛事的宿主小组） |
| GET | `/api/groups/name/{token}` | 🌐 | 按小组 URL 标识查询小组 |
| GET | `/api/groups/{groupId}` | 🌐 | 小组详情（含成员、统计） |
| PUT | `/api/groups/{groupId}` | 👥 | 更新小组信息，body：`{title, desc, allow_join, hidden?}`；`review_status` 修改**仅练习平台管理员** |
| POST | `/api/groups/{groupId}/close-request` | 👥 | 申请关闭小组（通知练习平台管理员审核） |
| POST | `/api/groups/{groupId}/users` | 🔑 | 加入小组（自由加入的小组），body：`{userId, nickname}` |
| DELETE | `/api/groups/{groupId}/users/{userId}` | 🔑 | 退出小组 |
| PUT | `/api/groups/{groupId}/users/{userId}/nickname` | 🔑 | 设置组内昵称，body：`{nickname}` |
| PUT | `/api/groups/{groupId}/users/{userId}/privilege` | 👥 | 修改成员权限（`0` 管理员/`1` 助教/`2` 无权限），body：`{privilege}` |
| GET | `/api/groups/{groupId}/invitations` | 👥 | 待接受邀请列表 |
| POST | `/api/groups/{groupId}/invitations` | 👥 | 邀请成员，body：`{email, privilege}` |

---

## 四、自定义模块（小组）

| 方法 | 路径 | 权限 | 说明 |
|------|------|------|------|
| GET | `/api/groups/{groupId}/custom-module` | 🌐 | 获取模块内容与开启状态，返回 `{enabled, content, content_updated_at}` |
| PUT | `/api/groups/{groupId}/custom-module/content` | 👥 | 保存模块 Markdown 内容（≤100KB），body：`{content}`（小组管理员或助教可操作） |
| PUT | `/api/groups/{groupId}/custom-module/settings` | 👥 | 开关模块（小组管理员即可），body：`{enabled, name}`（`name` ≤2 字符，开启时必填） |

---

## 五、赛事

| 方法 | 路径 | 权限 | 说明 |
|------|------|------|------|
| GET | `/api/contests/active/list` | 🌐 | 进行中的赛事列表 |
| GET | `/api/contests/ongoing/list` | 🌐 | 长期题单列表 |
| GET | `/api/contests/group/{groupId}` | 🌐 | 指定小组的赛事列表（含题单） |
| GET | `/api/contests/name/{token}` | 🌐 | 按赛事 URL 标识查询赛事 |
| GET | `/api/contests/{contestId}` | 🌐 | 赛事详情（含题目摘要、报名状态等） |
| GET | `/api/contests/{contestId}/manage-permission` | 🔑 | 查询当前用户对该赛事的管理权限，返回 `{can_manage, role, can_manage_admins, visible_testcase_count_locked?}` |
| POST | `/api/contests` | 👥 | 创建赛事/题单（字段见赛事创建表单，含赛事类型、赛段、封榜等配置） |
| PUT | `/api/contests/{contestId}` | 👥 | 更新赛事配置（排名方式、计分规则、竞赛模式、测试点范围等） |
| DELETE | `/api/contests/{contestId}` | 👥 | 删除赛事 |
| GET | `/api/contests/{contestId}/registration` | 🔑 | 获取本人在该赛事的报名信息 |
| POST | `/api/contests/{contestId}/registration` | 🔑 | 提交/更新报名信息 |
| POST | `/api/contests/{contestId}/gitcode-signup/refresh` | 🔑 | 刷新 GitCode 队伍报名状态 |
| POST | `/api/contests/{contestId}/huawei-signup/refresh` | 🔑 | 刷新华为队伍报名状态（报名截止后不可用，名单冻结） |
| POST | `/api/contests/{contestId}/theory-exams` | 👥 | 创建理论试卷（组卷字段与约束见 [12-理论题](功能参考/12-理论题.md)） |
| PUT | `/api/contests/{contestId}/theory-exams/{problemId}` | 👥 | 编辑理论试卷（有提交记录后题目构成锁定） |
| DELETE | `/api/contests/{contestId}/theory-exams/{problemId}` | 👥 | 删除理论试卷 |

---

## 六、题目

| 方法 | 路径 | 权限 | 说明 |
|------|------|------|------|
| GET | `/api/problems/contest/{contestId}` | 🌐 | 赛事/题单题目列表，按当前登录会话计算个人通过状态；query：`all_versions`（练习平台管理员 / 小组管理员 / 赛事管理员可看全部版本） |
| GET | `/api/problems/name/{token}` | 🌐 | 按题目 URL 标识查询 |
| GET | `/api/problems/{problemId}` | 🌐 | 题目详情（理论题含 `theory_*` 配置） |
| GET | `/api/problems/{problemId}/template` | 🔑 | 获取答题工程文件树（仅可编辑文件下发） |
| GET | `/api/problems/{problemId}/package` | 🔑 | 下载空工程包（文件流） |
| GET | `/api/problems/{problemId}/case-append` | 👥 | 查询向题目追加测试点的任务状态与可用性 |
| POST | `/api/problems/{problemId}/case-append` | 👥 | 向题目追加测试点（`multipart/form-data`，上传测试用例 JSON） |
| GET | `/api/problems/{problemId}/ranking` | 🌐 | 单题排行榜，query：`page`、`size`（≤100）、`q`（模糊搜索提交人） |
| GET | `/api/problems/{problemId}/versions` | 🌐 | 题目版本列表 |
| GET | `/api/problems/{problemId}/theory-questions` | 🔑 | 获取理论试卷题目（含 `attempt_number`、`question_order`、`selected_questions_hash`） |
| GET | `/api/problems/{problemId}/submission-count` | 👥 | 题目提交数（删除试卷前校验用） |
| POST | `/api/problems` | 👥 | 创建算子题目（`multipart/form-data`：`jsonFile` 必填 + `.py`/`.zip` 按模板要求；可配置计入排行榜的测试点范围） |
| PUT | `/api/problems/{problemId}` | 👥 | 编辑题目（文件上传规则见 [08-算子题目创建](功能参考/08-算子题目创建.md)；可配置计入排行榜的测试点范围） |
| DELETE | `/api/problems/{problemId}` | 👥 | 删除题目 |
| POST | `/api/problems/{sourceId}/versions` | 👥 | 创建题目新版本，body：`{version_label?, ...}`（FormData） |

---

## 七、提交与评测

| 方法 | 路径 | 权限 | 说明 |
|------|------|------|------|
| POST | `/api/submissions/submit` | 🔑 | 提交算子代码，body：`{problemId, userId, files{...}}`（理论题则传 `answers, attempt_number, question_order, selected_questions_hash`） |
| GET | `/api/submissions/{submissionId}` | 🔑 | 提交详情（理论题含逐题对错与得分） |
| GET | `/api/submissions/{submissionId}/package` | 🔑 | 下载该次提交工程包（文件流） |
| GET | `/api/submissions/user/{userId}` | 🔑 | 当前用户提交列表，query：`withCount`、`limit`、`skip`、`q`、`status`、`order` |
| GET | `/api/submissions/user/{userId}/statuses` | 🔑 | 当前用户出现过的提交状态集合（筛选项） |
| GET | `/api/submissions/user/{userId}/problem/{problemId}` | 🔑 | 当前用户在该题目的提交记录 |
| GET | `/api/submissions/contest/{contestId}/stats` | 🌐 | 赛事提交统计，query：`group=summary\|problem` |
| GET | `/api/submissions/problem/{problemId}/gitcode-submit-status` | 🔑 | GitCode 提交前置状态（未绑定跳绑定 / 已有 PR 提示） |
| POST | `/api/submissions/check-cla` | 🔑 | CLA 签署检查，body：`{problemId, emails[]}` |
| POST | `/api/submissions/submit-to-gitcode` | 🔑 | 提交到 GitCode 开源仓，body：`{problemId, gitcodeToken, teamInfo{...}}`（PAT 仅当次使用） |

---

## 八、理论题库

| 方法 | 路径 | 权限 | 说明 |
|------|------|------|------|
| GET | `/api/problem-bank-categories` | 👥 | 分类树，query：`scope=global\|group`、`group_id` |
| POST | `/api/problem-bank-categories` | 👥 | 创建分类，body：`{scope, group_id?, name, level, parent_id?}` |
| PUT | `/api/problem-bank-categories/{categoryId}` | 👥 | 编辑分类 |
| DELETE | `/api/problem-bank-categories/{categoryId}` | 👥 | 删除分类 |
| GET | `/api/bank-problems` | 👥 | 题库题目列表，query：`scope`、`group_id`、`category_id`/`parent_category_id`、`question_type`、`difficulty_min/max`、`q`、`page`、`size`（≤100） |
| GET | `/api/bank-problems/{problemId}` | 👥 | 题目详情（含 `options`、`answer`、`match_mode`、`explanation`、`difficulty`） |
| POST | `/api/bank-problems` | 👥 | 创建题目，body：`{scope, group_id?, title, content, category_id, question_type, options?, answer[], match_mode?, explanation?, difficulty}` |
| PUT | `/api/bank-problems/{problemId}` | 👥 | 编辑题目 |
| DELETE | `/api/bank-problems/{problemId}` | 👥 | 删除题目 |
| POST | `/api/bank-problems/batch` | 👥 | 批量获取题目，body：`{ids[]}` |
| POST | `/api/bank-problems/sync-to-group` | 👥 | 从公开题库导入本组，body：`{source_ids[], target_group_id, target_category_id}` |
| POST | `/api/bank-problems/{problemId}/archive-to-global` | 🛡 | 归档小组题目到全局题库，body：`{target_category_id}` |

---

## 九、消息

| 方法 | 路径 | 权限 | 说明 |
|------|------|------|------|
| GET | `/api/messages` | 🔑 | 消息列表（按当前登录会话取用户），query：`status=unread\|read\|accepted\|rejected\|expired\|handled`、`type`、`withCount`、`skip`、`limit`；`handled` 为 `accepted\|rejected\|expired` 的合并 |
| POST | `/api/messages/{messageId}/action` | 🔑 | 处理消息（如审核通过/拒绝），body：`{userId, action: approve\|reject}` |
| PATCH | `/api/messages/{messageId}/read` | 🔑 | 标记已读，body：`{userId}` |
| DELETE | `/api/messages/{messageId}` | 🔑 | 删除消息，query：`userId` |

---

## 十、CANNLab 云开发（beta，按题目开启）

> 凭证由平台代理自动注入，前端无需携带令牌。CANNLab 服务自身的 `/config`、`/prepare` 接口基址由平台配置下发，此处仅列经平台代理的资源接口。

| 方法 | 路径 | 权限 | 说明 |
|------|------|------|------|
| GET | `/api/v5/cann/resources` | 🔑 | 环境实例列表，query：`type=cann`、`page`、`per_page`（返回环境名、状态、实例标识等） |
| POST | `/api/v5/cann/resources/{key}/start?type=cann` | 🔑 | 实例开机 |
| POST | `/api/v5/cann/resources/{key}/stop?type=cann` | 🔑 | 实例关机 |

**常见错误**：未绑定 GitCode、授权失效（需重新授权）、云开发实例不可用时会返回相应错误提示；触发频率限制（`429`）时响应含 `retryAfter`（秒），客户端应退避重试。

---

## 相关文档

- [00-平台概览](功能参考/00-平台概览.md) — 角色权限体系
- [12-理论题](功能参考/12-理论题.md) — 理论试卷组卷字段与约束
- [07-赛事与题单管理](功能参考/07-赛事与题单管理.md) — 赛事配置字段
- [08-算子题目创建](功能参考/08-算子题目创建.md) — 题目创建上传规则
