#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""只读扫描：在 refs/算子库_JSONL数据集 的 JSONL 索引里找 radius/KNN/点云/pdist 相关条目。
不联网、不改任何库内文件。仅打印证据。
"""
import csv
import io
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
JL = os.path.join(ROOT, "refs", "算子库_JSONL数据集", "算子库_JSONL")
IDX = os.path.join(ROOT, "build", "refs_jsonl", "entries.tsv")

PAT = re.compile(r"(?i)radius|knn|pdist|ball|点云|近邻|poisson")

rows = []
with open(IDX, "r", encoding="utf-8", newline="") as f:
    r = csv.DictReader(f, delimiter="\t")
    for row in r:
        p = row.get("path") or ""
        if PAT.search(p):
            rows.append(row)

print("hit_rows=%d" % len(rows))
print("")
for row in rows:
    print("[%s:%s] cat=%s season=%s team=%s op=%s lines=%s bytes=%s" % (
        row["file"], row["lineno"], row["category"], row["season"], row["team"],
        row["operator"], row["lines"], row["bytes"]))
    print("    path=%s" % row["path"])
print("")

# 只对被点名的少量行取正文摘录
WANT = [
    ("docs_analysis.jsonl", "48"),
    ("code_cann.jsonl", "3963"),
    ("code_cann.jsonl", "4585"),
    ("code_cann.jsonl", "4796"),
    ("code_cann.jsonl", "5285"),
    ("code_cann.jsonl", "3879"),
]
print("=" * 78)
print("内容摘录（前 900 字符）")
for fname, lineno in WANT:
    fp = os.path.join(JL, fname)
    want = int(lineno)
    with open(fp, "r", encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            if i == want:
                try:
                    obj = json.loads(line)
                except Exception as e:
                    print("!! parse fail %s:%s %r" % (fname, lineno, e))
                    break
                print("")
                print("-" * 78)
                print("### %s:%s  path=%s  lines=%s bytes=%s" % (
                    fname, lineno, obj.get("path"), obj.get("lines"), obj.get("bytes")))
                c = obj.get("content") or ""
                print("--- content head 900 ---")
                print(c[:900])
                break
        else:
            print("!! missing line %s:%s" % (fname, lineno))
