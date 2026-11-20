# -*- coding: utf-8 -*-
"""CANNJudge 只读 GET 探针：枚举 endpoint、落盘响应、扫前端 JS 找真实路由。

只用 GET。绝不 POST。
用法:
  python build/api_hunt.py web                 # 抓站点 HTML + JS bundle, 抽 /api/ 路由串
  python build/api_hunt.py probe [file]        # 探 file 里的路径 (每行一个), 默认内建清单
  python build/api_hunt.py one <path>          # 探单个路径
"""
import base64
import json
import os
import re
import ssl
import sys
import urllib.error
import urllib.request

BASE = "https://cannjudge.cn"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "build", "api")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"


def cookie():
    p = os.path.join(ROOT, ".secret", "auth.txt")
    raw = os.environ.get("CANNJUDGE_AUTH", "").strip()
    if not raw and os.path.isfile(p):
        with open(p, encoding="utf-8-sig") as f:
            raw = f.read().strip()
    if raw.lower().startswith("cookie:"):
        raw = raw.split(":", 1)[1].strip()
    if "=" not in raw:
        raw = "cannjudge_auth=" + raw
    return raw


CTX = ssl.create_default_context()


def get(path, accept="application/json, text/plain, */*", save=None, timeout=40):
    url = path if path.startswith("http") else BASE + path
    req = urllib.request.Request(url, headers={
        "Cookie": cookie(),
        "Accept": accept,
        "User-Agent": UA,
        "Referer": BASE + "/public/gcc_2026_mfg",
    }, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
            body = r.read()
            code, ctype = r.status, r.headers.get("Content-Type", "")
    except urllib.error.HTTPError as e:
        body = e.read()
        code, ctype = e.code, e.headers.get("Content-Type", "")
    except Exception as e:  # noqa
        return {"path": path, "code": -1, "err": f"{type(e).__name__}: {e}", "bytes": 0, "ctype": ""}
    if save:
        name = re.sub(r"[^A-Za-z0-9._-]+", "_", save)
        with open(os.path.join(OUT, name), "wb") as f:
            f.write(body)
    return {"path": path, "code": code, "bytes": len(body), "ctype": ctype, "body": body}


def show(res, n=600, body=False):
    print(f"[{res['code']:>4}] {res['path']}  {res['bytes']}B  {res['ctype'][:40]}")
    if res.get("err"):
        print("   err:", res["err"])
    elif body:
        try:
            t = res["body"].decode("utf-8", "replace")
        except Exception:
            t = repr(res["body"])
        print("   ", t[:n].replace("\n", "\n    "))


def uid():
    tok = None
    for part in cookie().split(";"):
        part = part.strip()
        if part.startswith("cannjudge_auth="):
            tok = part.split("=", 1)[1]
    for seg in (tok or "").split("."):
        try:
            info = json.loads(base64.urlsafe_b64decode(seg + "=" * (-len(seg) % 4)))
            if isinstance(info, dict):
                if info.get("uid") or info.get("userId"):
                    return info.get("uid") or info.get("userId")
        except Exception:
            pass
    return None


def cmd_web():
    os.makedirs(OUT, exist_ok=True)
    paths = ["/", "/public/gcc_2026_mfg", "/gcc_2026_mfg", "/problems",
             "/problem/6af1ca066bd0f9be379a6c84"]
    for p in paths:
        r = get(p, accept="text/html,application/xhtml+xml,*/*", save="html_" + p.strip("/").replace("/", "_") or "html_root")
        print(f"[{r['code']:>4}] {p}  {r['bytes']}B  {r['ctype'][:30]}")
        if r["code"] == 200 and r["body"]:
            t = r["body"].decode("utf-8", "replace")
            open(os.path.join(OUT, "_last.html"), "w", encoding="utf-8", newline="\n").write(t)
            srcs = re.findall(r'(?:src|href)="([^"]+\.(?:js|css))"', t)
            print("    assets:", len(srcs))
            for s in srcs[:40]:
                print("      ", s)
                u = s if s.startswith("http") else BASE + (s if s.startswith("/") else "/" + s)
                rr = get(u, accept="*/*", save="js_" + re.sub(r"[^A-Za-z0-9._-]", "_", s)[-80:])
                if rr["code"] == 200:
                    txt = rr["body"].decode("utf-8", "replace")
                    apis = sorted(set(re.findall(r'["\'`](/api/[A-Za-z0-9_/\-{}$:.]*)', txt)))
                    print(f"        [{rr['code']}] {rr['bytes']}B  api-strings={len(apis)}")
                    for a in apis[:200]:
                        print("           ", a)
            # inline json hints
            for pat in ("__INITIAL_STATE__", "__NUXT__", "__NEXT_DATA__", "window.__", "createApp"):
                if pat in t:
                    print("    inline hint:", pat)


def probe(paths, body=False, save_each=True):
    os.makedirs(OUT, exist_ok=True)
    rows = []
    for p in paths:
        p = p.strip()
        if not p or p.startswith("#"):
            continue
        name = "p_" + re.sub(r"[^A-Za-z0-9._-]+", "_", p).strip("_")[:100] + ".json"
        r = get(p, save=name if save_each else None)
        show(r, body=body)
        rows.append({k: r[k] for k in ("path", "code", "bytes", "ctype")})
        if body and r.get("body"):
            try:
                txt = r["body"].decode("utf-8", "replace")
                print("    BODY:", txt[:1000].replace("\n", "\n          "))
            except Exception:
                pass
    with open(os.path.join(OUT, "_probe_summary.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(rows, f, ensure_ascii=False, indent=1)
    print(f"\n[summary] {len(rows)} paths probed -> {OUT}")


DEFAULT = """
/api/problems/6af1ca066bd0f9be379a6c84
/api/problems/6af1ca066bd0f9be379a6c84/detail
/api/problems/6af1ca066bd0f9be379a6c84/testcases
/api/problems/6af1ca066bd0f9be379a6c84/testcase
/api/problems/6af1ca066bd0f9be379a6c84/cases
/api/problems/6af1ca066bd0f9be379a6c84/template
/api/problems/6af1ca066bd0f9be379a6c84/ranking
/api/problems/6af1ca066bd0f9be379a6c84/submissions
/api/testcases/6af1ca066bd0f9be379a6c89
/api/testcase/6af1ca066bd0f9be379a6c89
/api/cases/6af1ca066bd0f9be379a6c89
/api/testcases/25193
/api/testcase/25193
/api/submissions/6afae52e6bd0f9be37422ce2
/api/submissions/6afae52e6bd0f9be37422ce2/cases
/api/submissions/6afae52e6bd0f9be37422ce2/detail
/api/submissions/6afae52e6bd0f9be37422ce2/testcases
/api/submissions/6afae52e6bd0f9be37422ce2/result
/api/submissions/problem/6af1ca066bd0f9be379a6c84/latest
/api/me
/api/users/me
/api/users/{uid}
/api/users/{uid}/submissions
/api/users/me/{uid}
/api/contest
/api/contests/gcc_2026_mfg
/api/problems
/api/health
"""


def main():
    os.makedirs(OUT, exist_ok=True)
    cmd = sys.argv[1] if len(sys.argv) > 1 else "probe"
    if cmd == "web":
        cmd_web()
    elif cmd == "one":
        show(get(sys.argv[2]), body=True)
    elif cmd == "probe":
        src = sys.argv[2] if len(sys.argv) > 2 else None
        if src and os.path.isfile(src):
            with open(src, encoding="utf-8") as f:
                paths = [l.strip() for l in f if l.strip()]
        else:
            u = uid()
            print(f"[uid] {u}")
            paths = [l.replace("{uid}", str(u)) for l in DEFAULT.replace("/api/users/{uid}", "/api/users/" + str(u)).splitlines()
                     if l.strip()]
        probe(paths)
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
