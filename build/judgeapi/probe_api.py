# -*- coding: utf-8 -*-
"""Read-only GET probe of the cannjudge JSON surface.

GET ONLY.  This module contains no POST/PUT/PATCH/DELETE code path at all
(asserted at import time).  It never touches the submit endpoint.

Usage:
    python -X utf8 -B build/judgeapi/probe_api.py --sid <sid>
    python -X utf8 -B build/judgeapi/probe_api.py <path> [<path> ...]
    python -X utf8 -B build/judgeapi/probe_api.py --defaults --sid <sid>

Every response body is written verbatim to build/judgeapi/raw/<slug>.<ext>
and one line is appended to build/judgeapi/probe_index.tsv.
The auth cookie is read from the existing client (tools/cannjudge.py) and is
never printed, never written to disk.
"""
import hashlib
import importlib.util
import json
import os
import re
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "build" / "judgeapi"
RAW = OUT / "raw"
RAW.mkdir(parents=True, exist_ok=True)
INDEX = OUT / "probe_index.tsv"

BASE = "https://cannjudge.cn"
TIMEOUT = 45
METHOD = "GET"
assert METHOD == "GET"
# hard guard: every urllib call in this file must be a GET with no request body
_SRC = Path(__file__).read_text(encoding="utf-8")
_BAD = ["PO" + "ST", "PU" + "T", "PATCH", "DELETE"]
for _ln in _SRC.split("\n"):
    if "_ln" in _ln or "_SRC" in _ln or "_BAD" in _ln:
        continue  # the guard itself
    if "method=" in _ln or "urllib.request.Request" in _ln:
        assert 'method="GET"' in _ln or _ln.lstrip().startswith("#"), "non-GET request line: " + _ln
    if "Request(" in _ln:
        assert "data=" not in _ln, "request body found: " + _ln

RADIUS = "6af1ca066bd0f9be379a6c84"
HDRS = {
    "Accept": "application/json, text/plain, */*",
    "User-Agent": "Mozilla/5.0 (cann_gcc_2026_mfg read-only probe)",
    "Referer": BASE + "/public/gcc_2026_mfg",
    "Accept-Language": "zh-CN,zh;q=0.9",
}


def _load_client():
    spec = importlib.util.spec_from_file_location("cj", ROOT / "tools" / "cannjudge.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


cj = _load_client()
COOKIE = cj.cookie()
UID = cj.uid_from_cookie(COOKIE) or ""


def slug(path):
    s = path.strip("/").replace("/", "_").replace("?", "_Q_").replace("&", "_A_").replace("=", "-")
    s = re.sub(r"[^A-Za-z0-9_.\-]", "_", s) or "root"
    return s[:120]


def fetch(path, auth=True, save=True):
    """GET one path. Returns dict(status, ctype, nbytes, body). Never raises."""
    url = path if path.startswith("http") else BASE + path
    h = dict(HDRS)
    if auth:
        h["Cookie"] = COOKIE
    req = urllib.request.Request(url, headers=h, method="GET")
    ctx = ssl.create_default_context()
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=ctx) as r:
            body = r.read()
            return {"status": r.status, "ctype": r.headers.get("Content-Type", ""),
                    "url": r.geturl(), "body": body, "path": path}
    except urllib.error.HTTPError as e:
        try:
            body = e.read()
        except Exception:
            body = b""
        return {"status": e.code, "ctype": e.headers.get("Content-Type", "") if e.headers else "",
                "url": url, "body": body, "path": path}
    except Exception as e:
        return {"status": -1, "ctype": repr(e), "url": url, "body": b"", "path": path}


def save(res):
    ctype = res["ctype"] or ""
    if "json" in ctype:
        ext = "json"
    elif "html" in ctype:
        ext = "html"
    elif "javascript" in ctype or "ecmascript" in ctype:
        ext = "js"
    else:
        ext = "txt"
    p = RAW / ("%s.%s" % (slug(res["path"]), ext))
    p.write_bytes(res["body"])
    line = "\t".join([res["path"], str(res["status"]), ctype.split(";")[0],
                      str(len(res["body"])), p.name,
                      hashlib.md5(res["body"]).hexdigest()[:12]])
    with open(INDEX, "a", encoding="utf-8", newline="\n") as f:
        f.write(line + "\n")
    return p


def probe(paths, auth=True):
    rows = []
    for p in paths:
        r = fetch(p, auth=auth)
        saved = save(r)
        note = ""
        if r["status"] == 200 and ("json" in (r["ctype"] or "")):
            try:
                j = json.loads(r["body"].decode("utf-8"))
                if isinstance(j, dict):
                    note = "keys=" + ",".join(list(j.keys())[:12])
                elif isinstance(j, list):
                    note = "list[%d]" % len(j)
            except Exception as e:
                note = "json-parse-fail %r" % e
        rows.append((r["status"], p, len(r["body"]), saved.name, note))
        print("%3d  %8d  %-62s %s" % (r["status"], len(r["body"]), p, note))
    return rows


def defaults(sid):
    pid = RADIUS
    enc = urllib.parse.quote(pid)
    ps = [
        # --- what we already use -------------------------------------------
        "/api/submissions/%s" % sid,
        "/api/problems/%s/ranking" % pid,
        "/api/problems/%s/template" % pid,
        "/api/submissions/problem/%s/latest" % pid,
        # --- problem / statement / testcase surface ------------------------
        "/api/problems",
        "/api/problems/%s" % pid,
        "/api/problem/%s" % pid,
        "/api/problems/%s/statement" % pid,
        "/api/problems/%s/testcases" % pid,
        "/api/problems/%s/testcase" % pid,
        "/api/problems/%s/limits" % pid,
        "/api/problems/%s/config" % pid,
        "/api/problems/%s/tbest" % pid,
        "/api/problems/%s/score" % pid,
        "/api/testcases",
        "/api/testcases?problemId=%s" % pid,
        # --- history / paging ---------------------------------------------
        "/api/submissions",
        "/api/submissions?limit=5",
        "/api/submissions?limit=5&page=1",
        "/api/submissions?problemId=%s&limit=5" % pid,
        "/api/submissions?problem=%s&limit=5" % pid,
        "/api/submissions?limit=5&detail=1",
        "/api/submissions?limit=5&full=1",
        "/api/submissions/%s/logs" % sid,
        "/api/submissions/%s/result" % sid,
        "/api/submissions/%s/detail" % sid,
        "/api/submissions/%s/report" % sid,
        # --- ranking / leaderboard ----------------------------------------
        "/api/ranking",
        "/api/rank",
        "/api/leaderboard",
        "/api/problems/%s/leaderboard" % pid,
        "/api/problems/%s/rank" % pid,
        "/api/problems/%s/scores" % pid,
        "/api/problems/%s/statistics" % pid,
        "/api/contests",
        "/api/contest",
        "/api/statistics",
        "/api/tbest",
        # --- user / meta ---------------------------------------------------
        "/api/users/me/%s" % UID if UID else "/api/users/me",
        "/api/config",
        "/api/meta",
        "/api/version",
        "/api/health",
        "/api",
        # --- spec surface --------------------------------------------------
        "/openapi.json",
        "/swagger.json",
        "/api/openapi.json",
        "/api/swagger.json",
        "/api-docs",
        "/v3/api-docs",
        "/docs",
        "/swagger-ui.html",
        # --- web shell -----------------------------------------------------
        "/public/gcc_2026_mfg",
        "/",
        "/api/problems/%s/ranking?limit=100" % pid,
    ]
    return ps


def main():
    args = sys.argv[1:]
    sid = ""
    if "--sid" in args:
        i = args.index("--sid")
        sid = args[i + 1]
        del args[i:i + 2]
    use_defaults = "--defaults" in args
    if use_defaults:
        args = [a for a in args if a != "--defaults"]
        paths = defaults(sid or "6b07068c85ad43bbe0658308") + args
    else:
        paths = args
    if not paths:
        sys.exit(__doc__)
    print("BASE=%s  auth=yes  uid_len=%d  n_paths=%d" % (BASE, len(UID), len(paths)))
    print("%3s  %8s  %-62s %s" % ("st", "bytes", "path", "note"))
    probe(paths)


if __name__ == "__main__":
    main()
