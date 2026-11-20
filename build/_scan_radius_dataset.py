# -*- coding: utf-8 -*-
"""在 refs/算子库_JSONL数据集 里找 radius 算子的官方实现痕迹（只读扫描）。"""
import io
import os
import sys

BASE = os.path.join("refs", "\u7b97\u5b50\u5e93_JSONL\u6570\u636e\u96c6", "\u7b97\u5b50\u5e93_JSONL")
TARGET = b"radius"

for name in ("index.jsonl", "code_skill.jsonl", "code_cann.jsonl"):
    path = os.path.join(BASE, name)
    if not os.path.exists(path):
        print("[skip]", name)
        continue
    size = os.path.getsize(path)
    print("=== %s  %.1f MB ===" % (name, size / 1048576.0))
    with open(path, "rb") as f:
        data = f.read()
    hits = []
    start = 0
    while len(hits) < 12:
        p = data.find(TARGET, start)
        if p < 0:
            break
        hits.append(p)
        start = p + 1
    print("  radius 出现次数(前 12):", len(hits))
    for p in hits:
        lo = max(0, p - 160)
        hi = min(len(data), p + 160)
        frag = data[lo:hi].decode("utf-8", "replace").replace("\n", " ")
        print("  @" + str(p) + " ... " + frag)
    print()
