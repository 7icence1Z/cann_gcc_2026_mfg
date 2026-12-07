# -*- coding: utf-8 -*-
"""Cross-check: which ops/radius packages have a shotlog row, and which do not.
Read-only. Prints the never-fired package list (desc) with kernel size."""
import io
import os
import re

ROOT = r"ops\radius"

# 1) collect shotlog variant names (field 1)
names = set()
with io.open(r"build\shotlog.tsv", "r", encoding="utf-8", errors="replace") as f:
    for ln in f:
        if ln.startswith("#") or not ln.strip():
            continue
        fs = ln.split("\t")
        if len(fs) > 1:
            names.add(fs[1].strip())

# 2) collect package dirs
pkgs = []
for d in os.listdir(ROOT):
    p = os.path.join(ROOT, d)
    if not os.path.isdir(p):
        continue
    m = re.match(r"^v(\d+)-(.+)$", d)
    if not m:
        continue
    kf = os.path.join(p, "op_kernel", "radius.cpp")
    sz = os.path.getsize(kf) if os.path.exists(kf) else -1
    pkgs.append((int(m.group(1)), d, sz))

pkgs.sort()

fired = [x for x in pkgs if x[1] in names]
unfired = [x for x in pkgs if x[1] not in names]

print("packages: %d  fired(name-exact): %d  unfired: %d" % (len(pkgs), len(fired), len(unfired)))
print("max number: %s" % (pkgs[-1][1],))
print("\n=== never-fired packages with number >= 1000 (desc) ===")
for n, d, sz in reversed([x for x in unfired if x[0] >= 1000]):
    print("  v%-5d %-32s kernel=%7d B" % (n, d[len(str(n)) + 2:], sz))
print("\n=== never-fired packages, number < 1000: %d (omitted) ==="
      % len([x for x in unfired if x[0] < 1000]))
print("\n=== fired packages with number >= 1000, with their c3 reading ===")
c3 = {}
with io.open(r"build\shotlog.tsv", "r", encoding="utf-8", errors="replace") as f:
    N = re.compile(r"(?<![\w.])(\d+\.\d+)(?![\w.])")
    for ln in f:
        if ln.startswith("#") or not ln.strip():
            continue
        fs = ln.split("\t")
        if len(fs) < 4:
            continue
        nums = N.findall(fs[3])
        if len(nums) == 8:
            c3.setdefault(fs[1].strip(), []).append("%.2f" % float(nums[2]))
for n, d, sz in [x for x in fired if x[0] >= 1000]:
    print("  v%-5d %-32s c3=%s" % (n, d[len(str(n)) + 2:], " ".join(c3.get(d, []))))
