# -*- coding: utf-8 -*-
"""_pkg541 -> _pkg541A: add the A/B arm (diag bit2 = force the old GM scalar path).

The judge package `ops/radius/v541-segub` must not reference `a.diag` (no such field there);
only this devlab twin gets the gate, so the same binary can run both arms back-to-back.
"""
import hashlib
import io
import os
import shutil

SRC = "build/devlab/wr/_pkg541"
DST = "build/devlab/wr/_pkg541A"
OLD = "    const bool segub = (!FP16) && ((int64_t)a.n * DD * 4 <= (int64_t)SEGUB_BYTES);\n"
NEW = ("    const bool segub = (!FP16) && ((int64_t)a.n * DD * 4 <= (int64_t)SEGUB_BYTES) &&\n"
       "                       ((a.diag & 4) == 0);   // [AB] diag bit2 = old GM scalar path\n")

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
p = DST + "/op_kernel/radius.cpp"
t = io.open(p, encoding="utf-8", newline="").read()
assert t.count(OLD) == 1, t.count(OLD)
t = t.replace(OLD, NEW)
io.open(p, "w", encoding="utf-8", newline="").write(t)
print("KERNEL_MD5_A=" + hashlib.md5(t.encode("utf-8")).hexdigest())
print("lines =", t.count("\n"))
