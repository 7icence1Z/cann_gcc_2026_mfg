"""HTTP client for the remote AscendC kernel evaluation service.

The service hosts a 3-step REST API at e.g. ``http://113.46.4.206:8766`` and
returns results in the same dict shape that the local ``run_eval_subprocess``
produces — so callers can swap eval backends without touching their result
parsing.

Protocol (see ``GET /api/v1/help`` on the service for the full doc):

  1. ``POST /api/v1/submit`` multipart with ``files=@<op>.txt``, ``alias=<id>``,
     ``device_id=<0-15>`` → ``HTTP 202`` and ``{job_id, ...}``.
  2. ``GET /api/v1/jobs/<job_id>`` poll until ``status in {done, failed}``.
  3. ``GET /api/v1/jobs/<job_id>/result`` → ``{result: {ops: [{verdict, raw}]}}``
     where ``raw`` is the same dict the local ``eval_single`` returns.

Submitting the same ``alias::op`` repeatedly is the supported pattern for the
``--with-device`` iter loop — server auto-bumps a ``version`` counter and keeps
per-version logs reachable at ``/api/v1/jobs/<job_id>/logs/<op>``.
"""

from __future__ import annotations

import io
import logging
import time
from typing import Any

import requests


logger = logging.getLogger(__name__)


_DEFAULT_POLL_INTERVAL_S = 5.0
_HTTP_TIMEOUT_S = 30.0            # per HTTP request (not the whole evaluate)
_SUBMIT_RETRIES = 3
_SUBMIT_BACKOFF_S = (2.0, 5.0, 10.0)


class EvalServiceError(Exception):
    """Raised when the remote eval service rejects a submission outright
    (e.g. malformed op name, payload too large) — the caller's gen loop
    can synthesize a 'runner_crash' result and move on."""


class EvalServiceClient:
    """Thin wrapper over the 3-step submit/poll/result protocol.

    The public :meth:`evaluate` matches the signature & return shape of
    :func:`utils.runner_common.run_eval_subprocess` so the two backends are
    drop-in interchangeable. ``fast_mode`` is accepted for API parity but
    ignored — the service always runs the full benchmark (compile +
    correctness + perf); callers that only need a subset (e.g. the
    ``try_kernel`` MCP tool) just read the fields they care about.
    """

    def __init__(self, base_url: str, alias: str, device_id: int = 0):
        if not base_url:
            raise ValueError("base_url is required")
        if not alias:
            raise ValueError("alias is required")
        self.base_url = base_url.rstrip('/')
        self.alias = alias
        self.device_id = int(device_id)

    # ---- protocol primitives -------------------------------------------------

    def submit(self, op: str, kernel_text: str) -> str:
        """Submit one ``.txt`` to ``/api/v1/submit`` and return the ``job_id``.
        Retries 2-3 times on 429/5xx with exponential backoff before raising
        :class:`EvalServiceError`."""
        url = f"{self.base_url}/api/v1/submit"
        files = {'files': (f'{op}.txt', io.BytesIO(kernel_text.encode('utf-8')), 'text/plain')}
        data = {'alias': self.alias, 'device_id': str(self.device_id)}

        last_err: str | None = None
        for attempt in range(_SUBMIT_RETRIES):
            try:
                r = requests.post(url, files=files, data=data, timeout=_HTTP_TIMEOUT_S)
                if r.status_code in (200, 202):
                    body = r.json()
                    job_id = body.get('job_id')
                    if not job_id:
                        raise EvalServiceError(f"submit ok but no job_id in {body!r}")
                    return job_id
                if r.status_code == 400:
                    # 4xx is permanent (bad input);不重试。
                    raise EvalServiceError(f"submit 400: {r.text[:500]}")
                if r.status_code in (429, 500, 502, 503, 504):
                    last_err = f"submit {r.status_code}: {r.text[:300]}"
                    time.sleep(_SUBMIT_BACKOFF_S[attempt])
                    continue
                # Any other status: treat as transient once, then bail.
                raise EvalServiceError(f"submit {r.status_code}: {r.text[:500]}")
            except requests.RequestException as e:
                last_err = f"submit request error: {type(e).__name__}: {e}"
                if attempt + 1 < _SUBMIT_RETRIES:
                    time.sleep(_SUBMIT_BACKOFF_S[attempt])
                    continue
                raise EvalServiceError(last_err) from e
        raise EvalServiceError(last_err or "submit failed after retries")

    def poll_status(self, job_id: str) -> dict:
        url = f"{self.base_url}/api/v1/jobs/{job_id}"
        r = requests.get(url, timeout=_HTTP_TIMEOUT_S)
        r.raise_for_status()
        return r.json()

    def fetch_result(self, job_id: str) -> dict:
        url = f"{self.base_url}/api/v1/jobs/{job_id}/result"
        r = requests.get(url, timeout=_HTTP_TIMEOUT_S)
        r.raise_for_status()
        return r.json()

    def fetch_log(self, job_id: str, op: str) -> str:
        """GET /api/v1/jobs/<job_id>/logs/<op> → text/plain 合并日志
        (msopgen / build.sh / Deploy / pybind 各阶段 + CANN 运行时错栈)。
        诊断辅助:失败返回空串,不抛 —— 别因为日志拉不到就阻塞 try_kernel 反馈。"""
        url = f"{self.base_url}/api/v1/jobs/{job_id}/logs/{op}"
        try:
            r = requests.get(url, timeout=_HTTP_TIMEOUT_S)
            if r.status_code == 200:
                return r.text
            logger.warning(f"fetch_log {job_id}/{op}: HTTP {r.status_code}")
        except requests.RequestException as e:
            logger.warning(f"fetch_log {job_id}/{op}: {type(e).__name__}: {e}")
        return ""

    def wait_result(self, job_id: str, timeout_s: float,
                    poll_interval_s: float = _DEFAULT_POLL_INTERVAL_S) -> dict:
        """Poll until ``status in {done, failed}`` or wall-clock exceeds
        ``timeout_s``. On success returns the ``result.ops[0]`` payload of
        ``GET /jobs/<id>/result``;on timeout returns a synthesized
        ``{verdict: 'timeout_fail', raw: {failure_stage: 'timeout', ...}}``."""
        deadline = time.monotonic() + timeout_s
        last_phase = None
        while True:
            try:
                st = self.poll_status(job_id)
            except requests.RequestException as e:
                logger.warning(f"poll_status transient error {type(e).__name__}: {e}")
                if time.monotonic() >= deadline:
                    return _synth_timeout(job_id, timeout_s, f"poll error: {e}")
                time.sleep(poll_interval_s)
                continue

            phase = st.get('phase')
            if phase != last_phase:
                logger.info(f"[service] job {job_id}: phase={phase}")
                last_phase = phase

            if st.get('status') in ('done', 'failed'):
                try:
                    body = self.fetch_result(job_id)
                except requests.RequestException as e:
                    return _synth_runner_crash(job_id, f"fetch_result error: {e}")
                ops = (body.get('result') or {}).get('ops') or []
                if not ops:
                    return _synth_runner_crash(job_id,
                        f"service returned empty result.ops for status={st.get('status')}")
                return ops[0]

            if time.monotonic() >= deadline:
                return _synth_timeout(job_id, timeout_s,
                    f"poll exceeded {timeout_s}s in phase={phase}")
            time.sleep(poll_interval_s)

    # ---- the run_eval_subprocess-shaped facade -------------------------------

    def evaluate(self, op: str, response_txt: str, eval_timeout: float,
                 fast_mode: bool = False) -> tuple[dict, bool]:
        """Submit + wait + translate. Returns ``(result_dict, fatal)`` in the
        exact shape ``utils.runner_common.run_eval_subprocess`` returns —
        callers (the ``try_kernel`` MCP callback and the inline eval
        consumer thread) need no special-casing.

        ``fast_mode`` is accepted but ignored;the service always runs the
        full benchmark. ``fatal=False`` always — service failures are
        per-op transient, not "abort the whole run" config errors.
        """
        started = time.monotonic()
        try:
            job_id = self.submit(op, response_txt)
        except EvalServiceError as e:
            logger.error(f"[service] {op}: submit failed: {e}")
            srv = _synth_runner_crash(msg=f"submit failed: {e}",
                                      duration_sec=time.monotonic() - started)
            return _translate(srv, duration_sec=time.monotonic() - started,
                              base_url=self.base_url), False

        logger.info(f"[service] {op}: submitted job {job_id}, polling…")
        srv = self.wait_result(job_id, timeout_s=eval_timeout)
        # 失败时自动拉 Step 4 详细日志(stdout+stderr 合并),供 try_kernel
        # 反馈给 Agent 做根因分析;passed 不拉(节省 context + 带宽)。
        if srv.get('verdict') and srv['verdict'] != 'passed':
            srv['detailed_log'] = self.fetch_log(job_id, op)
        srv['job_id'] = job_id
        translated = _translate(srv, duration_sec=time.monotonic() - started,
                                base_url=self.base_url)
        return translated, False


# ---- service → local schema translation -----------------------------------

# verdict → failure_stage when service didn't fill raw.failure_stage explicitly.
_VERDICT_TO_STAGE = {
    'passed': None,
    'accuracy_fail': 'precision_error',
    'compile_fail': 'compile_error',
    'runtime_fail': 'runtime_error',
    'timeout_fail': 'timeout',
    'anti_hack_fail': 'anti_hack_fail',
    'eval_aborted': 'runner_crash',
}


def _translate(srv_op_entry: dict, duration_sec: float,
               base_url: str = "") -> dict:
    """Translate the service's ``result.ops[0]`` entry into a dict matching
    ``run_eval_subprocess`` return. The service already returns ``raw`` in
    the same field names — we just merge structured extras so the try_kernel
    callback can pass them through to the Agent verbatim (verdict / summary /
    violations / detailed_log / log_url / job_id)."""
    raw = dict(srv_op_entry.get('raw') or {})
    verdict      = srv_op_entry.get('verdict')
    summary      = srv_op_entry.get('summary')
    violations   = srv_op_entry.get('violations') or []
    log_url      = srv_op_entry.get('log_url')
    job_id       = srv_op_entry.get('job_id')
    detailed_log = srv_op_entry.get('detailed_log') or ""

    # Backfill failure_stage from verdict if service left it null on a fail.
    if raw.get('failure_stage') is None and verdict and verdict != 'passed':
        raw['failure_stage'] = _VERDICT_TO_STAGE.get(verdict, 'runner_crash')

    # anti_hack_fail: surface violations text as correctness_info so the
    # try_kernel feedback to Claude shows what rules it broke. (Keep the
    # structured `service_violations` list too — see below.)
    if verdict == 'anti_hack_fail' and violations:
        raw.setdefault('correctness_info',
            "anti-hack violations:\n" +
            "\n".join(f"- {v}" if isinstance(v, str) else repr(v) for v in violations))

    raw.setdefault('compiled', bool(raw.get('compiled')))
    raw.setdefault('correctness', bool(raw.get('correctness')))
    raw.setdefault('performance', raw.get('performance'))
    raw.setdefault('duration_sec', float(raw.get('duration_sec') or duration_sec or 0.0))
    raw.setdefault('failure_stage', None)

    # Service-only structured fields — Agent-facing callback picks them up by
    # name. Absent on local backend (callback skips via `if key in result`).
    if verdict is not None:
        raw['service_verdict'] = verdict
    if summary:
        raw['service_summary'] = summary
    if violations:
        raw['service_violations'] = list(violations)
    if log_url:
        # 拼成完整 URL,Agent / 人都能直接点开。
        raw['log_url'] = (f"{base_url.rstrip('/')}{log_url}"
                          if log_url.startswith('/') else log_url)
        raw.setdefault('log_path', raw['log_url'])
    if detailed_log:
        raw['detailed_log'] = detailed_log
    if job_id:
        raw['job_id'] = job_id
    return raw


def _synth_timeout(job_id: str, timeout_s: float, msg: str) -> dict:
    return {
        'verdict': 'timeout_fail',
        'raw': {
            'compiled': False,
            'correctness': False,
            'performance': None,
            'failure_stage': 'timeout',
            'correctness_info': f"client-side timeout after {timeout_s}s: {msg} (job={job_id})",
            'duration_sec': float(timeout_s),
        },
    }


def _synth_runner_crash(msg: str, duration_sec: float = 0.0) -> dict:
    """Used both for service-side crashes (wrong job state, empty result.ops)
    and for client-side issues. Same shape so :func:`_translate` works on it."""
    return {
        'verdict': 'eval_aborted',
        'raw': {
            'compiled': False,
            'correctness': False,
            'performance': None,
            'failure_stage': 'runner_crash',
            'correctness_info': msg,
            'duration_sec': float(duration_sec),
        },
    }
