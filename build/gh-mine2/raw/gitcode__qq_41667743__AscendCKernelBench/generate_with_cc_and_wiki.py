#!/usr/bin/env python3
"""Generate AscendC kernels using the Claude Code CLI (cann-ask wiki by default).

Generation modes (all single-shot — the model must deliver via the in-process
`submit_kernel` MCP tool, no on-device compile/test):
  - baseline                 : standard prompt from PROMPT_REGISTRY, tools disabled.
  - --with-wiki              : enable AscendC Kernel Wiki retrieval. --wiki-mode picks
        skill (default) : the `cann-ask` Claude Code skill.
        local           : Read/Glob/Grep over the local AscendC-Kernel-Wiki/ directory.

Pipeline:
  - Generation: K-way parallel via asyncio.gather + Semaphore(--gen-workers).
    `--gen-workers 1` (default) is plain sequential generation; > 1 overlaps K
    in-flight SDK queries.
  - Evaluation (default ON; pass --no-evaluate to skip): as soon as a {op}.txt
    is written it is enqueued to a single background eval consumer thread that
    runs eval_single_runner.py and persists an incremental result[_<cats>].json
    atomically. NPU eval of op_i overlaps with LLM gen of op_{i+1}, saving
    roughly N × T_eval of wall-clock per batch versus running gen and eval
    as two separate phases.
"""

import asyncio
import os
import queue
import sys
import threading
import argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from generate_and_write import generate_prompt
from utils.claude_sdk_adapter import (
    EXPECTED_FIELDS,
    SUBMIT_TOOL_DIRECTIVE,
    append_metric,
    render_kernel_text,
    run_generation,
)
from utils.claude_cli_adapter import run_generation_cli
from utils.runner_common import (
    add_model_arg, add_gen_args, add_eval_args, add_gen_parallel_args,
    build_output_dir, resolve_ops, resolve_output_file,
    load_checkpoint, persist_atomic, run_eval_subprocess,
)


REPO_ROOT = os.path.dirname(os.path.abspath(__file__))

DEFAULT_WIKI_DIR = os.path.join(REPO_ROOT, 'AscendC-Kernel-Wiki', 'wiki')

# --wiki-mode skill: retrieve via the cann-ask Claude Code skill + its MCP tools.
# 注:Claude Code 的 Skill 是 prompt 注入而非隔离 subagent,skill 内部仍依赖主
# agent 的 allowed_tools 里有 MCP wiki 工具才能真正调用 wiki_search。所以这里
# 不能只留 Skill(*) 删掉 MCP,否则 skill 内部失能。强制"走 skill 不直调 MCP"
# 靠 WIKI_PREAMBLE_SKILL / CONSTRAINT_SUFFIX_WIKI_SKILL 的硬措辞约束。
WIKI_SKILL_TOOLS = [
    'Skill(cann-ask)',
    'Skill(setup-cann-wiki)',
    'mcp__cann-wiki__wiki_search',
    'mcp__cann-wiki__wiki_get_page',
    'mcp__cann-wiki__wiki_get_index',
    'mcp__cann-wiki__wiki_submit_trajectory',
]

# --wiki-mode local: Read/Glob/Grep over the local wiki directory.
def _wiki_preamble_local(wiki_dir):
    return f"""以下是本地 AscendC Kernel Wiki 知识库，你可以在生成前通过 Read、Glob、Grep 工具查阅其中的 API 文档和示例代码。

Wiki 本地路径：{wiki_dir}

Wiki 目录结构：
```
wiki/
├── SCHEMA.md        # 标签体系、页面类型定义
├── index.md         # 全局索引——查询入口
├── guide/
│   ├── concepts/    # 编程模型、内存层级、流水线同步...
│   ├── api/         # 向量计算、数据搬运、矩阵 API...
│   ├── practice/    # 向量编程、Tiling、双缓冲、融合算子编程...
│   ├── engineering/ # 自定义算子工程、框架适配...
│   └── toolchain/   # msopgen、bisheng、msprof
├── patterns/        # 逐元素、归约、矩阵乘、Tiling 等编程模式
├── operators/       # 860+ 算子，按 nn/math/transformer/cv 分类
└── sources/         # 原始资料摘要
```

Wiki 查询协议（请严格按此步骤检索知识）：

**步骤 1 — 会话定向**
1. 读取 {wiki_dir}/index.md — 获取全局索引，了解已有页面和分类结构。
2. 读取 {wiki_dir}/SCHEMA.md — 理解标签体系和页面类型。

**步骤 2 — 页面发现**
1. 根据当前算子涉及的操作类型，从 index.md 按关键词匹配候选页面。
2. 编程模式问题（逐元素、归约、矩阵乘等）→ 重点查阅 wiki/patterns/ 下的模式页。
3. 具体算子实现 → 定位 wiki/operators/ 对应分类目录。
4. API 用法（DataCopy、Reduce、Cast、Matmul 等）→ 查阅 wiki/guide/api/ 对应页面。
5. 融合算子开发 → 查阅 wiki/guide/practice/fusion-programming.md。
6. 使用 Grep 在 {wiki_dir}/**/*.md 中搜索与当前算子相关的关键词，与 index 结果合并。

**步骤 3 — 深度读取**
1. 读取 top 3~5 候选页面的完整内容。
2. 关注页面中的代码示例、API 约束、参数限制、性能注意事项。
3. 将查阅到的 API 用法、参数限制、最佳实践融入你的内核生成中。

注意：请仅使用 Read、Glob、Grep 工具查阅上述 Wiki 目录中的文件，不要修改任何文件或执行其他工具操作。
"""

WIKI_PREAMBLE_SKILL = """重要提示：
- Ascend C编程任务中，垂域知识缺失或困惑会导致失败（例如某个Ascend C API不能100%写出其签名等、编程范式和设计决策不确定、工具链使用问题、算子编译或执行报错不确定原因等），必须经 `Skill(cann-ask)` 入口查询，由 skill 负责 shape 分类 + SCHEMA tags 锚定 + query 拆分 + 批量 fetch + 答案合成。
- 至少调用一次 `Skill(cann-ask)`。即使你认为自己会写任务算子，也必须先经 skill 查一次高价值知识再写。
- **禁止直接调用底层 MCP 工具** `mcp__cann-wiki__wiki_search` / `mcp__cann-wiki__wiki_get_page` / `mcp__cann-wiki__wiki_get_index`。直调会绕过 skill 的 query 规划，导致 query 退化为关键词长串、tags 漏传、limit 不当、4 路并发 sub-query 退化为 1 路，召回质量显著下降。`mcp__cann-wiki__*` 是 skill 的底层依赖、不是给模型直调的入口。
- `Skill(cann-ask)` 是 **skill 名**（在 SKILL 工具列表里），不是 MCP namespace。两者完全不同：前者是入口、后者是底层；只能用前者。
"""

OUTPUT_FORMAT_RULES = f"""
输出格式（最终交付必须严格遵守）：
{SUBMIT_TOOL_DIRECTIVE}
"""

ASCENDC_PITFALLS = """
AscendC 内核常见坑位（必须规避，否则编译失败或运行出错）：
- aicore 函数里禁止 float 与 unsigned 整型之间直接 `static_cast`，例如不要写
  `static_cast<float>(uint32_val)` 或 `static_cast<uint32_t>(float_val)`。
  需要互转时先绕一层 int32_t，例如：
    `static_cast<float>(static_cast<int32_t>(uintVal))`。
- tiling 结构体里如果某个 `uint32_t` 字段要参与浮点运算（例如作为归一化除数），
  建议在 host 侧预先算成 `float` 并放进独立字段，kernel 里直接读 float，避免
  在 aicore 函数里做整浮互转。
- `uint32_t` 循环计数器不要直接当浮点除数或乘数，也先转成 int32_t 再转 float。
- 所有从 tiling 传进来的标量，kernel 侧声明的类型必须与 tiling 结构体里的一致，
  否则会出现 "cast between floating and unsigned integer" 之类的错误。
"""

CONSTRAINT_SUFFIX = f"""

---
重要约束（必须严格遵守）：
1. 你只能单次直接生成完整答案，不能多次调用任何工具、检索或重新查询。
2. 你不能进行上板/编译测试，只能依赖自身的 LLM 能力和上下文进行推理。
3. 请将完整生成内容直接输出到 stdout，不要保存或写入任何文件。
{OUTPUT_FORMAT_RULES}
{ASCENDC_PITFALLS}
"""

def _constraint_suffix_wiki_local(wiki_dir):
    return f"""

---
重要约束（必须严格遵守）：
1. 你可以使用 Read、Glob、Grep 工具查阅本地 AscendC Kernel Wiki（{wiki_dir}）中的参考资料，但不能调用其他任何工具。查阅完成后，必须一次性生成完整答案，不能多轮迭代修改。
2. 你不能进行上板/编译测试，只能依赖自身的 LLM 能力、上下文和 Wiki 参考信息进行推理。
3. 请将完整生成内容直接输出到 stdout，不要保存或写入任何文件。
{OUTPUT_FORMAT_RULES}
{ASCENDC_PITFALLS}
"""

CONSTRAINT_SUFFIX_WIKI_SKILL = f"""

---
重要约束（必须严格遵守）：
1. 若需 AscendC 领域参考资料，**只能经 `Skill(cann-ask)` 查询**（skill 入口，名字 `cann-ask`）。**禁止直接调** `mcp__cann-wiki__wiki_search` / `mcp__cann-wiki__wiki_get_page` / `mcp__cann-wiki__wiki_get_index` 等底层 MCP 工具 —— 这些是 skill 的内部依赖，直调视为违规、等同未查 wiki。查阅完成后，必须一次性生成完整答案，不能多轮迭代修改。
2. `Skill(cann-ask)` 是 AscendC 领域知识的主要入口，鼓励充分使用：通用领域问题（非 Ascend C 直接相关）或上下文已明确的信息可不查；每次 `try_kernel` 失败后，带上新的失败信息（`compile_info` / `correctness_info`）重新经 `Skill(cann-ask)` 查询是 wiki feedback loop 的关键环节，应主动复查。
3. 你不能进行上板/编译测试，只能依赖自身的 LLM 能力、上下文和 Wiki 参考信息进行推理。
4. 请将完整生成内容直接输出到 stdout，不要保存或写入任何文件。
{OUTPUT_FORMAT_RULES}
{ASCENDC_PITFALLS}
"""


# --with-device: on-device feedback loop.  When this preamble is present the
# model also has access to the `try_kernel` MCP tool — it can iterate against
# real NPU compile + correctness checks before final `submit_kernel`.
DEVICE_PREAMBLE = f"""**On-device feedback loop（--with-device 已开启）**

你拥有一个额外的工具 `try_kernel`，可以在最终提交前真实在 NPU 上跑 compile + correctness check 并拿到结构化反馈：
- `compiled` / `correctness`：阶段通过与否
- `failure_stage`：`compile_error` / `precision_error` / `runtime_error` / `null`
- `compile_info` / `correctness_info`：当对应阶段失败时的真实错误文本（msopgen / 编译器 stderr / allclose 差异）
- `iteration` / `max_iterations`：当前是第几次试

使用规范（必须严格遵守）：
1. 你**至多调用 `try_kernel` N 次**（N 由 server 注入到工具描述里，常见 10 次）。超过后工具会强制返错，要求立刻 submit。
2. 每次拿到反馈后，先**精准定位错误**（看 `compile_info` / `correctness_info`），只修出错那块，小步快迭，避免推倒重来。
3. `try_kernel` **不跑 perf**（只跑 compile + correctness，~45s/次），用来快速验证；perf 评测在最终 submit 后由系统自动跑。
4. **`submit_kernel` 仍然是最终交付的唯一出口**，必须调用一次。即使 `try_kernel` 已经 correctness=True，也必须再 submit 一次相同的最终版本（submit 是产物落盘的入口）。
5. **submit_kernel 有前置硬门槛**：你**必须先至少调用一次 `try_kernel`** 在真实 NPU 上验证；一次都没 try 就 submit 会被工具**直接拒绝（is_error）**。正确流程：try_kernel 看反馈 → 修 → 再 try → correctness=True（或迭代到满意 / 次数耗尽）→ submit_kernel 收口。只 try 不 submit = 本算子无产出。
6. **Wiki 反馈循环**：每次 `try_kernel` 拿到 failure（`failure_stage` 非 null）后，若失败原因属于 AscendC 知识盲区（API 签名 / 编程范式 / 已知坑 / 工具链）而非纯 typo / 局部笔误，应再调一次 `cann-ask` 并把失败片段以如下格式附在输入末尾：
   ```
   <本轮要问的具体问题>

   [DEVICE_FEEDBACK: <compile_info 或 correctness_info 的关键 50-200 字片段，不要塞整段 stack>]
   ```
   skill 会把 `device_feedback` 注入 `wiki_search`，server 端 tier2 Agent 据此优先召回能解决该类失败的 recipe。这是 wiki 持续改进的反馈来源，请认真对待。
{ASCENDC_PITFALLS}
"""


def build_prompt(language, strategy, op, wiki=False, wiki_mode='skill', device=False,
                 out_dir=None, progress_enabled=False, wiki_dir=None):
    """Assemble the full prompt: optional wiki preamble + optional device
    preamble, the base prompt from PROMPT_REGISTRY, then the matching
    constraint suffix. `wiki_mode` ('local'|'skill') picks the wiki variant;
    `wiki_dir` overrides the local wiki path (default = DEFAULT_WIKI_DIR).
    `device=True` (from --with-device) tacks on DEVICE_PREAMBLE which tells
    the model about the `try_kernel` on-device feedback loop.

    `progress_enabled=True` (defaults to `--with-wiki && !--no-progress`)
    appends prompts/progress_template.md to the prompt tail, instructing the
    model to write `{out_dir}/{op}.progress.md` as a wiki-feedback log. The
    tail position is intentional: it overrides the wiki-suffix's
    "不要保存或写入任何文件" clause for that one path.
    """
    base = generate_prompt(language, strategy, op)
    wiki_dir = wiki_dir or DEFAULT_WIKI_DIR
    parts = []
    if wiki:
        parts.append(WIKI_PREAMBLE_SKILL if wiki_mode == 'skill'
                     else _wiki_preamble_local(wiki_dir))
        parts.append("\n\n---\n\n")
    if device:
        parts.append(DEVICE_PREAMBLE)
        parts.append("\n\n---\n\n")
    parts.append(base)
    # 后缀选择:device 优先于 wiki。CONSTRAINT_SUFFIX_WIKI_* 是给"单次生成 +
    # 输出 stdout + 不上板"的老 local/skill 模式写的,和 DEVICE_PREAMBLE(多轮
    # try_kernel + submit_kernel 工具 + 真实上板)直接矛盾。device 开启时只用
    # OUTPUT_FORMAT_RULES(内含 SUBMIT_TOOL_DIRECTIVE,要求经 submit_kernel 工具
    # 提交),让 try/submit 工具流和 wiki 知识访问(顶部 preamble)不再打架。
    if device:
        parts.append(f"\n\n---\n\n{OUTPUT_FORMAT_RULES}")
    elif wiki:
        parts.append(CONSTRAINT_SUFFIX_WIKI_SKILL if wiki_mode == 'skill'
                     else _constraint_suffix_wiki_local(wiki_dir))
    else:
        parts.append(CONSTRAINT_SUFFIX)

    if progress_enabled and out_dir is not None:
        template_path = os.path.join(REPO_ROOT, 'prompts', 'progress_template.md')
        try:
            with open(template_path, 'r', encoding='utf-8') as f:
                template = f.read()
        except FileNotFoundError:
            print(f"[WARN][progress] template missing at {template_path}; "
                  f"skipping wiki-feedback injection for {op}")
        else:
            progress_path = os.path.abspath(os.path.join(out_dir, f'{op}.progress.md'))
            parts.append(template.replace('{op}', op)
                                 .replace('{progress_path}', progress_path))

    return ''.join(parts)


def _persist_result(out_dir, op, result):
    """Write `{op}.txt` (or `.raw.txt` on failure) and append metrics line.
    Shared by the sync and async entry points so behavior stays identical."""
    print(f"[INFO] {op} done in {result.duration_s:.1f}s, "
          f"turns={result.num_turns}, cost=${result.cost_usd:.4f}, "
          f"limit_hit={result.limit_hit}, has_fields={result.fields is not None}")
    append_metric(out_dir, result)

    if result.limit_hit:
        print(f"[SKIP] {op}: limit hit ({result.error or 'budget/rate'})")
        return

    if result.fields is None:
        raw_path = os.path.join(out_dir, f'{op}.raw.txt')
        with open(raw_path, 'w') as f:
            f.write(result.raw_text or '')
            if result.error:
                f.write(f"\n\n[ERROR] {result.error}\n")
        # 双路径通用措辞:SDK 路径要求模型走 submit_kernel MCP 工具;
        # CLI 路径要求 stdout 是六变量直接赋值。两边失败都落到这里。
        reason = result.error or "output did not satisfy the 6-field protocol"
        print(f"[SKIP] {op}: {reason}; raw saved to {raw_path}")
        return

    missing = [k for k in EXPECTED_FIELDS if not result.fields.get(k)]
    if missing:
        raw_path = os.path.join(out_dir, f'{op}.raw.txt')
        with open(raw_path, 'w') as f:
            f.write(repr(result.fields))
        print(f"[SKIP] {op}: submit_kernel missing/empty fields: {missing}; raw saved to {raw_path}")
        return

    out_path = os.path.join(out_dir, f'{op}.txt')
    with open(out_path, 'w') as f:
        f.write(render_kernel_text(result.fields))


async def _run_generation_by_method(method, prompt, op, **kw):
    """Dispatch to the SDK or CLI adapter. Both return the same KernelResult
    dataclass so `_persist_result` is method-agnostic. The CLI path does NOT
    accept `device_eval_callback` / `max_iters` / `enable_progress` (it's
    one-shot subprocess with no Write/Edit tool injection); those kwargs are
    stripped before forwarding."""
    if method == "cli":
        kw.pop("device_eval_callback", None)
        kw.pop("max_iters", None)
        kw.pop("enable_progress", None)
        return await run_generation_cli(prompt, op, **kw)
    return await run_generation(prompt, op, **kw)


async def agenerate_with_claude_code(prompt, out_dir, op, timeout=300,
                                     disable_skills=False, with_wiki=False,
                                     extra_allowed_tools=None, method="sdk",
                                     device_eval_callback=None, max_iters=0,
                                     enable_progress=False):
    """Async generation worker for one op. `main()` runs many of these
    concurrently via `asyncio.gather` + `asyncio.Semaphore(--gen-workers)`.

    `method` picks the backend: 'sdk' (claude_agent_sdk + in-process
    submit_kernel MCP, default) or 'cli' (subprocess `claude -p`).
    `device_eval_callback` + `max_iters` (SDK path only) enable the
    `try_kernel` MCP tool for on-device feedback during generation."""
    out_path = os.path.join(out_dir, f'{op}.txt')
    if os.path.exists(out_path):
        print(f"[INFO] Already generated at {out_path}, skip")
        return

    device_tag = f" (device max iter={max_iters})" if max_iters > 0 else ""
    print(f"[INFO] Generating {op} via Claude {method.upper()}{device_tag} "
          f"(prompt_len={len(prompt)})...")
    result = await _run_generation_by_method(
        method, prompt, op,
        timeout=timeout,
        with_wiki=with_wiki,
        disable_skills=disable_skills,
        cwd=REPO_ROOT,
        extra_allowed_tools=extra_allowed_tools,
        device_eval_callback=device_eval_callback,
        max_iters=max_iters,
        enable_progress=enable_progress,
    )
    _persist_result(out_dir, op, result)


def generate_with_claude_code(prompt, out_dir, op, timeout=300, disable_skills=False,
                              with_wiki=False, extra_allowed_tools=None, method="sdk",
                              device_eval_callback=None, max_iters=0,
                              enable_progress=False):
    """Sync entry point — wraps the async version in asyncio.run().

    `method='sdk'` (default): the model must deliver via the in-process
    `submit_kernel` MCP tool (6 fields, schema-validated).
    `method='cli'`: subprocess invokes `claude -p` and the six fields are
    extracted from stdout via regex + `ast.parse`.
    Output is rendered to `{out_dir}/{op}.txt` in the same triple-quoted
    -assignment format that `eval_single_runner.py` expects. Per-op metrics
    are appended to `{out_dir}/metrics.jsonl`.
    """
    asyncio.run(agenerate_with_claude_code(
        prompt, out_dir, op,
        timeout=timeout,
        disable_skills=disable_skills,
        with_wiki=with_wiki,
        extra_allowed_tools=extra_allowed_tools,
        method=method,
        device_eval_callback=device_eval_callback,
        max_iters=max_iters,
        enable_progress=enable_progress,
    ))


# ==========================================================================
# --with-device: on-device feedback loop. Each Claude session can call the
# `try_kernel` MCP tool to compile+correctness-check a candidate on real NPU
# and read structured feedback. We serialize NPU access across K parallel
# gen-workers AND the eval consumer thread via a module-level threading.Lock
# — the shared op-engineer workspace (ascend_op_projects/CppExtension/) can
# only host one compile/wheel-install at a time. Using threading.Lock (not
# asyncio.Lock) lets the eval consumer thread (which is NOT in an event
# loop) also participate in serialization; async callers grab it inside
# `asyncio.to_thread` so the event loop isn't blocked while waiting.
# ==========================================================================

_DEVICE_LOCK = threading.Lock()


def _run_eval_subprocess_locked(op, response_txt, eval_timeout, fast_mode):
    """Blocking helper that wraps `run_eval_subprocess` with `_DEVICE_LOCK`.
    Safe to call from both the eval consumer thread (directly) and async
    coroutines (via `asyncio.to_thread`)."""
    with _DEVICE_LOCK:
        return run_eval_subprocess(op, response_txt, eval_timeout,
                                   fast_mode=fast_mode)


# ==========================================================================
# Eval backend abstraction — local subprocess vs remote HTTP service. Both
# expose the same `evaluate(op, response_txt, eval_timeout, fast_mode)
# -> (result_dict, fatal)` so the two call sites (`_make_device_eval_callback`
# for try_kernel; `_eval_worker` for the final benchmark) are backend-agnostic.
# ==========================================================================

# try_kernel feedback 错误文本截断 cap。32000 char ≈ 8000 tokens,够装下完整
# C++ 编译错误栈 + CANN 运行时栈,Opus 1M context 轻松吃下。
_COMPILE_INFO_CAP = 32000
_CORRECTNESS_INFO_CAP = 32000


class _LocalEvalBackend:
    """Local NPU eval via `eval_single_runner.py` subprocess. When
    `device_lock_required=True` (set when --with-device is on), serialize
    all calls via `_DEVICE_LOCK` to avoid the shared
    `ascend_op_projects/CppExtension/` workspace getting stomped by
    concurrent try_kernel + final-benchmark runs."""

    def __init__(self, device_lock_required: bool = False):
        self._locked = device_lock_required

    def evaluate(self, op, response_txt, eval_timeout, fast_mode):
        if self._locked:
            return _run_eval_subprocess_locked(op, response_txt, eval_timeout, fast_mode)
        return run_eval_subprocess(op, response_txt, eval_timeout, fast_mode=fast_mode)


class _ServiceEvalBackend:
    """Remote eval via HTTP POST to the kernel evaluation service.
    `fast_mode` is accepted but ignored — the service always runs the full
    benchmark; the try_kernel callback simply ignores the perf field when
    it builds its compact feedback to the model."""

    def __init__(self, url: str, alias: str, device_id: int):
        # Import here so people not using --eval-mode service don't need
        # `requests` installed (we still ship it in requirements.txt; this is
        # defensive in case of stripped-down environments).
        from utils.eval_service_client import EvalServiceClient
        self._client = EvalServiceClient(url, alias, device_id)

    def evaluate(self, op, response_txt, eval_timeout, fast_mode):
        return self._client.evaluate(op, response_txt, eval_timeout)


def _make_device_eval_callback(op, eval_timeout, eval_backend):
    """Return an async callback the `try_kernel` MCP tool can `await`. The
    underlying eval (compile + correctness, no perf) goes through
    `eval_backend.evaluate(..., fast_mode=True)` — local backend skips
    perf; service backend always runs full benchmark but the callback only
    reads the compile/correctness fields it needs to feed Claude."""
    async def _eval(fields):
        response_txt = render_kernel_text(fields)
        # eval_backend.evaluate is blocking (subprocess.run for local;
        # requests.post/get loop for service) — offload to a thread so the
        # event loop isn't blocked while we wait.
        result, _fatal = await asyncio.to_thread(
            eval_backend.evaluate,
            op, response_txt, eval_timeout, True,   # fast_mode (advisory)
        )
        feedback = {
            "compiled": result.get("compiled"),
            "correctness": result.get("correctness"),
            "failure_stage": result.get("failure_stage"),
            "duration_sec": round(result.get("duration_sec", 0), 1),
        }
        # 错误文本:失败时附上,cap 32000 char(典型 C++ 编译错误栈 8-32KB,
        # 旧的 4000 会截掉大半;Opus 1M context 完全吃得下)。
        if not feedback["compiled"] and result.get("compile_info"):
            feedback["compile_info"] = result["compile_info"][:_COMPILE_INFO_CAP]
        if feedback["compiled"] and not feedback["correctness"] \
                and result.get("correctness_info"):
            feedback["correctness_info"] = result["correctness_info"][:_CORRECTNESS_INFO_CAP]
        # Service-only 结构化字段(本地 backend 取不到这些 key,跳过即可)。
        # 让 Agent 能根据 verdict/summary/violations/log_url 做精准决策,
        # 再把 detailed_log 喂给 cann-ask 的 device_feedback 做 wiki 检索。
        for key in ("service_verdict", "service_summary", "service_violations",
                    "log_url", "job_id", "hardware"):
            if result.get(key) is not None:
                feedback[key] = result[key]
        if result.get("detailed_log"):
            feedback["detailed_log"] = result["detailed_log"]
        print(f"[DEVICE] {op}: compiled={feedback['compiled']} "
              f"correctness={feedback['correctness']} "
              f"stage={feedback['failure_stage']} "
              f"verdict={feedback.get('service_verdict', '-')} "
              f"dur={feedback['duration_sec']}s "
              f"log_len={len(feedback.get('detailed_log', ''))}")
        return feedback
    return _eval


def wiki_extra_tools(with_wiki, wiki_mode):
    """Tools to allow on top of --with-wiki: the cann-ask skills in skill mode."""
    return WIKI_SKILL_TOOLS if (with_wiki and wiki_mode == 'skill') else None


# ==========================================================================
# Inline gen+eval overlap — drives generation in parallel and consumes each
# finished {op}.txt with a single background eval thread.
# ==========================================================================

_SENTINEL = object()


def _eval_worker(q, output_file, result, eval_timeout, eval_backend):
    """Background consumer: pull (op, kernel_path) tuples and evaluate them
    via `eval_backend.evaluate(..., fast_mode=False)` (full benchmark
    including perf).

    On a fatal error (misconfigured project_root_path, local mode only)
    the queue is drained — every subsequent op would fail identically —
    but the worker keeps reading until the sentinel so the producer's
    `q.put(_SENTINEL)` never blocks. Service-backend errors are
    transient by design (per-op only, no `fatal=True`).
    """
    drained = False
    while True:
        item = q.get()
        if item is _SENTINEL:
            return
        if drained:
            continue
        op, kernel_path = item
        if op in result:
            print(f"[EVAL] {op} already in result.json, skip")
            continue
        try:
            with open(kernel_path, 'r') as f:
                response_txt = f.read()
        except FileNotFoundError:
            print(f"[EVAL] {op}: kernel file missing, skip silently")
            continue
        print(f"[EVAL] Starting {op}")
        item_result, fatal = eval_backend.evaluate(
            op, response_txt, eval_timeout, False)   # fast_mode=False
        if fatal:
            print(f"[EVAL] FATAL on {op}: possibly incorrect 'project_root_path' "
                  "in config.py — draining remaining ops")
            drained = True
            continue
        result[op] = item_result
        persist_atomic(output_file, result)
        print(f"[EVAL] {op} done: compiled={item_result.get('compiled')} "
              f"correctness={item_result.get('correctness')}")


async def _gen_one_op(sem, language, args, op, extra_tools, out_dir, q, eval_backend):
    """One coroutine per op. The semaphore caps in-flight SDK queries to
    --gen-workers. On completion enqueue for the eval consumer if a {op}.txt
    was actually written; failures are swallowed so peers continue.
    """
    progress_enabled = args.with_wiki and not args.no_progress
    async with sem:
        try:
            prompt = build_prompt(language, args.strategy, op,
                                  wiki=args.with_wiki, wiki_mode=args.wiki_mode,
                                  device=args.with_device,
                                  out_dir=out_dir, progress_enabled=progress_enabled,
                                  wiki_dir=args.wiki_dir)
            device_cb = (_make_device_eval_callback(op, args.eval_timeout, eval_backend)
                         if args.with_device else None)
            await agenerate_with_claude_code(
                prompt, out_dir, op,
                timeout=args.timeout,
                disable_skills=args.disable_skills,
                with_wiki=args.with_wiki,
                extra_allowed_tools=extra_tools,
                method=args.method,
                device_eval_callback=device_cb,
                max_iters=args.device_iterations if args.with_device else 0,
                enable_progress=progress_enabled,
            )
        except Exception as e:
            print(f"[ERROR] Generation failed for {op}: {e}")
            return

    # Wiki feedback log fallback: agent may forget to Write `{op}.progress.md`.
    # Always materialize a file (placeholder if agent missed) so downstream
    # aggregation can rely on `find */*.progress.md` covering every op.
    if progress_enabled:
        progress_path = os.path.join(out_dir, f'{op}.progress.md')
        if not os.path.exists(progress_path):
            print(f"[WARN][progress] {op}: agent did not write progress.md, "
                  f"placing placeholder at {progress_path}")
            with open(progress_path, 'w', encoding='utf-8') as f:
                f.write("<!-- agent did not write retrospective -->\n")

    if args.no_evaluate or q is None:
        return
    kernel_path = os.path.join(out_dir, f'{op}.txt')
    if os.path.exists(kernel_path):
        q.put((op, kernel_path))


async def _drive_generation(ops, language, args, extra_tools, out_dir, q, eval_backend):
    sem = asyncio.Semaphore(args.gen_workers)
    tasks = [
        asyncio.create_task(
            _gen_one_op(sem, language, args, op, extra_tools, out_dir, q, eval_backend))
        for op in ops
    ]
    await asyncio.gather(*tasks, return_exceptions=False)


def main():
    parser = argparse.ArgumentParser(
        description="Generate AscendC kernels via Claude Code CLI; by default "
                    "evaluate each one immediately after generation (overlapped). "
                    "Pass --no-evaluate to generate only. --gen-workers K controls "
                    "K-way parallel generation (default 1 = sequential).")
    add_model_arg(parser)
    add_gen_args(parser)
    add_eval_args(parser)
    add_gen_parallel_args(parser)
    parser.add_argument(
        "--method", choices=["sdk", "cli"], default="sdk",
        help="Claude 调用后端:sdk(默认,via claude-agent-sdk 库 + 内置 "
             "submit_kernel MCP)或 cli(via subprocess 调 `claude -p` + "
             "stdout 六变量正则抽取)。")
    parser.add_argument(
        "--with-device", action="store_true",
        help="给 Claude 注入 try_kernel MCP 工具,可在生成中途真实上板 "
             "compile+correctness 检查并拿反馈;最终仍走 submit_kernel + "
             "完整 benchmark。仅 --method sdk 支持。")
    parser.add_argument(
        "--device-iterations", type=int, default=10,
        help="单算子 try_kernel 最多被调用次数(默认 10);超过则工具返错 "
             "提示模型立刻 submit_kernel 收尾。")
    parser.add_argument(
        "--eval-mode", choices=["local", "service"], default="service",
        help="评测后端:service(默认,POST 到远端评测服务,无需本机 NPU)/ "
             "local(本地起 eval_single_runner 子进程,需 CANN + NPU)")
    parser.add_argument(
        "--eval-service-url", default="http://113.46.4.206:8767",
        help="--eval-mode service 时的 base URL")
    parser.add_argument(
        "--eval-alias", default="AscendCKernelBench",
        help="--eval-mode service 时的 agent 标识(group_id = alias::op,"
             "同 alias + 同 op 自动按 version 累加,正好支撑 try_kernel 多轮)")
    parser.add_argument(
        "--eval-device-id", type=int, default=0,
        help="--eval-mode service 时服务端的 NPU device_id(0-15)")
    parser.add_argument(
        "--no-progress", action="store_true",
        help="关闭 wiki 反馈复盘(--with-wiki 模式下默认启用)。启用时,模型每次 "
             "try_kernel 后追加 entry 到 {out_dir}/{op}.progress.md,作为给 wiki "
             "维护方的诉求日志;详见 docs/wiki_feedback_loop_spec.md。")
    args = parser.parse_args()

    # Claude CLI 在 root + --dangerously-skip-permissions 组合下要求显式声明沙箱;
    # 直接 python 调本脚本时用户经常忘记 export,所以我们主动注入。已设值保留。
    os.environ.setdefault('IS_SANDBOX', '1')

    if args.gen_workers < 1:
        raise SystemExit('--gen-workers must be >= 1')
    if args.with_device and args.method != "sdk":
        raise SystemExit('--with-device 仅支持 --method sdk(CLI subprocess 不能注册 MCP 工具)')
    if args.with_device and args.device_iterations < 1:
        raise SystemExit('--device-iterations 必须 >= 1')

    # --with-device 多轮上板时强制单 worker:并行多 worker 会让多个 SDK
    # session 同时叫 try_kernel,共享 NPU 工作区 + Anthropic 账号级 rate
    # limit 都容易撞车;K=1 是最稳的默认。
    if args.with_device and args.gen_workers > 1:
        print(f"[WARN] --with-device 不支持 --gen-workers > 1(实测 K=4 易触发账号级 "
              f"rate-limit 和 NPU 工作区竞态);已从 {args.gen_workers} 强制改为 1")
        args.gen_workers = 1

    # 多轮上板每次 try_kernel 含完整 compile + correctness,慢的 op 单次就要 10+ min;
    # 默认 1800/600 在 device 模式偏紧,自动 bump 到实测够用的水位。
    if args.with_device:
        if args.timeout < 7200:
            print(f"[INFO] --with-device 自动把 --timeout {args.timeout} -> 7200s "
                  f"(每 op 最坏 10 iter × ~10 min)")
            args.timeout = 7200
        if args.eval_timeout < 1800:
            print(f"[INFO] --with-device 自动把 --eval-timeout {args.eval_timeout} -> 1800s "
                  f"(单次 try_kernel / 单次 final benchmark 都用)")
            args.eval_timeout = 1800

    language = 'ascendc'
    ops = resolve_ops(args.ops, args.categories)
    extra_tools = wiki_extra_tools(args.with_wiki, args.wiki_mode)

    # Construct the eval backend ONCE: shared by try_kernel callback (per op)
    # and the inline final-benchmark consumer thread.
    if args.eval_mode == "service":
        eval_backend = _ServiceEvalBackend(args.eval_service_url,
                                           args.eval_alias,
                                           args.eval_device_id)
    else:
        # --with-device implies _DEVICE_LOCK protection on local backend so
        # try_kernel and final-benchmark don't fight over the workspace.
        eval_backend = _LocalEvalBackend(device_lock_required=args.with_device)

    print(f"Model name      : {args.model_name}")
    print(f"Strategy        : {args.strategy}")
    print(f"Categories      : {args.categories}")
    print(f"Ops (count={len(ops)}): {ops[:5]}{'...' if len(ops) > 5 else ''}")
    print(f"Method          : {args.method}")
    print(f"Gen workers     : {args.gen_workers}")
    print(f"Disable skills  : {args.disable_skills}")
    effective_wiki_dir = args.wiki_dir or DEFAULT_WIKI_DIR
    if args.with_wiki and args.wiki_mode == 'local' and not os.path.isdir(effective_wiki_dir):
        print(f"[WARN] --wiki-mode local 指向的目录不存在: {effective_wiki_dir} "
              f"(用 --wiki-dir 指向有效目录)")
    print(f"With Wiki       : {args.with_wiki}"
          + (f" (mode={args.wiki_mode}"
             + (f", {effective_wiki_dir}" if args.wiki_mode == 'local' else '')
             + ")" if args.with_wiki else ""))
    if args.with_wiki:
        progress_state = "off" if args.no_progress else "on"
        print(f"Progress doc    : {progress_state} (-> {{out_dir}}/{{op}}.progress.md)")
    print(f"With Device     : {args.with_device}"
          + (f" (max iter={args.device_iterations})" if args.with_device else ""))
    print(f"Eval mode       : {args.eval_mode}"
          + (f" (url={args.eval_service_url}, alias={args.eval_alias}, "
             f"device_id={args.eval_device_id})" if args.eval_mode == "service" else ""))
    print(f"Evaluate        : {not args.no_evaluate} (eval timeout {args.eval_timeout}s)")

    for run in range(args.runs):
        out_dir = build_output_dir(args.strategy, args.model_name, run, language)
        os.makedirs(out_dir, exist_ok=True)

        q = None
        eval_thread = None
        output_file = None
        if not args.no_evaluate:
            output_file = resolve_output_file(out_dir, args.ops, args.categories)
            result = load_checkpoint(output_file)
            if result:
                print(f"[INFO] Resuming with {len(result)} existing entries in {output_file}")
            q = queue.Queue()
            eval_thread = threading.Thread(
                target=_eval_worker,
                args=(q, output_file, result, args.eval_timeout, eval_backend),
                daemon=False,
            )
            eval_thread.start()

        try:
            asyncio.run(_drive_generation(
                ops, language, args, extra_tools, out_dir, q, eval_backend))
        finally:
            if eval_thread is not None:
                q.put(_SENTINEL)
                print("[INFO] Generation done, waiting for outstanding evaluations...")
                eval_thread.join()
                print(f"[INFO] All evaluations done, results in {output_file}")


if __name__ == '__main__':
    main()
