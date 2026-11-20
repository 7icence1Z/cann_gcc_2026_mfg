# -*- coding: utf-8 -*-
"""1) 榜单接口里的 testcases 字段（可能含用例 shape 元数据）
2) 我自己提交的 files 字段（平台到底存/传了哪几个文件，门禁脚本要用）
只读。
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import cannjudge as cj

RADIUS = "6af1ca066bd0f9be379a6c84"
MYSID = "6afad0ba6bd0f9be371c793e"

rank = cj.request("GET", f"/api/problems/{RADIUS}/ranking")
print("=== ranking.testcases ===")
print(json.dumps(rank.get("testcases"), ensure_ascii=False, indent=2)[:4000])
print("=== total_testcase_count ===", rank.get("total_testcase_count"))

s = cj.request("GET", f"/api/submissions/{MYSID}")
print("\n=== 我的提交：files ===")
print(json.dumps(s.get("files"), ensure_ascii=False, indent=2)[:1500])
print("can_view_code=", s.get("can_view_code"), " public_only=", s.get("public_only"))
for k in ("tiling_h", "tiling_key_h", "tiling_key_cpp", "host_cpp", "kernel_cpp"):
    v = s.get(k) or ""
    print(f"{k}: len={len(v)}  head={v[:60]!r}")
