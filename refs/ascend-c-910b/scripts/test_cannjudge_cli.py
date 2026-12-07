from __future__ import annotations

import base64
import dataclasses
import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cannjudge_cli as cli

REPO_ROOT = cli.find_repo_root(Path(__file__).resolve().parent)


def _make_fake_jwt(payload: dict[str, Any]) -> str:
    header = base64.urlsafe_b64encode(b'{"alg":"HS256","typ":"JWT"}').decode("ascii").rstrip("=")
    body = (
        base64.urlsafe_b64encode(json.dumps(payload).encode("utf-8"))
        .decode("ascii")
        .rstrip("=")
    )
    return f"{header}.{body}.fakesig"


def test_env_parsing_and_auth_normalization(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CANNJUDGE_AUTH", raising=False)
    monkeypatch.delenv("CANNJUDGE_USER_ID", raising=False)
    monkeypatch.delenv("CANNJUDGE_NICKNAME", raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text(
        "# comment\n"
        'CANNJUDGE_AUTH="cannjudge_auth=abc.def.ghi; Path=/; HttpOnly"\n'
        "export CANNJUDGE_USER_ID='0123456789abcdef01234567'\n"
        "CANNJUDGE_NICKNAME=tester_one\n",
        encoding="utf-8",
    )

    cfg = cli.load_runtime_config(env_file)
    assert cfg["auth_token"] == "abc.def.ghi"
    assert cfg["user_id"] == "0123456789abcdef01234567"
    assert cfg["nickname"] == "tester_one"
    assert cfg["contest_id"] == cli.DEFAULT_CONTEST_ID
    assert cli.normalize_auth_token("your_cannjudge_auth_jwt_here") is None


def test_jwt_decode_and_identity_resolution() -> None:
    oid = "0123456789abcdef01234567"
    token_with_oid = _make_fake_jwt({"_id": oid, "ID": 17942, "nickname": "alice"})
    assert cli.decode_jwt_payload(token_with_oid)["_id"] == oid

    class DummyClient(cli.CannJudgeClient):
        def get_user_me(self, numeric_id: int) -> dict[str, Any]:
            return {"_id": oid, "ID": numeric_id, "nickname": "bob"}

    # JWT with oid directly
    ident1 = cli.resolve_user_identity(
        DummyClient(),
        {"auth_token": token_with_oid, "user_id": "", "nickname": ""},
    )
    assert ident1.user_id == oid
    assert ident1.numeric_id == 17942
    assert ident1.nickname == "alice"

    # JWT with only numeric ID -> resolves via /api/users/me/{numeric_id}
    token_num_only = _make_fake_jwt({"id": 17942})
    ident2 = cli.resolve_user_identity(
        DummyClient(),
        {"auth_token": token_num_only, "user_id": "", "nickname": ""},
    )
    assert ident2.user_id == oid
    assert ident2.numeric_id == 17942
    assert ident2.nickname == "bob"

    # 2-part `<base64url(payload)>.<sig>` token with `"uid"`
    payload_b64 = (
        base64.urlsafe_b64encode(json.dumps({"uid": oid, "exp": 1796641210370}).encode("utf-8"))
        .decode("ascii")
        .rstrip("=")
    )
    two_part_token = f"{payload_b64}.fakesig123"
    assert cli.decode_jwt_payload(two_part_token)["uid"] == oid
    ident3 = cli.resolve_user_identity(
        DummyClient(),
        {"auth_token": two_part_token, "user_id": "", "nickname": ""},
    )
    assert ident3.user_id == oid


def test_collect_files_on_real_templates() -> None:
    fps_dir = REPO_ROOT / "FurthestPointSample_problem_3158_template"
    bq_dir = REPO_ROOT / "BallQuery_problem_3159_template"
    assert fps_dir.is_dir()
    assert bq_dir.is_dir()

    fps_code = cli.resolve_code_dir(fps_dir)
    fps_files, fps_shortcuts = cli.collect_submission_files(
        fps_code, problem_slug="furthestpointsample"
    )
    fps_paths = {f["path"] for f in fps_files}
    fps_core = {
        "op_host/furthest_point_sample.cpp",
        "op_kernel/furthest_point_sample.cpp",
        "op_kernel/furthest_point_sample_tiling.h",
        "op_kernel/tiling_key_furthest_point_sample.h",
    }
    assert fps_core.issubset(fps_paths)
    assert all(p.endswith(".h") for p in fps_paths - fps_core)
    assert all(bool(fps_shortcuts[k]) for k in ("host_cpp", "kernel_cpp", "tiling_h", "tiling_key_h"))
    assert all("\r\n" not in f["content"] for f in fps_files)

    # BallQuery has a populated build/ directory; verify build/ and CMakeLists.txt are excluded.
    bq_code = cli.resolve_code_dir(bq_dir / "code")
    bq_files, bq_shortcuts = cli.collect_submission_files(bq_code, problem_slug="ballquery")
    bq_paths = {f["path"] for f in bq_files}
    bq_core = {
        "op_host/ball_query.cpp",
        "op_kernel/ball_query.cpp",
        "op_kernel/ball_query_tiling.h",
        "op_kernel/tiling_key_ball_query.h",
    }
    assert bq_core.issubset(bq_paths)
    assert all(p.endswith(".h") for p in bq_paths - bq_core)
    assert all("build/" not in p and "CMakeLists.txt" not in p for p in bq_paths)
    assert "BallQueryTilingData" in bq_shortcuts["tiling_h"]
    assert "ASCENDC_TPL_ARGS_DECL" in bq_shortcuts["tiling_key_h"]
    assert "TilingFunc" in bq_shortcuts["host_cpp"]
    assert "ball_query" in bq_shortcuts["kernel_cpp"]


def test_problem_matching() -> None:
    problems = [
        {
            "_id": "6af1c8736bd0f9be37971169",
            "ID": 3158,
            "name": "furthestpointsample",
            "canonical_name": "furthestpointsample",
            "title": "点云计算：FurthestPointSample",
        },
        {
            "_id": "6af1c92b6bd0f9be3798a712",
            "ID": 3159,
            "name": "ballquery",
            "canonical_name": "ballquery",
            "title": "点云计算：BallQuery",
        },
        {
            "_id": "6af6cbd36bd0f9be37ba0aae",
            "ID": 3201,
            "name": "complexexp__v2",
            "canonical_name": "complexexp",
            "title": "仿真计算：ComplexExp",
        },
    ]

    assert cli.match_problem(problems, directory=Path("FurthestPointSample_problem_3158_template"))["ID"] == 3158
    assert cli.match_problem(problems, directory=Path("BallQuery_problem_3159_template"))["ID"] == 3159
    assert cli.match_problem(problems, query="3201")["canonical_name"] == "complexexp"
    assert cli.match_problem(problems, query="complexexp")["ID"] == 3201
    assert cli.match_problem(problems, query="BallQuery")["ID"] == 3159


def test_ranking_pagination_gaps_and_snapshot_diff(tmp_path: Path) -> None:
    prob = {
        "_id": "p_bq",
        "ID": 3159,
        "name": "ballquery",
        "canonical_name": "ballquery",
        "title": "点云计算：BallQuery",
        "difficulty": 1,
        "ranking_testcase_count": 8,
        "total_testcase_count": 18,
    }
    testcases = [{"_id": "tc1", "ID": 25175, "tbest": 3.0}, {"_id": "tc2", "ID": 25176, "tbest": 4.0}]
    page1_rows = [
        {
            "rank": i,
            "user_id": f"u{i}",
            "user": {"_id": f"u{i}", "nickname": f"user{i}", "ID": 100 + i},
            "score": 100.0 - i,
            "status": "Pass",
            "result": [{"testcase_id": "tc1", "time": 3.1}, {"testcase_id": "tc2", "time": 4.2}],
        }
        for i in range(1, 21)
    ]
    page2_rows = [
        {
            "rank": 25,
            "user_id": "me_oid",
            "user": {"_id": "me_oid", "nickname": "me_nick", "ID": 17942},
            "score": 70.0,
            "status": "Pass",
            "result": [{"testcase_id": "tc1", "time": 6.0}, {"testcase_id": "tc2", "time": 8.0}],
        }
    ]

    class PagedClient(cli.CannJudgeClient):
        def get_ranking_page(self, problem_id: str, page: int = 1, size: int = 100) -> dict[str, Any]:
            rows = page1_rows if page == 1 else page2_rows
            return {"total": 25, "pages": 2, "current": page, "size": 20, "rows": rows, "testcases": testcases}

    ident = cli.UserIdentity(user_id="me_oid", numeric_id=17942, nickname="me_nick")
    summary = cli.fetch_problem_board(PagedClient(), prob, ident)
    assert summary.my_rank == 25
    assert summary.my_score == 70.0
    assert summary.top1_score == 99.0
    assert summary.top2_score == 98.0
    assert summary.top3_score == 97.0
    assert summary.top10_score == 90.0
    assert summary.top20_score == 80.0
    assert summary.gap_to_top1 == 29.0
    assert summary.gap_to_top3 == 27.0
    assert summary.gap_to_top10 == 20.0
    assert summary.ranking_testcase_count == 8
    assert summary.total_testcase_count == 18
    assert summary.my_time_sum == pytest.approx(14.0)
    assert summary.tbest_sum == pytest.approx(7.0)

    snap_path = tmp_path / "board_latest.json"
    cli.save_snapshot(
        [dataclasses.replace(summary, my_rank=30, top1_score=98.0)],
        cli.DEFAULT_CONTEST_ID,
        {"problemCount": 15},
        path=snap_path,
    )
    prev = cli.load_previous_snapshot(snap_path)
    assert cli.compute_rank_delta(summary, prev) == " (↑5)"
    assert cli.compute_top1_delta(summary, prev) == " (+1.00)"

    md = cli.render_markdown_report([summary], {"problemCount": 15, "participantCount": 390, "submissionCount": 52648}, ident)
    assert "| 3159 | BallQuery | 1 | 25 | #25/25 | 70.00 | 99.00 | 90.00 | 80.00 | -29.00 | 2.00x |" in md
    assert "获奖" not in md

    board_txt = cli.render_board_report([summary], {"problemCount": 15}, None, ident, prev)
    assert "获奖" not in board_txt
    assert "赛制红线" not in board_txt
    assert "冲奖优先建议" not in board_txt

    detail_txt = cli.render_problem_detail(summary)
    assert "获奖线" not in detail_txt
    assert "距Top3:" in detail_txt


def test_submit_payload_schema_and_polling_terminal_states(monkeypatch: pytest.MonkeyPatch) -> None:
    captured_requests: list[tuple[str, str, dict[str, Any] | None]] = []
    poll_states = iter(["Pending", "Compiling", "Pass"])

    class MockClient(cli.CannJudgeClient):
        def request_json(
            self,
            method: str,
            path: str,
            payload: dict[str, Any] | None = None,
            extra_headers: dict[str, str] | None = None,
        ) -> Any:
            captured_requests.append((method, path, payload))
            if path == "/api/submissions/submit":
                return {"code": 0, "msg": "success", "data": {"submissionId": "sub_123"}}
            status = next(poll_states)
            return {
                "_id": "sub_123",
                "ID": 999,
                "status": status,
                "result": [{"testcase_id": "tc1", "time": 3.5, "precision_ratio": 1, "testcase_status": status, "score": 0, "best_time": 3.0}],
            }

    client = MockClient(auth_token="dummy")
    files = [
        {"path": "op_host/ball_query.cpp", "content": "host"},
        {"path": "op_kernel/ball_query.cpp", "content": "kernel"},
    ]
    shortcuts = {"host_cpp": "host", "kernel_cpp": "kernel", "tiling_h": "th", "tiling_key_h": "tkh"}
    resp = client.submit_solution("prob_oid", "ballquery", "user_oid", files, shortcuts)
    assert resp["data"]["submissionId"] == "sub_123"

    _, submit_path, submit_payload = captured_requests[0]
    assert submit_path == "/api/submissions/submit"
    assert submit_payload is not None
    assert set(submit_payload.keys()) == {
        "problemId",
        "userId",
        "files",
        "host_cpp",
        "kernel_cpp",
        "tiling_h",
        "tiling_key_h",
    }

    monkeypatch.setattr(cli.time, "sleep", lambda _s: None)
    final_sub = cli.poll_submission(client, "sub_123", user_id="user_oid", poll_interval=0.01, timeout=10.0)
    assert final_sub["status"] == "Pass"
    assert cli.is_terminal_status("Pass") is True
    assert cli.is_terminal_status("Failed") is True
    assert cli.is_terminal_status("Compiling") is False


def test_find_repo_root_upward_discovery(tmp_path: Path) -> None:
    nested = tmp_path / ".agents" / "skills" / "ascend-c-910b" / "scripts"
    nested.mkdir(parents=True)
    (tmp_path / "pyproject.toml").write_text("[project]\nname = 'demo'\n", encoding="utf-8")
    assert cli.find_repo_root(nested) == tmp_path.resolve()

    # `.env` takes priority over outer markers when present inside a sub-root
    sub_root = tmp_path / "sub"
    deep = sub_root / "a" / "b"
    deep.mkdir(parents=True)
    (sub_root / ".env").write_text("CANNJUDGE_AUTH=test\n", encoding="utf-8")
    assert cli.find_repo_root(deep) == sub_root.resolve()


def test_extra_cpp_blocked_and_hidden_testcases_rendered(tmp_path: Path) -> None:
    code = tmp_path / "code"
    (code / "op_host").mkdir(parents=True)
    (code / "op_kernel").mkdir(parents=True)
    (code / "op_host" / "demo.cpp").write_text("int h = 1;\n", encoding="utf-8")
    (code / "op_kernel" / "demo.cpp").write_text("int k = 1;\n", encoding="utf-8")
    (code / "op_kernel" / "demo_small.h").write_text("#pragma once\n", encoding="utf-8")
    (code / "op_host" / "demo_strategy.h").write_text("#pragma once\n", encoding="utf-8")

    # Flat .h split files in op_kernel/ and op_host/ must be accepted cleanly
    files, _ = cli.collect_submission_files(code, problem_slug="demo")
    paths = {f["path"] for f in files}
    assert "op_kernel/demo_small.h" in paths
    assert "op_host/demo_strategy.h" in paths

    # Extra .cpp backup file must be blocked
    bak_cpp = code / "op_kernel" / "demo_bak.cpp"
    bak_cpp.write_text("int k = 2;\n", encoding="utf-8")
    with pytest.raises(cli.CannJudgeError, match="多余编译单元"):
        cli.collect_submission_files(code, problem_slug="demo")
    bak_cpp.unlink()

    # User-created .hpp file must be blocked (CANNJudge backend allows only .h)
    bad_hpp = code / "op_kernel" / "demo_bad.hpp"
    bad_hpp.write_text("#pragma once\n", encoding="utf-8")
    with pytest.raises(cli.CannJudgeError, match="扩展名规范"):
        cli.collect_submission_files(code, problem_slug="demo")
    bad_hpp.unlink()

    # Nested subdirectory header must be blocked (CANNJudge requires flat 2-segment paths)
    (code / "op_kernel" / "detail").mkdir()
    (code / "op_kernel" / "detail" / "helper.h").write_text("#pragma once\n", encoding="utf-8")
    with pytest.raises(cli.CannJudgeError, match="子目录源码文件"):
        cli.collect_submission_files(code, problem_slug="demo")

    sub_text = cli.render_submission_result({
        "_id": "s1",
        "ID": 101,
        "status": "Pass",
        "hidden_review_required": True,
        "problem": {"ID": 3159, "title": "BallQuery"},
        "result": [
            {"testcase_status": "Pass", "time": 2.5, "best_time": 2.0, "precision_ratio": 1.0, "score": 80.0},
            {"testcase_status": "Hidden", "time": None, "score": 0},
            {"testcase_status": "Hidden", "time": None, "score": 0},
        ],
    })
    assert "公开点通过 1/1" in sub_text
    assert "隐藏点 2 个" in sub_text
    assert "隐藏测试点评测失败" in sub_text


def test_skill_env_priority_and_workspace_fallback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("CANNJUDGE_AUTH", "CANNJUDGE_USER_ID", "CANNJUDGE_NICKNAME", "CANNJUDGE_CONTEST_ID"):
        monkeypatch.delenv(key, raising=False)

    skill_dir = tmp_path / "skill"
    repo_root = tmp_path / "workspace"
    skill_dir.mkdir()
    repo_root.mkdir()
    monkeypatch.setattr(cli, "SKILL_DIR", skill_dir)
    monkeypatch.setattr(cli, "REPO_ROOT", repo_root)

    # 1. Fallback to workspace root .env when skill/.env does not exist
    (repo_root / ".env").write_text(
        "CANNJUDGE_AUTH=root_token\nCANNJUDGE_NICKNAME=root_user\n",
        encoding="utf-8",
    )
    cfg_fallback = cli.load_runtime_config(None)
    assert cfg_fallback["auth_token"] == "root_token"
    assert cfg_fallback["nickname"] == "root_user"

    # 2. skill/.env takes priority over workspace root .env while inheriting unset keys
    (skill_dir / ".env").write_text("CANNJUDGE_AUTH=skill_token\n", encoding="utf-8")
    cfg_skill = cli.load_runtime_config(None)
    assert cfg_skill["auth_token"] == "skill_token"
    assert cfg_skill["nickname"] == "root_user"

    # 3. Process environment overrides both .env files
    monkeypatch.setenv("CANNJUDGE_AUTH", "env_token")
    cfg_env = cli.load_runtime_config(None)
    assert cfg_env["auth_token"] == "env_token"
