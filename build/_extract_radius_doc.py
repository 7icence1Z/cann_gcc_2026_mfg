# -*- coding: utf-8 -*-
"""从 code_cann.jsonl 里把 radius 任务书的 JSON 记录整条抽出来（只读）。"""
import io
import json
import os

BASE = os.path.join("refs", "\u7b97\u5b50\u5e93_JSONL\u6570\u636e\u96c6", "\u7b97\u5b50\u5e93_JSONL")
PATH = os.path.join(BASE, "code_cann.jsonl")
NEEDLE = b"radius_task_doc.md"
OUT = os.path.join("build", "_radius_task_doc.md")

with open(PATH, "rb") as f:
    data = f.read()

pos = 0
found = 0
seen = set()
while True:
    p = data.find(NEEDLE, pos)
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
    except Exception as exc:  # noqa: BLE001
        print("[parse-fail]", exc, "len", len(line))
        continue
    rid = obj.get("id")
    if rid in seen:
        continue
    seen.add(rid)
    content = obj.get("content", "")
    print("==== id=%s  path=%s  bytes=%s  lines=%s ====" % (
        rid, obj.get("path"), obj.get("bytes"), obj.get("lines")))
    print("     summary:", str(obj.get("summary", ""))[:120].replace("\n", " "))
    found += 1
    if obj.get("file") == "radius_task_doc.md" and content:
        with io.open(OUT, "w", encoding="utf-8", newline="\n") as w:
            w.write(content)
        print("     -> 写出 %s（%d 字符）" % (OUT, len(content)))
    if found >= 8:
        break
print("记录数:", found)
