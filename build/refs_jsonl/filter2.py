# -*- coding: utf-8 -*-
"""Filter kw_hits2.tsv by any of the given patterns (argv) and print compact rows."""
import io
import sys

OUT = r"D:\cann_gcc_2026_mfg\build\refs_jsonl"
rows = [l.rstrip("\n").split("\t") for l in io.open(OUT + r"\kw_hits2.tsv", encoding="utf-8")][1:]
keys = sys.argv[1:]
sel = []
for r in rows:
    m = r[7].split(",")
    if any(k in m for k in keys):
        sel.append(r)
print(f"matched {len(sel)} records for {keys}")
for r in sel:
    fn, ln, rid, op, path, by, clen, m = r
    print(f"{fn}:{ln}\t{by}B\t{clen}ch\t{m}\t{path}")
