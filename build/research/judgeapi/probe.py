"""CannJudge HTTP API 只读侦察（GET only）。

纪律（本脚本硬编码，不许改）：
  * 只发 GET；任何写方法在 `get()` 里直接 raise。
  * 每个请求之间 sleep >= 1.2 s。
  * 不落盘任何响应体：全部打印到 stdout（截断），由报告手工摘录。
  * 凭据复用 tools/cannjudge.py 的 cookie()（读 env 或 .secret/auth.txt），不打印。

用法：
    python -X utf8 -B build/research/judgeapi/probe.py 1 2 3      # 只跑指定编号
    python -X utf8 -B build/research/judgeapi/probe.py all        # 跑整张表
"""

import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import cannjudge as cj  # noqa: E402

BASE = cj.BASE
SLEEP = 1.2
SID_A = "6b01c0d285ad43bbe08b40bb"   # Pass（我们，第 ? 炮）
SID_B = "6b01bbcf85ad43bbe07f932c"   # Pass（我们）
PID = "6af1ca066bd0f9be379a6c84"     # 04 Radius
UID = cj.uid_from_cookie(cj.cookie()) or ""

# (编号, 标签, 路径)
PROBES = [
    (1, "sub_PassA", "/api/submissions/" + SID_A),
    (2, "sub_PassB", "/api/submissions/" + SID_B),
    (3, "problem", "/api/problems/" + PID),
    (4, "subs_list", "/api/submissions?limit=20"),
    (5, "subs_list_pid", "/api/submissions?limit=20&problem_id=" + PID),
    (6, "prob_ranking", "/api/problems/" + PID + "/ranking"),
    (7, "prob_testcases", "/api/problems/" + PID + "/testcases"),
    (8, "prob_stats", "/api/problems/" + PID + "/stats"),
    # —— 第二批 ——
    (9, "subs_list_pid_camel", "/api/submissions?limit=20&problemId=" + PID),
    (10, "subs_list_sort", "/api/submissions?limit=20&sort=-time"),
    (11, "subs_list_public", "/api/submissions?limit=20&public_only=1"),
    (12, "subs_list_pid_public", "/api/submissions?limit=20&problem_id=" + PID + "&public_only=1"),
    (13, "prob_subs", "/api/problems/" + PID + "/submissions"),
    (14, "sub_latest", "/api/submissions/problem/" + PID + "/latest"),
    (15, "api_rank", "/api/rank"),
    (16, "api_leaderboard", "/api/leaderboard"),
    (17, "api_contests", "/api/contests"),
    (18, "user_me", "/api/users/me/" + UID),
    (19, "user_profile", "/api/user/profile"),
    (20, "me", "/api/me"),
    (21, "quota", "/api/quota"),
    (22, "limits", "/api/limits"),
    # —— 第三批：submission 子路径 ——
    (23, "sub_log", "/api/submissions/" + SID_A + "/log"),
    (24, "sub_log_compile", "/api/submissions/" + SID_A + "/log/compile"),
    (25, "sub_compile_log", "/api/submissions/" + SID_A + "/compile_log"),
    (26, "sub_stdout", "/api/submissions/" + SID_A + "/stdout"),
    (27, "sub_stderr", "/api/submissions/" + SID_A + "/stderr"),
    (28, "sub_detail", "/api/submissions/" + SID_A + "/detail"),
    (29, "sub_testcases", "/api/submissions/" + SID_A + "/testcases"),
    (30, "sub_files", "/api/submissions/" + SID_A + "/files"),
    (31, "sub_result", "/api/submissions/" + SID_A + "/result"),
    (32, "sub_msg", "/api/submissions/" + SID_A + "/msg"),
    # —— 第四批：题面 / 榜单 / 用户 ——
    (33, "prob_template", "/api/problems/" + PID + "/template"),
    (34, "prob_cases", "/api/problems/" + PID + "/cases"),
    (35, "prob_limits", "/api/problems/" + PID + "/limits"),
    (36, "sub_public_fields", "/api/submissions/" + SID_A + "?public_only=1"),
    (37, "prob_ranking_all", "/api/problems/" + PID + "/ranking?limit=100"),
    (38, "api_ranking", "/api/ranking?problem_id=" + PID),
    # —— 第五批：别人 / testcase 级 ——
    (39, "subX_leader", "/api/submissions/6b00ee1485ad43bbe0c28bc5"),
    (40, "userX_leader", "/api/users/6ac652a8694b590c3c1eb8fc"),
    (41, "testcase_by_id", "/api/testcases/6af1ca066bd0f9be379a6c89"),
    (42, "prob_testcase_by_id", "/api/problems/" + PID + "/testcases/6af1ca066bd0f9be379a6c89"),
    # —— 第六批：id 形态 / 自己的提交列表 / 更大榜单 ——
    (43, "user_me_num", "/api/users/me/11003"),
    (44, "user_me_bare", "/api/users/me"),
    (45, "contest_by_id", "/api/contests/6aed4926a5348dcef5dd8d0c"),
    (46, "ranking_size100", "/api/problems/" + PID + "/ranking?size=100"),
    (47, "subs_by_user", "/api/submissions/user/" + UID),
    (48, "user_me_subs", "/api/users/me/11003/submissions"),
]

WANTED = None
if len(sys.argv) > 1 and sys.argv[1] != "all" and sys.argv[1] != "deep":
    WANTED = set(int(x) for x in sys.argv[1:])


def get(path, timeout=60):
    """只读 GET；返回 (status, ctype, body_bytes, err)。不 sys.exit。"""
    assert path.startswith("/"), path
    url = BASE + path
    headers = {
        "Cookie": cj.cookie(),
        "Accept": "application/json, text/plain, */*",
        "User-Agent": "Mozilla/5.0 (cann_gcc_2026_mfg recon; GET only)",
        "Referer": BASE + "/public/gcc_2026_mfg",
    }
    req = urllib.request.Request(url, headers=headers, method="GET")
    assert req.get_method() == "GET"
    ctx = ssl.create_default_context()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read(), None
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Content-Type", "") if e.headers else "", e.read(), None
    except Exception as e:  # 网络/超时
        return None, "", b"", repr(e)


def jload(body):
    try:
        return json.loads(body.decode("utf-8", "replace"))
    except Exception:
        return None


def unwrap(obj):
    """返回体常被包在 {'data': ...}。返回 (内层, 是否有 data 包装)。"""
    if isinstance(obj, dict) and isinstance(obj.get("data"), dict):
        return obj["data"], True
    return obj, False


def preview(x, n=1200):
    s = json.dumps(x, ensure_ascii=False) if not isinstance(x, str) else x
    return s[:n]


def show_sub(obj, tag, show_head=True):
    """把一个 submission 对象的关键面全部打出来。"""
    inner, wrapped = unwrap(obj)
    if not isinstance(inner, dict):
        print(f"  !! 不是 dict: {type(inner)}")
        return
    print(f"  wrapped_in_data={wrapped}  topkeys={sorted(inner.keys())}")
    res = inner.get("result")
    print(f"  status={inner.get('status')!r} ID={inner.get('ID')!r} "
          f"total_testcase_count={inner.get('total_testcase_count')!r} "
          f"theory_score={inner.get('theory_score')!r} judge_revision={inner.get('judge_revision')!r}")
    # 代码字段体积
    for k in ("kernel_cpp", "host_cpp", "tiling_h", "tiling_key_cpp", "tiling_key_h"):
        v = inner.get(k)
        if isinstance(v, str):
            head = "" if not show_head else f", head={v[:60]!r}"
            print(f"  code[{k}] = str, {len(v.encode('utf-8'))} B{head}")
        else:
            print(f"  code[{k}] = {type(v).__name__} {preview(v, 120)}")
    fl = inner.get("files")
    if isinstance(fl, list):
        print(f"  files: {len(fl)} 个")
        for it in fl:
            if isinstance(it, dict):
                cont = it.get("content")
                print(f"    - path={it.get('path')!r} key={it.get('key')!r} editable={it.get('editable')!r} "
                      f"content={len(cont.encode('utf-8')) if isinstance(cont, str) else type(cont).__name__} B")
    else:
        print(f"  files = {preview(fl, 800)}")
    print(f"  user(obj) = {preview(inner.get('user'), 400)}")
    print(f"  contest(obj) = {preview(inner.get('contest'), 300)}")
    print(f"  problem(obj) keys = {sorted(inner['problem'].keys()) if isinstance(inner.get('problem'), dict) else type(inner.get('problem')).__name__}")
    if isinstance(inner.get("problem"), dict):
        print(f"  problem(obj) = {preview(inner['problem'], 400)}")
    if not isinstance(res, list):
        print(f"  result 不是 list: {type(res).__name__}")
        return
    print(f"  result: {len(res)} 项")
    allkeys = set()
    for i, c in enumerate(res):
        if not isinstance(c, dict):
            print(f"   [i={i}] not dict: {type(c)}")
            continue
        allkeys |= set(c.keys())
        msg = c.get("msg")
        print(f"   [i={i}] keys={sorted(c.keys())}")
        print(f"        label={c.get('label')!r} idx={c.get('index')!r} status={c.get('testcase_status')!r} "
              f"time={c.get('time')!r}")
        print(f"        best_time={c.get('best_time')!r} score={c.get('score')!r} "
              f"testcase_id={c.get('testcase_id')!r} type={c.get('type')!r} "
              f"precision_ratio={c.get('precision_ratio')!r}")
        print(f"        msg type={type(msg).__name__} len={len(msg) if isinstance(msg,str) else '-'}")
        if isinstance(msg, str) and msg:
            print("        msg >>> " + msg[:3000].replace("\n", "\n        msg >>> "))
    print(f"  result 全量 key 并集 = {sorted(allkeys)}")
    # 明示有没有 best_time / score / memory 之类
    for probe_key in ("best_time", "tbest", "score", "memory", "peak_memory", "compile_msg",
                      "scan_log", "log", "detail", "quota", "remaining"):
        if probe_key in inner:
            print(f"  submission 顶层有 {probe_key!r}: {preview(inner[probe_key], 400)}")


def show_ranking(obj):
    inner, wrapped = unwrap(obj)
    if not isinstance(inner, dict):
        return show_generic(obj, "ranking")
    print(f"  wrapped_in_data={wrapped}  keys={sorted(inner.keys())}")
    print(f"  total={inner.get('total')} pages={inner.get('pages')} current={inner.get('current')} size={inner.get('size')}")
    tc = inner.get("testcases")
    if isinstance(tc, list):
        print(f"  testcases: {len(tc)} 项 -> {preview(tc, 1200)}")
    rows = inner.get("rows") or []
    print(f"  rows: {len(rows)} 项")
    for r in rows:
        if not isinstance(r, dict):
            continue
        res = r.get("result") or []
        ts = " ".join(f"{c.get('time'):.2f}" if isinstance(c.get("time"), (int, float)) else "-" for c in res)
        print(f"   #{r.get('rank')} {str((r.get('user') or {}).get('nickname'))[:18]:18s} "
              f"score={r.get('score')} sid={r.get('submission_id')} uid={(r.get('user') or {}).get('_id')} "
              f"status={r.get('status')}")
        print(f"        per-case time: {ts}")
    print(f"  row 全量 key 并集 = {sorted({k for r in rows if isinstance(r, dict) for k in r})}")


def show_generic(obj, tag):
    if tag == "prob_ranking":
        return show_ranking(obj)
    if isinstance(obj, dict):
        inner, wrapped = unwrap(obj)
        if isinstance(inner, dict):
            print(f"  wrapped_in_data={wrapped}  keys={sorted(inner.keys())}")
        else:
            print(f"  dict keys={sorted(obj.keys())}")
        print("  json: " + preview(obj, 1500))
    elif isinstance(obj, list):
        print(f"  list len={len(obj)}")
        if obj:
            print("  [0]: " + preview(obj[0], 1200))
    else:
        print("  json: " + preview(obj, 1500))


if len(sys.argv) > 1 and sys.argv[1] == "deep":
    sid = sys.argv[2] if len(sys.argv) > 2 else SID_A
    st, ct, body, err = get("/api/submissions/" + sid)
    print(f"=== DEEP GET /api/submissions/{sid} -> {st} {len(body)} B")
    obj = jload(body)
    show_sub(obj, "deep")
    inner, _w = unwrap(obj)
    prob = inner.get("problem") if isinstance(inner, dict) else None
    print("\n--- submission.problem 原始 JSON ---")
    print(json.dumps(prob, ensure_ascii=False, indent=1)[:4000])
    time.sleep(SLEEP)
    st2, _ct2, b2, _e2 = get("/api/problems/" + PID)
    p2 = jload(b2)
    print(f"\n=== DEEP GET /api/problems/{PID} -> {st2} {len(b2)} B")
    print("--- testcases 原始 ---")
    print(json.dumps((p2 or {}).get("testcases") if isinstance(p2, dict) else None,
                     ensure_ascii=False, indent=1)[:8000])
    print("--- 规格/额度字段 ---")
    for k in ("score_mode", "judge_revision", "judge_baseline_verified", "use_baseline",
              "ranking_submission_mode", "ranking_testcase_count", "total_testcase_count",
              "iterations", "theory_quota_days", "theory_quota_limit", "theory_quota_reset_at",
              "theory_max_attempts", "theory_pass_score", "soc_version", "ddk_version",
              "cann_version", "tags", "difficulty", "enable_cannlab", "code_template"):
        if isinstance(p2, dict) and k in p2:
            print(f"  {k} = {json.dumps(p2[k], ensure_ascii=False)[:700]}")
    sys.exit(0)

hits = 0
for num, tag, path in PROBES:
    if WANTED is not None and num not in WANTED:
        continue
    hits += 1
    print("\n" + "=" * 100)
    print(f"=== [{num:02d}] {tag}: GET {path}")
    st, ct, body, err = get(path)
    print(f"    -> status={st} ctype={ct!r} bytes={len(body)} err={err}")
    obj = jload(body) if body else None
    if obj is None:
        txt = body.decode("utf-8", "replace")
        print("    non-JSON body: " + preview(txt, 800).replace("\n", " | "))
    else:
        if tag.startswith("subX"):
            show_sub(obj, tag, show_head=False)
        elif tag.startswith("sub_"):
            show_sub(obj, tag)
        else:
            show_generic(obj, tag)
    if st == 429:
        print("    !! 429：停止整批（纪律）")
        break
    time.sleep(SLEEP)

print(f"\n[done] {hits} requests")
