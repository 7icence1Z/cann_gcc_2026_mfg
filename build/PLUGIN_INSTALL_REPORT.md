# DSH 插件 / Skill 安装报告

执行者：`plugin-installer`（子代理） · 时间：2026-12-03 18:2x–18:4x · 宿主：DSH `0.2.2-rc.5`，profile `desktop`（`C:\Users\Lenovo\.dsh\profiles\desktop`）
本报告只写**实际执行过的命令与返回值**；凡未复读验证的一律标「未验证」。

## 0. 结论速览

| 仓库 | 形态 | 处理 | 结果 |
|---|---|---|---|
| `MichengAI/dsh-skills-manager` | **A：真 DSH bundle** | ✅ 装（二选一选中它） | 装好，`fiberPhase=active` |
| `Sivan757/dsh-agent-plugins-market` | A：真 DSH bundle（无 `engines.dsh`） | ❌ 不装（风险更高） | — |
| `muratcankoylan/Agent-Skills-for-Context-Engineering` | C：Claude 格式 skill 集 | ✅ 转 1 个 | `context-optimization` |
| `karpathy/autoresearch` | **D：独立 Python 工具** | ❌ 不装（不是 skill） | — |
| `obra/superpowers` | C：Claude Code 插件（skills+hooks） | ✅ 转 1 个 | `dispatching-parallel-agents` |
| `OthmanAdi/planning-with-files` | C：多宿主 skill 集（无 bundle） | ✅ 转 1 个 | `planning-with-files` |
| `K-Dense-AI/scientific-agent-skills` | C：177 个科研 skill | ❌ 不装（与本题无关 + 体积） | — |

## 1. 安装前基线

- `dsh.profile.bundles`：10 条（`@deepseek-ai/dsh-base`、`dsh-web-app`、`dshmarket`、`@michengai/dsh-codex-ui`、`dsh-better-sidebar`、`dsh-free-search`、`dsh-zotero-local`、`ds-harness-remote`、`dsh-opencode-session`、`dsh-subagent-default-model`）。
- 长期存在的**旧故障（与本次无关，装前就有）**：`dsh-context-budget`（`link:` 指向的包不存在 ⇒ `ERR_MODULE_NOT_FOUND`，`fiberPhase=null`）、`@michengai/dsh-codex-ui` 版本不兼容、`@deepseek-harness-tui/dsh-tui` 不兼容且已禁用。
- 技能根目录：`C:\Users\Lenovo\.dsh\skills` **不存在**；`C:\Users\Lenovo\.agents\skills` 存在（28 个目录，已有 `ars-*`/`kw-*`/`srs-*` 命名前缀）。
- 项目根 `D:\cann_gcc_2026_mfg` 内的 `.dsh/skills`、`.agents/skills` **均不存在**（未在本仓创建任何东西）。

## 2. 二选一：判据与结论

| 判据 | `MichengAI/dsh-skills-manager` 1.5.7 | `Sivan757/dsh-agent-plugins-market` 0.16.1 |
|---|---|---|
| ① 真 DSH 制品 | `dsh.manifestVersion=1` + `dsh.bundle.patch=./cordis.patch.yml` + `engines.dsh: ">=0.2.2-rc.1 <0.3.0-0"` ✅ | bundle 层有，但 **`engines.dsh` 缺失**（只有 `engines.node`），靠 peerDeps 钉 0.2.2-rc.5 ⚠️ |
| ② 维护状态 | 642★，Apache-2.0，push 12-01，CHANGELOG 56 KB，9 语言 README，含 test/check-committed-lib | 25★，MIT，push 12-02（更新），CHANGELOG 90 KB，monorepo + docs-site |
| ③ 能装第三方 skill 源 | 「发现」页：ClawHub 热榜 + skills.sh 目录检索；**公开 GitHub 仓库订阅 + 增量更新 diff 预览 + 备份/回退**；导入 ZIP/文件夹/`SKILL.md`；覆盖 DSH、公共 Agent、Codex、Claude Code、Cursor 等 20+ 目录 | 主打把 Claude Code / Codex / Cursor / Kimi 插件仓**原样**装进来（适配层），方向同样对 |
| ④ 安全 | 无 `install`/`postinstall`/`prepare` 钩子；`lib` 预编译随包发；运行期依赖只有 `fflate` | **`prepare` 钩子 = `setup-git-hooks.mjs && host-skills.mjs link && pnpm run build`**，装即执行仓库脚本；42 MB 仓、devDeps 巨大 |

**结论：选 `MichengAI/dsh-skills-manager@1.5.7`。** 决定性理由是 ①（唯一显式声明 `engines.dsh` 且落在 0.2.2-rc.x 内）和 ④（无安装期构建脚本）；③ 两者都满足，它还给到「diff 预览 + 回退」。
两个都不是「不适用」——它们是这个生态里唯一两个能管 skill 源的 DSH 插件。

## 3. 实操记录（真实命令 / 返回）

1. 连通性：`registry.npmjs.org` 200（`@michengai/dsh-skills-manager` latest = 1.5.7）；`git ls-remote` 到 GitHub 正常（`fec8c690…`）。
2. 安装：`plugin_manager(install_bundle, target="@michengai/dsh-skills-manager@1.5.7")`
   → `packageResult.exitCode=0`、`bundle=@michengai/dsh-skills-manager`、`version=1.5.7`、`application="applied"`、
   **无 `pendingBuilds`**、无版本门拦截；logs: `…\profiles\desktop\.plugin-manager\logs\operation-v1a6Pq\pnpm.log`。
   `warnings` 只有那条装前就有的 `context-budget` 导入失败。
3. 复核：`list_bundles` → `availability="profile"`, `version="1.5.7"`, `enabled=true`, `installed=true`, row `include:skills-manager`；
   `list_plugins` → `entryId: include:skills-manager`, `enabled=true`, **`fiberPhase: "active"`**（`list_plugins` 总条数 214）。
4. 三个 skill：以 `https://api.github.com/repos/<repo>/contents/<path>`（base64）下载 → 保留原 frontmatter → 正文首行插入英文出处块 → 写入
   `C:\Users\Lenovo\.agents\skills\<name>\SKILL.md`（UTF-8 无 BOM，`bom=False` 已复读确认）。

| 已装 skill | 来源（许可） | 体积 | 常驻上下文（仅 description） | 载入正文时 |
|---|---|---|---|---|
| `context-optimization` | muratcankoylan/Agent-Skills-for-Context-Engineering（MIT） | 16.6 KB | ≈70 tok | ≈4.2 k tok |
| `dispatching-parallel-agents` | obra/superpowers（MIT） | 6.4 KB | ≈20 tok | ≈1.6 k tok |
| `planning-with-files` | OthmanAdi/planning-with-files（MIT） | 40.6 KB + reference 8.5 KB + examples 4.5 KB | ≈120 tok | ≈10 k tok |

三个 skill 装完**立刻**出现在本会话技能目录里（无需重启），`SKILL.md` 已用 `read` 复读确认 frontmatter 正常。

## 4. 五个仓库逐个

- **Agent-Skills-for-Context-Engineering**（18.5 k★, MIT）：`skills/` 下 20 个目录，每个含 `SKILL.md`（Claude/Anthropic 格式），另有 `.claude-plugin/`、`.plugin/`；**无** `package.json` 的 `dsh` 字段、**无** `cordis.patch.yml` ⇒ 形态 C。只转 `context-optimization`（context 预算/掩码/前缀缓存/分区），其余 19 个与已有 `ars-*`、`deep-research` 重复或过窄。
- **karpathy/autoresearch**（101 k★, 无 LICENSE）：顶层只有 `README.md`、`prepare.py`、`train.py`、`program.md`、`pyproject.toml`、`uv.lock`、`analysis.ipynb`、`progress.png`。**没有任何 `SKILL.md` 或插件清单** ⇒ 形态 D（单机 GPU 的 nanochat 自动研究脚手架）。它连许可证都没有，且要求本地 CUDA 训练环境 ⇒ **不装**，只能当方法论读物。
- **obra/superpowers**（331.8 k★, MIT）：`skills/` 15 个技能目录 + `hooks/` + `index.js`（536 B 的 Claude hook 入口）+ `.claude-plugin/` + 一份 433 B 的 `package.json`（无 `dsh.bundle`）⇒ 形态 C。只转 `dispatching-parallel-agents`（本项目大量派子代理，现有技能里没有对应条目）；其余 14 个（TDD、worktree、代码评审、写计划…）与 `ars-*`、`planning-with-files` 重叠，且深度依赖 Claude 的 hooks/slash 命令，硬转会得到一堆跑不通的指令。
- **OthmanAdi/planning-with-files**（28.3 k★, MIT）：`skills/planning-with-files/`（`SKILL.md` + `reference.md` + `examples.md` + `scripts/` + `templates/`），根目录**没有** `package.json`、**没有** `cordis.patch.yml`（`.dsh/` 只是它的 npm 开发工作区）⇒ 形态 C，不是 DSH bundle。转 `planning-with-files` 本体 + `reference.md` + `examples.md`；**`scripts/`（shell/PowerShell hook 脚本）与 `templates/` 故意不复制、不执行**，并在正文前的出处块里写明「正文里调 `scripts/` 的命令需改走手工流程」；同时剥离了 Claude 专用 frontmatter（`hooks:`、`allowed-tools:`），只保留 `name`/`description`/`user-invocable`。
- **K-Dense-AI/scientific-agent-skills**（59.4 k★, MIT）：`skills/` 177 个 + `plugin.json`（Claude 插件清单）+ `pyproject.toml` + `scan_skills.py` ⇒ 形态 C。内容面向生物/化学/医学数据库（PubChem、UniProt、GEO 等），与本仓（Ascend C 算子）无交集；全装会把技能目录从 ~55 条顶到 230+ 条、常驻 token 涨几倍 ⇒ **一个都不装**。

## 5. 装后 diff

- 新增 bundle 1 条：`@michengai/dsh-skills-manager`（`dsh.profile.bundles` 10 → 11 条；profile `package.json` 依赖 +1）。
- 新增 skill 3 条（`C:\Users\Lenovo\.agents\skills\{context-optimization, dispatching-parallel-agents, planning-with-files}`）。
- **副作用（需知悉）**：插件一启用就把 `C:\Users\Lenovo\.codex\skills` 的 **15 个 Codex 技能**并进了 DSH 技能目录（`astra-luna-lead`、`chihocraft-*`、`gaussian-*`、`hatch-pet`、`speak-zhouli`、`stop-that-shit`、`paseo-import-codex-session` 等），常驻 token 约 **+700**。这是它的设计（聚合 20+ 工具目录）；若不需要，在「设置 → 技能 → 来源目录…」里改掉 Codex 那一行即可，不必卸载插件。
- 未变：`context-budget` 仍是坏的（`fiberPhase=null`），`codex-ui`/`dsh-tui` 的旧告警不变。

## 6. 需要你拍板的事

1. **要不要保留 Codex 系 15 个技能的合并**（见 §5）。这是当前唯一的实质上下文开销。
2. **是否刷新/重启**：宿主侧已经 `active`；Web 面板要**刷新 `http://127.0.0.1:57009`（F5）**才看得到「设置 → 技能」与侧栏入口。若刷新后入口仍不出现，再**重启 DSH**（README 的官方指引是「重启并刷新」）。
3. **要不要装 `dsh-agent-plugins-market` 做兼容层**（把 Claude/Codex 插件原样跑）——我判断不值得：它没有 `engines.dsh`，且 `prepare` 会在安装时跑 `pnpm build`。
4. **`scientific-agent-skills` 若你真要**（比如后续要写论文），建议只用管理器「发现」页按需装单个，不要整仓。

## 7. 回滚

| 项 | 回滚方式 |
|---|---|
| 管理器插件 | `plugin_manager(action="remove_bundle", target="@michengai/dsh-skills-manager")`；或 `set_bundle(enabled=false)` 先停用 |
| 三个 skill | 删 `C:\Users\Lenovo\.agents\skills\{context-optimization,dispatching-parallel-agents,planning-with-files}` 三个目录（无其他文件引用） |
| 临时件 | `D:\dsh_plugin_tmp\`（`fetch_skills.ps1`、`install_skills.ps1`、`fix_pwl.ps1`、`raw\*`）可整目录删除 |

未做且不要做的事：未 `git add/commit/push`，未改 `D:\cann_gcc_2026_mfg` 内任何既有文件（本报告是唯一新增文件），未改 `app.asar`/`node_modules`，未执行任何仓库自带脚本。
