# -*- coding: utf-8 -*-
"""v802/v803 产物自检：只读，不改任何包。打印 host 的唯一插入块、实际行号、行尾与 md5。

用法: python -X utf8 -B build/cloud24_mk80N_chk.py
"""
import difflib
import hashlib
import pathlib

BASE = "v735-qcells-ncby-n"
ROOT = pathlib.Path(".")
baseh = (ROOT / f"ops/radius/{BASE}/op_host/radius.cpp").read_bytes()
basek = (ROOT / f"ops/radius/{BASE}/op_kernel/radius.cpp").read_bytes()
basel = baseh.decode("utf-8").splitlines()
print(f"base host md5 {hashlib.md5(baseh).hexdigest().upper()}  kernel md5 {hashlib.md5(basek).hexdigest().upper()}")

for pkg in ("v802-hspin0", "v803-hdruler"):
    p = ROOT / f"ops/radius/{pkg}"
    hb = (p / "op_host/radius.cpp").read_bytes()
    kb = (p / "op_kernel/radius.cpp").read_bytes()
    nb = (p / "NOTES.md").read_bytes()
    newl = hb.decode("utf-8").splitlines()
    print("=" * 24, pkg)
    print(f"  host md5 {hashlib.md5(hb).hexdigest().upper()} ({len(hb)-len(baseh):+d} B)  CRLF={b'\\r\\n' in hb}")
    print(f"  kernel md5 {hashlib.md5(kb).hexdigest().upper()}  same={kb == basek}")
    print(f"  NOTES CRLF={b'\\r\\n' in nb}  tiling.h same={(p/'op_kernel/radius_tiling.h').read_bytes() == (ROOT/f'ops/radius/{BASE}/op_kernel/radius_tiling.h').read_bytes()}")
    for line in difflib.unified_diff(basel, newl, lineterm="", n=1):
        print("  " + line)
    for i, l in enumerate(newl, 1):
        if "tiling->spin" in l or "dspin" in l:
            print(f"  -> L{i}: {l.strip()}")
