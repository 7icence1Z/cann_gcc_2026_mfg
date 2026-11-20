# -*- coding: utf-8 -*-
"""探测 testcase 元数据端点（能否拿到 TP1 的 shape/输入）。只读。"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import cannjudge as cj
from urllib.error import HTTPError

TP1 = "6af1ca066bd0f9be379a6c89"
RADIUS = "6af1ca066bd0f9be379a6c84"

probes = [
    f"/api/testcases/{TP1}",
    f"/api/problems/{RADIUS}/testcases",
    f"/api/problems/{RADIUS}",
    f"/api/testcases/{TP1}/input",
    f"/api/problems/{RADIUS}/detail",
]
for p in probes:
    try:
        r = cj.request("GET", p)
        txt = json.dumps(r, ensure_ascii=False)
        print(f"OK   {p}  len={len(txt)}")
        print("     ", txt[:900])
    except HTTPError as e:
        print(f"HTTP {e.code}  {p}")
    except Exception as e:
        print(f"ERR  {p}  {type(e).__name__}: {e}")
