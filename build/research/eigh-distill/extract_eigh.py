#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把 code_elec.jsonl 里 path 含 eigh 的 68 条记录抽到 extract/ 下，并出清单。
记录 key + 文件名 + 行数 会被写进 manifest.txt（供报告引用"第 N 条记录的 id=..."）。
"""
import io, json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
DS = os.path.join(ROOT, "refs", "算子库_JSONL数据集", "算子库_JSONL")
BASE = os.path.join(ROOT, "build", "research", "eigh-distill", "extract")
os.makedirs(BASE, exist_ok=True)
man = io.open(os.path.join(BASE, "manifest.txt"), "w", encoding="utf-8", newline="\n")

n = 0
with io.open(os.path.join(DS, "code_elec.jsonl"), encoding="utf-8", newline="") as f:
    for ln, line in enumerate(f, 1):
        line = line.strip()
        if not line:
            continue
        d = json.loads(line)
        p = (d.get("path") or "").replace("\\", "/")
        if "eigh" not in p.lower():
            continue
        n += 1
        m = re.search(r"submissioins/([^/]+)/code/(.+)$", p)
        team, rel = (m.group(1), m.group(2)) if m else ("_unknown", p.split("/")[-1])
        dst = os.path.join(BASE, team, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        c = d.get("content") or ""
        with io.open(dst, "w", encoding="utf-8", newline="\n") as g:
            g.write(c)
        real = c.count("\n") + (0 if c.endswith("\n") else 1)
        man.write("%3d  line=%-5d key=%-14s lang=%-4s lines=%-6s bytes=%-8s %s\n"
                  % (n, ln, d.get("id"), d.get("lang"), d.get("lines"), d.get("bytes"), team + "/" + rel))
man.close()
print("records =", n, "->", BASE)
