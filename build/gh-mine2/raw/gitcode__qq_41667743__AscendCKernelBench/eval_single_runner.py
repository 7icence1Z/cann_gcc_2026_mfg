# eval_single_runner.py
"""Subprocess entry: evaluate one operator's generated kernel.

Stdout/stderr are typically redirected by the caller (run_eval_subprocess) to
a per-op log file; `setup_logging()` here writes through Python's logging to
that same fd, so each line is timestamped consistently with the parent process.

Exit codes (consumed by `utils/runner_common.py`):
  0       — success (result.json written to argv[3])
  100     — FileNotFoundError (project_root_path misconfigured; caller aborts run)
  -11     — SIGSEGV (set by the kernel itself, not us)
  other   — generic crash (runner_crash)
"""
import logging
import sys
import json

from utils.log_setup import setup_logging

setup_logging()
logger = logging.getLogger(__name__)


def _main() -> None:
    response_txt_path = sys.argv[1]
    op = sys.argv[2]
    result_path = sys.argv[3]
    # Optional 4th arg: '--fast' skips the perf benchmark (used by the
    # try_kernel MCP tool for iterative on-device feedback during gen).
    fast = len(sys.argv) >= 5 and sys.argv[4] == '--fast'

    with open(response_txt_path, 'r') as f:
        response_txt = f.read()

    # Import here so a setup-time crash in evaluation_utils (e.g. importing
    # backends) gets logged with our format, not as a bare traceback.
    from utils.evaluation_utils import eval_single, eval_single_fast

    eval_fn = eval_single_fast if fast else eval_single
    result = eval_fn(response_txt, op, 'ascendc')

    with open(result_path, 'w') as f:
        json.dump(result, f)


if __name__ == '__main__':
    try:
        _main()
    except FileNotFoundError:
        logger.exception('FileNotFoundError — likely a misconfigured project_root_path')
        sys.exit(100)
    except Exception:
        logger.exception('eval_single_runner crashed')
        sys.exit(1)
