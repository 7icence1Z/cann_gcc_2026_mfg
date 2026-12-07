# -*- coding: utf-8 -*-
import io, pathlib
ROOT = pathlib.Path(r"D:\cann_gcc_2026_mfg")
ops = ROOT/"ops"/"radius"
def rd(p): return io.open(str(p), encoding="utf-8", newline="").read()
k = rd(ops/"v2071-c6-c3-base"/"op_kernel"/"radius.cpp")
print("haloG lines:")
for i,l in enumerate(k.split("\n"),1):
    if "haloG" in l: print(" %d| %s" % (i, l[:110]))
print("\n=== kW / rst / staging evidence ===")
for i,l in enumerate(k.split("\n"),1):
    if ("kW" in l and ("bool" in l or "rst" in l or "if" in l)) or "stOff" in l:
        print(" %d| %s" % (i, l[:120]))
