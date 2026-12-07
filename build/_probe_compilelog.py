# -*- coding: utf-8 -*-
"""探测平台编译日志：先看 GET /api/submissions/<sid> 的原始 JSON 有没有被格式化丢掉，
再扫一圈可能的日志端点。复用 tools/cannjudge.py 的鉴权，不碰它。"""
import importlib.util
import json
import sys
from pathlib import Path

SID = sys.argv[1] if len(sys.argv) > 1 else "6b0677a785ad43bbe0e43891"

spec = importlib.util.spec_from_file_location("cj", Path("tools/cannjudge.py"))
cj = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cj)

print("=" * 90)
print("A) 原始回执 GET /api/submissions/%s" % SID)
print("=" * 90)
raw = cj.request("GET", "/api/submissions/%s" % SID)
txt = json.dumps(raw, ensure_ascii=False, indent=1)
print(txt[:6000])
print("... (raw len %d)" % len(txt))

print()
print("=" * 90)
print("B) 键名清单（找 log / message / error / reason 之类）")
print("=" * 90)


def walk(o, prefix=""):
    if isinstance(o, dict):
        for k, v in o.items():
            p = prefix + "/" + str(k)
            if isinstance(v, (dict, list)):
                print("  %-60s %s len=%d" % (p, type(v).__name__, len(v)))
                walk(v, p)
            else:
                s = str(v)
                print("  %-60s %r" % (p, s[:120]))
    elif isinstance(o, list):
        for i, v in enumerate(o[:3]):
            walk(v, prefix + "[%d]" % i)


walk(raw)

print()
print("=" * 90)
print("C) 扫日志端点")
print("=" * 90)
CANDS = [
    "/api/submissions/%s/log",
    "/api/submissions/%s/logs",
    "/api/submissions/%s/compile",
    "/api/submissions/%s/compile-log",
    "/api/submissions/%s/compileLog",
    "/api/submissions/%s/compile_log",
    "/api/submissions/%s/build-log",
    "/api/submissions/%s/buildLog",
    "/api/submissions/%s/error",
    "/api/submissions/%s/detail",
    "/api/submissions/%s/detail/log",
    "/api/submissions/%s/result",
    "/api/submissions/%s/output",
    "/api/submissions/%s/stdout",
    "/api/submissions/%s/stderr",
    "/api/submissions/%s/messages",
    "/api/submissions/%s/info",
    "/api/submissions/%s/cases",
    "/api/submissions/%s/cases/log",
    "/api/submissions/log/%s" % SID,
    "/api/compile-logs/%s" % SID,
    "/api/logs/submissions/%s" % SID,
]
for path in CANDS:
    try:
        r = cj.request("GET", path)
        body = json.dumps(r, ensure_ascii=False)
        print("  %-46s OK   %s" % (path, body[:220]))
    except SystemExit:
        print("  %-46s --   (systemexit)" % path)
    except Exception as e:
        print("  %-46s ERR  %s" % (path, str(e)[:160]))
