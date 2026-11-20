# -*- coding: utf-8 -*-
"""Path-based candidate listing from entries.tsv (no content reads)."""
import io
import re

OUT = r"D:\cann_gcc_2026_mfg\build\refs_jsonl"
rows = [l.rstrip("\n").split("\t") for l in io.open(OUT + r"\entries.tsv", encoding="utf-8")][1:]

PATS = [
    r"radius",
    r"knn",
    r"ball_query|ballquery",
    r"point_cloud|pointcloud",
    r"gnn",
    r"furthest|fps",
]

lines = []
for pat in PATS:
    p = re.compile(pat, re.I)
    s = [r for r in rows if p.search(r[7])]
    lines.append("=" * 100)
    lines.append(f"{pat} -> {len(s)} records")
    for r in s[:80]:
        fn, ln = r[0], r[1]
        rid, cat, season, team, op = r[2], r[3], r[4], r[5], r[6]
        path = r[7]
        lang = r[8] if len(r) > 8 else ""
        bytes_ = r[10] if len(r) > 10 else ""
        lines.append(f"  {fn}:{ln}\t{lang}\t{bytes_}B\t{op[:28]}\t{path[:160]}")
    if len(s) > 80:
        lines.append(f"  ... ({len(s)-80} more)")

txt = "\n".join(lines)
print(txt)
io.open(OUT + r"\path_cands2.txt", "w", encoding="utf-8", newline="\n").write(txt + "\n")
