"""CANNJudge 客户端（标准库实现）：取模板 / 提交 / 查结果 / 看榜。

凭据只从环境变量 CANNJUDGE_AUTH 读（cookie 串，形如 `cannjudge_auth=...`），不落盘、不入库、不打印。

用法：
    python tools/cannjudge.py template  --problem radius [--out ops/radius/template]
    python tools/cannjudge.py me
    python tools/cannjudge.py submit    --problem radius --dir ops/radius/v1 [--dry]
    python tools/cannjudge.py query     --sid <submissionId> [--wait 180]
    python tools/cannjudge.py latest    --problem radius
    python tools/cannjudge.py rank      --problem radius
"""

import argparse
import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://cannjudge.cn"
TIMEOUT = 60

# 04 Radius / 12 ComplexDiv 的 problem_id（见 data/problems_of_contest.json）
PROBLEMS = {
    "radius": "6af1ca066bd0f9be379a6c84",
    "complexdiv": "6af2d43a6bd0f9be3756251e",
    "gathercoo": "6af1cbe56bd0f9be379e1c23",
    "segmentmincsr": "6af1cdaa6bd0f9be37a1afe1",
}


def problem_id(name):
    return PROBLEMS.get(name, name)


def cookie():
    raw = os.environ.get("CANNJUDGE_AUTH", "").strip()
    if not raw:
        # 本地兜底：仓库根的 .secret/auth.txt（已在 .gitignore 里，不入库）
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        p = os.path.join(here, ".secret", "auth.txt")
        if os.path.isfile(p):
            with open(p, encoding="utf-8-sig") as f:
                raw = f.read().strip()
    if not raw:
        sys.exit("缺凭据：请设置环境变量 CANNJUDGE_AUTH，或写 .secret/auth.txt（cookie 串）")
    if raw.lower().startswith("cookie:"):
        raw = raw.split(":", 1)[1].strip()
    if "=" not in raw:
        raw = "cannjudge_auth=" + raw
    return raw


def uid_from_cookie(raw):
    """从 JWT payload 里读 uid（cannjudge 把用户 ObjectId 放在 uid 字段）。"""
    import base64

    for part in raw.split(";"):
        part = part.strip()
        if not part.startswith("cannjudge_auth="):
            continue
        tok = part.split("=", 1)[1]
        # 这个 cookie 是 `base64(payload).signature`（2 段），不是标准 JWT（3 段）⇒ 逐段试解
        for seg in tok.split("."):
            body = seg + "=" * (-len(seg) % 4)
            try:
                info = json.loads(base64.urlsafe_b64decode(body))
            except Exception:
                continue
            if isinstance(info, dict) and (info.get("uid") or info.get("userId")):
                return info.get("uid") or info.get("userId")
        return None
    return None


def request(method, path, payload=None, raw=False):
    url = BASE + path
    data = None
    headers = {
        "Cookie": cookie(),
        "Accept": "application/json, text/plain, */*",
        "User-Agent": "Mozilla/5.0 (cann_gcc_2026_mfg tool)",
        "Referer": BASE + "/public/gcc_2026_mfg",
    }
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    ctx = ssl.create_default_context()
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=ctx) as r:
            body = r.read()
            if raw:
                return body
            return json.loads(body.decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        sys.exit(f"HTTP {e.code} {method} {path}\n{body[:2000]}")


def get_template(pid):
    return request("GET", f"/api/problems/{pid}/template")


def show_template(pid, out_dir=None):
    tpl = get_template(pid)
    data = tpl.get("data", tpl)
    files = data.get("files", [])
    print(f"[template] problem={pid}  code_template={data.get('code_template')}  文件 {len(files)} 个")
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    for it in files:
        path = it.get("path") or it.get("key")
        content = it.get("content") or ""
        editable = it.get("editable") is not False
        print(f"  {'EDIT' if editable else 'READ'}  {path:50s} {len(content.encode('utf-8')):8d} B")
        if out_dir:
            dst = os.path.join(out_dir, path)
            os.makedirs(os.path.dirname(dst) or out_dir, exist_ok=True)
            with open(dst, "w", encoding="utf-8", newline="\n") as f:
                f.write(content)
    if out_dir:
        with open(os.path.join(out_dir, "_template.json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        print(f"[template] 已落盘 -> {out_dir}")
    return data


def collect_registry_files(root):
    """传统算子工程：四个可编辑文件必须各自唯一。"""
    import glob

    if os.path.isdir(os.path.join(root, "code")):
        root = os.path.join(root, "code")
    pats = {
        "tiling_h": ("op_kernel/*_tiling.h", True),
        "tiling_key_h": ("op_kernel/tiling_key_*.h", False),
        "host_cpp": ("op_host/*.cpp", True),
        "kernel_cpp": ("op_kernel/*.cpp", True),
    }
    out = {}
    for key, (pat, must) in pats.items():
        hits = sorted(glob.glob(os.path.join(root, pat)))
        hits = [h for h in hits if os.path.isfile(h)]
        if key == "kernel_cpp":
            hits = [h for h in hits if "_tiling" not in os.path.basename(h)]
        if not hits:
            if must:
                sys.exit(f"缺文件：{key} ({pat}) 在 {root} 下找不到")
            out[key] = ""
        elif len(hits) > 1:
            sys.exit(f"{key} 必须唯一，实际 {len(hits)} 个：" + ", ".join(os.path.basename(h) for h in hits))
        else:
            with open(hits[0], encoding="utf-8-sig") as f:
                out[key] = f.read()
    return out


def submit(pid, directory, dry=False, wait=0):
    files = collect_registry_files(directory)
    print(f"[submit] problem={pid} dir={directory} dryRun={dry}")
    for k in ("tiling_h", "tiling_key_h", "host_cpp", "kernel_cpp"):
        print(f"   {k:12s} {len((files.get(k) or '').encode('utf-8')):8d} B")
    if dry:
        return
    uid = uid_from_cookie(cookie())
    payload = {"problemId": pid, "userId": uid, **files}
    r = request("POST", "/api/submissions/submit", payload)
    data = r.get("data") or {}
    sid = r.get("_id") or r.get("id") or data.get("_id") or data.get("submissionId")
    print(f"[submit] -> sid={sid} status={r.get('status')}")
    print(json.dumps({k: v for k, v in r.items() if k not in ("tiling_h", "tiling_key_h", "host_cpp", "kernel_cpp")},
                     ensure_ascii=False)[:1500])
    # 自动登记炮次：sid 是唯一键，成绩与耗时由查询端回填（见 tools/shots.py）。
    # 审计发现过「打了上百炮却查不到读数」，所以登记必须自动，不能靠手写。
    if sid:
        try:
            import subprocess as _sp
            _sp.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                  "shots.py"), "add", str(sid),
                     os.path.basename(os.path.abspath(directory or ""))], check=False)
        except Exception as _e:
            print("[submit] 炮次登记失败（不影响提交）: %s" % _e)
    if sid and wait:
        query(sid, wait)
    return r


def fmt_result(r):
    print(f"  id={r.get('_id') or r.get('id')}  status={r.get('status')}  number=#{r.get('number') or r.get('submission_number')}  "
          f"score={r.get('score')}  verdict={r.get('verdict')}")
    if r.get("msg"):
        print(f"  msg={str(r['msg'])[:1500]}")
    res = r.get("result") or []
    if res:
        print(f"  {'case':6s} {'time_us':>10s} {'tbest':>10s} {'status':>16s} {'prec':>8s}")
        for c in res:
            t = c.get("time")
            t_s = f"{t:.3f}" if isinstance(t, (int, float)) else "-"
            print(f"  {str(c.get('label') or c.get('index')):6s} {t_s:>10s} {str(c.get('tbest', '-')):>10} "
                  f"{str(c.get('testcase_status', '')):>16s} {str(c.get('precision_ratio', '-')):>8}")


def query(sid, wait=0):
    deadline = time.time() + wait
    while True:
        r = request("GET", f"/api/submissions/{sid}")
        st = (r.get("status") or "").lower()
        if st not in ("running", "pending", "queued", "") or time.time() > deadline:
            fmt_result(r)
            return r
        print(f"  ... {st} ({(r.get('msg') or '')[:80]})")
        time.sleep(10)


def latest(pid):
    r = request("GET", f"/api/submissions/problem/{pid}/latest")
    fmt_result(r)
    return r


def rank(pid, limit=20):
    r = request("GET", f"/api/problems/{pid}/ranking")
    rows = r.get("rows") or r.get("data") or []
    print(f"[rank] problem={pid} rows={len(rows)}")
    for row in rows[:limit]:
        print(f"  {row.get('rank'):>3} {str(row.get('name'))[:24]:24s} {row.get('score'):>7} "
              f"{row.get('submissionNumber') or '':>4} {str(row.get('status'))[:12]}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    t = sub.add_parser("template")
    t.add_argument("--problem", required=True)
    t.add_argument("--out")

    sub.add_parser("me")

    s = sub.add_parser("submit")
    s.add_argument("--problem", required=True)
    s.add_argument("--dir", required=True)
    s.add_argument("--dry", action="store_true", help="only inspect source files locally; do not submit")
    s.add_argument("--wait", type=int, default=0)

    q = sub.add_parser("query")
    q.add_argument("--sid", required=True)
    q.add_argument("--wait", type=int, default=0)

    l = sub.add_parser("latest")
    l.add_argument("--problem", required=True)

    k = sub.add_parser("rank")
    k.add_argument("--problem", required=True)
    k.add_argument("--limit", type=int, default=20)

    a = ap.parse_args()
    if a.cmd == "template":
        show_template(problem_id(a.problem), a.out)
    elif a.cmd == "me":
        uid = uid_from_cookie(cookie())
        print(f"uid={uid}")
        print(json.dumps(request("GET", f"/api/users/me/{uid}"), ensure_ascii=False)[:1200])
    elif a.cmd == "submit":
        submit(problem_id(a.problem), a.dir, a.dry, a.wait)
    elif a.cmd == "query":
        query(a.sid, a.wait)
    elif a.cmd == "latest":
        latest(problem_id(a.problem))
    elif a.cmd == "rank":
        rank(problem_id(a.problem), a.limit)


if __name__ == "__main__":
    main()
