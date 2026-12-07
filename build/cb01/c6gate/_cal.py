# -*- coding: utf-8 -*-
"""c6gate 插桩基座：编译 4 个变体、跑单个 case 计时（校准用）。"""
import importlib.util, io, os, subprocess, sys, time
import numpy as np
sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
AB = os.path.join(ROOT, "build", "research", "2dtile", "ab2dt.py")
spec = importlib.util.spec_from_file_location("ab2dt", AB)
ab = importlib.util.module_from_spec(spec); spec.loader.exec_module(ab)
print("GXX", ab.GXX, "exists", os.path.exists(ab.GXX))
print("SHIM", ab.SHIM, "DRV", ab.DRV)
print("SIM attrs", [n for n in dir(ab.SIM) if not n.startswith("_")])
print("REFL", [n for n in dir(ab.REF) if "case" in n.lower()])
