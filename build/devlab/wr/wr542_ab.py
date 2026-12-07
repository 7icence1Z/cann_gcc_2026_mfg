# -*- coding: utf-8 -*-
"""_pkg542 -> _pkg542A: one-line A/B gate, diag bit9 (512) = old 4-way-only behaviour."""
import hashlib
import io
import os
import shutil

SRC = "build/devlab/wr/_pkg542"
DST = "build/devlab/wr/_pkg542A"
OLD = "        for (; j + 8 <= jend; j += 8) {\n"
NEW = "        for (; ((a.diag & 512u) == 0u) && j + 8 <= jend; j += 8) {   // [AB] bit9 = 4-way only\n"

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
p = DST + "/op_kernel/radius.cpp"
t = io.open(p, encoding="utf-8", newline="").read()
assert t.count(OLD) == 1, t.count(OLD)
t = t.replace(OLD, NEW)
io.open(p, "w", encoding="utf-8", newline="").write(t)
print("KERNEL_MD5_A=" + hashlib.md5(t.encode("utf-8")).hexdigest())
