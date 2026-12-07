# -*- coding: utf-8 -*-
"""Print the actual diff text of stackable candidates vs v870-slim-mech."""
import difflib, io, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
R = ROOT / "ops" / "radius"
BASE = R / "v870-slim-mech" / "op_kernel" / "radius.cpp"


def L(p):
    return io.open(p, "r", encoding="utf-8", newline="").read().split("\n")


base = L(BASE)
CTX = 3

pkgs = sys.argv[1:] or ["v887-chain2x", "v930-bulk"]
for pk in pkgs:
    cur = L(R / pk / "op_kernel" / "radius.cpp")
    print("#" * 76)
    print("### %s   (%d lines vs base %d)" % (pk, len(cur), len(base)))
    print("#" * 76)
    sm = difflib.SequenceMatcher(None, base, cur, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        lo = max(0, i1 - CTX)
        hi = min(len(base), i2 + CTX)
        print("\n--- %s  base[%d..%d) -> cur[%d..%d)" % (tag, i1 + 1, i2, j1 + 1, j2))
        for k in range(lo, i1):
            print("    %5d | %s" % (k + 1, base[k]))
        for k in range(i1, i2):
            print("  - %5d | %s" % (k + 1, base[k]))
        for k in range(j1, j2):
            print("  + %5d | %s" % (k + 1, cur[k]))
        for k in range(i2, hi):
            print("    %5d | %s" % (k + 1, base[k]))
