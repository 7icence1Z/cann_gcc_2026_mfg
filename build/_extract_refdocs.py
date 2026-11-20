# -*- coding: utf-8 -*-
"""把 4 支官方队伍的 radius design.md 抽到 build/_refdoc/ 并搜 row1/偏移关键词（只读）。"""
import io
import json
import os

BASE = os.path.join("refs", "\u7b97\u5b50\u5e93_JSONL\u6570\u636e\u96c6", "\u7b97\u5b50\u5e93_JSONL")
PATH = os.path.join(BASE, "code_cann.jsonl")
OUTDIR = os.path.join("build", "_refdoc")

if not os.path.isdir(OUTDIR):
    os.makedirs(OUTDIR)

with open(PATH, "rb") as f:
    data = f.read()

KEYS = (b"08-7-radius", b"self_test_case")
written = {}
pos = 0
while True:
    p = data.find(b"08-7-radius", pos)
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
    path = str(obj.get("path", ""))
    content = obj.get("content") or ""
    if "promax" in path or not content:
        continue
    team = path.split("08-7-radius/")[-1].split("/")[0]
    if team in written:
        continue
    written[team] = True
    dst = os.path.join(OUTDIR, "%s_design.md" % team)
    with io.open(dst, "w", encoding="utf-8", newline="\n") as w:
        w.write(content)
    print("写出 %s (%d 字符) <- %s" % (dst, len(content), path))

print()
KW = ["\u504f\u79fb", "\u6279\u5185", "\u5168\u5c40", "row1", "out[1", "\u7d22\u5f15\u5bf9", "\u672a\u547d\u4e2d"]
for team in sorted(written):
    dst = os.path.join(OUTDIR, "%s_design.md" % team)
    with io.open(dst, "r", encoding="utf-8", newline="") as f:
        lines = f.read().replace("\r\n", "\n").split("\n")
    print("===== %s (%d 行) =====" % (team, len(lines)))
    hit = 0
    for idx, ln in enumerate(lines):
        if any(k in ln for k in KW):
            print("  L%d: %s" % (idx + 1, ln.strip()[:150]))
            hit += 1
            if hit >= 12:
                break
    print()
