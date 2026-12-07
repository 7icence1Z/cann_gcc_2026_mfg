"""Adapter for invoking Claude Code via the `claude` CLI binary (subprocess).

Mirrors the public surface of `utils.claude_sdk_adapter`:

* `run_generation_cli(...)` returns the same `KernelResult` dataclass, so the
  caller (`generate_with_cc_and_wiki.py`) can dispatch on `--method` and
  `_persist_result` / metrics writing stays untouched.
* Output protocol here is the historical one — Claude prints six top-level
  Python `<var> = '''...'''` assignments to stdout, which we extract via
  regex + `ast.parse` (no `exec`). When extraction fails we leave
  `fields=None` and stash stdout in `raw_text`, so the shared persistence
  path saves a `{op}.raw.txt` exactly like the SDK rate-limit/empty branch.

Key tradeoffs vs the SDK path:
* No structured `cost_usd` / `num_turns` — CLI doesn't surface them; we
  fill `duration_s` from wall-clock and leave the others at 0.
* Rate-limit detection is heuristic (output length + known marker strings),
  matching the historical implementation.
"""

from __future__ import annotations

import asyncio
import ast
import os
import re
import shutil
import time

# Reuse the SDK adapter's KernelResult dataclass and EXPECTED_FIELDS tuple so
# both methods produce shape-identical results (the SDK adapter is the source
# of truth for the kernel-result contract).
from utils.claude_sdk_adapter import EXPECTED_FIELDS, KernelResult


_RATE_LIMIT_MARKERS = (
    "You've hit your limit",
    "Please log in",
    "Rate limit exceeded",
)

# Match the historical baseline tool blocklist verbatim — keeps `--method cli`
# behaviorally aligned with the pre-SDK era.
_BASELINE_DISALLOWED = (
    "Read Glob Grep Write Edit Bash Task WebFetch WebSearch NotebookEdit"
)

_VAR_ASSIGN_RE = re.compile(
    r'^(' + '|'.join(EXPECTED_FIELDS) + r')\s*=',
    re.MULTILINE,
)

_FENCE_RE = re.compile(
    r'^```(?:python|py|cpp|c\+\+)?\s*\n(.*)\n```\s*$',
    re.DOTALL,
)


def _strip_to_assignments(raw: str) -> str | None:
    """Strip any leading prose/markdown fence and trim to the first
    `project_json_src`-style assignment. Returns None if all six expected
    variable names are not assigned, signalling a rate-limit / error output.
    """
    if not raw:
        return None
    text = raw.strip()

    m = _FENCE_RE.match(text)
    if m:
        text = m.group(1).strip()

    first = _VAR_ASSIGN_RE.search(text)
    if first is None:
        return None
    text = text[first.start():]

    present = {m.group(1) for m in _VAR_ASSIGN_RE.finditer(text)}
    if not set(EXPECTED_FIELDS).issubset(present):
        return None

    return text.rstrip() + '\n'


def _parse_fields(cleaned: str) -> dict[str, str] | None:
    """Pull the six string literal values out of the cleaned text via
    `ast.parse` (no `exec`). Returns None if any field's value isn't a
    plain string constant.
    """
    try:
        module = ast.parse(cleaned)
    except SyntaxError:
        return None

    fields: dict[str, str] = {}
    for node in module.body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        if not isinstance(target, ast.Name) or target.id not in EXPECTED_FIELDS:
            continue
        # Accept only string literal RHS — defends against eval-of-arbitrary-code.
        if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            fields[target.id] = node.value.value

    if not set(EXPECTED_FIELDS).issubset(fields.keys()):
        return None
    return {k: fields[k] for k in EXPECTED_FIELDS}


def _build_cli_argv(
    with_wiki: bool,
    disable_skills: bool,
    extra_allowed_tools: list[str] | None,
) -> list[str]:
    claude_bin = shutil.which("claude") or "/usr/bin/claude"
    cmd = [claude_bin, "-p", "--output-format", "text"]

    if with_wiki:
        allowed = ["Read", "Glob", "Grep"]
        if extra_allowed_tools:
            allowed.extend(extra_allowed_tools)
        cmd += ["--allowed-tools", " ".join(allowed)]
    else:
        # baseline: hard-block tool use the same way the historical script did
        cmd += ["--disallowed-tools", _BASELINE_DISALLOWED]
    if disable_skills:
        cmd.append("--disable-slash-commands")
    return cmd


async def run_generation_cli(
    prompt: str,
    op: str,
    *,
    timeout: float,
    with_wiki: bool = False,
    disable_skills: bool = False,
    cwd: str | None = None,
    extra_allowed_tools: list[str] | None = None,
) -> KernelResult:
    """Run one Claude Code generation via `subprocess.run(['claude', '-p', ...])`.

    Returns a `KernelResult` whose `fields` is None when stdout failed to
    parse into the six expected assignments (timeout, rate-limit, or model
    deviated from the output protocol). The caller's `_persist_result`
    handles the None case by writing `{op}.raw.txt`.
    """
    result = KernelResult(op=op)
    argv = _build_cli_argv(with_wiki, disable_skills, extra_allowed_tools)

    start = time.monotonic()
    proc = None
    try:
        proc = await asyncio.create_subprocess_exec(
            *argv,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=cwd,
            env=os.environ.copy(),
        )
        stdout_b, stderr_b = await asyncio.wait_for(
            proc.communicate(prompt.encode("utf-8")),
            timeout=timeout,
        )
    except asyncio.TimeoutError:
        if proc is not None:
            proc.kill()
            try:
                await proc.wait()
            except Exception:
                pass
        result.error = f"timeout after {timeout}s"
        result.duration_s = time.monotonic() - start
        return result
    except FileNotFoundError as e:
        result.error = f"claude CLI not found: {e}"
        result.duration_s = time.monotonic() - start
        return result
    except Exception as e:  # noqa: BLE001 - surfaced via result.error for log
        result.error = f"{type(e).__name__}: {e}"
        result.duration_s = time.monotonic() - start
        return result

    result.duration_s = time.monotonic() - start
    stdout = stdout_b.decode("utf-8", errors="replace")
    stderr = stderr_b.decode("utf-8", errors="replace")
    result.raw_text = stdout

    if proc.returncode != 0 and not stdout.strip():
        # Exit non-zero with empty stdout → treat as plain CLI failure.
        result.error = f"claude exit={proc.returncode}: {stderr[:500]}"
        return result

    trimmed = stdout.strip()
    if len(trimmed) < 200 or any(m in trimmed for m in _RATE_LIMIT_MARKERS):
        result.limit_hit = True
        result.error = "rate-limit or empty CLI output"
        return result

    cleaned = _strip_to_assignments(stdout)
    if cleaned is None:
        result.error = "could not locate all six required variables in stdout"
        return result

    fields = _parse_fields(cleaned)
    if fields is None:
        result.error = "ast.parse failed to extract six string-literal fields"
        return result

    result.fields = fields
    return result
