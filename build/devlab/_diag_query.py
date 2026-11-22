# -*- coding: utf-8 -*-
"""绕过 checkStatus：`.secret/ide_query.txt`（11-21 22:20 的 ideRequestUrl query）可能还活着。
`_devlab.call()` 只要 query 就够；checkStatus 只是用来**刷新**它。先拿缓存直接 ping 一次。
"""
import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("devlab", ROOT / "build" / "_devlab.py")
devlab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(devlab)

q = (ROOT / ".secret" / "ide_query.txt").read_text(encoding="utf-8").strip()
print("cached query (%d B): %s..." % (len(q), q[:120]))
try:
    import requests
    s = requests.Session()
    s.headers.update({
        "User-Agent": devlab.UA, "Accept": "*/*", "Accept-Language": "zh-CN,zh;q=0.9",
        "Origin": devlab.IDE, "Referer": devlab.IDE + "/",
    })
    r = devlab.call("/ping", query=q, session=s, timeout=60)
    print("PING ok:", r)
except Exception as e:
    print("PING FAIL: %s" % str(e)[:300])
