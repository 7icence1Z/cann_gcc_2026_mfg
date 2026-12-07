import base64
import json
import pathlib
import sys
import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent
SECRET = ROOT / ".secret"
HOST = "https://hidevlab.huawei.com"
GW = "/hidevlabgatewayservice/com.huawei.ipd.hicomputing.lab:hidevlabservice"
ENV = "2123632912856330240"
IDE = "https://online-sz01.hicomputing.huawei.com"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36"
)


def _session_and_query():
    sid = (SECRET / "webide_session.txt").read_text(encoding="utf-8").strip()
    s = requests.Session()
    s.headers.update({
        "User-Agent": UA,
        "Accept": "*/*",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Content-Type": "application/json;charset=UTF-8",
        "Origin": HOST,
        "Referer": HOST + "/web-ide-console?devEnvId=" + ENV,
        "Cookie": sid,
    })
    r = s.post(HOST + GW + "/hidevlabservice/webIde/checkStatus/" + ENV, data="{}", timeout=30)
    ide_url = r.json()["data"]["ideRequestUrl"]
    query = ide_url.split("?", 1)[1]
    s.headers["Origin"] = IDE
    s.headers["Referer"] = ide_url
    return s, query


def _info():
    return json.loads((SECRET / "agent_info.json").read_text(encoding="utf-8"))


def call(path, method="GET", payload=None, timeout=900):
    info = _info()
    s, query = _session_and_query()
    url = f"{IDE}/proxy/{info['port']}{path}{'&' if '?' in path else '?'}{query}"
    headers = {"X-Tok": info["token"]}
    if method == "GET":
        rr = s.get(url, headers=headers, timeout=timeout)
    else:
        rr = s.post(url, headers=headers, data=json.dumps(payload or {}), timeout=timeout)
    if rr.status_code != 200:
        raise RuntimeError(f"HTTP {rr.status_code}: {rr.text[:400]}")
    return rr.json()


def main():
    op = sys.argv[1]
    if op == "ping":
        print(json.dumps(call("/ping"), ensure_ascii=False))
    elif op == "run":
        cmd = sys.argv[2]
        timeout = int(sys.argv[3]) if len(sys.argv) > 3 else 600
        res = call("/run", "POST", {"cmd": cmd, "timeout": timeout}, timeout=timeout + 60)
        if res.get("out"):
            sys.stdout.write(res["out"])
        if res.get("err"):
            sys.stderr.write(res["err"])
        sys.exit(res.get("rc", 0))
    elif op == "put":
        raw = pathlib.Path(sys.argv[2]).read_bytes()
        b64 = base64.b64encode(raw).decode("ascii")
        res = call("/put", "POST", {"path": sys.argv[3], "b64": b64})
        print(json.dumps(res, ensure_ascii=False))
    elif op == "get":
        res = call("/get?path=" + sys.argv[2])
        raw = base64.b64decode(res["b64"])
        pathlib.Path(sys.argv[3]).write_bytes(raw)
        print("OK", sys.argv[3], len(raw))
    else:
        raise SystemExit(f"unknown op: {op}")


if __name__ == "__main__":
    main()
