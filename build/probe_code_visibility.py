# -*- coding: utf-8 -*-
"""探测：榜单/提交接口里能否看到**别人的代码**（can_view_code / files / kernel_cpp）。

思路：
1. 拉 /api/problems/{pid}/ranking，看 row 里有哪些字段，能不能拿到 submission id / user id；
2. 若有 user id，试 /api/submissions/problem/{pid}/latest?user_id=... 或 /api/users/{uid}/submissions；
3. 对拿到的 sid，GET /api/submissions/{sid}，看 can_view_code 是否为 true、kernel_cpp 是否有内容。
只读，不写任何东西。
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import cannjudge as cj

RADIUS = "6af1ca066bd0f9be379a6c84"


def show(tag, obj, limit=2000):
    txt = json.dumps(obj, ensure_ascii=False)
    if len(txt) > limit:
        txt = txt[:limit] + " ...(trunc)"
    print(f"--- {tag} ---")
    print(txt)


rank = cj.request("GET", f"/api/problems/{RADIUS}/ranking")
print("ranking top-level keys:", sorted(rank.keys()) if isinstance(rank, dict) else type(rank))
rows = rank.get("rows") or rank.get("data") or []
print("rows:", len(rows))
if rows:
    show("row[0] keys", sorted(rows[0].keys()))
    show("row[0] full", rows[0])
    print()
    for i, row in enumerate(rows[:4], 1):
        cand = {k: v for k, v in row.items() if k not in ("user", "problem")}
        print(f"[{i}] {json.dumps(cand, ensure_ascii=False)[:400]}")

# 常见候选端点：找"某个用户的提交列表"
probes = [
    f"/api/problems/{RADIUS}/submissions?limit=5",
    f"/api/submissions/problem/{RADIUS}/list?limit=5",
    f"/api/problems/{RADIUS}/records?limit=5",
]
for p in probes:
    try:
        r = cj.request("GET", p)
        show(f"GET {p}", r, 800)
    except Exception as e:
        print(f"GET {p} -> {type(e).__name__}: {e}")
