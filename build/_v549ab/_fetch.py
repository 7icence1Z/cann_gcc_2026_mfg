# -*- coding: utf-8 -*-
"""把远端 c1chain2.out 取回本地（UTF-8, LF），供 _c1tab.py 解析。"""
import importlib.util
import io
import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8")
H = pathlib.Path("build/_v549ab")
spec = importlib.util.spec_from_file_location("ub", str(H / "ub.py"))
ub = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ub)
out = ub.sh("cat /workspace/dsh/wr/ab/c1chain2.out", 120)
print("rc", out["rc"], "bytes", len(out["out"]))
io.open("build/_v549ab/c1chain2.raw.txt", "w", encoding="utf-8", newline="\n").write(out["out"])
