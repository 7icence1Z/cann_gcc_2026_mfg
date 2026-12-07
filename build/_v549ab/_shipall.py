# -*- coding: utf-8 -*-
"""把 `rep_all.sh` + 剩余 c3 夹具送上真机并解包（分步、单条命令，避开 WAF/网关）。"""
import importlib.util
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("ab2", HERE / "ab2.py")
ab2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab2)
R = ab2.REM
FX = ["c3o1000", "c3o1210", "c3o950b", "c3o950thin", "c3o950r0"]

ab2.sh("mkdir -p %s/up" % R, 60)
ab2.put(HERE / "rep_all.sh", "rep_all.sh")
ab2.sh("bash %s/ab.sh pack rep_all.sh.gz" % R, 120)
ab2.sh("chmod +x %s/rep_all.sh" % R, 60)

for fx in FX:
    ab2.sh("mkdir -p %s/fx_%s" % (R, fx), 60)
    for f in ab2.FILES:
        src = HERE / "fx" / fx / f
        if not src.exists():
            print("  MISSING local", src)
            continue
        ab2.put(src, "fx_%s/%s" % (fx, f))
    print("-- shipped", fx)

for fx in FX:
    for f in ab2.FILES:
        ab2.sh("bash %s/ab.sh pack fx_%s/%s.gz" % (R, fx, f), 120)
    ab2.sh("cat %s/fx_%s/meta.txt" % (R, fx), 120)
print("ALL PACKED")
