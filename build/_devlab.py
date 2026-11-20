"""Drive the DevLab container through the platform port proxy.

Channel (reverse-engineered, all three are required):
    1. Cookie: sessionId=<hidevlab console session>      (cross-domain, accepted by online-sz01)
    2. query : ?<the whole ideRequestUrl query string>    (serverId=container_..., machineType=...)
    3. X-Tok : <agent shared secret>                      (our own agent, defence in depth)

Base URL:
    https://online-sz01.hicomputing.huawei.com/proxy/<PORT>/<path>?<query>

CLI
    python -B build/_devlab.py ping
    python -B build/_devlab.py run "<shell command>" [timeout]
    python -B build/_devlab.py put <local> <remote>
    python -B build/_devlab.py get <remote> <local>
    python -B build/_devlab.py ls [remote_dir]
"""
import base64
import json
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
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36"
)


def _session_and_query():
    import requests

    sid = SESSION_FILE.read_text(encoding="utf-8").strip()
    s = requests.Session()
    s.headers.update(
        {
            "User-Agent": UA,
            "Accept": "*/*",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Content-Type": "application/json;charset=UTF-8",
            "Origin": HOST,
            "Referer": HOST + "/web-ide-console?devEnvId=" + ENV,
            "Cookie": sid,
        }
    )
    r = s.post(HOST + GW + "/hidevlabservice/webIde/checkStatus/" + ENV, data="{}", timeout=30)
    ide_url = r.json()["data"]["ideRequestUrl"]
    query = ide_url.split("?", 1)[1]
    QUERY_CACHE.write_text(query, encoding="utf-8")
    s.headers["Origin"] = IDE
    s.headers["Referer"] = ide_url
    return s, query


def _info():
    return json.loads(INFO_FILE.read_text(encoding="utf-8"))


def call(path, method="GET", payload=None, timeout=900, query=None, session=None):
    info = _info()
    if session is None or query is None:
        session, query = _session_and_query()
    url = "%s/proxy/%s%s%s%s" % (IDE, info["port"], path, "&" if "?" in path else "?", query)
    headers = {"X-Tok": info["token"]}
    if method == "GET":
        rr = session.get(url, headers=headers, timeout=timeout)
    else:
        rr = session.post(url, headers=headers, data=json.dumps(payload or {}), timeout=timeout)
    if rr.status_code == 500 and "ECONNREFUSED" in rr.text:
        raise RuntimeError(
            "agent not running on port %s (proxy says: %s). "
            "Paste the bootstrap line from .secret/agent_boot.txt in the IDE terminal."
            % (info["port"], rr.text.strip())
        )
    if rr.status_code != 200:
        raise RuntimeError("HTTP %d: %s" % (rr.status_code, rr.text[:400]))
    return rr.json()


def ping():
    return call("/ping")


def sh(cmd, timeout=900, cwd=None):
    return call("/run", "POST", {"cmd": cmd, "timeout": timeout, "cwd": cwd}, timeout=timeout + 60)


def put(local, remote):
    raw = pathlib.Path(local).read_bytes()
    return put_bytes(raw, remote)


def put_bytes(raw, remote):
    return call("/put", "POST", {"path": remote, "b64": base64.b64encode(raw).decode()})


def get(remote, local):
    obj = call("/get?path=" + remote)
    if "err" in obj:
        raise RuntimeError(obj["err"])
    pathlib.Path(local).write_bytes(base64.b64decode(obj["b64"]))
    return obj["bytes"]


def ls(remote="/workspace"):
    return call("/ls?path=" + remote)


def main(argv):
    if not argv:
        print(__doc__)
        return 1
    op = argv[0]
    if op == "ping":
        print(json.dumps(ping(), ensure_ascii=False))
    elif op == "run":
        res = sh(argv[1], int(argv[2]) if len(argv) > 2 else 900)
        print("rc=%s" % res.get("rc"))
        if res.get("out"):
            print(res["out"], end="")
        if res.get("err"):
            print("--- stderr ---")
            print(res["err"], end="")
    elif op == "put":
        print(json.dumps(put(argv[1], argv[2]), ensure_ascii=False))
    elif op == "get":
        print("got %d B -> %s" % (get(argv[1], argv[2]), argv[2]))
    elif op == "ls":
        print("\n".join(ls(argv[1] if len(argv) > 1 else "/workspace")["entries"]))
    else:
        print("unknown op %r" % op)
        return 2
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception as exc:  # noqa: BLE001
        print("ERROR: %s" % exc)
        sys.exit(1)
