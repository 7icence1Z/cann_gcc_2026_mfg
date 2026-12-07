#!/usr/bin/env python3
"""v2063-c3-fast 4 文件体积 / md5 / CRLF 体检（新增脚本）。"""
import hashlib
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PKG = os.path.join(ROOT, "ops", "radius", "v2063-c3-fast")
BASE = os.path.join(ROOT, "ops", "radius", "v2058-t8-halo2d-ycast")
FILES = [
    "op_host/radius.cpp",
    "op_kernel/radius.cpp",
    "op_kernel/radius_tiling.h",
    "op_kernel/tiling_key_radius.h",
]

tot = 0
for rel in FILES:
    for tag, base in (("v2063", PKG), ("v2058", BASE)):
        p = os.path.join(base, rel)
        b = open(p, "rb").read()
        print("%-6s %-30s %8d B  md5=%s  crlf=%d"
              % (tag, rel, len(b), hashlib.md5(b).hexdigest()[:10], b.count(b"\r\n")))
        if tag == "v2063":
            tot += len(b)
print()
print("v2063 四文件合计 %d B = %.1f KiB（上限 399360 B）" % (tot, tot / 1024.0))
h = open(os.path.join(PKG, "op_host/radius.cpp"), "rb").read()
print("workspace 线索：", [ln.strip() for ln in h.decode("utf-8").split("\n")
                          if "workspace" in ln][:4])
for rel in os.listdir(os.path.join(PKG, "op_kernel")):
    pass
print("包内文件：", sorted(os.listdir(PKG)), sorted(os.listdir(os.path.join(PKG, "op_kernel"))))
