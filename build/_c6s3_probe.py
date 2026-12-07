# -*- coding: utf-8 -*-
"""Scratch: scan NOTES for 507015 mentions + print geometry table for kW shapes."""
import io, glob, os, sys

def scan():
    rows = []
    for p in glob.glob('ops/radius/v21*/NOTES.md'):
        try:
            t = io.open(p, encoding='utf-8', errors='replace').read()
        except Exception:
            continue
        n = t.count('507015')
        if n:
            rows.append((os.path.basename(os.path.dirname(p)), n, len(t)))
    for r in sorted(rows, key=lambda x: -x[1])[:40]:
        print(r)

if __name__ == '__main__':
    scan()
