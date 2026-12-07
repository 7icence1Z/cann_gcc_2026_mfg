"""Shared orchestration helpers for the generate*/evaluation* entry points.

Before this module, every entry point copy-pasted the same argparse blocks,
output-dir construction, operator resolution, checkpoint load/persist and the
`eval_single_runner.py` subprocess call. They all live here now so the entry
points only contain what is genuinely unique to them.
"""

import contextlib
import json
import logging
import os
import subprocess
import tempfile
import time

from config import temperature, top_p
from dataset import dataset


logger = logging.getLogger(__name__)

LANGUAGE = 'ascendc'

# eval_single_runner.py exit codes used for fault classification (see its
# top-level try/except). Anything else → 'runner_crash'.
EXIT_FATAL_CONFIG = 100   # FileNotFoundError — project_root_path misconfigured


# --------------------------------------------------------------------------
# paths / operator resolution
# --------------------------------------------------------------------------

def build_output_dir(strategy, model_name, run, language=LANGUAGE):
    """`output/{language}/{strategy}/{temperature}-{top_p}/{model_name}/run{run}`.

    `model_name` may be a `provider/model` string — only the part after the
    last `/` is used as the directory name.
    """
    name = model_name.split('/', 1)[1] if '/' in model_name else model_name
    return f'output/{language}/{strategy}/{temperature}-{top_p}/{name}/run{run}'


def resolve_ops(ops, categories):
    """Explicit `--ops` wins; otherwise filter `dataset` by `--categories`
    (`['all']` selects every operator). Raises SystemExit on an empty result.
    """
    if ops:
        return list(ops)
    if categories == ['all']:
        return list(dataset.keys())
    cats = set(categories)
    selected = [op for op, meta in dataset.items() if meta.get('category') in cats]
    if not selected:
        raise SystemExit(f'[ERROR] No ops found for categories={categories}')
    return selected


def resolve_output_file(out_dir, ops, categories):
    """Result JSON path: `result.json` when `--ops` is given or categories is
    `['all']`; otherwise `result_<cat1>_<cat2>...json`.
    """
    if ops or categories == ['all']:
        return os.path.join(out_dir, 'result.json')
    return os.path.join(out_dir, f'result_{"_".join(categories)}.json')


# --------------------------------------------------------------------------
# checkpoint load / atomic persist
# --------------------------------------------------------------------------

def load_checkpoint(output_file):
    """Load an existing result JSON as the resume checkpoint, or `{}`."""
    if not os.path.exists(output_file):
        return {}
    try:
        with open(output_file, 'r') as f:
            return json.load(f)
    except Exception as e:
        logger.warning(f'Failed to load existing {output_file} ({e}), starting fresh')
        return {}


def persist_atomic(output_file, result):
    """Atomically write `result` to `output_file` (tempfile + os.replace), so a
    Ctrl-C mid-write never leaves a corrupt checkpoint.
    """
    os.makedirs(os.path.dirname(output_file) or '.', exist_ok=True)
    tmp = output_file + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(result, f, indent=2)
    os.replace(tmp, output_file)


# --------------------------------------------------------------------------
# single-op evaluation subprocess
# --------------------------------------------------------------------------

def run_eval_subprocess(op, response_txt, eval_timeout=180, python_bin='python3',
                        env=None, cwd=None, op_log_dir=None, fast_mode=False):
    """Run `eval_single_runner.py` on `response_txt` and classify the outcome.

    When `op_log_dir` is set (or `$OP_LOG_DIR` is in the env), the subprocess
    stdout AND stderr are redirected to `<op_log_dir>/<op>.log`. The merged
    log contains Python logger output (already timestamped by the subprocess's
    own setup_logging()), Python stack traces, and any C++-side stderr
    (torch_npu warnings, CANN runtime errors) — everything written to fd 1/2.
    Without `op_log_dir` (standalone CLI use), subprocess streams to the
    parent's stdout/stderr unchanged.

    Returns `(result_dict, fatal)`. `fatal=True` aborts the whole run — set
    when the runner exits with EXIT_FATAL_CONFIG, meaning
    `config.project_root_path` is misconfigured and retrying further ops is
    pointless.

    `result_dict` always carries `failure_stage` (None on success) and
    `duration_sec`. When `op_log_dir` is set, it also carries `log_path`
    (relative to op_log_dir's parent — the job dir).
    """
    log_dir = op_log_dir if op_log_dir is not None else os.environ.get('OP_LOG_DIR')
    log_file = None
    log_rel_path = None
    if log_dir:
        os.makedirs(log_dir, exist_ok=True)
        log_file = os.path.join(log_dir, f'{op}.log')
        # `log_path` is reported relative to op_log_dir's parent so the web
        # layer (which sets OP_LOG_DIR=<job_dir>/op_logs) gets a clean
        # `op_logs/<op>.log` it can serve via /download/<job_id>/<rel>.
        log_rel_path = os.path.join(os.path.basename(log_dir.rstrip(os.sep)), f'{op}.log')

    started = time.monotonic()

    @contextlib.contextmanager
    def _output_streams():
        if log_file:
            with open(log_file, 'a') as lf:
                yield {'stdout': lf, 'stderr': subprocess.STDOUT}
        else:
            yield {}   # inherit parent's stdout/stderr

    with tempfile.NamedTemporaryFile(mode='w+', delete=True) as tf_in, \
            tempfile.NamedTemporaryFile(mode='r', delete=True) as tf_out, \
            _output_streams() as streams:
        tf_in.write(response_txt)
        tf_in.flush()

        def _synth(failure_stage, info, compiled=True):
            d = {
                'compiled': compiled, 'correctness': False, 'performance': None,
                'correctness_info': info, 'failure_stage': failure_stage,
                'duration_sec': round(time.monotonic() - started, 3),
            }
            if log_rel_path:
                d['log_path'] = log_rel_path
            return d

        argv = [python_bin, 'eval_single_runner.py', tf_in.name, op, tf_out.name]
        if fast_mode:
            argv.append('--fast')   # skip perf benchmark — used by try_kernel
        try:
            subprocess.run(
                argv,
                check=True, text=True, timeout=eval_timeout,
                env=env, cwd=cwd, **streams,
            )
        except subprocess.CalledProcessError as e:
            if e.returncode == EXIT_FATAL_CONFIG:
                return _synth('fatal_config',
                              'FileNotFoundError — check project_root_path',
                              compiled=False), True
            if e.returncode == -11:
                return _synth('segfault', 'Segmentation fault'), False
            return _synth('runner_crash',
                          f'eval_single_runner.py exited rc={e.returncode}'), False
        except subprocess.TimeoutExpired:
            return _synth('timeout', f'Timed out after {eval_timeout}s'), False

        # Success path: read result + augment with run-level fields.
        result = json.load(tf_out)
        result['duration_sec'] = round(time.monotonic() - started, 3)
        result.setdefault('failure_stage', None)  # eval_single may have set it
        if log_rel_path:
            result['log_path'] = log_rel_path
        return result, False


# --------------------------------------------------------------------------
# argparse builders (shared across entry points)
# --------------------------------------------------------------------------

def add_model_arg(parser, default='claude-code'):
    """`--model-name` (with `--model` as a backward-compatible alias)."""
    parser.add_argument('--model-name', '--model', dest='model_name', default=default,
                        help='Output directory model name (--model is an alias)')


def add_gen_args(parser):
    """Generation flags shared by all Claude-CLI generation entry points."""
    parser.add_argument('--strategy', default='add_shot')
    parser.add_argument('--categories', nargs='+', default=['fuse'],
                        help='Dataset categories to generate (default: fuse)')
    parser.add_argument('--ops', nargs='+', default=None,
                        help='Explicit operator list, overrides --categories')
    parser.add_argument('--runs', type=int, default=1)
    parser.add_argument('--timeout', type=int, default=1800,
                        help='Generation timeout per operator in seconds '
                             '(default 1800 = 30min;--with-device 时会自动 bump 到 7200)')
    parser.add_argument('--disable-skills', action='store_true',
                        help='Pass --disable-slash-commands to the claude CLI')
    parser.add_argument('--with-wiki', action='store_true',
                        help='Enable AscendC Kernel Wiki retrieval during generation')
    parser.add_argument('--wiki-mode', choices=['local', 'skill'], default='skill',
                        help="Wiki retrieval mode for --with-wiki: 'skill' (default) = the "
                             "cann-ask Claude Code skill; 'local' = Read/Glob/Grep over the "
                             "local wiki dir")
    parser.add_argument('--wiki-dir', default=None,
                        help="Local wiki directory for --wiki-mode local. Default = "
                             "<repo>/AscendC-Kernel-Wiki/wiki. Ignored when --wiki-mode skill.")


def add_eval_args(parser):
    """Extra flags for the gen+eval entry point."""
    parser.add_argument('--eval-timeout', type=int, default=600,
                        help='Evaluation timeout per operator in seconds '
                             '(default 600 = 10min;--with-device 时同时用作 try_kernel '
                             '单次子进程超时,会自动 bump 到 1800)')
    parser.add_argument('--no-evaluate', action='store_true',
                        help='Generate only, do not evaluate')


def add_gen_parallel_args(parser):
    """K-way parallel generation knob."""
    parser.add_argument('--gen-workers', type=int,
                        default=int(os.environ.get('GEN_WORKERS', '1')),
                        help='Concurrent Claude CLI generations '
                             '(default 1 = sequential, or $GEN_WORKERS)')


def add_parallel_eval_args(parser):
    """Parallel-evaluation knobs (default --workers 1 keeps the serial path)."""
    parser.add_argument('--workers', type=int, default=1,
                        help='Parallel evaluation worker processes (default 1 = serial); '
                             '>1 gives each worker its own venv/workspace/NPU')
    parser.add_argument('--npus', type=int, default=None,
                        help='NPUs to use when --workers > 1 (default: auto-detect /dev/davinci*)')
