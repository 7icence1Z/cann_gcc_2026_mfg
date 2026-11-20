# -*- coding: utf-8 -*-
"""打响应头 + 试 testcase 数据可能的后缀/路由变体。只读 GET。"""
import os
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from api_hunt import BASE, cookie, UA, CTX  # noqa

PID = "6af1ca066bd0f9be379a6c84"
TID = "6af1ca066bd0f9be379a6c89"
NUM = "25193"
UID = "6ad62e95193e507d8e3d7dd7"
CID = "6aed4926a5348dcef5dd8d0c"


def head(path):
    url = BASE + path
    req = urllib.request.Request(url, headers={"Cookie": cookie(), "User-Agent": UA,
                                               "Accept": "*/*"}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=30, context=CTX) as r:
            body = r.read(200)
            return r.status, dict(r.headers), body
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read(200)
    except Exception as e:  # noqa
        return -1, {}, str(e).encode()


PATHS = [
    "/api/testcases",
    "/api/testcases/",
    "/api/testcases/" + TID,
    "/api/testcases/" + TID + "/",
    "/api/testcases/" + TID + ".json",
    "/api/testcases/" + NUM + ".json",
    "/api/testcases/" + TID + "/npu_cases",
    "/api/testcases/" + TID + "/impl",
    "/api/problems/" + PID + "/testcases/" + TID,
    "/api/problems/" + PID + "/testcases/" + TID + ".json",
    "/api/problems/" + PID + "/testcases/" + NUM,
    "/api/problems/" + PID + "/testcase/" + TID,
    "/api/problems/" + PID + "/case/" + TID,
    "/api/problems/" + PID + "/cases/" + TID,
    "/api/problems/" + PID + "/npu-cases",
    "/api/problems/" + PID + "/case-append/" + TID,
    "/api/problems/" + PID + "/versions",
    "/api/problems/" + PID + "/submissions",
    "/api/submissions?problemId=" + PID + "&userId=" + UID,
    "/api/submissions?problem_id=" + PID,
    "/api/users/" + UID + "/submissions",
    "/api/user/" + UID + "/submissions",
    "/api/contests/" + CID + "/submissions",
    "/api/contest/" + CID + "/submissions",
    "/api/submissions/contest/" + CID + "/list",
    "/api/me/submissions",
    "/api/v1/problems/" + PID + "/testcases",
    "/api/foo-not-exist",
    "/api/problems/" + PID + "/package?userId=" + UID,
]

if __name__ == "__main__":
    for p in PATHS:
        code, h, body = head(p)
        srv = h.get("Server") or h.get("server") or ""
        ctype = (h.get("Content-Type") or h.get("content-type") or "")[:40]
        eb = h.get("X-Powered-By") or ""
        print(f"[{code:>4}] {p}")
        print(f"        server={srv!r} ctype={ctype!r} xpb={eb!r} len={h.get('Content-Length')}")
        if code not in (200,):
            t = body.decode("utf-8", "replace").replace("\n", " ")[:120]
            print(f"        body={t}")
