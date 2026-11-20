# -*- coding: utf-8 -*-
"""扫 code_cann.jsonl 找 torch_cluster / radius_cpu 源码记录（只读）。"""
import json
import os

BASE = os.path.join("refs", "\u7b97\u5b50\u5e93_JSONL\u6570\u636e\u96c6", "\u7b97\u5b50\u5e93_JSONL")
PATH = os.path.join(BASE, "code_cann.jsonl")

with open(PATH, "rb") as f:
    data = f.read()

for needle in (b"radius_cpu", b"torch_cluster", b"def radius"):
    print("=== needle:", needle.decode(), "===")
    pos = 0
    seen = set()
    n = 0
    while n < 6:
        p = data.find(needle, pos)
        if p < 0:
            break
        pos = p + 1
        lo = data.rfind(b"\n", 0, p) + 1
        hi = data.find(b"\n", p)
        if hi < 0:
            hi = len(data)
        line = data[lo:hi]
        if line.startswith(b"\xef\xbb\xbf"):
            line = line[3:]
        try:
            obj = json.loads(line.decode("utf-8"))
        except Exception:
            continue
        key = (obj.get("id"), obj.get("path"))
        if key in seen:
            continue
        seen.add(key)
        n += 1
        print("  id=%s bytes=%s path=%s" % (obj.get("id"), obj.get("bytes"), obj.get("path")))
    print()
