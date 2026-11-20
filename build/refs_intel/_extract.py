#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""只读抽取：按 entries.tsv 的 (源jsonl文件, 行号) 取正文。不联网、不改库。"""
import csv
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
JL = os.path.join(ROOT, "refs", "算子库_JSONL数据集", "算子库_JSONL")
IDX = os.path.join(ROOT, "build", "refs_jsonl", "entries.tsv")


def load_index():
    out = []
    with open(IDX, "r", encoding="utf-8", newline="") as f:
        rd = csv.reader(f, delimiter="\t")
        header = next(rd)
        for fld in rd:
            if len(fld) < 13:
                continue
            out.append({
                "src": fld[0],
                "lineno": int(fld[1]),
                "path": fld[7],
                "name": fld[8],
                "lines": fld[10],
                "bytes": fld[11],
            })
    return out


def get_content(src, lineno):
    fp = os.path.join(JL, src)
    with open(fp, "r", encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            if i == lineno:
                return json.loads(line)
    return None


def main():
    want_patterns = sys.argv[1:]
    idx = load_index()
    hits = []
    for row in idx:
        if row["path"].startswith("官方参考/大佬研究/算子大佬研究promax_文档"):
            continue  # promax 与 算子大佬研究_文档 是同一批文件的重复副本
        for pat in want_patterns:
            if pat in row["path"]:
                hits.append(row)
                break
    for row in hits:
        obj = get_content(row["src"], row["lineno"])
        print("=" * 78)
        print("### %s:%s  %s  (lines=%s bytes=%s)" % (
            row["src"], row["lineno"], row["path"], row["lines"], row["bytes"]))
        if obj is None:
            print("!! MISSING")
            continue
        c = obj.get("content") or ""
        print(c[: int(os.environ.get("HEAD", "1200"))])


if __name__ == "__main__":
    main()
