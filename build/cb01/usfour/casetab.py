# -*- coding: utf-8 -*-
"""Print the case table of the two frozen suites (name, n, m, d, k, r, dtype, half) so the
instrumented run can pick shapes that actually enter RadiusGridScan."""
import ast
import io
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
print("%-6s %-28s %8s %8s %3s %5s %6s %5s %5s %4s" % (
    "suite", "name", "n", "m", "d", "k", "r", "dt", "same", "cm"))
for fn in ("_suite_vec.py", "_suite_cells.py"):
    txt = io.open(os.path.join(ROOT, "build", fn), encoding="utf-8").read()
    i = txt.index("CASES = [")
    j = txt.index("[", i)
    depth = 0
    for k in range(j, len(txt)):
        if txt[k] == "[":
            depth += 1
        elif txt[k] == "]":
            depth -= 1
            if depth == 0:
                break
    for t in ast.literal_eval(txt[j:k + 1]):
        name, n, m, d, k, r, dt, ign, same, half = t
        # armWorth (v1483 L2093): n*(0.156-6/128) - 1400 - n*128/m > 0  => cells arm (GridScan skipped)
        aw = n * (0.156 - 6.0 / 128.0) - 1400.0 - n * 128.0 / m
        print("%-6s %-28s %8d %8d %3d %5d %6.2f %5s %5d %4s   armWorth=%+8.1f %s" % (
            fn[7:-3], name, n, m, d, k, r, dt, same, half, aw,
            "CELLS" if aw > 0 else "GRID"))
