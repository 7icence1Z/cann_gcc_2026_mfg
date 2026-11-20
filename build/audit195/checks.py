# -*- coding: utf-8 -*-
"""Upload-surface checks for ops/radius/v195-nearestk (read-only)."""
import hashlib
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BASE = os.path.join(ROOT, "ops", "radius", "v195-nearestk")
FILES = ["op_kernel/radius.cpp", "op_kernel/radius_tiling.h",
         "op_kernel/tiling_key_radius.h", "op_host/radius.cpp"]
BAD = ["PRINTF", "getenv", "printf(", "std::cout", "std::cerr"]

tot = 0
for f in FILES:
    p = os.path.join(BASE, f)
    b = open(p, "rb").read()
    t = b.decode("utf-8")
    tot += len(b)
    print("%-32s %6d B  md5=%s  CRLF=%d  LF=%d" % (
        f, len(b), hashlib.md5(b).hexdigest(), b.count(b"\r\n"), t.count("\n")))
    inc = re.findall(r'#include\s+[<"][^>"]+[>"]', t)
    print("    includes: " + ", ".join(inc))
    hits = [w for w in BAD if w in t]
    if hits:
        print("    !! forbidden tokens: " + ", ".join(hits))
print("total upload bytes (4 cores) = %d" % tot)

host = open(os.path.join(BASE, "op_host/radius.cpp"), encoding="utf-8").read().split("\n")
for i, ln in enumerate(host, 1):
    if "WorkspaceSize" in ln or "workspace" in ln.lower():
        print("host:%d: %s" % (i, ln.strip()))
    if "tiling->by" in ln or "tiling->bx" in ln:
        print("host:%d: %s" % (i, ln.strip()))
