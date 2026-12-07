# -*- coding: utf-8 -*-
"""Inspect raw structure of a few shotlog rows (UTF-8), field by field."""
import io

PATH = r"build\shotlog.tsv"
with io.open(PATH, "r", encoding="utf-8", errors="replace") as f:
    lines = [ln.rstrip("\n") for ln in f]
print("total lines", len(lines))
for idx in (2, 100, 200, 300, 380, 400, 405, 409, 410):
    if idx >= len(lines):
        continue
    ln = lines[idx]
    fs = ln.split("\t")
    print("\n--- line %d : %d fields" % (idx, len(fs)))
    for i, f in enumerate(fs):
        show = f if len(f) < 120 else f[:120] + "..."
        print("   [%d] %s" % (i, show))
