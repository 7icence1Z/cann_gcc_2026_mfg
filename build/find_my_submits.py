# -*- coding: utf-8 -*-
"""找"我的提交列表"：试几个只读 GET，拿回刚提交那次的 submissionId（我上一次把返回 JSON 截掉了）。
配额只剩 27 次（午夜重置），所以宁可花 2 分钟找接口也不重交。
"""
import json
import os
import ssl
import urllib.request

BASE = "https://cannjudge.cn"
PID = "6af1ca066bd0f9be379a6c84"
COOKIE = os.environ["CANNJUDGE_AUTH"].strip()
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE


def get(path):
    url = BASE + path
    req = urllib.request.Request(url, headers={
        "Cookie": COOKIE,
        "Referer": BASE + "/public/gcc_2026_mfg",
        "User-Agent": "Mozilla/5.0",
        "Accept": "application/json",
    })
    try:
        with urllib.request.urlopen(req, timeout=20, context=CTX) as r:
            body = r.read().decode("utf-8", "replace")
            return r.status, body
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:200]
    except Exception as e:  # noqa: BLE001
        return -1, repr(e)[:200]


paths = [
    "/api/problems/%s/submissions" % PID,
    "/api/submissions?problemId=%s" % PID,
    "/api/problems/%s/submission?page=1" % PID,
    "/api/submissions/mine?problemId=%s" % PID,
    "/api/problems/%s/last-submission" % PID,
    "/api/problems/%s/latest" % PID,
    "/api/submissions?problem_id=%s&page=1" % PID,
]
for p in paths:
    st, body = get(p)
    flag = ""
    if st == 200 and '"code":0' in body.replace(' ', ''):
        flag = "  <== OK"
        try:
            j = json.loads(body)
            data = j.get("data")
            if isinstance(data, list):
                ids = [d.get("_id") or d.get("id") for d in data[:6] if isinstance(d, dict)]
                flag += " ids=%s" % ids
            elif isinstance(data, dict):
                flag += " keys=%s" % list(data.keys())[:8]
        except Exception:  # noqa: BLE001
            pass
    print("%-58s %s %s%s" % (p, st, body[:90].replace("\n", " "), flag))
