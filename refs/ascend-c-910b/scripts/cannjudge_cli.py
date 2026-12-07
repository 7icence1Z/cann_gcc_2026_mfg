#!/usr/bin/env python3
"""CANNJudge CLI tool for 2026 Manufacturing Operator Contest (gcc_2026_mfg).

Provides:
- `board`: Real-time 15-problem leaderboard, personal rank/score gap analysis,
  per-testcase latency bottleneck breakdown, snapshot diffing, and Markdown export.
- `submit`: One-click submission of local `op_host/` + `op_kernel/` source files
  and live polling of compilation & testcase evaluation results.
- `status`: Query or poll an existing submission ID.
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import gzip
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

DEFAULT_BASE_URL = "https://cannjudge.cn"
DEFAULT_CONTEST_ID = "6aed4926a5348dcef5dd8d0c"
DEFAULT_CONTEST_SLUG = "gcc_2026_mfg"


def find_repo_root(start: Path | None = None) -> Path:
    """Walk upward from start (or cwd / script dir) to locate the workspace root with `.env` or `.git`."""
    seeds: list[Path] = []
    if start is not None:
        seeds.append(start.resolve())
    else:
        with contextlib.suppress(OSError):
            seeds.append(Path.cwd().resolve())
        seeds.append(Path(__file__).resolve().parent)

    for marker in (".env", ".git", "pyproject.toml"):
        for seed in seeds:
            cur = seed if seed.is_dir() else seed.parent
            for candidate in (cur, *cur.parents):
                if (candidate / marker).exists():
                    return candidate

    return seeds[0] if seeds else Path(__file__).resolve().parent


def resolve_cache_dir(repo_root: Path) -> Path:
    """Prefer existing workspace `scripts/.cannjudge_cache` to preserve historical snapshots."""
    legacy_scripts_dir = repo_root / "scripts"
    if legacy_scripts_dir.is_dir():
        return legacy_scripts_dir / ".cannjudge_cache"
    return Path(__file__).resolve().parent / ".cannjudge_cache"


SKILL_DIR = Path(__file__).resolve().parent.parent
SKILL_ENV_PATH = SKILL_DIR / ".env"
REPO_ROOT = find_repo_root()
DEFAULT_ENV_PATH = SKILL_ENV_PATH if SKILL_ENV_PATH.is_file() else REPO_ROOT / ".env"
CACHE_DIR = resolve_cache_dir(REPO_ROOT)
SNAPSHOT_PATH = CACHE_DIR / "board_latest.json"

ALLOWED_SOURCE_EXTENSIONS = frozenset({
    ".cpp",
    ".cc",
    ".cxx",
    ".c",
    ".h",
    ".hpp",
    ".hh",
    ".inl",
    ".inc",
})
IN_PROGRESS_STATUSES = frozenset({
    "",
    "pending",
    "queued",
    "queue",
    "waiting",
    "compiling",
    "building",
    "running",
    "judging",
    "testing",
    "evaluating",
    "init",
    "created",
    "submitted",
})
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
HEX24_RE = re.compile(r"^[0-9a-fA-F]{24}$")
USER_CREATED_FILENAME_RE = re.compile(r"^(?=.{1,128}$)[\w][\w.-]*\.(?:h|cpp)$")
MAX_USER_CREATED_FILES = 20


class CannJudgeError(RuntimeError):
    """Domain error with user-facing message and optional HTTP status."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(slots=True, frozen=True)
class UserIdentity:
    user_id: str | None = None
    numeric_id: int | None = None
    nickname: str | None = None

    def has_identity(self) -> bool:
        return bool(self.user_id or self.nickname or self.numeric_id is not None)


@dataclass(slots=True, frozen=True)
class ProblemBoardSummary:
    problem_oid: str
    problem_id: int
    name: str
    canonical_name: str
    title: str
    difficulty: int
    total_passed: int
    my_rank: int | None
    my_score: float | None
    my_status: str | None
    my_time_sum: float | None
    tbest_sum: float | None
    top1_score: float | None
    top1_user: str | None
    top1_time_sum: float | None
    top10_score: float | None
    top20_score: float | None
    gap_to_top1: float | None
    gap_to_top10: float | None
    testcases: list[dict[str, Any]]
    rows: list[dict[str, Any]]
    my_row: dict[str, Any] | None
    top2_score: float | None = None
    top3_score: float | None = None
    top3_time_sum: float | None = None
    gap_to_top3: float | None = None
    ranking_testcase_count: int = 0
    total_testcase_count: int = 0


def configure_console() -> None:
    """Ensure UTF-8 output on Windows consoles."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            with contextlib.suppress(Exception):
                stream.reconfigure(encoding="utf-8", errors="replace")


def normalize_auth_token(raw: str | None) -> str | None:
    """Strip quotes, whitespace, and optional `cannjudge_auth=` prefix."""
    if not raw:
        return None
    token = raw.strip().strip('"').strip("'").strip()
    if not token:
        return None
    if "cannjudge_auth=" in token:
        after = token.split("cannjudge_auth=", 1)[1]
        token = after.split(";", 1)[0].strip().strip('"').strip("'")
    elif ";" in token:
        token = token.split(";", 1)[0].strip()
    if not token or token == "your_cannjudge_auth_jwt_here":
        return None
    return token


def parse_env_file(env_path: Path) -> dict[str, str]:
    """Parse a `.env` file into key-value pairs without mutating `os.environ`."""
    if not env_path.is_file():
        return {}
    values: dict[str, str] = {}
    text = env_path.read_text(encoding="utf-8", errors="replace")
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and ((val[0] == val[-1] == '"') or (val[0] == val[-1] == "'")):
            val = val[1:-1]
        if key:
            values[key] = val
    return values


def resolve_default_env_paths(
    skill_dir: Path | None = None,
    repo_root: Path | None = None,
) -> list[Path]:
    """Return ordered default `.env` search paths: skill-local `.env` first, then workspace root `.env`."""
    candidates = [
        (skill_dir or SKILL_DIR) / ".env",
        (repo_root or REPO_ROOT) / ".env",
    ]
    unique: list[Path] = []
    seen: set[Path] = set()
    for path in candidates:
        resolved = path.resolve()
        if resolved not in seen:
            seen.add(resolved)
            unique.append(path)
    return unique


def load_runtime_config(
    env_path: Path | None = None,
    contest_id_override: str | None = None,
    *,
    fallback_env_paths: list[Path] | None = None,
) -> dict[str, str]:
    """Load configuration from process environment with `.env` fallback.

    Priority: `os.environ` > explicit `env_path` (or `skill/.env`) > fallback `.env` files.
    """
    paths = [env_path, *(fallback_env_paths or [])] if env_path is not None else resolve_default_env_paths()
    file_env: dict[str, str] = {}
    for candidate in reversed(paths):
        file_env.update(parse_env_file(candidate))

    def get_val(name: str, default: str = "") -> str:
        env_val = os.environ.get(name)
        if env_val is not None and env_val.strip():
            return env_val.strip()
        return file_env.get(name, default).strip()

    auth_token = normalize_auth_token(get_val("CANNJUDGE_AUTH")) or ""
    contest_id = contest_id_override or get_val("CANNJUDGE_CONTEST_ID") or DEFAULT_CONTEST_ID
    base_url = get_val("CANNJUDGE_BASE_URL") or DEFAULT_BASE_URL
    return {
        "auth_token": auth_token,
        "user_id": get_val("CANNJUDGE_USER_ID"),
        "nickname": get_val("CANNJUDGE_NICKNAME"),
        "contest_id": contest_id,
        "base_url": base_url.rstrip("/"),
    }


def decode_jwt_payload(token: str) -> dict[str, Any]:
    """Decode the JSON payload of a 3-part JWT or 2-part `<payload>.<sig>` token."""
    parts = token.split(".")
    if len(parts) < 2:
        return {}
    candidates = [parts[0]] if len(parts) == 2 else [parts[1], parts[0]]
    for segment in candidates:
        payload_b64 = segment.strip()
        if not payload_b64:
            continue
        padding = (-len(payload_b64)) % 4
        payload_b64 += "=" * padding
        with contextlib.suppress(Exception):
            raw = base64.urlsafe_b64decode(payload_b64.encode("ascii"))
            parsed = json.loads(raw.decode("utf-8"))
            if isinstance(parsed, dict):
                return parsed
    return {}


class CannJudgeClient:
    """Minimal stdlib HTTP JSON client for CANNJudge APIs."""

    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        auth_token: str | None = None,
        timeout: float = 20.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.auth_token = auth_token or None
        self.timeout = timeout

    def request_json(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> Any:
        url = path if path.startswith("http") else f"{self.base_url}{path}"
        headers: dict[str, str] = {
            "Accept": "application/json, text/plain, */*",
            "Accept-Encoding": "gzip, identity",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) cannjudge-cli/1.0",
        }
        if self.auth_token:
            headers["Cookie"] = f"cannjudge_auth={self.auth_token}"
        if extra_headers:
            headers.update(extra_headers)

        body_bytes: bytes | None = None
        if payload is not None:
            headers.setdefault("Content-Type", "application/json")
            body_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")

        req = urllib.request.Request(url, data=body_bytes, headers=headers, method=method.upper())
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read()
                encoding = (resp.headers.get("Content-Encoding") or "").lower()
                if "gzip" in encoding:
                    raw = gzip.decompress(raw)
                text = raw.decode("utf-8", errors="replace")
                return json.loads(text) if text.strip() else {}
        except urllib.error.HTTPError as exc:
            err_body = exc.read()
            if "gzip" in (exc.headers.get("Content-Encoding") or "").lower():
                with contextlib.suppress(Exception):
                    err_body = gzip.decompress(err_body)
            err_text = err_body.decode("utf-8", errors="replace").strip()
            detail = err_text
            with contextlib.suppress(json.JSONDecodeError):
                parsed_err = json.loads(err_text)
                if isinstance(parsed_err, dict):
                    detail = str(parsed_err.get("msg") or parsed_err.get("message") or err_text)
            if exc.code in (401, 403):
                hint = (
                    "请检查 skill 目录 .env（或工作区根目录 .env）中的 CANNJUDGE_AUTH 是否已配置或已过期（"
                    "可从浏览器 F12 -> Network -> Cookie 复制最新的 cannjudge_auth 值）。"
                )
                raise CannJudgeError(
                    f"HTTP {exc.code} 鉴权失败 ({path}): {detail}\n{hint}",
                    status_code=exc.code,
                ) from exc
            raise CannJudgeError(
                f"HTTP {exc.code} 请求失败 ({path}): {detail}",
                status_code=exc.code,
            ) from exc
        except urllib.error.URLError as exc:
            raise CannJudgeError(f"网络请求失败 ({path}): {exc.reason}") from exc
        except json.JSONDecodeError as exc:
            raise CannJudgeError(f"响应 JSON 解析失败 ({path}): {exc}") from exc

    def get_problems(self, contest_id: str) -> list[dict[str, Any]]:
        data = self.request_json("GET", f"/api/problems/contest/{contest_id}")
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and isinstance(data.get("data"), list):
            return data["data"]
        raise CannJudgeError("题目列表接口返回格式不符合预期。")

    def get_contest(self, contest_id: str) -> dict[str, Any]:
        data = self.request_json("GET", f"/api/contests/{contest_id}")
        return data if isinstance(data, dict) else {}

    def get_contest_summary(self, contest_id: str) -> dict[str, Any]:
        data = self.request_json("GET", f"/api/submissions/contest/{contest_id}/stats?group=summary")
        return data if isinstance(data, dict) else {}

    def get_quota(self, contest_id: str) -> dict[str, Any]:
        data = self.request_json("GET", f"/api/contests/{contest_id}/my-submission-quota")
        return data if isinstance(data, dict) else {}

    def get_user_me(self, numeric_id: int) -> dict[str, Any]:
        data = self.request_json("GET", f"/api/users/me/{numeric_id}")
        return data if isinstance(data, dict) else {}

    def get_ranking_page(
        self, problem_id: str, page: int = 1, size: int = 100
    ) -> dict[str, Any]:
        query = urllib.parse.urlencode({"page": page, "size": size})
        data = self.request_json("GET", f"/api/problems/{problem_id}/ranking?{query}")
        if not isinstance(data, dict):
            raise CannJudgeError(f"榜单接口返回非对象 ({problem_id})。")
        return data

    def get_template(self, problem_id: str, user_id: str | None = None) -> dict[str, Any]:
        suffix = f"?{urllib.parse.urlencode({'userId': user_id})}" if user_id else ""
        data = self.request_json("GET", f"/api/problems/{problem_id}/template{suffix}")
        return data if isinstance(data, dict) else {}

    def submit_solution(
        self,
        problem_id: str,
        problem_name: str,
        user_id: str,
        files: list[dict[str, str]],
        shortcut_fields: dict[str, str],
        contest_slug: str = DEFAULT_CONTEST_SLUG,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "problemId": problem_id,
            "userId": user_id,
            "files": files,
            "host_cpp": shortcut_fields.get("host_cpp", ""),
            "kernel_cpp": shortcut_fields.get("kernel_cpp", ""),
            "tiling_h": shortcut_fields.get("tiling_h", ""),
            "tiling_key_h": shortcut_fields.get("tiling_key_h", ""),
        }
        headers = {
            "Origin": self.base_url,
            "Referer": f"{self.base_url}/public/{contest_slug}/{problem_name}/submit",
        }
        data = self.request_json("POST", "/api/submissions/submit", payload=payload, extra_headers=headers)
        return data if isinstance(data, dict) else {}

    def get_submission(self, submission_id: str, user_id: str | None = None) -> dict[str, Any]:
        suffix = f"?{urllib.parse.urlencode({'userId': user_id})}" if user_id else ""
        data = self.request_json("GET", f"/api/submissions/{submission_id}{suffix}")
        if not isinstance(data, dict):
            raise CannJudgeError(f"提交详情接口返回格式异常 ({submission_id})。")
        return data


def resolve_user_identity(
    client: CannJudgeClient,
    config: dict[str, str],
) -> UserIdentity:
    """Resolve user `_id`, numeric `ID`, and `nickname` from env / JWT / API."""
    user_id = config.get("user_id") or None
    nickname = config.get("nickname") or None
    numeric_id: int | None = None

    token = config.get("auth_token") or ""
    if token:
        claims = decode_jwt_payload(token)
        for key in ("uid", "_id", "userId", "user_id", "id", "sub"):
            val = claims.get(key)
            if isinstance(val, str) and HEX24_RE.match(val):
                user_id = user_id or val
            elif isinstance(val, int) and numeric_id is None:
                numeric_id = val
            elif isinstance(val, str) and val.isdigit() and numeric_id is None:
                numeric_id = int(val)
        if isinstance(claims.get("ID"), int) and numeric_id is None:
            numeric_id = claims["ID"]
        for key in ("nickname", "username", "name"):
            val = claims.get(key)
            if isinstance(val, str) and val.strip() and not nickname:
                nickname = val.strip()

        if (not user_id or not nickname) and numeric_id is not None:
            with contextlib.suppress(CannJudgeError):
                profile = client.get_user_me(numeric_id)
                if isinstance(profile.get("_id"), str) and not user_id:
                    user_id = profile["_id"]
                if isinstance(profile.get("nickname"), str) and profile["nickname"].strip() and not nickname:
                    nickname = profile["nickname"].strip()
                if isinstance(profile.get("ID"), int):
                    numeric_id = profile["ID"]

    return UserIdentity(user_id=user_id, numeric_id=numeric_id, nickname=nickname)


def _row_matches_identity(row: dict[str, Any], identity: UserIdentity) -> bool:
    if identity.user_id:
        candidates = (
            row.get("user_id"),
            (row.get("user") or {}).get("_id") if isinstance(row.get("user"), dict) else None,
            (row.get("submitter") or {}).get("_id")
            if isinstance(row.get("submitter"), dict)
            else None,
        )
        if any(c == identity.user_id for c in candidates):
            return True
    if identity.numeric_id is not None:
        num_candidates = (
            (row.get("user") or {}).get("ID") if isinstance(row.get("user"), dict) else None,
            (row.get("submitter") or {}).get("ID")
            if isinstance(row.get("submitter"), dict)
            else None,
        )
        if any(c == identity.numeric_id for c in num_candidates):
            return True
    if identity.nickname:
        nick_candidates = (
            (row.get("user") or {}).get("nickname") if isinstance(row.get("user"), dict) else None,
            (row.get("submitter") or {}).get("nickname")
            if isinstance(row.get("submitter"), dict)
            else None,
        )
        if any(c == identity.nickname for c in nick_candidates):
            return True
    return False


def _sum_testcase_times(results: Any) -> float | None:
    if not isinstance(results, list) or not results:
        return None
    times: list[float] = []
    for item in results:
        if isinstance(item, dict) and isinstance(item.get("time"), (int, float)):
            times.append(float(item["time"]))
    return sum(times) if times else None


def _sum_tbest(testcases: Any) -> float | None:
    if not isinstance(testcases, list) or not testcases:
        return None
    tbests: list[float] = []
    for tc in testcases:
        if isinstance(tc, dict) and isinstance(tc.get("tbest"), (int, float)):
            tbests.append(float(tc["tbest"]))
    return sum(tbests) if tbests else None


def _row_display_user(row: dict[str, Any] | None) -> str | None:
    if not isinstance(row, dict):
        return None
    user = row.get("user")
    if isinstance(user, dict) and user.get("nickname"):
        return str(user["nickname"])
    team = row.get("team")
    if isinstance(team, dict) and team.get("team_name"):
        return str(team["team_name"])
    return str(row.get("user_id") or "") or None


def fetch_problem_board(
    client: CannJudgeClient,
    problem: dict[str, Any],
    identity: UserIdentity,
    top_n: int = 20,
    find_user: bool = True,
) -> ProblemBoardSummary:
    """Fetch ranking pages for a problem and summarize top scores and personal gaps."""
    problem_oid = str(problem["_id"])
    first_page = client.get_ranking_page(problem_oid, page=1, size=100)
    rows: list[dict[str, Any]] = list(first_page.get("rows") or [])
    total_pages = int(first_page.get("pages") or 1)
    total_passed = int(first_page.get("total") or len(rows))
    testcases = list(first_page.get("testcases") or [])

    min_rows_needed = max(20, top_n)
    my_row = next((r for r in rows if _row_matches_identity(r, identity)), None)

    page = 2
    while page <= total_pages:
        need_more_top = len(rows) < min_rows_needed
        need_find_user = find_user and identity.has_identity() and my_row is None
        if not (need_more_top or need_find_user):
            break
        page_data = client.get_ranking_page(problem_oid, page=page, size=100)
        page_rows = list(page_data.get("rows") or [])
        if not page_rows:
            break
        rows.extend(page_rows)
        if my_row is None and identity.has_identity():
            my_row = next((r for r in page_rows if _row_matches_identity(r, identity)), None)
        page += 1

    top1_row = rows[0] if len(rows) >= 1 else None
    top2_row = rows[1] if len(rows) >= 2 else None
    top3_row = rows[2] if len(rows) >= 3 else None
    top10_row = rows[9] if len(rows) >= 10 else None
    top20_row = rows[19] if len(rows) >= 20 else None

    top1_score = float(top1_row["score"]) if top1_row and top1_row.get("score") is not None else None
    top2_score = float(top2_row["score"]) if top2_row and top2_row.get("score") is not None else None
    top3_score = float(top3_row["score"]) if top3_row and top3_row.get("score") is not None else None
    top10_score = (
        float(top10_row["score"]) if top10_row and top10_row.get("score") is not None else None
    )
    top20_score = (
        float(top20_row["score"]) if top20_row and top20_row.get("score") is not None else None
    )

    my_rank = int(my_row["rank"]) if my_row and my_row.get("rank") is not None else None
    my_score = float(my_row["score"]) if my_row and my_row.get("score") is not None else None
    my_status = str(my_row.get("status") or "") if my_row else None
    my_passed = my_row is not None and (
        (my_score is not None and my_score > 0.0) or (my_status or "").lower() == "pass"
    )
    my_time_sum = _sum_testcase_times(my_row.get("result")) if (my_row and my_passed) else None
    top1_time_sum = _sum_testcase_times(top1_row.get("result")) if top1_row else None
    top3_time_sum = _sum_testcase_times(top3_row.get("result")) if top3_row else None
    tbest_sum = _sum_tbest(testcases)

    gap_to_top1 = (
        round(top1_score - my_score, 2)
        if (top1_score is not None and my_score is not None)
        else (round(top1_score, 2) if top1_score is not None else None)
    )
    gap_to_top3 = (
        round(top3_score - my_score, 2)
        if (top3_score is not None and my_score is not None)
        else (round(top3_score, 2) if top3_score is not None else None)
    )
    gap_to_top10 = (
        round(top10_score - my_score, 2)
        if (top10_score is not None and my_score is not None)
        else (round(top10_score, 2) if top10_score is not None else None)
    )

    ranking_tc_count = int(problem.get("ranking_testcase_count") or len(testcases) or 0)
    total_tc_count = int(problem.get("total_testcase_count") or ranking_tc_count)

    return ProblemBoardSummary(
        problem_oid=problem_oid,
        problem_id=int(problem.get("ID") or 0),
        name=str(problem.get("name") or ""),
        canonical_name=str(problem.get("canonical_name") or problem.get("name") or ""),
        title=str(problem.get("title") or problem.get("name") or ""),
        difficulty=int(problem.get("difficulty") or 0),
        total_passed=total_passed,
        my_rank=my_rank,
        my_score=my_score,
        my_status=my_status,
        my_time_sum=my_time_sum,
        tbest_sum=tbest_sum,
        top1_score=top1_score,
        top1_user=_row_display_user(top1_row),
        top1_time_sum=top1_time_sum,
        top10_score=top10_score,
        top20_score=top20_score,
        gap_to_top1=gap_to_top1,
        gap_to_top10=gap_to_top10,
        testcases=testcases,
        rows=rows,
        my_row=my_row,
        top2_score=top2_score,
        top3_score=top3_score,
        top3_time_sum=top3_time_sum,
        gap_to_top3=gap_to_top3,
        ranking_testcase_count=ranking_tc_count,
        total_testcase_count=total_tc_count,
    )


def _normalize_slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def match_problem(
    problems: list[dict[str, Any]],
    query: str | None = None,
    directory: Path | None = None,
) -> dict[str, Any]:
    """Match a problem by explicit query or template directory name."""
    if query:
        q = query.strip()
        q_norm = _normalize_slug(q)
        for p in problems:
            if q == str(p.get("ID", "")) or q == str(p.get("_id", "")):
                return p
        for p in problems:
            names = [str(p.get("canonical_name", "")), str(p.get("name", ""))]
            if any(q.lower() == n.lower() for n in names if n):
                return p
        exact_norm = [
            p
            for p in problems
            if q_norm
            in {
                _normalize_slug(str(p.get("canonical_name", ""))),
                _normalize_slug(str(p.get("name", ""))),
                _normalize_slug(str(p.get("title", "")).split("：")[-1].split(":")[-1]),
            }
        ]
        if len(exact_norm) == 1:
            return exact_norm[0]
        partial = [
            p
            for p in problems
            if q_norm
            and (
                q_norm in _normalize_slug(str(p.get("canonical_name", "")))
                or q_norm in _normalize_slug(str(p.get("name", "")))
                or q.lower() in str(p.get("title", "")).lower()
            )
        ]
        if len(partial) == 1:
            return partial[0]
        if len(partial) > 1:
            opts = ", ".join(f"{p.get('ID')}:{p.get('canonical_name')}" for p in partial)
            raise CannJudgeError(f"题目关键词 '{query}' 匹配到多个题目: {opts}")
        raise CannJudgeError(f"未找到匹配的题目: '{query}'")

    if directory is not None:
        dir_name = directory.resolve().name
        if m := re.search(r"problem_(\d+)", dir_name, re.IGNORECASE):
            pid = int(m.group(1))
            for p in problems:
                if int(p.get("ID") or 0) == pid:
                    return p
        dir_norm = _normalize_slug(dir_name)
        prefix_matches = [
            p
            for p in problems
            if (cn := _normalize_slug(str(p.get("canonical_name", "")))) and dir_norm.startswith(cn)
        ]
        if len(prefix_matches) == 1:
            return prefix_matches[0]
        contains_matches = [
            p
            for p in problems
            if (cn := _normalize_slug(str(p.get("canonical_name", "")))) and cn in dir_norm
        ]
        if len(contains_matches) == 1:
            return contains_matches[0]

    raise CannJudgeError("无法从目录名自动识别题目，请使用 --problem 指定题号或题目名。")


def resolve_code_dir(target: Path) -> Path:
    """Resolve `code/` directory from either a problem template root or `code/` itself."""
    resolved = target.resolve()
    if not resolved.exists() or not resolved.is_dir():
        raise CannJudgeError(f"目录不存在: {target}")

    code_sub = resolved / "code"
    if code_sub.is_dir() and ((code_sub / "op_host").is_dir() or (code_sub / "op_kernel").is_dir()):
        return code_sub
    if (resolved / "op_host").is_dir() or (resolved / "op_kernel").is_dir():
        return resolved
    raise CannJudgeError(
        f"在 {target} 下未找到 op_host/ 或 op_kernel/ 目录（请传入算子模板根目录或 code/ 目录）。"
    )


def collect_submission_files(
    code_dir: Path,
    template_files: list[dict[str, Any]] | None = None,
    allow_missing: bool = False,
    problem_slug: str | None = None,
    allow_extra: bool = False,
) -> tuple[list[dict[str, str]], dict[str, str]]:
    """Collect `op_host/` and `op_kernel/` source files and populate shortcut fields."""
    local_map: dict[str, str] = {}
    nested_files: list[str] = []
    for folder_name in ("op_host", "op_kernel"):
        folder = code_dir / folder_name
        if not folder.is_dir():
            continue
        entries = sorted(
            (p for p in folder.rglob("*") if p.is_file()),
            key=lambda p: str(p.relative_to(code_dir)).lower(),
        )
        for entry in entries:
            rel_parts = entry.relative_to(folder).parts
            if any(part.startswith(".") for part in rel_parts):
                continue
            if entry.name.lower() == "cmakelists.txt":
                continue
            if entry.suffix.lower() not in ALLOWED_SOURCE_EXTENSIONS:
                continue
            rel_path = f"{folder_name}/{'/'.join(rel_parts)}"
            if len(rel_parts) > 1:
                nested_files.append(rel_path)
                continue
            content = entry.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
            local_map[rel_path] = content

    if nested_files and not allow_extra:
        raise CannJudgeError(
            f"检测到子目录源码文件: {', '.join(nested_files)}。"
            "CANNJudge 后端仅允许在 op_host/ 和 op_kernel/ 根层平铺新建 .h 文件（禁止子目录），请平铺移至对应根层。"
        )

    if not local_map:
        raise CannJudgeError(f"在 {code_dir} 的 op_host/ 和 op_kernel/ 下未收集到任何源码文件。")

    tu_suffixes = {".cpp", ".cc", ".cxx", ".c"}
    ordered_files: list[dict[str, str]] = []
    seen: set[str] = set()
    editable_set: set[str] = set()
    if template_files:
        editable_paths = [
            str(item["path"])
            for item in template_files
            if isinstance(item, dict) and item.get("editable") and item.get("path")
        ]
        editable_set = set(editable_paths)
        missing = [p for p in editable_paths if p not in local_map]
        if missing and not allow_missing:
            raise CannJudgeError(
                f"缺少模板要求的可编辑文件: {', '.join(missing)}（如需强制提交可加 --allow-missing）"
            )
        for path_key in editable_paths:
            if path_key in local_map:
                ordered_files.append({"path": path_key, "content": local_map[path_key]})
                seen.add(path_key)

    extra_tus: list[str] = []
    user_created_paths: list[str] = []
    if editable_set:
        extra_tus = [
            p for p in sorted(local_map) if Path(p).suffix.lower() in tu_suffixes and p not in editable_set
        ]
        user_created_paths = [p for p in sorted(local_map) if p not in editable_set]
    else:
        for prefix in ("op_host/", "op_kernel/"):
            tus = [p for p in sorted(local_map) if p.startswith(prefix) and Path(p).suffix.lower() in tu_suffixes]
            if len(tus) > 1:
                extra_tus.extend(tus)
        user_created_paths = [
            p
            for p in sorted(local_map)
            if Path(p).suffix.lower() not in tu_suffixes
            and "tiling" not in Path(p).name.lower()
        ]
    if extra_tus and not allow_extra:
        raise CannJudgeError(
            f"检测到非预期或多余编译单元: {', '.join(extra_tus)}。"
            "拆文件请只拆平铺 .h 头文件，不要在 op_host/ 或 op_kernel/ 下新增多余 .cpp（如确需提交请加 --allow-extra）。"
        )

    invalid_extra_names = [
        p for p in user_created_paths if not USER_CREATED_FILENAME_RE.match(Path(p).name)
    ]
    if invalid_extra_names and not allow_extra:
        raise CannJudgeError(
            f"检测到不符合 CANNJudge 命名/扩展名规范的新建文件: {', '.join(invalid_extra_names)}。"
            "新建头文件必须使用 .h 扩展名（不可用 .hpp/.inl）且仅含字母/数字/下划线/点/短横线。"
        )

    if len(user_created_paths) > MAX_USER_CREATED_FILES and not allow_extra:
        raise CannJudgeError(
            f"新建自定义文件数 ({len(user_created_paths)}) 超过 CANNJudge 上限 ({MAX_USER_CREATED_FILES})，请合并部分头文件。"
        )

    for path_key in sorted(local_map):
        if path_key not in seen:
            ordered_files.append({"path": path_key, "content": local_map[path_key]})

    slug_norm = _normalize_slug(problem_slug or "")

    def pick_file(candidates: list[str]) -> str:
        if not candidates:
            return ""
        if slug_norm:
            for c in candidates:
                if slug_norm in _normalize_slug(Path(c).stem):
                    return local_map[c]
        return local_map[candidates[0]]

    host_cpp_paths = [
        p for p in local_map if p.startswith("op_host/") and Path(p).suffix.lower() in {".cpp", ".cc"}
    ]
    kernel_cpp_paths = [
        p
        for p in local_map
        if p.startswith("op_kernel/") and Path(p).suffix.lower() in {".cpp", ".cc"}
    ]
    tiling_key_paths = [
        p
        for p in local_map
        if p.startswith("op_kernel/")
        and Path(p).suffix.lower() in {".h", ".hpp"}
        and "tiling_key" in Path(p).name.lower()
    ]
    tiling_h_paths = [
        p
        for p in local_map
        if p.startswith("op_kernel/")
        and Path(p).suffix.lower() in {".h", ".hpp"}
        and "tiling" in Path(p).name.lower()
        and "tiling_key" not in Path(p).name.lower()
    ]

    shortcuts = {
        "host_cpp": pick_file(sorted(host_cpp_paths)),
        "kernel_cpp": pick_file(sorted(kernel_cpp_paths)),
        "tiling_key_h": pick_file(sorted(tiling_key_paths)),
        "tiling_h": pick_file(sorted(tiling_h_paths)),
    }
    return ordered_files, shortcuts


def display_width(text: str) -> int:
    """Compute terminal display width accounting for CJK full-width characters."""
    clean = ANSI_RE.sub("", text)
    width = 0
    for ch in clean:
        if unicodedata.combining(ch):
            continue
        width += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return width


def truncate_cell(text: str, max_width: int) -> str:
    """Truncate text so its terminal display width is at most `max_width`."""
    if display_width(text) <= max_width:
        return text
    if max_width <= 1:
        return "…"[:max_width]
    out: list[str] = []
    cur = 0
    for ch in text:
        w = 0 if unicodedata.combining(ch) else (2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1)
        if cur + w > max_width - 1:
            break
        out.append(ch)
        cur += w
    return "".join(out) + "…"


def pad_cell(text: str, width: int, align: str = "left") -> str:
    """Pad text with spaces to match exact terminal display width."""
    w = display_width(text)
    if w > width:
        text = truncate_cell(text, width)
        w = display_width(text)
    pad = max(0, width - w)
    if align == "right":
        return (" " * pad) + text
    if align == "center":
        left = pad // 2
        return (" " * left) + text + (" " * (pad - left))
    return text + (" " * pad)


def format_table(
    headers: list[tuple[str, str]],
    rows: list[list[str]],
) -> str:
    """Render an aligned ASCII/CJK table. `headers` is a list of `(label, align)`."""
    col_widths = [display_width(label) for label, _ in headers]
    for row in rows:
        for idx, cell in enumerate(row):
            col_widths[idx] = max(col_widths[idx], display_width(cell))

    header_line = "  ".join(
        pad_cell(label, col_widths[idx], align) for idx, (label, align) in enumerate(headers)
    )
    sep_line = "  ".join("-" * w for w in col_widths)
    body_lines = [
        "  ".join(
            pad_cell(row[idx] if idx < len(row) else "", col_widths[idx], headers[idx][1])
            for idx in range(len(headers))
        )
        for row in rows
    ]
    return "\n".join([header_line, sep_line, *body_lines])


def _fmt_score(val: float | None) -> str:
    return f"{val:.2f}" if val is not None else "-"


def _fmt_gap(val: float | None) -> str:
    if val is None:
        return "-"
    if val > 0:
        return f"-{val:.2f}"
    if val < 0:
        return f"+{abs(val):.2f}"
    return "0.00"


def _fmt_ratio(my_t: float | None, best_t: float | None) -> str:
    if my_t is None or best_t is None or best_t <= 0:
        return "-"
    return f"{my_t / best_t:.2f}x"


def _short_title(title: str) -> str:
    if "：" in title:
        return title.split("：", 1)[1].strip()
    if ":" in title:
        return title.split(":", 1)[1].strip()
    return title


def load_previous_snapshot(path: Path = SNAPSHOT_PATH) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    with contextlib.suppress(OSError, json.JSONDecodeError):
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    return None


def save_snapshot(
    summaries: list[ProblemBoardSummary],
    contest_id: str,
    contest_summary: dict[str, Any],
    path: Path = SNAPSHOT_PATH,
) -> None:
    """Persist lightweight leaderboard snapshot (no credentials) for diffing."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "contest_id": contest_id,
        "saved_at": datetime.now().isoformat(timespec="seconds"),
        "contest_summary": contest_summary,
        "problems": {
            s.problem_oid: {
                "ID": s.problem_id,
                "name": s.canonical_name,
                "my_rank": s.my_rank,
                "my_score": s.my_score,
                "top1_score": s.top1_score,
                "top3_score": s.top3_score,
                "total_passed": s.total_passed,
            }
            for s in summaries
        },
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def compute_rank_delta(
    summary: ProblemBoardSummary, prev_snapshot: dict[str, Any] | None
) -> str:
    if not prev_snapshot:
        return ""
    prev_probs = prev_snapshot.get("problems")
    if not isinstance(prev_probs, dict):
        return ""
    prev = prev_probs.get(summary.problem_oid)
    if not isinstance(prev, dict):
        return ""
    prev_rank = prev.get("my_rank")
    if summary.my_rank is not None and isinstance(prev_rank, int):
        diff = prev_rank - summary.my_rank
        if diff > 0:
            return f" (↑{diff})"
        if diff < 0:
            return f" (↓{-diff})"
    elif summary.my_rank is not None and prev_rank is None:
        return " (NEW)"
    return ""


def compute_top1_delta(
    summary: ProblemBoardSummary, prev_snapshot: dict[str, Any] | None
) -> str:
    if not prev_snapshot:
        return ""
    prev_probs = prev_snapshot.get("problems")
    if not isinstance(prev_probs, dict):
        return ""
    prev = prev_probs.get(summary.problem_oid)
    if not isinstance(prev, dict):
        return ""
    prev_top1 = prev.get("top1_score")
    if summary.top1_score is not None and isinstance(prev_top1, (int, float)):
        diff = summary.top1_score - float(prev_top1)
        if abs(diff) >= 0.01:
            return f" ({diff:+.2f})"
    return ""


def _prize_strike_sort_key(s: ProblemBoardSummary) -> tuple[int, float, int]:
    """Order problems by highest probability of breaking into (or defending) single-problem Top 3."""
    if s.my_rank is not None and s.my_score is not None and s.my_score > 0:
        if s.my_rank > 3:
            return (0, s.gap_to_top3 if s.gap_to_top3 is not None else 999.0, s.total_passed)
        return (1, float(s.my_rank), s.total_passed)
    if s.my_score == 0.0:
        return (2, s.top3_score if s.top3_score is not None else 100.0, s.total_passed)
    return (3, s.top3_score if s.top3_score is not None else 100.0, s.total_passed)


def sort_summaries(summaries: list[ProblemBoardSummary], sort_key: str) -> list[ProblemBoardSummary]:
    match sort_key:
        case "id":
            return sorted(summaries, key=lambda s: s.problem_id)
        case "top3":
            return sorted(summaries, key=_prize_strike_sort_key)
        case "gap":
            return sorted(
                summaries,
                key=lambda s: (s.gap_to_top1 if s.gap_to_top1 is not None else -1.0),
                reverse=True,
            )
        case "score":
            return sorted(
                summaries,
                key=lambda s: (s.my_score if s.my_score is not None else -1.0),
                reverse=True,
            )
        case "rank":
            return sorted(
                summaries,
                key=lambda s: (s.my_rank if s.my_rank is not None else 999999),
            )
        case "pass":
            return sorted(summaries, key=lambda s: s.total_passed, reverse=True)
        case _:
            return sorted(summaries, key=lambda s: s.problem_id)


def _format_contest_rules_banner(contest_info: dict[str, Any] | None) -> str:
    pub_w = contest_info.get("final_ranking_public_weight") if isinstance(contest_info, dict) else None
    if isinstance(pub_w, (int, float)) and 0.0 < float(pub_w) < 1.0:
        pub_pct = int(round(float(pub_w) * 100))
        hid_pct = 100 - pub_pct
        return f"测例权重: 公开测例 {pub_pct}% + 隐藏测例 {hid_pct}% (严防过拟合公开 Shape)"
    return "测例权重: 公开测例 10% + 隐藏测例 90% (严防过拟合公开 Shape)"


def render_board_report(
    summaries: list[ProblemBoardSummary],
    contest_summary: dict[str, Any],
    quota: dict[str, Any] | None,
    identity: UserIdentity,
    prev_snapshot: dict[str, Any] | None,
    sort_key: str = "id",
    contest_info: dict[str, Any] | None = None,
) -> str:
    """Render the full problem leaderboard and score gap summary."""
    ordered = sort_summaries(summaries, sort_key)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines: list[str] = []

    p_cnt = contest_summary.get("problemCount", len(summaries))
    users_cnt = contest_summary.get("participantCount", "-")
    subs_cnt = contest_summary.get("submissionCount", "-")
    user_label = identity.nickname or identity.user_id or "未登录(匿名)"
    header = (
        f"CANNJudge 实时榜单 [{now_str}] | 题目: {p_cnt} | 参赛人数: {users_cnt} | "
        f"总提交: {subs_cnt} | 当前用户: {user_label}"
    )
    if quota and "used" in quota and "limit" in quota:
        header += f" | 今日配额: {quota['used']}/{quota['limit']}"
    lines.append(header)
    lines.append(_format_contest_rules_banner(contest_info))
    if prev_snapshot and prev_snapshot.get("saved_at"):
        lines.append(f"对比上次快照: {prev_snapshot['saved_at']}")
    lines.append("")

    headers = [
        ("ID", "right"),
        ("题目", "left"),
        ("难度", "center"),
        ("公/总", "right"),
        ("通过", "right"),
        ("我的排名", "right"),
        ("我的得分", "right"),
        ("榜一", "right"),
        ("Top3", "right"),
        ("Top10", "right"),
        ("距榜一", "right"),
        ("距Top3", "right"),
        ("耗时/tbest", "right"),
    ]
    table_rows: list[list[str]] = []
    passed_count = 0
    in_top3_count = 0
    my_total_score = 0.0
    top1_total_score = 0.0

    for s in ordered:
        if s.my_score is not None and s.my_score > 0:
            passed_count += 1
            my_total_score += s.my_score
            if s.my_rank is not None and s.my_rank <= 3:
                in_top3_count += 1
        if s.top1_score is not None:
            top1_total_score += s.top1_score

        rank_str = f"#{s.my_rank}/{s.total_passed}" if s.my_rank is not None else "未上榜"
        rank_str += compute_rank_delta(s, prev_snapshot)
        top1_str = _fmt_score(s.top1_score) + compute_top1_delta(s, prev_snapshot)
        tc_ratio_str = (
            f"{s.ranking_testcase_count}/{s.total_testcase_count}"
            if s.total_testcase_count > 0
            else "-"
        )

        table_rows.append([
            str(s.problem_id),
            _short_title(s.title),
            str(s.difficulty) if s.difficulty else "-",
            tc_ratio_str,
            str(s.total_passed),
            rank_str,
            _fmt_score(s.my_score),
            top1_str,
            _fmt_score(s.top3_score),
            _fmt_score(s.top10_score),
            _fmt_gap(s.gap_to_top1),
            _fmt_gap(s.gap_to_top3),
            _fmt_ratio(s.my_time_sum, s.tbest_sum),
        ])

    lines.append(format_table(headers, table_rows))
    lines.append("")
    lines.append(
        f"总览: 有效上榜 {passed_count}/{len(summaries)} 题 | 当前前 3: {in_top3_count} 题 | "
        f"我的有效总分: {my_total_score:.2f} | 各题榜一之和: {top1_total_score:.2f}"
    )

    return "\n".join(lines)


def render_problem_detail(summary: ProblemBoardSummary, top_n: int = 20) -> str:
    """Render Top N leaderboard + per-testcase bottleneck analysis for one problem."""
    lines: list[str] = []
    lines.append(
        f"[{summary.problem_id}] {summary.title} ({summary.canonical_name}) | "
        f"难度: {summary.difficulty} | 通过人数: {summary.total_passed}"
    )
    if summary.total_testcase_count > 0:
        hidden_cnt = max(0, summary.total_testcase_count - summary.ranking_testcase_count)
        lines.append(
            f"测例构成: 公开排榜 {summary.ranking_testcase_count} 例 (权重 10%) + "
            f"隐藏终榜 {hidden_cnt} 例 (权重 90%，共 {summary.total_testcase_count} 例；严禁写死公开 Shape 上界)"
        )
    if summary.my_rank is not None:
        lines.append(
            f"我的成绩: #{summary.my_rank}/{summary.total_passed} | 得分: {_fmt_score(summary.my_score)} | "
            f"距Top3: {_fmt_gap(summary.gap_to_top3)} (Top3={_fmt_score(summary.top3_score)}) | "
            f"距榜一: {_fmt_gap(summary.gap_to_top1)} (榜一={_fmt_score(summary.top1_score)})"
        )
    else:
        lines.append(
            f"我的成绩: 暂未上榜 | Top3: {_fmt_score(summary.top3_score)} "
            f"(Top2={_fmt_score(summary.top2_score)}, 榜一={_fmt_score(summary.top1_score)})"
        )
    lines.append("")

    # Top N rows (+ my_row if outside Top N)
    display_rows = list(summary.rows[:top_n])
    if summary.my_row and summary.my_rank and summary.my_rank > top_n:
        display_rows.append(summary.my_row)

    rank_headers = [
        ("Rank", "right"),
        ("用户", "left"),
        ("队伍", "left"),
        ("Score", "right"),
        ("总耗时(ms)", "right"),
        ("提交时间", "left"),
    ]
    rank_table: list[list[str]] = []
    for r in display_rows:
        mark = "*" if summary.my_row and r.get("rank") == summary.my_row.get("rank") else ""
        team_name = ""
        if isinstance(r.get("team"), dict):
            team_name = str(r["team"].get("team_name") or "")
        user_name = _row_display_user(r) or "-"
        t_sum = _sum_testcase_times(r.get("result"))
        ctime = str(r.get("create_time") or "")[:19].replace("T", " ")
        rank_table.append([
            f"{mark}{r.get('rank', '-')}",
            truncate_cell(user_name, 18),
            truncate_cell(team_name or "-", 18),
            f"{float(r['score']):.2f}" if r.get("score") is not None else "-",
            f"{t_sum:.2f}" if t_sum is not None else "-",
            ctime,
        ])
    lines.append(format_table(rank_headers, rank_table))

    # Per-testcase breakdown
    if summary.testcases:
        lines.append("")
        lines.append("逐 Case 耗时对比 (仅公开排榜测例，单位: ms):")
        top1_row = summary.rows[0] if summary.rows else None
        top3_row = summary.rows[2] if len(summary.rows) >= 3 else None
        top1_times = {
            str(item.get("testcase_id")): float(item["time"])
            for item in (top1_row.get("result") or [] if top1_row else [])
            if isinstance(item, dict) and isinstance(item.get("time"), (int, float))
        }
        top3_times = {
            str(item.get("testcase_id")): float(item["time"])
            for item in (top3_row.get("result") or [] if top3_row else [])
            if isinstance(item, dict) and isinstance(item.get("time"), (int, float))
        }
        my_times = {
            str(item.get("testcase_id")): float(item["time"])
            for item in (summary.my_row.get("result") or [] if summary.my_row else [])
            if isinstance(item, dict) and isinstance(item.get("time"), (int, float))
        }

        tc_headers = [
            ("Case", "right"),
            ("TC_ID", "right"),
            ("我的耗时", "right"),
            ("Top3耗时", "right"),
            ("榜一耗时", "right"),
            ("全站tbest", "right"),
            ("我的/tbest", "right"),
            ("距Top3", "right"),
            ("距榜一", "right"),
        ]
        tc_rows: list[list[str]] = []
        case_ratios: list[tuple[float, int, int | str]] = []
        for idx, tc in enumerate(summary.testcases, start=1):
            tc_oid = str(tc.get("_id") or tc.get("id") or "")
            tc_num = tc.get("ID") or "-"
            tbest = float(tc["tbest"]) if isinstance(tc.get("tbest"), (int, float)) else None
            my_t = my_times.get(tc_oid)
            top3_t = top3_times.get(tc_oid)
            top1_t = top1_times.get(tc_oid)
            ratio = (my_t / tbest) if (my_t is not None and tbest and tbest > 0) else None
            if ratio is not None:
                case_ratios.append((ratio, idx, tc_num))
            delta_top3 = (
                f"{my_t - top3_t:+.3f}" if (my_t is not None and top3_t is not None) else "-"
            )
            delta_top1 = (
                f"{my_t - top1_t:+.3f}" if (my_t is not None and top1_t is not None) else "-"
            )
            tc_rows.append([
                str(idx),
                str(tc_num),
                f"{my_t:.3f}" if my_t is not None else "-",
                f"{top3_t:.3f}" if top3_t is not None else "-",
                f"{top1_t:.3f}" if top1_t is not None else "-",
                f"{tbest:.3f}" if tbest is not None else "-",
                f"{ratio:.2f}x" if ratio is not None else "-",
                delta_top3,
                delta_top1,
            ])
        lines.append(format_table(tc_headers, tc_rows))
        if case_ratios:
            case_ratios.sort(key=lambda item: item[0], reverse=True)
            top_bottlenecks = ", ".join(
                f"Case {c_idx} (TC {tc_id}: {r_val:.2f}x)" for r_val, c_idx, tc_id in case_ratios[:2]
            )
            worst_r = case_ratios[0][0]
            tier_hint = (
                "架构代差(>2.0x，禁微调，需换并行轴/驻留/Cube方案)"
                if worst_r > 2.0
                else (
                    "流水与访存瓶颈(1.3~2.0x，攻克V_S同步/SoA/512B对齐/攒批写出)"
                    if worst_r >= 1.3
                    else "冲刺榜一区间(<1.3x，下沉 __ubuf__ intrinsic / 512B BankGroup错位 / TilingKey合体)"
                )
            )
            lines.append(f"瓶颈定靶: 最拖分测例为 {top_bottlenecks} -> 诊断层级: {tier_hint}")

    return "\n".join(lines)


def render_markdown_report(
    summaries: list[ProblemBoardSummary],
    contest_summary: dict[str, Any],
    identity: UserIdentity,
    sort_key: str = "id",
) -> str:
    """Export the 15-problem board as a GitHub-Flavored Markdown report."""
    ordered = sort_summaries(summaries, sort_key)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    user_label = identity.nickname or identity.user_id or "匿名"
    lines = [
        f"# CANNJudge 实时榜单战报 ({now_str})",
        "",
        f"- 题目数: {contest_summary.get('problemCount', len(summaries))}",
        f"- 参赛人数: {contest_summary.get('participantCount', '-')}",
        f"- 总提交数: {contest_summary.get('submissionCount', '-')}",
        f"- 当前用户: `{user_label}`",
        "- 测例权重: 公开测例 10% + 隐藏测例 90%",
        "",
        "| ID | 题目 | 难度 | 通过人数 | 我的排名 | 我的得分 | 榜一 | Top10 | Top20 | 距榜一 | 耗时/tbest |",
        "| ---: | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for s in ordered:
        rank_str = f"#{s.my_rank}/{s.total_passed}" if s.my_rank is not None else "未上榜"
        lines.append(
            f"| {s.problem_id} | {_short_title(s.title)} | {s.difficulty or '-'} | "
            f"{s.total_passed} | {rank_str} | {_fmt_score(s.my_score)} | "
            f"{_fmt_score(s.top1_score)} | {_fmt_score(s.top10_score)} | "
            f"{_fmt_score(s.top20_score)} | {_fmt_gap(s.gap_to_top1)} | "
            f"{_fmt_ratio(s.my_time_sum, s.tbest_sum)} |"
        )

    lines.extend([
        "",
        "## 单题 Top3 分差表",
        "",
        "| ID | 题目 | 公开/总测例 | 我的排名 | 我的得分 | Top2 | Top3 | 距Top3 |",
        "| ---: | :--- | :---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for s in sort_summaries(summaries, "top3"):
        rank_str = f"#{s.my_rank}/{s.total_passed}" if s.my_rank is not None else "未上榜"
        tc_str = (
            f"{s.ranking_testcase_count}/{s.total_testcase_count}"
            if s.total_testcase_count > 0
            else "-"
        )
        lines.append(
            f"| {s.problem_id} | {_short_title(s.title)} | {tc_str} | {rank_str} | "
            f"{_fmt_score(s.my_score)} | {_fmt_score(s.top2_score)} | "
            f"{_fmt_score(s.top3_score)} | {_fmt_gap(s.gap_to_top3)} |"
        )
    return "\n".join(lines) + "\n"


def is_terminal_status(status: str | None) -> bool:
    return (status or "").strip().lower() not in IN_PROGRESS_STATUSES


def _extract_logs(submission: dict[str, Any]) -> list[tuple[str, str]]:
    logs: list[tuple[str, str]] = []
    for key in (
        "compile_log",
        "compileLog",
        "compile_error",
        "error",
        "err_msg",
        "errorMsg",
        "message",
        "stderr",
        "log",
        "logs",
        "detail",
    ):
        val = submission.get(key)
        if isinstance(val, str) and val.strip():
            logs.append((key, val.strip()))
        elif isinstance(val, dict):
            text = json.dumps(val, ensure_ascii=False, indent=2)
            if text.strip():
                logs.append((key, text))
    return logs


def render_submission_result(submission: dict[str, Any]) -> str:
    """Format a submission status response into human-readable summary & testcase table."""
    lines: list[str] = []
    sub_oid = submission.get("_id", "-")
    sub_num = submission.get("ID", "-")
    status = str(submission.get("status") or "Unknown")
    prob = submission.get("problem") or {}
    prob_label = (
        f"[{prob.get('ID', '-')}] {prob.get('title') or prob.get('name') or '-'}"
        if isinstance(prob, dict)
        else "-"
    )
    lines.append(f"提交 ID: {sub_oid} (#{sub_num}) | 题目: {prob_label} | 状态: {status}")

    if submission.get("hidden_review_required") is True:
        lines.append("[告警] 隐藏测试点评测失败，进入待复核状态（终榜占 90% 权重，请立即排查大 Shape / 非对齐越界）！")

    results = submission.get("result")
    if isinstance(results, list) and results:
        headers = [
            ("Case", "right"),
            ("状态", "left"),
            ("耗时(ms)", "right"),
            ("best_time", "right"),
            ("精度通过率", "right"),
            ("得分", "right"),
        ]
        rows: list[list[str]] = []
        total_time = 0.0
        total_best = 0.0
        has_best = False
        visible_total = 0
        visible_passed = 0
        hidden_count = 0
        for idx, item in enumerate(results, start=1):
            if not isinstance(item, dict):
                continue
            tc_status = str(item.get("testcase_status") or "-")
            if tc_status.lower() == "hidden":
                hidden_count += 1
                continue
            visible_total += 1
            if tc_status.lower() in {"pass", "passed", "accepted", "ok"}:
                visible_passed += 1
            t = item.get("time")
            bt = item.get("best_time")
            pr = item.get("precision_ratio")
            sc = item.get("score")
            if isinstance(t, (int, float)):
                total_time += float(t)
            if isinstance(bt, (int, float)):
                total_best += float(bt)
                has_best = True
            rows.append([
                str(idx),
                tc_status,
                f"{float(t):.3f}" if isinstance(t, (int, float)) else "-",
                f"{float(bt):.3f}" if isinstance(bt, (int, float)) else "-",
                f"{float(pr) * 100:.0f}%" if isinstance(pr, (int, float)) else "-",
                f"{float(sc):.2f}" if isinstance(sc, (int, float)) else "-",
            ])
        lines.append(
            f"测例统计: 公开点通过 {visible_passed}/{visible_total}"
            + (
                f" | 隐藏点 {hidden_count} 个 (状态: Hidden，终榜权重 90%)"
                if hidden_count > 0
                else ""
            )
        )
        if rows:
            lines.append("")
            lines.append(format_table(headers, rows))
            summary_line = f"公开点合计耗时: {total_time:.3f} ms"
            if has_best and total_best > 0:
                summary_line += f" | best_time 合计: {total_best:.3f} ms ({total_time / total_best:.2f}x)"
            lines.append(summary_line)

    logs = _extract_logs(submission)
    if logs:
        lines.append("")
        lines.append("判题日志 / 报错详情:")
        for key, text in logs:
            lines.append(f"--- {key} ---")
            lines.append(text)

    for idx, item in enumerate(results or [], start=1):
        if not isinstance(item, dict):
            continue
        tc_msg = item.get("error") or item.get("message") or item.get("msg") or item.get("log")
        if isinstance(tc_msg, str) and tc_msg.strip():
            lines.append(f"Case {idx} 日志: {tc_msg.strip()}")

    return "\n".join(lines)


def poll_submission(
    client: CannJudgeClient,
    submission_id: str,
    user_id: str | None,
    poll_interval: float = 3.0,
    timeout: float = 600.0,
) -> dict[str, Any]:
    """Poll submission until terminal state or timeout."""
    start = time.monotonic()
    last_status = None
    while True:
        sub = client.get_submission(submission_id, user_id=user_id)
        status = str(sub.get("status") or "")
        elapsed = time.monotonic() - start
        if status != last_status:
            print(f"[{elapsed:5.1f}s] 当前状态: {status or 'Pending'} ...", flush=True)
            last_status = status
        if is_terminal_status(status):
            return sub
        if elapsed >= timeout:
            raise CannJudgeError(f"等待判题超时 ({timeout:.0f}s)，最后状态: {status}")
        time.sleep(poll_interval)


def handle_board(args: argparse.Namespace, client: CannJudgeClient, config: dict[str, str]) -> int:
    contest_id = config["contest_id"]
    identity = resolve_user_identity(client, config)
    problems = client.get_problems(contest_id)
    contest_summary: dict[str, Any] = {}
    contest_info: dict[str, Any] = {}
    with contextlib.suppress(CannJudgeError):
        contest_summary = client.get_contest_summary(contest_id)
    with contextlib.suppress(CannJudgeError):
        contest_info = client.get_contest(contest_id)

    def run_once() -> int:
        quota: dict[str, Any] | None = None
        if config.get("auth_token"):
            with contextlib.suppress(CannJudgeError):
                quota = client.get_quota(contest_id)

        if args.problem:
            problem = match_problem(problems, query=args.problem)
            summary = fetch_problem_board(
                client, problem, identity, top_n=args.top, find_user=True
            )
            if args.json:
                print(json.dumps(asdict(summary), ensure_ascii=False, indent=2))
            else:
                print(render_problem_detail(summary, top_n=args.top))
            return 0

        prev_snapshot = None if args.no_snapshot else load_previous_snapshot()
        max_workers = max(1, min(args.workers, 8))
        summaries: list[ProblemBoardSummary] = []
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = {
                pool.submit(
                    fetch_problem_board,
                    client,
                    prob,
                    identity,
                    args.top,
                    True,
                ): prob
                for prob in problems
            }
            for fut in as_completed(futures):
                summaries.append(fut.result())

        if args.json:
            payload = {
                "generated_at": datetime.now().isoformat(timespec="seconds"),
                "contest_summary": contest_summary,
                "quota": quota,
                "problems": [
                    {k: v for k, v in asdict(s).items() if k not in {"rows", "my_row", "testcases"}}
                    for s in sort_summaries(summaries, args.sort)
                ],
            }
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(
                render_board_report(
                    summaries,
                    contest_summary,
                    quota,
                    identity,
                    prev_snapshot,
                    sort_key=args.sort,
                    contest_info=contest_info,
                )
            )

        if args.md:
            md_path = Path(args.md)
            md_path.parent.mkdir(parents=True, exist_ok=True)
            md_content = render_markdown_report(
                summaries, contest_summary, identity, sort_key=args.sort
            )
            md_path.write_text(md_content, encoding="utf-8")
            print(f"\n已导出 Markdown 战报: {md_path}")

        if not args.no_snapshot:
            save_snapshot(summaries, contest_id, contest_summary)
        return 0

    if args.watch and args.watch > 0:
        try:
            while True:
                run_once()
                print(f"\n--- {args.watch} 秒后自动刷新 (Ctrl+C 退出) ---\n", flush=True)
                time.sleep(args.watch)
        except KeyboardInterrupt:
            print("\n已停止监控。")
            return 0
    return run_once()


def handle_submit(args: argparse.Namespace, client: CannJudgeClient, config: dict[str, str]) -> int:
    contest_id = config["contest_id"]
    target_dir = Path(args.dir)
    code_dir = resolve_code_dir(target_dir)
    problems = client.get_problems(contest_id)
    problem = match_problem(problems, query=args.problem, directory=target_dir)
    identity = resolve_user_identity(client, config)

    template_files: list[dict[str, Any]] | None = None
    if config.get("auth_token") and identity.user_id:
        with contextlib.suppress(CannJudgeError):
            tpl_resp = client.get_template(str(problem["_id"]), identity.user_id)
            tpl_data = tpl_resp.get("data")
            if isinstance(tpl_data, dict) and isinstance(tpl_data.get("files"), list):
                template_files = tpl_data["files"]

    files, shortcuts = collect_submission_files(
        code_dir,
        template_files=template_files,
        allow_missing=args.allow_missing,
        problem_slug=str(problem.get("canonical_name") or problem.get("name") or ""),
        allow_extra=args.allow_extra,
    )

    rank_tc = int(problem.get("ranking_testcase_count") or 0)
    total_tc = int(problem.get("total_testcase_count") or rank_tc)
    hidden_tc = max(0, total_tc - rank_tc)
    print(f"目标题目: [{problem.get('ID')}] {problem.get('title')} ({problem.get('name')})")
    if total_tc > 0:
        print(f"测例构成: 公开排榜 {rank_tc} 例 + 隐藏终榜 {hidden_tc} 例 (隐藏点占终榜权重 90%)")
    print(f"源码目录: {code_dir}")
    print("将提交以下文件:")
    for f in files:
        content = f["content"]
        line_cnt = len(content.splitlines())
        byte_cnt = len(content.encode("utf-8"))
        print(f"  - {f['path']} ({line_cnt} 行, {byte_cnt} bytes)")
    shortcut_status = ", ".join(
        f"{k}={'OK' if shortcuts.get(k) else 'EMPTY'}"
        for k in ("host_cpp", "kernel_cpp", "tiling_h", "tiling_key_h")
    )
    print(f"快捷字段: {shortcut_status}")

    if config.get("auth_token"):
        with contextlib.suppress(CannJudgeError):
            quota = client.get_quota(contest_id)
            if "used" in quota and "limit" in quota:
                print(f"今日提交配额: {quota['used']}/{quota['limit']}")

    if args.dry_run:
        print("\n[--dry-run] 演习完成，未向服务器发送提交请求。")
        return 0

    if not config.get("auth_token"):
        raise CannJudgeError(
            "未配置 CANNJUDGE_AUTH，无法提交代码。请将 skill 目录下的 .env.example 复制为 .env，"
            "并设置 CANNJUDGE_AUTH=<cookie值>（也可配置在工作区根目录 .env）。"
        )
    if not identity.user_id:
        raise CannJudgeError(
            "无法解析当前用户的 MongoDB userId。请在 .env 中补充 CANNJUDGE_USER_ID=<你的_id>。"
        )

    resp = client.submit_solution(
        problem_id=str(problem["_id"]),
        problem_name=str(problem["name"]),
        user_id=identity.user_id,
        files=files,
        shortcut_fields=shortcuts,
    )
    if resp.get("code", 0) != 0:
        raise CannJudgeError(f"提交失败: {resp.get('msg') or resp}")

    data = resp.get("data") if isinstance(resp.get("data"), dict) else {}
    submission_id = str(data.get("submissionId") or resp.get("submissionId") or "")
    if not submission_id:
        raise CannJudgeError(f"提交接口未返回 submissionId: {resp}")

    print(f"\n提交成功! submissionId = {submission_id}")
    if args.no_wait:
        print(
            "稍后可使用以下命令查询结果: "
            f"uv run python .agents/skills/ascend-c-910b/scripts/cannjudge_cli.py status {submission_id}"
        )
        return 0

    sub = poll_submission(
        client,
        submission_id,
        user_id=identity.user_id,
        poll_interval=args.poll_interval,
        timeout=args.timeout,
    )
    print("")
    print(render_submission_result(sub))

    if str(sub.get("status") or "").lower() == "pass":
        with contextlib.suppress(CannJudgeError):
            board = fetch_problem_board(client, problem, identity, top_n=10, find_user=True)
            print("")
            print(
                f"当前榜单位置: #{board.my_rank}/{board.total_passed} | "
                f"得分: {_fmt_score(board.my_score)} | Top3: {_fmt_score(board.top3_score)} "
                f"(距Top3: {_fmt_gap(board.gap_to_top3)}) | 榜一: {_fmt_score(board.top1_score)} "
                f"(距榜一: {_fmt_gap(board.gap_to_top1)})"
            )
        return 0
    return 1


def handle_status(args: argparse.Namespace, client: CannJudgeClient, config: dict[str, str]) -> int:
    identity = resolve_user_identity(client, config)
    if args.wait:
        sub = poll_submission(
            client,
            args.submission_id,
            user_id=identity.user_id,
            poll_interval=args.poll_interval,
            timeout=args.timeout,
        )
    else:
        sub = client.get_submission(args.submission_id, user_id=identity.user_id)

    if args.json:
        print(json.dumps(sub, ensure_ascii=False, indent=2))
    else:
        print(render_submission_result(sub))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cannjudge_cli.py",
        description="CANNJudge 2026 制造行业算子专场 CLI (读榜分析 + 一键提交)",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # board
    p_board = subparsers.add_parser("board", help="拉取 15 题实时榜单与差距分析")
    p_board.add_argument("--problem", help="仅查看指定题目的 TopN 与逐 Case 耗时对比 (ID/英文名)")
    p_board.add_argument("--top", type=int, default=20, help="单题详情展示前 N 名 (默认 20)")
    p_board.add_argument(
        "--sort",
        choices=("id", "top3", "gap", "score", "rank", "pass"),
        default="id",
        help="汇总表排序方式: id | top3(按距Top3排序) | gap | score | rank | pass (默认 id)",
    )
    p_board.add_argument("--watch", type=int, default=0, help="每隔 N 秒自动刷新一次")
    p_board.add_argument("--md", help="导出 Markdown 战报到指定文件路径")
    p_board.add_argument("--json", action="store_true", help="以 JSON 格式输出")
    p_board.add_argument("--no-snapshot", action="store_true", help="不读写本地历史快照")
    p_board.add_argument("--workers", type=int, default=5, help="并发拉取榜单线程数 (默认 5)")
    p_board.add_argument("--contest-id", help="覆盖默认赛事 ID")
    p_board.add_argument(
        "--env-file",
        default=None,
        help="自定义 .env 路径（默认优先读取 skill 目录 .env，回退工作区根目录 .env）",
    )

    # submit
    p_submit = subparsers.add_parser("submit", help="打包本地 op_host/op_kernel 并提交评测")
    p_submit.add_argument("dir", help="题目模板根目录或 code/ 目录路径")
    p_submit.add_argument("--problem", help="显式指定题目 ID 或名称 (默认按目录名自动识别)")
    p_submit.add_argument("--dry-run", action="store_true", help="仅检查匹配与文件清单，不实际提交")
    p_submit.add_argument("--no-wait", action="store_true", help="提交后不等待判题结果")
    p_submit.add_argument("--poll-interval", type=float, default=3.0, help="轮询间隔秒数 (默认 3.0)")
    p_submit.add_argument("--timeout", type=float, default=600.0, help="轮询超时秒数 (默认 600)")
    p_submit.add_argument("--allow-missing", action="store_true", help="缺少模板文件时仍允许提交")
    p_submit.add_argument("--allow-extra", action="store_true", help="允许提交非模板的多余 .cpp 编译单元")
    p_submit.add_argument("--contest-id", help="覆盖默认赛事 ID")
    p_submit.add_argument(
        "--env-file",
        default=None,
        help="自定义 .env 路径（默认优先读取 skill 目录 .env，回退工作区根目录 .env）",
    )

    # status
    p_status = subparsers.add_parser("status", help="查询或轮询已有 submissionId 的评测结果")
    p_status.add_argument("submission_id", help="提交记录 _id")
    p_status.add_argument("--wait", action="store_true", help="持续轮询直到评测完成")
    p_status.add_argument("--poll-interval", type=float, default=3.0, help="轮询间隔秒数 (默认 3.0)")
    p_status.add_argument("--timeout", type=float, default=600.0, help="轮询超时秒数 (默认 600)")
    p_status.add_argument("--json", action="store_true", help="以 JSON 格式输出")
    p_status.add_argument("--contest-id", help="覆盖默认赛事 ID")
    p_status.add_argument(
        "--env-file",
        default=None,
        help="自定义 .env 路径（默认优先读取 skill 目录 .env，回退工作区根目录 .env）",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    configure_console()
    parser = build_parser()
    args = parser.parse_args(argv)
    env_path = Path(args.env_file) if args.env_file else None
    config = load_runtime_config(env_path, getattr(args, "contest_id", None))
    client = CannJudgeClient(base_url=config["base_url"], auth_token=config["auth_token"] or None)

    try:
        match args.command:
            case "board":
                return handle_board(args, client, config)
            case "submit":
                return handle_submit(args, client, config)
            case "status":
                return handle_status(args, client, config)
            case _:
                parser.print_help()
                return 2
    except CannJudgeError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
