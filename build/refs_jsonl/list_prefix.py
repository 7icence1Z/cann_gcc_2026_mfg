# -*- coding: utf-8 -*-
"""List records whose path starts with a given prefix."""
import io
import sys

OUT = r"D:\cann_gcc_2026_mfg\build\refs_jsonl"
rows = [l.rstrip("\n").split("\t") for l in io.open(OUT + r"\entries.tsv", encoding="utf-8")][1:]

prefixes = sys.argv[1:]
lines = []
for pre in prefixes:
    s = [r for r in rows if pre.lower() in r[7].lower()]
    lines.append("=" * 100)
    lines.append(f"substr {pre!r} -> {len(s)} records")
    for r in s:
        fn, ln = r[0], r[1]
        op = r[6]
        path = r[7]
        lns = r[10]
        by = r[11]
        lines.append(f"  {fn}:{ln}\t{lns}L\t{by}B\t{op[:24]}\t{path}")
txt = "\n".join(lines)
print(txt)
io.open(OUT + r"\prefix_list.txt", "w", encoding="utf-8", newline="\n").write(txt + "\n")
