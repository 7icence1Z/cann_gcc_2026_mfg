# -*- coding: utf-8 -*-
"""按片上传网格夹具（二进制安全 + 逐文件 md5 核对）。

    python -X utf8 -B build/_v549ab/_shipgrid.py <start> <count>
"""
import importlib.util
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
start = int(sys.argv[1]) if len(sys.argv) > 1 else 0
count = int(sys.argv[2]) if len(sys.argv) > 2 else 12

spec = importlib.util.spec_from_file_location("pr", HERE / "_putraw.py")
pr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pr)
fxs = sorted(p.name for p in (HERE / "fx").iterdir() if p.is_dir() and p.name.startswith("c3g"))
sl = fxs[start:start + count]
print("slice %d..%d of %d: %s" % (start, start + len(sl), len(fxs), " ".join(sl)))
for fx in sl:
    for f in pr.BINS + ["meta.txt"]:
        lp = HERE / "fx" / fx / f
        pr.put_raw(lp, "fx_%s/%s" % (fx, f))
print("SHIPPED %d" % len(sl))
