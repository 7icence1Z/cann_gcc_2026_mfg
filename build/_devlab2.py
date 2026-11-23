"""DevLab 客户端 v2（新文件；`build/_devlab.py` 冻结不改）。

与 v1 的三处差别（都是为了 2026-11-23 那次 401 之后还能干活）：
  1. **Cookie 可用环境变量覆盖**：`WEBIDE_COOKIE`（整串，含 sessionId/HWWAFSESTIME/HWWAFSESID/accessToken）。
     不设时仍读 `.secret/webide_session.txt`（`.secret/` 是冻结区，永不写）。
  2. `checkStatus` 失败时**把原始响应打出来**，不再只抛 `'data'`。
  3. `IDE_QUERY` 环境变量可直接给整条 query string（跳过 checkStatus）；另若响应里没有
     `accessToken` 而环境里有 `WEBIDE_AT`，自动把 `&accessToken=` 拼到 query 末尾。

CLI: ping | diag | run "<cmd>" [timeout] | put <local> <remote> | get <remote> <local> | ls [dir]
"""
import base64
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SECRET = ROOT / ".secret"
SESSION_FILE = SECRET / "webide_session.txt"
INFO_FILE = SECRET / "agent_info.json"
QUERY_CACHE = SECRET / "ide_query.txt"

HOST = "https://hidevlab.huawei.com"
GW = "/hidevlabgatewayservice/com.huawei.ipd.hicomputing.lab:hidevlabservice"
ENV = "2123632912856330240"
IDE = "https://online-sz01.hicomputing.huawei.com"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36")


def _cookie():
    c = os.environ.get("WEBIDE_COOKIE", "").strip()
    if c:
        return c
    return SESSION_FILE.read_text(encoding="utf-8").strip()


def _diag():
    import requests
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Accept": "*/*",
                      "Content-Type": "application/json;charset=UTF-8",
                      "Origin": HOST, "Cookie": _cookie(),
                      "Referer": HOST + "/web-ide-console?devEnvId=" + ENV})
    r = s.post(HOST + GW + "/hidevlabservice/webIde/checkStatus/" + ENV,
               data="{}", timeout=30)
    return r.status_code, r.text[:600]


def _session_and_query():
    import requests
    q_env = os.environ.get("IDE_QUERY", "").strip()
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Accept": "*/*",
                      "Content-Type": "application/json;charset=UTF-8",
                      "Origin": HOST, "Referer": HOST + "/web-ide-console?devEnvId=" + ENV,
                      "Cookie": _cookie()})
    if q_env:
        query = q_env
    else:
        r = s.post(HOST + GW + "/hidevlabservice/webIde/checkStatus/" + ENV,
                   data="{}", timeout=30)
        try:
            ide_url = r.json()["data"]["ideRequestUrl"]
        except Exception:
            raise SystemExit("checkStatus 失败 status=%d body=%s"
                             % (r.status_code, r.text[:300]))
        query = ide_url.split("?", 1)[1]
        s.headers["Origin"] = IDE
        s.headers["Referer"] = ide_url
    at = os.environ.get("WEBIDE_AT", "").strip()
    if at and "accessToken=" not in query:
        query = query + "&accessToken=" + at
    return s, query


def _info():
    return json.loads(INFO_FILE.read_text(encoding="utf-8"))


def call(path, method="GET", payload=None, timeout=900):
    info = _info()
    session, query = _session_and_query()
    url = "%s/proxy/%s%s%s%s" % (IDE, info["port"], path,
                                 "&" if "?" in path else "?", query)
    headers = {"X-Tok": info["token"]}
    if method == "GET":
        rr = session.get(url, headers=headers, timeout=timeout)
    else:
        rr = session.post(url, headers=headers, data=json.dumps(payload or {}), timeout=timeout)
    if rr.status_code != 200:
        raise RuntimeError("HTTP %d: %s" % (rr.status_code, rr.text[:400]))
    return rr.json()


def main(argv):
    if not argv:
        print(__doc__)
        return 1
    op = argv[0]
    if op == "diag":
        st, body = _diag()
        print("checkStatus status=%d body=%s" % (st, body))
    elif op == "ping":
        print(json.dumps(call("/ping"), ensure_ascii=False))
    elif op == "run":
        res = call("/run", "POST", {"cmd": argv[1],
                                    "timeout": int(argv[2]) if len(argv) > 2 else 900})
        print("rc=%s" % res.get("rc"))
        if res.get("out"):
            print(res["out"], end="")
        if res.get("err"):
            print("--- stderr ---")
            print(res["err"], end="")
    elif op == "put":
        raw = pathlib.Path(argv[1]).read_bytes()
        print(json.dumps(call("/put", "POST", {"path": argv[2],
                                               "b64": base64.b64encode(raw).decode()}),
                         ensure_ascii=False))
    elif op == "get":
        obj = call("/get?path=" + argv[1])
        if "err" in obj:
            raise RuntimeError(obj["err"])
        pathlib.Path(argv[2]).write_bytes(base64.b64decode(obj["b64"]))
        print("got %d B -> %s" % (obj["bytes"], argv[2]))
    elif op == "ls":
        print("\n".join(call("/ls?path=" + (argv[1] if len(argv) > 1 else "/workspace"))["entries"]))
    else:
        print("unknown op %r" % op)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]) or 0)