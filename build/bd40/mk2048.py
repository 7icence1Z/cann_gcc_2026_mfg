# -*- coding: utf-8 -*-
"""生成 n=2048 的造表单价补点夹具（与 tabslim 的 F1/F7 同族：m=75 K=8 D=3 fp32 fill=0.12125）。

为了**不重写一套语义**，直接 import `build/tabslim/mkfx.py`，只把 OUT 指向本目录、加一个 spec。
    python -X utf8 -B build/bd40/mk2048.py
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build" / "tabslim"))
import mkfx  # noqa: E402

mkfx.OUT = ROOT / "build" / "bd40" / "fx"
mkfx.OUT.mkdir(parents=True, exist_ok=True)
mkfx.build("N2048", dict(m=75, K=8, n=2048, D=3, bx=1, by=1, dt="fp32", fill=0.12125, ign=0))
