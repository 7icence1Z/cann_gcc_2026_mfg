# -*- coding: utf-8 -*-
"""Compact view of the layrun dumps: only the columns the lchain admission table needs."""
import io
import sys

sys.stdout.reconfigure(encoding="utf-8")
COLS = ["ubBase", "ubEnd", "wEnd", "wslotMin", "Lmax", "perQF",
        "alMax", "blk", "nqMax", "capMax", "frm", "frm1", "nf1", "nf2", "nf3", "nf4"]
for fn in sys.argv[1:]:
    print("=" * 150)
    print(fn)
    for ln in io.open(fn, encoding="utf-8").read().split("\n"):
        if not ln.strip() or ln.startswith("kernel") or ln.startswith("anchors"):
            print(ln)
            continue
        if ln.startswith("TOTAL"):
            print(ln)
            continue
        head, _, tail = ln.partition("  ")
        d = dict(kv.split("=", 1) for kv in tail.split() if "=" in kv)
        name = " ".join(head.split()[:3])
        print("%-56s %s" % (name, " ".join("%s=%s" % (c, d.get(c, "-")) for c in COLS)))
