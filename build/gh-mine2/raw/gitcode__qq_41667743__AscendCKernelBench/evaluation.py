#!/usr/bin/env python3
"""Evaluate generated AscendC kernels.

  --workers 1 (default) : serial — evaluate ops one at a time in-process.
  --workers N > 1       : parallel — each worker gets its own venv, workspace
        (ascend_op_projects_w{i}) and NPU slot (worker_id % npus), so workers
        don't collide on the shared pybind install / opp deploy dir.

Both paths read generated kernels from
`output/{lang}/{strategy}/{temp}-{top_p}/{model}/run{N}/{op}.txt`, evaluate via
`eval_single_runner.py`, and write an incremental `result[_<cats>].json`
checkpoint (resume by re-running the same command).

(--workers replaces the former standalone evaluation_parallel.py.)
"""

import argparse
import logging
import multiprocessing
import os
import shutil
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass

from dataset import dataset
from utils.log_setup import setup_logging
from utils.runner_common import (
    add_model_arg, build_output_dir, resolve_ops, resolve_output_file,
    load_checkpoint, persist_atomic, run_eval_subprocess,
)

setup_logging()
logger = logging.getLogger(__name__)

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
WORKER_ENVS_DIR = os.path.join(PROJECT_ROOT, '.worker_envs')
TEMPLATE_OP_DIR = os.path.join(PROJECT_ROOT, 'ascend_op_projects')
EVAL_TIMEOUT = 180  # per-op evaluation subprocess timeout (seconds);
                    # covers compile + correctness (5 trials) + perf (100 trials).
                    # 中途 timeout 时进度日志会落在卡住的循环行上方便定位。

_BANNER = '=' * 60


# ==========================================================================
# serial path  (--workers 1)
# ==========================================================================

def _classify_status(result_item: dict) -> str:
    """Short status tag for the [END] banner."""
    if result_item.get('correctness'):
        return 'ok'
    return result_item.get('failure_stage') or 'unknown'


def eval_all_serial(out_dir, ops, categories, op_log_dir=None):
    """Evaluate `ops` serially. `op_log_dir` (defaults to `$OP_LOG_DIR`) is
    forwarded to `run_eval_subprocess`, which writes a per-op log file there.
    """
    output_file = resolve_output_file(out_dir, None, categories)
    result = load_checkpoint(output_file)

    ops = list(ops)
    pending = [op for op in ops if op not in result]
    if not pending:
        logger.info(f"All {len(ops)} ops already evaluated, see {output_file}")
        return
    if result:
        logger.info(f"Resuming: {len(result)} done, {len(pending)} remaining "
                    f"(out of {len(ops)})")

    for op in pending:
        op_txt_path = os.path.join(out_dir, f'{op}.txt')
        logger.info(_BANNER)
        logger.info(f"[BEGIN] {op}")
        logger.info(_BANNER)
        try:
            with open(op_txt_path, 'r') as f:
                response_txt = f.read()
        except FileNotFoundError:
            logger.error(f"Generated kernel file not found: {op_txt_path}")
            result[op] = {
                'compiled': False, 'correctness': False, 'performance': None,
                'correctness_info': f'Generated kernel file not found: {op_txt_path}',
                'failure_stage': 'missing', 'duration_sec': 0.0,
            }
            persist_atomic(output_file, result)
            logger.info(f"[END]   {op}  status=missing  duration=0.00s")
            logger.info(_BANNER)
            continue

        result_item, fatal = run_eval_subprocess(
            op, response_txt, EVAL_TIMEOUT, op_log_dir=op_log_dir,
        )
        result[op] = result_item
        persist_atomic(output_file, result)
        status = _classify_status(result_item)
        duration = result_item.get('duration_sec', 0.0)
        logger.info(f"[END]   {op}  status={status}  duration={duration:.2f}s")
        logger.info(_BANNER)
        logger.info(f"result: {result_item}")
        if fatal:
            logger.error("Fatal config error — aborting remaining ops")
            break

    logger.info(f"Evaluated, written into {output_file}")


# ==========================================================================
# parallel path  (--workers N > 1)
# ==========================================================================

@dataclass
class WorkerSpec:
    worker_id: int
    device_id: int
    op_engineer_dir: str   # ascend_op_projects_w{i}
    python_bin: str        # .worker_envs/w{i}/bin/python
    venv_bin_dir: str      # .worker_envs/w{i}/bin (prepended to PATH)


_WORKER_SPEC: WorkerSpec | None = None


def detect_num_npus() -> int:
    """Best-effort detection of available Ascend NPUs. Falls back to 1."""
    try:
        davinci = [f for f in os.listdir('/dev')
                   if f.startswith('davinci') and f[7:].isdigit()]
        if davinci:
            return len(davinci)
    except OSError:
        pass
    return 1


def ensure_worker_envs(workers: int, num_npus: int) -> list[WorkerSpec]:
    """Idempotently set up per-worker venv + workspace. Returns specs."""
    os.makedirs(WORKER_ENVS_DIR, exist_ok=True)
    specs = []
    for i in range(workers):
        venv_dir = os.path.join(WORKER_ENVS_DIR, f'w{i}')
        venv_bin = os.path.join(venv_dir, 'bin')
        python_bin = os.path.join(venv_bin, 'python')
        workspace = os.path.join(PROJECT_ROOT, f'ascend_op_projects_w{i}')
        cpp_ext = os.path.join(workspace, 'CppExtension')

        if not os.path.exists(python_bin):
            logger.info(f'[setup] creating venv {venv_dir} ...')
            subprocess.run(
                [sys.executable, '-m', 'venv', '--system-site-packages', venv_dir],
                check=True,
            )

        if not os.path.exists(cpp_ext):
            src = os.path.join(TEMPLATE_OP_DIR, 'CppExtension')
            if not os.path.exists(src):
                raise RuntimeError(
                    f'CppExtension template not found at {src}; '
                    f'run the serial pipeline once to populate it.'
                )
            logger.info(f'[setup] cloning CppExtension -> {cpp_ext} ...')
            os.makedirs(workspace, exist_ok=True)
            # Skip build artifacts; stale wheels from prior Python versions
            # (e.g. cp313) would break `pip install *.whl` on the worker's
            # cp311 venv. Each worker rebuilds these on first op.
            shutil.copytree(
                src, cpp_ext,
                ignore=shutil.ignore_patterns('dist', 'build', '*.egg-info'),
            )

        specs.append(WorkerSpec(
            worker_id=i,
            device_id=i % num_npus,
            op_engineer_dir=workspace,
            python_bin=python_bin,
            venv_bin_dir=venv_bin,
        ))
    return specs


def _init_worker(id_queue) -> None:
    """ProcessPoolExecutor initializer: each pool process claims one WorkerSpec."""
    global _WORKER_SPEC
    _WORKER_SPEC = id_queue.get()


def _eval_one_op(op: str, out_dir: str) -> tuple[str, dict, bool]:
    """Pool task. Reads the generated kernel txt, evaluates it in this worker's
    isolated env. Returns (op, result_item, fatal)."""
    assert _WORKER_SPEC is not None, 'worker initializer did not run'
    spec = _WORKER_SPEC
    op_txt_path = os.path.join(out_dir, f'{op}.txt')
    try:
        with open(op_txt_path, 'r') as f:
            response_txt = f.read()
    except FileNotFoundError:
        return op, {
            'compiled': False, 'correctness': False, 'performance': None,
            'correctness_info': f'Generated kernel file not found: {op_txt_path}',
        }, False

    env = os.environ.copy()
    env['ASCEND_DEVICE_ID'] = str(spec.device_id)
    env['OP_ENGINEER_DIR'] = spec.op_engineer_dir
    # Put venv's bin first on PATH so build_and_run.sh's `python3`/`pip3`
    # resolve to the worker's venv, not the global interpreter.
    env['PATH'] = f"{spec.venv_bin_dir}:{env.get('PATH', '')}"
    # Pin the dynamic linker to *this* worker's deployed libopapi.so from process
    # start. Setting LD_LIBRARY_PATH inside the pipeline (after deploy) is too
    # late for ld.so, which caches the search path at process start — the result
    # is that the eval subprocess can dlopen a stale libopapi.so inherited from
    # another worker's or the serial workspace's path, producing
    #   `aclnn<Op>Custom ... not in libopapi.so`
    # even though the worker just deployed its own. ASCEND_CUSTOM_OPP_PATH gets
    # `pop`-ed by the pipeline before build (it perturbs build) and re-set after
    # deploy; pre-setting it here is harmless because of that pop.
    worker_customize = os.path.join(spec.op_engineer_dir, 'opp', 'vendors', 'customize')
    worker_lib = os.path.join(worker_customize, 'op_api', 'lib') + os.sep
    env['ASCEND_CUSTOM_OPP_PATH'] = worker_customize
    env['LD_LIBRARY_PATH'] = f"{worker_lib}:{env.get('LD_LIBRARY_PATH', '')}"
    result_item, fatal = run_eval_subprocess(
        op, response_txt, EVAL_TIMEOUT,
        python_bin=spec.python_bin, env=env, cwd=PROJECT_ROOT,
    )
    return op, result_item, fatal


def eval_all_parallel(out_dir, ops, categories, workers: int, num_npus: int):
    ops = list(ops)
    output_file = resolve_output_file(out_dir, None, categories)
    result = load_checkpoint(output_file)

    pending = [op for op in ops if op not in result]
    if not pending:
        logger.info(f'All {len(ops)} ops already evaluated, see {output_file}')
        return
    if result:
        logger.info(f'Resuming: {len(result)} done, {len(pending)} remaining '
                    f'(out of {len(ops)})')

    specs = ensure_worker_envs(workers, num_npus)
    logger.info(f'Workers: {workers}, NPUs: {num_npus}')
    for s in specs:
        logger.info(f'  w{s.worker_id} -> npu:{s.device_id}, '
                    f'workspace={os.path.basename(s.op_engineer_dir)}')

    ctx = multiprocessing.get_context('spawn')
    manager = ctx.Manager()
    id_queue = manager.Queue()
    for spec in specs:
        id_queue.put(spec)

    fatal_seen = False
    with ProcessPoolExecutor(
        max_workers=workers,
        mp_context=ctx,
        initializer=_init_worker,
        initargs=(id_queue,),
    ) as pool:
        futures = {pool.submit(_eval_one_op, op, out_dir): op for op in pending}
        for fut in as_completed(futures):
            op = futures[fut]
            try:
                op_done, result_item, fatal = fut.result()
            except Exception as e:
                logger.error(f'op {op} task raised: {e}')
                result[op] = {
                    'compiled': False, 'correctness': False, 'performance': None,
                    'correctness_info': f'Task crashed: {e}',
                    'failure_stage': 'runner_crash', 'duration_sec': 0.0,
                }
                persist_atomic(output_file, result)
                continue
            result[op_done] = result_item
            persist_atomic(output_file, result)
            logger.info(f'{op_done} -> {result_item}')
            if fatal:
                logger.error('fatal error encountered, aborting remaining tasks')
                fatal_seen = True
                for f in futures:
                    if not f.running() and not f.done():
                        f.cancel()
                break

    logger.info(f'Evaluated{"" if not fatal_seen else " (aborted)"}, '
                f'written into {output_file}')


# ==========================================================================

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description='Evaluate generated AscendC kernels.')
    add_model_arg(parser, default='deepseek-chat')
    parser.add_argument('--strategy', type=str, default='add_shot')
    parser.add_argument('--categories', nargs='+', default=['activation'],
                        help="Dataset categories to evaluate ('all' = every op)")
    parser.add_argument('--ops', nargs='+', default=None,
                        help='Explicit operator list; overrides --categories. '
                             'Only the listed ops are evaluated — everything '
                             'else in their category is skipped silently.')
    parser.add_argument('--runs', type=int, default=1, help='Number of runs')
    parser.add_argument('--workers', type=int, default=1,
                        help='Parallel evaluation worker processes (default 1 = serial); '
                             '>1 gives each worker its own venv/workspace/NPU')
    parser.add_argument('--npus', type=int, default=None,
                        help='NPUs to use when --workers > 1 (default: auto-detect /dev/davinci*)')
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.workers < 1:
        raise SystemExit('--workers must be >= 1')

    language = 'ascendc'
    ops = resolve_ops(args.ops, args.categories)

    logger.info(f'Model    : {args.model_name}')
    logger.info(f'Strategy : {args.strategy}')
    if args.ops:
        logger.info(f'Ops      : {args.ops}  ({len(ops)} ops, explicit --ops)')
    else:
        logger.info(f'Categories: {args.categories}  ({len(ops)} ops)')
    logger.info(f'Runs     : {args.runs}')
    logger.info(f'Workers  : {args.workers}')

    num_npus = None
    if args.workers > 1:
        num_npus = args.npus if args.npus else detect_num_npus()
        logger.info(f'NPUs     : {num_npus}')

    op_log_dir = os.environ.get('OP_LOG_DIR')
    if op_log_dir:
        logger.info(f'Per-op logs → {op_log_dir}')

    for run in range(args.runs):
        out_dir = build_output_dir(args.strategy, args.model_name, run, language)
        if args.workers == 1:
            eval_all_serial(out_dir, ops, args.categories, op_log_dir=op_log_dir)
        else:
            eval_all_parallel(out_dir, ops, args.categories, args.workers, num_npus)


if __name__ == '__main__':
    main()
