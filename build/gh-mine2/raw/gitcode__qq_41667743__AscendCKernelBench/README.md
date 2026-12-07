# AscendCKernelBench

面向昇腾 NPU 的 **AscendC 算子生成评测框架**:用统一流水线衡量大模型把 PyTorch 算子改写成自定义 AscendC 内核的能力。

## 要点速览

- **做什么**:两步流程 —— **生成**(让模型产出内核代码)→ **评测**(在昇腾硬件上编译、验正确性、测性能)。
- **测什么**:每个算子产出一份结果 JSON,含三类指标 + 失败定位字段:
  - `compiled` —— 六段源码能否经 `msopgen → build → deploy → pybind` 完整编译装载;
  - `correctness` —— 生成的 `ModelNew` 与 PyTorch 参考实现 `Model` 在 5 组随机输入下是否 `torch.allclose`(atol/rtol=1e-4);
  - `performance` —— 内核稳态耗时 `mean / std / min / max`(毫秒,3 warmup + 100 次计时);
  - `failure_stage` —— 失败发生在哪一档:`compile_error / precision_error / timeout / missing`,正确则为 `None`。
- **数据集**:`dataset.py` 约 300 个算子、15 个类别,参考实现在 `reference/{category}/{op}.py`。
- **本仓库只含评测框架**:编译产物、`output/` 结果、并行 worker 工作区都不入库,运行时按需生成。

## 快速开始

### 1. 安装依赖

```bash
# 系统:Python 3.11+ · CANN 工具链(msopgen / atc 在 $PATH)· Claude Code CLI ≥ 2.1
which claude && claude --version

# Python 依赖(pip,不需要 conda):
pip install -r requirements.txt
pip install torch-npu==2.7.1     # 仅昇腾 NPU 用户
pip install claude-agent-sdk     # Claude 生成入口必装(--method sdk 直接用;
                                 # --method cli 也复用其中的 KernelResult 协议)
```

本仓库 dev 机当前实测版本(参考,匹配即可避免兼容性问题):

| 依赖 | 版本 |
|---|---|
| Python | 3.11.4 |
| torch / torch-npu | 2.7.1 / 2.7.1.post2.dev20251226 |
| numpy | 1.26.4 |
| PyYAML | 6.0.3 |
| openai | 2.32.0 |
| Claude Code CLI | 2.1.142 |

**`IS_SANDBOX=1` 沙箱声明**:Claude Code CLI 在 root + `--dangerously-skip-permissions` 组合下要求**显式声明沙箱**,否则会拒绝启动。本仓库两条入口都已自动处理:

- `python generate_with_cc_and_wiki.py ...` —— `main()` 启动时 `os.environ.setdefault('IS_SANDBOX', '1')`,无需用户手工 export
- `bash run_batch.sh ...` —— 脚本头部 `export IS_SANDBOX=1`

只有当你在交互 shell 里 import 本仓库的 Python 模块手动跑 SDK 时,才需要自己 `export IS_SANDBOX=1`。

### 2. 跑一个最短的端到端示例

```bash
# 默认 SDK 路径,1 个算子,生成 + 内联评测
python generate_with_cc_and_wiki.py --ops add --model-name quick-start

# 改用 CLI 路径(subprocess 调 `claude` 二进制,不依赖 claude-agent-sdk 库)
python generate_with_cc_and_wiki.py --ops add --method cli --model-name quick-start-cli

# 让 Claude 多轮上板迭代(NPU 反馈,详见 §NPU 反馈循环)
# 默认 --eval-mode service:走远程评测服务(http://113.46.4.206:8767),不占本机 NPU
python generate_with_cc_and_wiki.py --ops gemm_add_relu --with-device \
    --device-iterations 10 --model-name quick-start-device

# 想用本地 NPU 评测(需本机 CANN 工具链 + 卡)就加 --eval-mode local
python generate_with_cc_and_wiki.py --ops gemm_add_relu --with-device \
    --eval-mode local --model-name quick-start-local

# 快速测试 wiki + device 全闭环(单 op,--device-iterations 3 跑得快;
# 会产出 {out_dir}/gemm_add_relu.progress.md wiki 反馈日志,详见 §Wiki 反馈复盘日志)
python -u generate_with_cc_and_wiki.py \
    --ops gemm_add_relu \
    --with-device --device-iterations 3 \
    --with-wiki --wiki-mode skill \
    --model-name quick-start-wiki-device

# 或走 OpenAI / Google GenAI 兼容 SDK(deepseek-chat、qwen-plus 等)
python generate_and_write.py --model deepseek-chat --strategy add_shot --categories activation
python evaluation.py        --model deepseek-chat --strategy add_shot --categories activation
```

### 3. 一键批量(推荐:`run_batch.sh`)

`run_batch.sh` 是 `generate_with_cc_and_wiki.py` 的便捷封装,把"算子集合 + 变体 + eval 开关 + 并行度"打成一行命令:

```bash
bash run_batch.sh                       # 默认:selected(40 op), wiki, K=4, 开 eval
bash run_batch.sh --smoke               # smoke(10 op),最快回归,~20 min
bash run_batch.sh --smoke baseline      # smoke,纯 LLM(关 wiki/skill,作对照基线)
bash run_batch.sh --smoke --no-eval     # smoke,只生成不上 NPU
bash run_batch.sh all wiki              # fuse 全部 100 op
```

详细参数 / env / 变体语义见下文 §批量脚本 `run_batch.sh`。

- 生成结果落在 `output/ascendc/{strategy}/{temp}-{top_p}/{model}/run{N}/{op}.txt`,评测结果写到同目录 `result[_<cats>].json`。
- `--categories all` 跑全量;所有入口都支持断点续测(重跑同命令即可补未完成的算子)。

## 目录结构

```text
config.py                            全局配置(SOC 自动探测,可被 ASCENDC_DEVICE 覆盖)
dataset.py                           算子元数据(~300 算子 · 15 类别)
requirements.txt                     Python 依赖
selected_ops.yaml                    40 个评测算子清单(run_batch.sh selected 用)
selected_ops_smoke.yaml              10 个 smoke 算子清单(run_batch.sh --smoke 用)

generate_and_write.py                生成入口:OpenAI / Google GenAI 兼容 SDK(deepseek-chat、qwen-plus 等)
generate_with_cc_and_wiki.py         生成入口:Claude(--method sdk | cli,默认 sdk)
                                     · K 路并行(--gen-workers)+ 默认内联评测(--no-evaluate 关)
                                     · 可选 wiki 检索(--with-wiki + --wiki-mode {skill,local})
evaluation.py                        独立评测入口(--workers 1 串行 / N 多进程并行;支持 --ops / --categories)
eval_single_runner.py                单算子评测子进程入口(被 evaluation.py 和内联评测共用)
generate_baseline_statistics.py      参考 Model 的硬件基线性能

run_claude_code_test.sh              SDK baseline vs wiki 两组对比的一键脚本
run_cc_static.sh                     已生成的 .txt 上板静态评测(自动探测 SOC + AddConfig 归一化)
run_full_smoke.sh                    全仓端到端 smoke 测试(回归用,所有入口都跑一遍)
run_batch.sh           参数化批量脚本:run_batch.sh [<scope>] [<variant>] [--no-eval]

backends/                            后端插件(AscendBackend,注册表模式)
prompt_generators/                   prompt 策略插件(add_shot / selected_shot / ascendc_anti_hack)
prompts/                             few-shot 示例(ascendc_new_model_*.py + cuda_model_*.py)
reference/                           PyTorch 参考实现,15 个类别子目录(正确性比对基准)

utils/
  runner_common.py                   共享 argparse 构造器 / 路径助手 / 评测子进程封装
  claude_sdk_adapter.py              --method sdk 路径:claude_agent_sdk + 内置 submit_kernel MCP
  claude_cli_adapter.py              --method cli 路径:subprocess 调 claude -p + 6 变量正则抽取
  evaluation_utils.py                eval_single() 核心:抽代码 → 编译 → 正确 → 性能
  ascend_compile_pipeline.py         msopgen → build → deploy → pybind 编译流水
  correctness.py / performance.py    正确性与性能模板
  ast_audit.py / runtime_guard.py    反作弊:AST 静态审计 + 运行时围栏
  schema_extractor.py                JSON schema 解析(算子参数)
  utils.py                           API key / 杂项

ascend_op_projects/CppExtension/     pybind 模板工程(各算子运行时克隆一份)
tools/                               schema 批校验 / 反作弊检查 / AST 与 runtime 测试用例
```

## 生成

两条生成路径,产物都是含六段源码字符串的 `{op}.txt`:

| 路径 | 入口 | 说明 |
|---|---|---|
| SDK | `generate_and_write.py` | OpenAI 兼容 / Google GenAI SDK 访问 `deepseek-chat`、`qwen-plus` 等 |
| Claude | `generate_with_cc_and_wiki.py` | `--method sdk`(默认,via `claude-agent-sdk` + 内置 `submit_kernel` MCP)或 `--method cli`(via subprocess 调 `claude -p`);可选 wiki 检索 + K 路并行生成 + 默认内联评测(详见下) |

prompt 策略:`add_shot`(默认,固定用 `add` 作 few-shot 示例)、`selected_shot`(按类别选示例算子)。

### `generate_with_cc_and_wiki.py` 详解

一份 SDK 调用同时完成"生成 + 内联评测",支持 K 路并行生成、wiki 检索(local / cann-ask skill 两种)、可选关 eval。

**最常用调用**

```bash
# 默认:K=1 串行生成 + 内联评测,无 wiki
python generate_with_cc_and_wiki.py --ops relu sigmoid tanh

# K=4 并行生成 + wiki(cann-ask skill,需要 MCP server,见下)
python generate_with_cc_and_wiki.py --ops <list> --gen-workers 4 --with-wiki

# 只生成不评测(后续单独跑 evaluation.py)
python generate_with_cc_and_wiki.py --ops <list> --no-evaluate

# baseline:关 skills + 关 wiki,纯 LLM 能力
python generate_with_cc_and_wiki.py --ops <list> --disable-skills

# 改走 CLI subprocess 调用(不依赖 claude-agent-sdk Python 包)
python generate_with_cc_and_wiki.py --ops <list> --method cli
```

**完整参数**

| 参数 | 默认 | 说明 |
|---|---|---|
| `--ops X Y Z` | — | 显式算子列表(优先于 `--categories`) |
| `--categories C1 C2 ...` | `['fuse']` | 按类别过滤;`all` = 全部算子 |
| `--model-name` / `--model` | `claude-code` | 输出子目录名,实验区分用 |
| `--method {sdk,cli}` | `sdk` | `sdk` = `claude_agent_sdk` 库 + 内置 `submit_kernel` MCP(结构化产物,可拿 cost / num_turns);`cli` = `subprocess.run(['claude', '-p', '--output-format', 'text', ...])` + stdout 六变量正则抽取 + `.raw.txt` 兜底 |
| `--strategy` | `add_shot` | prompt 策略,加载 `prompt_generators/ascendc_{name}.py` |
| `--runs N` | 1 | 重复次数(输出到 `run0`、`run1`...) |
| `--timeout S` | **1800**(30min) | 单算子生成超时(秒);**`--with-device` 自动 bump 到 7200**(2h)|
| `--gen-workers K` | 1 | K 路异步并行生成(`asyncio.Semaphore`);K=1 即串行;**`--with-device` 时强制 K=1**(K>1 会被警告并钳到 1) |
| `--disable-skills` | false | 透传 `--disable-slash-commands` 给 Claude CLI,禁所有 slash command |
| `--with-wiki` | false | 启用 wiki 检索(prompt 拼 wiki 前言 + `extra_allowed_tools`) |
| `--wiki-mode {local, skill}` | `skill` | `skill` = cann-ask skill + cann-wiki MCP 工具;`local` = Read/Glob/Grep 查本地 wiki dir |
| `--with-device` | false | 给 Claude 注入 `try_kernel` MCP 工具,可在生成中途真实上板 compile+correctness 检查并拿反馈(详见 §NPU 反馈循环)。仅 `--method sdk` 支持;**自动强制 `--gen-workers 1`、自动 bump `--timeout` 与 `--eval-timeout`** |
| `--device-iterations N` | 10 | 单算子 `try_kernel` 最多调用次数;超过则工具返错,提示模型立刻 `submit_kernel` 收尾 |
| `--eval-mode {local,service}` | **`service`**(默认) | 评测后端:`service` POST 到远端评测服务,不占本机 NPU;`local` 本地起 `eval_single_runner` 子进程,需本机 CANN + NPU。两种 backend 返回的 dict shape 一致,上层 try_kernel / final benchmark 流程不变 |
| `--eval-service-url` | `http://113.46.4.206:8767` | `--eval-mode service` 时的 base URL |
| `--eval-alias` | `AscendCKernelBench` | `--eval-mode service` 时的 agent 标识(group_id = `alias::op`,同 alias + 同 op 自动按 version 累加,正好对接 try_kernel 多轮迭代) |
| `--eval-device-id N` | 0 | `--eval-mode service` 时服务端用的 NPU 卡号(0-15)|
| `--no-evaluate` | false(即默认开 eval) | 跳过内联评测,只生成 |
| `--no-progress` | false(`--with-wiki` 时默认产出 progress.md) | 关闭 wiki 反馈复盘日志。开启时(默认),每个算子结束后会在 `{out_dir}/{op}.progress.md` 留一份给 wiki 维护方的反馈日志,见 §Wiki 反馈复盘日志 |
| `--eval-timeout S` | **600**(10min) | 单算子评测超时(秒;`--no-evaluate` 时无效);`--with-device` 时同样用作 `try_kernel` 单次超时,**自动 bump 到 1800**(30min);service 模式下用于 client poll 超时 |

**Pipeline**

- **生成**:`asyncio.gather` + `Semaphore(--gen-workers)`,K 路并发跑;单算子失败不影响其它。
- **评测**(默认开):单独后台线程消费队列;每写完一个 `{op}.txt` 立即调 `eval_single_runner.py` 评测,与后续生成 overlap;原子写 `result[_<cats>].json` checkpoint。
- **断点续测**:重跑同命令 —— 已有 `{op}.txt` 跳过生成,`result[op]` 已存在跳过评测。
- **产物**:`output/ascendc/{strategy}/{temp}-{top_p}/{model-name}/run{N}/` 下:
  - `{op}.txt` 生成的六段源码字符串
  - `{op}.raw.txt` 模型未走 `submit_kernel` 工具时保留原始输出(便于排查)
  - `result[_<cats>].json` 评测结果(`--no-evaluate` 时无此文件)
  - `metrics.jsonl` 每个 op 的 turns / cost / duration(逐行 append)
  - `{op}.progress.md` wiki 反馈复盘日志(`--with-wiki` 时默认产出,`--no-progress` 关;详见 §Wiki 反馈复盘日志)

**Wiki 路径准备**(仅 `--with-wiki --wiki-mode skill` 需要)

参考 `/mnt/workspace/claude_code/AscendC-Kernel-Wiki/README_use_wiki.md`,步骤:

1. **起 MCP server**:`cd /path/to/AscendC-Kernel-Wiki/mcp-server && IS_SANDBOX=1 python server.py --port 3000 --host 0.0.0.0`(首次 wiki_search 会下载约 2.4GB 模型到 `~/.cache/modelscope`,可用 `scripts/probe_models.py` 预热)。
2. **装 client skill 到本仓根**:`npx cann-wiki-skills add cann-ask` 或手动 `git clone https://github.com/qianbi1999/cann-wiki-skills /tmp/awks && cp -r /tmp/awks/skills/wiki/{cann-ask,setup-cann-wiki,session-upload} .claude/skills/`。**必须装在本仓 cwd 下** —— SDK 不会像交互式 Claude Code 那样向上 walk dir tree,只读 `$cwd/.claude/skills/`;装到 `~/.claude/` 或父目录都不生效。
3. **写 `.mcp.json` 到本仓根(同 cwd)**:同理 SDK 只读 `$cwd/.mcp.json`,不读 `~/.claude.json`。本仓已带一份示例:
   ```json
   {"mcpServers": {"cann-wiki": {"type": "http", "url": "http://localhost:3000/mcp"}}}
   ```
4. **SDK 加载约定**:`utils/claude_sdk_adapter.py` 默认 `setting_sources=['project']` + `skills='all'`,所以只要 step 2/3 落到正确目录,skill 和 MCP 都会自动注册。`--disable-skills` 会把 `setting_sources=[]`、`skills=None` 全部清空,跑纯白盒 baseline。
5. **`Skill(cann-ask)` 是唯一入口**:prompt 已硬性禁止模型直调 `mcp__cann-wiki__wiki_search` / `wiki_get_page` / `wiki_get_index` —— 这些是 skill 的底层依赖,直调会绕过 skill 的 query 规划(SCHEMA tag 锚定、sub-query 拆分、phase 切换)导致召回质量塌方。`Skill(cann-ask)` 是 **skill 名**(在 SKILL 工具列表里),不是 MCP namespace,两者完全不同。
6. **dev 容器有 HTTP proxy 时**:`NO_PROXY=localhost,127.0.0.1 python generate_with_cc_and_wiki.py --with-wiki ...`(否则 SDK 走 proxy 拿不到 MCP)。
7. 运行期看 MCP server 日志应该有 `wiki_search start / ok` 事件,证明工具真被调用。

### Wiki 反馈复盘日志(`{op}.progress.md`)

`--with-wiki` 默认产出一份 wiki 维护方反馈日志(关闭加 `--no-progress`),落到 `{out_dir}/{op}.progress.md`。模型每次 `try_kernel` 拿到反馈后必须 `Edit` 追加一条 `## try #N` entry,记录:

- **本轮做了什么** —— 思路简述
- **wiki 查询** —— 每次 `wiki_search` 调用都**全入参 dump**(`query` / `phase` / `tags` / `task_description` / `call_count` / `seen_ids` / `device_feedback` / `limit`)+ tier1/tier2 返回 id + 命中评价。不允许只记 query 偷工
- **反思 / 需求 / 证据** —— 重点写"wiki 怎么改让我下次更顺",不写算子工程

为此 `utils/claude_sdk_adapter.py` 在 `--with-wiki` 时自动把 `Write` / `Edit` 加入 `allowed_tools`,模板由 `prompts/progress_template.md` 注入到 prompt 尾部(放在末尾是为了覆盖 wiki-suffix 的"不要保存或写入任何文件"约束 —— `progress.md` 是**唯一允许写**的文件)。如果模型忘记写,bench 会兜底生成一份占位 `<!-- agent did not write retrospective -->`,审计时一眼能看出是哪个 op 失职。

文件**不影响 `submit_kernel` 的算子成绩**,但作为给 wiki 维护方做"模型实际怎么用 cann-ask"的审计入口 —— tags 是否从 SCHEMA 词表挑、query 是否退化成长串关键字、device_feedback 是否在第二轮起带上 —— 全部都能在 progress.md 里复盘。

### NPU 反馈循环(`--with-device`)

打开 `--with-device` 后(默认 off),`generate_with_cc_and_wiki.py` 给 Claude SDK 注入**第二个 MCP 工具 `try_kernel`**,模型在最终 `submit_kernel` 之前可以反复调它拿真实 NPU 反馈,把"凭知识硬猜"变成"试 → 看错 → 改 → 再试"。

**怎么工作**

- **`try_kernel(<6 字段>)` → 真实上板**:把候选 6 段源码上板跑 **compile + correctness check**(跳过 100 trial perf 以省时,典型 ~30-60s/次,复杂 op 可能更长)。
- **返回给模型的反馈**(结构化 JSON):
  - `compiled` / `correctness` / `failure_stage`(`compile_error` / `precision_error` / `runtime_error` / `timeout` / `null`)
  - `compile_info` / `correctness_info` —— 失败那档的真实错误文本(msopgen / 编译器 stderr / allclose 差异)
  - `iteration` / `max_iterations` —— 当前是第几次试
- **次数上限 = `--device-iterations`**(默认 **10**):到上限后 `try_kernel` 强制返 `is_error=True`,提示模型立刻 `submit_kernel` 收尾。
- **`submit_kernel` 有前置硬门槛**:必须先**至少调一次 `try_kernel`** 在真实 NPU 上验证;一次都没 try 就直接 submit 会被工具**拒绝**(`is_error=True`)。正确流程:try → 看反馈 → 修 → 再 try → correctness=True(或迭代到满意 / 次数耗尽)→ submit 收口。
- **`submit_kernel` 仍是最终出口**:只 `try_kernel` 不 `submit_kernel` = 本算子无产物。`submit_kernel` 后系统自动走**完整 benchmark(含 perf)** 并写 `result.json`;`metrics.jsonl` 多出 `iter_count_on_submit` 字段,记录模型实际用了几次 try。
- **Wiki 反馈循环**:每次 `try_kernel` 拿到 failure(`failure_stage` 非 null)后,若属于 AscendC 知识盲区(API 签名 / 编程范式 / 已知坑 / 工具链)而非局部 typo,prompt 要求模型再调一次 `Skill(cann-ask)`,并把失败片段附在 query 末尾:
  ```
  <本轮要问的具体问题>

  [DEVICE_FEEDBACK: <compile_info 或 correctness_info 的关键 50-200 字片段>]
  ```
  skill 会把 `device_feedback` 注入 `wiki_search`,server 端 tier2 Agent 据此优先召回能解决该类失败的 recipe。
- **`ClaudeAgentOptions.max_turns = device_iterations × 8`** 兜底,防模型陷死循环;触发 = `KernelResult.limit_hit=True`。(早先用 ×4,实测会让 `try_kernel` 跑满 max iter 后 max_turns 就到上限,挤掉最后一次 `submit_kernel`,因此 bump 到 ×8 留出收尾余量。)

**新参数**

| 参数 | 默认 | 说明 |
|---|---|---|
| `--with-device` | false | 启用本特性。仅 `--method sdk` 支持(CLI subprocess 不能注册 MCP 工具,argparse 拒绝组合) |
| `--device-iterations N` | 10 | 单算子 `try_kernel` 最多被调用次数(`N >= 1`)|

**自动钳制(开 `--with-device` 时强制生效)**

为了避免实测中踩过的几个坑(Anthropic 账号级 rate-limit、NPU 工作区竞态、过小 timeout 导致假超时),`main()` 解完 argparse 后会**自动调整三个相关参数**,并在 stdout 打 `[WARN] / [INFO]` 提示:

| 参数 | 钳制行为 |
|---|---|
| `--gen-workers` | 任何 `> 1` 的值都被**强制改为 1**(并行多 worker 会让多个 SDK session 同时叫 `try_kernel` → 撞 NPU 工作区 + 撞账号 rate limit) |
| `--timeout` | 小于 `7200` 的值会被**自动 bump 到 7200**(每 op 最坏 10 iter × ~10 min,1800 默认根本不够) |
| `--eval-timeout` | 小于 `1800` 的值会被**自动 bump 到 1800**(单次 try_kernel + 单次 final benchmark 都用,慢 op 实测 ~10 min) |

如果你显式 pass `--gen-workers 4 --timeout 1800`,会看到打印类似:
```
[WARN] --with-device 不支持 --gen-workers > 1...;已从 4 强制改为 1
[INFO] --with-device 自动把 --timeout 1800 -> 7200s
[INFO] --with-device 自动把 --eval-timeout 600 -> 1800s
```

**NPU 隔离 / 工作区竞态保护**

K 路并行生成时多个 worker / eval 消费者线程会同时想触碰共享的 `ascend_op_projects/CppExtension/` 工作区(msopgen 生成、build、deploy、pip install 同一份 `*.whl`)。模块级 **`threading.Lock _DEVICE_LOCK`** 串行化这条临界路径:

- 每次 `try_kernel`(在 async coroutine 里,经 `asyncio.to_thread` 包阻塞 subprocess)抢锁
- 后台 eval 消费者线程跑**最终 benchmark** 也抢同一个锁(`device_lock_required=True`),杜绝它和某个还在 gen 的 op 的 try_kernel 在 `dist/*.whl` 上互相覆盖
- 因为上面那条 K=1 钳制,这把锁在 `--with-device` 下其实只串行化 `try_kernel ↔ final benchmark`,但保留下来以备未来放宽 K=1 时仍然正确

**与 `--with-wiki` 组合**

正交能力(wiki 给知识,device 给反馈),但**两个都打开时是这套框架最有价值的形态**:模型先 `Skill(cann-ask)` 查一次 wiki → `try_kernel` → 失败拿到 `compile_info` / `correctness_info` → 把失败片段塞进 `[DEVICE_FEEDBACK: ...]` 再问一次 `Skill(cann-ask)` → 改 → 再 try → 直到收敛或耗尽。整轮过程在 `{op}.progress.md` 里逐 try entry 留档,既能给 wiki 维护方做闭环反馈,也能给训练侧做行为分析。

**Local vs Service 评测后端(`--eval-mode`)**

`try_kernel` 真实"上板"那一步既可以走本机 NPU,也可以走远程评测服务。**默认 `service`** —— 大多数用户不需要本机 CANN 工具链 + 卡就能跑多轮反馈。

| 维度 | `--eval-mode local` | `--eval-mode service`(默认) |
|---|---|---|
| 跑哪 | 本机起 `eval_single_runner.py` 子进程,占 `ascend_op_projects/CppExtension/` + 本机 NPU | 远端 `http://113.46.4.206:8767`,本机不占任何 NPU |
| 依赖 | CANN 工具链(`msopgen`、`atc`、`build.sh`) + torch_npu + 本机 NPU 卡 | 网络可达服务 URL;只需 `requests` 库 |
| 工作区竞态 | 多 `gen-workers` + try_kernel + 后台 benchmark 抢同一工作区 → 上面"NPU 隔离"那节说的 `_DEVICE_LOCK` 派上用场 | 完全无本机工作区,`_DEVICE_LOCK` 失效 |
| 多轮版本管理 | 自行覆盖工作区 | 服务端按 `alias::op` 自动累 `version`(v0/v1/v2/...),`/jobs` 页面可横向对比 |
| Per-iter 耗时 | fast_mode(compile+correctness)~30-65s | 总是跑完整 benchmark(含 perf 100 trial)~90-150s |
| 失败诊断 | `OP_LOG_DIR/<op>.log` 写本机 | 走 `/api/v1/jobs/<job_id>/logs/<op>`(URL 记在 result 的 `log_path` 字段) |

服务侧 `raw` 字段(`compiled` / `correctness` / `performance` / `failure_stage` / `compile_info` / `correctness_info` / `duration_sec`)和本地 `eval_single` 返回完全同 schema,所以 Claude 看到的 `try_kernel` 反馈、`metrics.jsonl` 字段、`result.json` 结构在两种 backend 下都一致。差异仅在底层延迟和资源占用。

服务侧 anti-hack 检查通不过时(`verdict=anti_hack_fail`),client 把 `violations` 列表展开写到 `correctness_info`,模型在下一轮 try_kernel 能直接看到违规细节并修正。

**用法示例**(单个算子,完全采用自动 bump 后的默认):
```bash
OP_LOG_DIR=/tmp/akb_device_oplogs \
    python generate_with_cc_and_wiki.py \
        --ops gemm_add_relu \
        --with-device --device-iterations 10 \
        --model-name gemm-add-relu-device
        # --gen-workers / --timeout / --eval-timeout 都让脚本自动钳制即可
```

10-op smoke 同理 —— 因为 K=1 强制,把 `--ops` 列表写全就行:
```bash
OP_LOG_DIR=/tmp/akb_smoke_device_oplogs \
    python generate_with_cc_and_wiki.py \
        --ops multi_query_attention scaled_dot_product_attention \
              matmul_with_transposed_b layer_norm rms_norm \
              gemm_add_relu matmul_swish_scaling gemm_max_subtract_gelu \
              mlp min_gpt_causal_attention \
        --with-device --device-iterations 10 \
        --model-name smoke-device
```

**成本 / 时间画像**(实测参考):
- 每 op 视复杂度可用 1-10 次 `try_kernel`;**probe 三例**:`relu` 1 iter / $0.74 / 一遍过 · `layer_norm` 2 iter / $1.84 / 第二次 fix 编译错 · `matmul_with_transposed_b` 5 iter / $6.78 / 多次 runtime_error 后 saturate 仍 submit 且 final 正确。
- Wall-time 比单 shot 长很多(每 try_kernel 含完整 compile + correctness ~30-90s);**`--gen-workers >= 2` 时**因为 NPU 串行,实测 1 个 op 经常等其他 op 释放锁,排队成本可能比 LLM thinking 时间还大 —— 想要更快收敛建议 `--gen-workers 1`,想要更高的 NPU 利用率配大 `--device-iterations`。
- Cost 通常 1.5-3x 于纯生成(turn 数翻倍读 NPU feedback),但 correctness 命中率有显著改善(原 single-shot 多个 op 编译都过不去,带 device 反馈后会真去读编译报错并修)。

### 批量脚本 `run_batch.sh`

`generate_with_cc_and_wiki.py` 的便捷封装,把"算子集合 + 变体 + eval 开关"打包成一行命令。

**最常用调用**

```bash
bash run_batch.sh                       # 默认: selected(40), wiki, 开 eval, K=4
bash run_batch.sh --smoke               # smoke(10), wiki, 开 eval, K=4
bash run_batch.sh selected baseline     # 40 LLM 算子, baseline, 开 eval
bash run_batch.sh --smoke baseline      # 10 smoke ops, 无 wiki(纯 LLM)
bash run_batch.sh --smoke --no-eval     # 10 ops, wiki, 只生成不评测
bash run_batch.sh 1 wiki                # fuse 第 1 批(10 个), wiki, 开 eval
bash run_batch.sh all wiki              # 全部 100 个 fuse 算子
WORKERS=8 bash run_batch.sh --smoke     # K=8 并行
MODEL=experiment-v2 bash run_batch.sh   # 自定义 model-name
```

**位置参数**

| 参数 | 取值 | 默认 |
|---|---|---|
| `<scope>` | `selected`(40,读 `selected_ops.yaml`) / `smoke`(10,读 `selected_ops_smoke.yaml`) / `<N>`(fuse 类第 N 批 `$BATCH_SIZE` 个) / `all`(全部 fuse) | `selected` |
| `<variant>` | `wiki`(`--with-wiki`)/ `baseline`(`--disable-skills`,无 wiki) | `wiki` |

**Flag**(可与位置参数自由组合)

| Flag | 说明 |
|---|---|
| `--smoke` / `--selected` | `<scope>` 的别名 |
| `--no-eval` / `--no-evaluate` | 关闭内联评测(透传 `--no-evaluate`) |
| `-h` / `--help` | 显示 usage |

**环境变量**

| Env | 默认 | 说明 |
|---|---|---|
| `WORKERS` | 4 | 透传 `--gen-workers`,K 路并行生成。**注意**:当 `run_batch.sh` 串到的命令带 `--with-device` 时(目前 `run_batch.sh` 默认变体里没有 device,但你若改装 / 透传 device flag),底层 Python 会**自动钳到 K=1**,这里的 4 失效 |
| `STRATEGY` | `add_shot` | prompt 策略 |
| `RUNS` | 1 | 重复次数 |
| `TIMEOUT` | **1800** | 单算子生成超时(秒,30 min);开 `--with-device` 时底层 Python **自动 bump 到 7200** |
| `EVAL_TIMEOUT` | **600** | 单算子评测超时(秒,10 min;`--no-eval` 时无效);开 `--with-device` 时底层 Python **自动 bump 到 1800** |
| `BATCH_SIZE` | 10 | fuse 类每批算子数 |
| `MODEL` | 自动 `claude-code-<scope>-<variant>` | 覆盖默认 model-name |

**默认 model-name**:`claude-code-<scope-tag>-<variant>`,如 `claude-code-selected-wiki`、`claude-code-fuse-1-baseline`、`claude-code-smoke-wiki`。`MODEL` 环境变量可覆盖整个名字。

脚本顶部会 `export IS_SANDBOX=1`(Claude SDK 在 root + `--dangerously-skip-permissions` 组合下需要);直接 `python generate_with_cc_and_wiki.py` 启动时 `main()` 也会 `os.environ.setdefault('IS_SANDBOX', '1')` 兜底注入。

## 评测

所有入口最终都经 `eval_single_runner.py` 子进程调用核心 `eval_single`,五档顺序执行(任一档失败即止):
**抽取代码 → 编译(msopgen→build→deploy→pybind)→ 正确性 → 性能 → 清理**。

| 入口 | 适用场景 |
|---|---|
| `evaluation.py` | 评测已有的内核 `.txt`。`--workers 1` 串行(默认,单 NPU / 调试);`--workers N` 多 NPU 并行,每 worker 独立 venv / 工作区 / NPU。支持 `--ops` 指定算子或 `--categories` 按类别 |
| `generate_with_cc_and_wiki.py`(默认) | 生成的同时内联评测(单独的 eval 消费者线程,与 K 路并行生成 overlap);只生成不评测加 `--no-evaluate` |

### 调试与日志

评测链路使用结构化日志(`[YYYY-MM-DD HH:MM:SS.mmm] [LEVEL] message`),失败定位由 `result.json` 的 `failure_stage` 字段直接告诉你卡在哪档:

| `failure_stage` | 含义 |
|---|---|
| `compile_error` | msopgen / build / deploy / pybind 任一阶段编译失败 |
| `precision_error` | 编译装载成功,但与 PyTorch 参考实现的输出不一致(atol/rtol=1e-4 不过) |
| `timeout` | `eval_single` 子进程超过 `EVAL_TIMEOUT`(默认 180s)未返回 |
| `missing` | 找不到对应的 `{op}.txt`(生成阶段没产出) |
| `None`(JSON `null`) | 正确,有完整 `performance` |

**Per-op 日志文件**:设 `OP_LOG_DIR=<dir>` 后,每个算子的评测子进程会把 stdout/stderr 写入 `<dir>/<op>.log`(一档一行,带毫秒级时间戳),不论是 `evaluation.py` 还是 `generate_with_cc_and_wiki.py` 的内联评测都会触发。不设 `OP_LOG_DIR` 时,所有日志合流到当前终端。

```bash
# 用法示例:把 smoke 的 10 个算子 log 都打到 /tmp/akb_oplogs/
OP_LOG_DIR=/tmp/akb_oplogs bash run_batch.sh --smoke

# 排查某个失败算子
cat /tmp/akb_oplogs/mlp.log | tail -50      # mlp 的最后 50 行编译/运行日志
```

## 关键配置(`config.py`)

| 项 | 默认 | 说明 |
|---|---|---|
| `num_correct_trials` / `num_perf_trials` / `num_warmup` | 5 / 100 / 3 | 正确性、性能、warmup 次数 |
| `temperature` / `top_p` | 0.0 / 1.0 | LLM 采样 |
| `ascendc_device` | 自动探测 | `acl.get_soc_name()` 探测当前 NPU SOC;可用环境变量 `ASCENDC_DEVICE` 强制指定 |
| `op_engineer_dir` | `ascend_op_projects/` | 编译工作区;环境变量 `OP_ENGINEER_DIR` 可覆盖 |
| `OP_LOG_DIR` | 不设 | 设为目录后,每个算子的评测子进程日志独立落到 `<dir>/<op>.log`(见 §评测 调试与日志) |

SDK 路径的 API key 已内置在 `utils/utils.py`,无需配环境变量;`--model` 选具体模型。

### 批量脚本之上常见 env 组合

```bash
# 内联评测想看 per-op log + wiki 模式要绕 dev 容器代理
OP_LOG_DIR=/tmp/oplogs NO_PROXY=localhost,127.0.0.1 \
    bash run_batch.sh --smoke

# 多 NPU 并行评测,日志按 op 拆开
OP_LOG_DIR=/tmp/oplogs python evaluation.py --model my-run --workers 4 --ops add relu sigmoid
```

## 扩展

- **新增 prompt 策略**:在 `prompt_generators/` 加 `ascendc_{name}.py`,继承 `BasePromptStrategy` 实现 `generate(op)`,用 `@register_prompt("ascendc", name)` 注册。
- **新增 backend**:在 `backends/` 加 `{lang}_backend.py`,实现 `Backend` 的六个方法,用 `@register_backend('{lang}')` 注册。

## Credits

本项目使用了 [KernelBench](https://github.com/ScalingIntelligence/KernelBench) 的代码,遵循 MIT License(见 `LICENSE`)。

本项目由 [MultiKernelBench](https://github.com/CharyChen0901/MultiKernelBench) 的 `claude-code-sdk-migration` 分支衍生而来,在其昇腾 NPU 评测框架基础上做了:Claude SDK + CLI 双后端、wiki 检索集成、K 路并行生成 + 内联评测 overlap、SOC 自动探测、批量脚本参数化、AST/运行时反作弊等扩展。感谢 MultiKernelBench 提供的最初框架。
