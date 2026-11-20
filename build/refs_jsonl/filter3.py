# -*- coding: utf-8 -*-
"""Filter kw_hits3.tsv by Chinese patterns."""
import io
import sys

OUT = r"D:\cann_gcc_2026_mfg\build\refs_jsonl"
rows = [l.rstrip("\n").split("\t") for l in io.open(OUT + r"\kw_hits3.tsv", encoding="utf-8")][1:]
keys = sys.argv[1:]
sel = [r for r in rows if any(k in r[7].split(",") for k in keys)]
print(f"matched {len(sel)} for {keys}")
for r in sel:
    fn, ln, rid, op, path, by, clen, m = r
    print(f"{fn}:{ln}\t{by}B\t{m}\t{path}")
