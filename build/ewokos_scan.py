# -*- coding: utf-8 -*-
"""Check whether MisaZhu/ewokos has any GPU / NPU / parallel-compute backend."""
import collections
import pathlib
import re

SRC = pathlib.Path(r"C:\Users\Lenovo\AppData\Local\Temp\dsh-spill-aq46R1\session-bfa45de60718\e96066413c06-web_fetch.txt")
txt = SRC.read_text(encoding="utf-8", errors="replace")
for a, b in (("\\_", "_"), ("\\[", "["), ("\\]", "]"), ("\\{", "{"), ("\\}", "}"), ("\\<", "<"), ("\\>", ">")):
    txt = txt.replace(a, b)

paths = re.findall(r'"path":\s*"([^"]+)"', txt)
print("paths found:", len(paths))
print("top-level split:", dict(collections.Counter(p.split("/")[0] for p in paths)))

KW = ["cuda", "gpu", "npu", "opencl", "vulkan", "metal", "tensor", "neon", "simd", "sse",
      "avx", "nna", "gnn", "knn", "octree", "kdtree", "kd-", "spatial", "radius",
      "neighbor", "pointcloud", "point_cloud", "math3d", "dst", "qsort", "heapsort"]

hit = False
low = [(p, p.lower()) for p in paths]
for k in KW:
    m = [p for p, lp in low if k in lp]
    if m:
        hit = True
        print("HIT %-12s %d  %s" % (k, len(m), m[:6]))
if not hit:
    print("NO KEYWORD HITS in any path")

# print the src/ / system/ subdir names to see what the OS actually contains
for pref in ("src/", "system/", "kernel/", "arch/"):
    subs = sorted(set(p.split("/")[1] for p in paths if p.startswith(pref) and "/" in p[len(pref):]))
    if subs:
        print("%-10s -> %s" % (pref, subs[:24]))
