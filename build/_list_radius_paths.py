# -*- coding: utf-8 -*-
"""列出 index.jsonl 里所有 path 含 radius 的条目（只读，完整清点）。"""
import json
import os

BASE = os.path.join("refs", "\u7b97\u5b50\u5e93_JSONL\u6570\u636e\u96c6", "\u7b97\u5b50\u5e93_JSONL")
PATH = os.path.join(BASE, "index.jsonl")

rows = []
with open(PATH, "rb") as f:
    for raw in f:
        raw = raw.strip()
        if not raw:
            continue
        if raw.startswith(b"\xef\xbb\xbf"):
            raw = raw[3:]
        try:
            obj = json.loads(raw.decode("utf-8"))
        except Exception:
            continue
        p = str(obj.get("path", ""))
        if "radius" in p.lower():
            rows.append((p, obj.get("lang"), obj.get("bytes")))

seen = set()
for p, lang, by in rows:
    key = p
    if key in seen:
        continue
    seen.add(key)
    print("%-6s %7s  %s" % (lang, by, p))
print("unique:", len(seen))
