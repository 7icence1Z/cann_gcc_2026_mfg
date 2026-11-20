#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""只读扫描 docs_analysis.jsonl（179 篇分析文档）正文里的 radius / 判题 / golden 线索。"""
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FP = os.path.join(ROOT, "refs", "算子库_JSONL数据集", "算子库_JSONL", "docs_analysis.jsonl")

KW = re.compile(r"radius|Radius|点云|ball|KNN|近邻", re.I)
BIG = re.compile(r"判题|golden|precision|榜单|竞赛", re.I)

rows = []
with open(FP, "r", encoding="utf-8") as f:
    for i, line in enumerate(f, 1):
        obj = json.loads(line)
        c = obj.get("content") or ""
        hits = KW.findall(c)
        if hits:
            rows.append((i, obj.get("path"), len(hits), len(c), obj.get("lines")))

print("docs total scanned; hits=%d" % len(rows))
for i, p, n, cl, ln in rows:
    print("L%-4d kw=%-4d chars=%-7d lines=%-5s %s" % (i, n, cl, ln, p))

print("")
print("=" * 78)
print("命中正文片段（每篇前 6 行含关键词的原句）")
with open(FP, "r", encoding="utf-8") as f:
    for i, line in enumerate(f, 1):
        if not any(i == r[0] for r in rows):
            continue
        obj = json.loads(line)
        print("")
        print("### %s" % obj.get("path"))
        shown = 0
        for ln in (obj.get("content") or "").split("\n"):
            if KW.search(ln):
                s = ln.strip()
                if len(s) > 200:
                    s = s[:200] + " ..."
                print("   | " + s)
                shown += 1
                if shown >= 6:
                    break
