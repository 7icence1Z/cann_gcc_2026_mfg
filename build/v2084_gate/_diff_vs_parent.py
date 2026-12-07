# -*- coding: utf-8 -*-
"""Unified diff of ops/radius/v2084-c4c5-batch vs ops/radius/v2072-t11-combo."""
import difflib
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
A = ROOT / "ops" / "radius" / "v2072-t11-combo"
B = ROOT / "ops" / "radius" / "v2084-c4c5-batch"
FILES = ["op_host/radius.cpp", "op_kernel/radius.cpp",
         "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h", "NOTES.md"]

for rel in FILES:
    a = (A / rel).read_text(encoding="utf-8").splitlines(keepends=True)
    b = (B / rel).read_text(encoding="utf-8").splitlines(keepends=True)
    if a == b:
        print("== %s : IDENTICAL (%d lines)" % (rel, len(a)))
        continue
    d = list(difflib.unified_diff(a, b, fromfile="v2072/" + rel, tofile="v2084/" + rel, n=6))
    print("== %s : %d lines changed" % (rel, len([x for x in d if x.startswith("+") or x.startswith("-")])))
    sys.stdout.writelines(d)
