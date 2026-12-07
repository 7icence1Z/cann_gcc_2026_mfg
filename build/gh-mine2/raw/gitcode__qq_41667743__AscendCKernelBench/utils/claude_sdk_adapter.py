"""Adapter for invoking Claude Code via the claude-agent-sdk-python.

Replaces the previous `subprocess.run(['claude', '-p', ...])` pattern in
the generation scripts. Key differences:

* Output is delivered through an in-process MCP tool `submit_kernel` with a
  strict 6-field schema, eliminating the brittle regex extraction of
  `project_json_src` ... `model_src` from stdout.
* Per-task cost / num_turns / duration / limit signals are surfaced as
  structured fields on `KernelResult`.
* Rate-limit / budget events are detected from `RateLimitEvent`,
  `AssistantMessage.error == 'rate_limit'`, and `ResultMessage.subtype`,
  not via stdout heuristics.
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Awaitable, Callable

from claude_agent_sdk import (
    AssistantMessage,
    CLIConnectionError,
    CLIJSONDecodeError,
    CLINotFoundError,
    ClaudeAgentOptions,
    ProcessError,
    RateLimitEvent,
    ResultMessage,
    TextBlock,
    create_sdk_mcp_server,
    query,
    tool,
)


EXPECTED_FIELDS = (
    "project_json_src",
    "host_tiling_src",
    "host_operator_src",
    "kernel_src",
    "python_bind_src",
    "model_src",
)


SUBMIT_TOOL_QUALIFIED = "mcp__kernel__submit_kernel"
TRY_TOOL_QUALIFIED = "mcp__kernel__try_kernel"


SUBMIT_TOOL_DIRECTIVE = (
    "你必须且只能通过 `submit_kernel` 工具一次性提交完整结果，"
    "工具的 6 个字段（project_json_src、host_tiling_src、host_operator_src、"
    "kernel_src、python_bind_src、model_src）必须全部填齐。"
    "禁止在工具调用之外输出任何代码片段或解释。"
    "禁止多次调用 `submit_kernel`，只允许一次最终提交。"
)


@dataclass
class KernelResult:
    op: str
    fields: dict[str, str] | None = None
    cost_usd: float = 0.0
    num_turns: int = 0
    duration_s: float = 0.0
    limit_hit: bool = False
    error: str | None = None
    raw_text: str = ""
    # Number of on-device try_kernel iterations the model used before
    # submitting. 0 when --with-device is off or the model went straight
    # to submit_kernel without trying.
    iter_count_on_submit: int = 0


_LIMIT_SUBTYPES = {
    "error_max_budget_usd",
    "error_max_turns",
    "error_rate_limit",
}


def _is_limit_signal(msg: Any) -> bool:
    if isinstance(msg, RateLimitEvent):
        # SDK emits these as routine quota-status updates with status='allowed';
        # only 'rejected' on the primary status means the request was blocked.
        # overage_status='rejected' just means the account has overage billing
        # disabled — it is NOT a limit hit when primary status is 'allowed'.
        return msg.rate_limit_info.status == "rejected"
    if isinstance(msg, AssistantMessage) and msg.error == "rate_limit":
        return True
    if isinstance(msg, ResultMessage) and msg.subtype in _LIMIT_SUBTYPES:
        return True
    return False


def _make_kernel_server(
    capture: dict[str, Any],
    device_eval_callback: Callable[[dict[str, str]], Awaitable[dict[str, Any]]] | None = None,
    max_iters: int = 0,
):
    """Build an SDK MCP server with `submit_kernel` (always) and optionally
    `try_kernel` (when --with-device is enabled).

    `submit_kernel` writes the final 6 fields into `capture['fields']` —
    that's the only way a result gets persisted.

    `try_kernel` (only when `device_eval_callback` is provided and
    `max_iters > 0`) lets the model compile + correctness-check a candidate
    on real NPU during generation. Each call increments a closure-scoped
    `iter_count`; past `max_iters` the tool returns an is_error response
    telling the model to submit its best version via `submit_kernel`.

    A fresh server per `run_generation` call keeps concurrent generations
    isolated (no module-level shared state — `iter_count` is per-op)."""
    schema = {name: str for name in EXPECTED_FIELDS}
    iter_count = 0

    device_active = device_eval_callback is not None and max_iters > 0

    @tool(
        "submit_kernel",
        "Submit the 6 AscendC source files for this operator. Call exactly "
        "once with all 6 fields filled in." + (
            " NOTE: in --with-device mode you must call try_kernel at least "
            "once before this is accepted." if device_active else ""),
        schema,
    )
    async def submit_kernel(args: dict[str, Any]) -> dict[str, Any]:
        # device 模式硬门槛:一次 try_kernel 都没调过就 submit → 拒绝。
        # 只挡 iter_count==0;try 过(哪怕全失败)即放行,留"尽力 N 轮交最佳"的余地。
        if device_active and iter_count == 0:
            return {
                "content": [{"type": "text", "text": (
                    "提交被拒绝:--with-device 模式下,你必须先调用至少一次 "
                    "`try_kernel` 在真实 NPU 上验证 compile + correctness 再 submit。"
                    "请先 try_kernel,根据反馈确认 correctness=True(或已尽力迭代)"
                    "后再来 submit_kernel。"
                )}],
                "is_error": True,
            }
        capture["fields"] = {k: args[k] for k in EXPECTED_FIELDS}
        capture["iter_count_on_submit"] = iter_count
        return {"content": [{"type": "text", "text": "ok"}]}

    tools = [submit_kernel]

    if device_active:
        @tool(
            "try_kernel",
            (
                f"Compile + correctness-check this candidate kernel on real NPU. "
                f"Returns structured feedback. Core fields:\n"
                f"- compiled, correctness (bool), failure_stage, duration_sec\n"
                f"- compile_info / correctness_info: 编译 / 精度错误文本 "
                f"(≤32000 char,失败时附上)\n"
                f"Service-backend extras (--eval-mode service 时存在):\n"
                f"- service_verdict: passed | accuracy_fail | compile_fail | "
                f"runtime_fail | timeout_fail | anti_hack_fail | eval_aborted\n"
                f"- service_summary: 一句话原因\n"
                f"- service_violations: 反作弊规则违规列表 (anti_hack_fail 时非空)\n"
                f"- detailed_log: 失败时自动拉取的子进程合并日志 (stdout+stderr,含 "
                f"msopgen / build.sh / pybind / CANN 运行时错栈) —— **优先看这个定位根因**,"
                f"并喂给 cann-ask 的 device_feedback 做精准 wiki 检索\n"
                f"- log_url, job_id: 远端日志地址 + 任务 id (可贴给人调试)\n"
                f"Up to {max_iters} calls allowed per op; iterate against the "
                f"feedback to fix errors before final submission. Does NOT run "
                f"the perf benchmark (~45s per call instead of ~150s). After "
                f"you're satisfied — or when this tool refuses further calls — "
                f"submit your final version via `submit_kernel`."
            ),
            schema,
        )
        async def try_kernel(args: dict[str, Any]) -> dict[str, Any]:
            nonlocal iter_count
            iter_count += 1
            if iter_count > max_iters:
                return {
                    "content": [{"type": "text", "text": (
                        f"Iteration limit ({max_iters}) reached. "
                        f"Submit your best version via submit_kernel now."
                    )}],
                    "is_error": True,
                }
            fields = {k: args[k] for k in EXPECTED_FIELDS}
            feedback = await device_eval_callback(fields)
            payload = {
                "iteration": iter_count,
                "max_iterations": max_iters,
                **feedback,
            }
            return {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}]}

        tools.append(try_kernel)

    return create_sdk_mcp_server(
        name="kernel",
        version="1.0.0",
        tools=tools,
    )


async def run_generation(
    prompt: str,
    op: str,
    *,
    timeout: float,
    with_wiki: bool = False,
    disable_skills: bool = False,
    cwd: str | None = None,
    extra_allowed_tools: list[str] | None = None,
    device_eval_callback: Callable[[dict[str, str]], Awaitable[dict[str, Any]]] | None = None,
    max_iters: int = 0,
    enable_progress: bool = False,
) -> KernelResult:
    """Run one Claude Code generation via the SDK.

    Returns a `KernelResult` whose `fields` is None when the model failed
    to submit via the `submit_kernel` tool (timeout, error, or limit hit).

    `extra_allowed_tools` is appended verbatim to the allowed_tools list, so
    callers can opt into skills (e.g. ``Skill(cann-ask)``) or other built-in
    tools without forking the adapter.

    When `device_eval_callback` is provided and `max_iters > 0`, the MCP
    server also exposes a `try_kernel` tool — the model may call it up to
    `max_iters` times to get real-NPU compile + correctness feedback
    during generation. `ClaudeAgentOptions.max_turns` is set to
    `max_iters * 12` as a safety cap. Each try_kernel iteration burns
    ~3-4 turns (model rewrites the 6-field kernel + reads feedback) plus
    extra wiki / Read turns for hard ops, so a saturating run needs
    headroom to still emit a final submit_kernel afterward — `* 12`
    leaves that room (earlier `* 4` then `* 8` were tight on wiki-heavy ops).
    """
    capture: dict[str, Any] = {}
    server = _make_kernel_server(
        capture,
        device_eval_callback=device_eval_callback,
        max_iters=max_iters,
    )

    if with_wiki:
        allowed_tools = ["Read", "Glob", "Grep", SUBMIT_TOOL_QUALIFIED]
    else:
        allowed_tools = [SUBMIT_TOOL_QUALIFIED]
    if device_eval_callback is not None and max_iters > 0:
        allowed_tools.append(TRY_TOOL_QUALIFIED)
    if enable_progress:
        # Wiki feedback log requires Write (initial file) and Edit (per-try
        # append). See docs/wiki_feedback_loop_spec.md §C2.
        allowed_tools.extend(["Write", "Edit"])
    if extra_allowed_tools:
        allowed_tools = allowed_tools + list(extra_allowed_tools)

    # setting_sources=['project'] 让 SDK 从 $cwd/.claude/ 发现 skill 注册;
    # skills='all' 加载所有发现到的 skill。Interactive Claude Code 会自动向上
    # walk dir tree,SDK 不会——所以 skill 必须装在 cwd 下的 .claude/skills/。
    # disable_skills=True 时强制空白 sandbox(不加载任何 skill / settings)。
    options = ClaudeAgentOptions(
        cwd=cwd,
        allowed_tools=allowed_tools,
        mcp_servers={"kernel": server},
        permission_mode="bypassPermissions",
        setting_sources=[] if disable_skills else ['project'],
        skills=None if disable_skills else 'all',
        max_turns=max_iters * 12 if max_iters > 0 else None,
        # 捕获 CLI 子进程 stderr → 不注册回调时 SDK 让 stderr 飘走,出错只能看到
        # "Check stderr output for details" 占位符 (subprocess_cli.py:677)。
        stderr=lambda line: print(f"[CLI] {line}", file=sys.stderr, flush=True),
    )

    result = KernelResult(op=op)
    text_chunks: list[str] = []
    start = time.time()

    async def _drive() -> None:
        async for msg in query(prompt=prompt, options=options):
            if _is_limit_signal(msg):
                result.limit_hit = True
            if isinstance(msg, AssistantMessage):
                for blk in msg.content:
                    if isinstance(blk, TextBlock):
                        text_chunks.append(blk.text)
            elif isinstance(msg, ResultMessage):
                result.num_turns = msg.num_turns
                result.cost_usd = msg.total_cost_usd or 0.0
                result.duration_s = msg.duration_ms / 1000.0
                if msg.is_error and msg.errors:
                    result.error = "; ".join(msg.errors)

    try:
        await asyncio.wait_for(_drive(), timeout=timeout)
    except asyncio.TimeoutError:
        result.error = f"timeout after {timeout}s"
    except CLINotFoundError as e:
        result.error = f"CLINotFoundError: {e}"
    except (CLIConnectionError, CLIJSONDecodeError, ProcessError) as e:
        result.error = f"{type(e).__name__}: {e}"
    except Exception as e:  # noqa: BLE001 - surfaced via result.error for log
        result.error = f"{type(e).__name__}: {e}"

    if result.duration_s == 0.0:
        result.duration_s = time.time() - start

    result.raw_text = "".join(text_chunks)
    if "fields" in capture:
        result.fields = capture["fields"]
    result.iter_count_on_submit = capture.get("iter_count_on_submit", 0)
    return result


def render_kernel_text(fields: dict[str, str]) -> str:
    """Render the 6 fields as a Python source file with triple-quoted string
    assignments, matching the format `eval_single_runner.py` expects when
    it `exec()`s the file."""
    parts: list[str] = []
    for name in EXPECTED_FIELDS:
        body = fields[name]
        if "'''" not in body:
            quote = "'''"
        elif '"""' not in body:
            quote = '"""'
        else:
            body = body.replace("'''", "\\'\\'\\'")
            quote = "'''"
        parts.append(f"{name} = {quote}{body}{quote}\n\n")
    return "".join(parts).rstrip() + "\n"


def append_metric(out_dir: str | Path, result: KernelResult) -> None:
    """Append one JSON line to `{out_dir}/metrics.jsonl` for this op."""
    payload = {
        "op": result.op,
        "cost_usd": round(result.cost_usd, 6),
        "num_turns": result.num_turns,
        "duration_s": round(result.duration_s, 2),
        "limit_hit": result.limit_hit,
        "error": result.error,
        "fields_present": result.fields is not None,
        "iter_count_on_submit": result.iter_count_on_submit,
    }
    path = Path(out_dir) / "metrics.jsonl"
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(payload, ensure_ascii=False) + "\n")
