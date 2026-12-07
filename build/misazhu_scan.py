# -*- coding: utf-8 -*-
"""Scan the spilled GitHub API dump for MisaZhu's repos (split on repo-object boundaries)."""
import re
import pathlib

SRC = pathlib.Path(r"C:\Users\Lenovo\AppData\Local\Temp\dsh-spill-aq46R1\session-bfa45de60718\4b3da7a27374-web_fetch.txt")
txt = SRC.read_text(encoding="utf-8", errors="replace")
# the dump is markdown-escaped: backslash before _ [ ] etc.
for a, b in (("\\_", "_"), ("\\[", "["), ("\\]", "]"), ("\\{", "{"), ("\\}", "}"), ("\\<", "<"), ("\\>", ">")):
    txt = txt.replace(a, b)

names = re.findall(r'"full_name":\s*"MisaZhu/([^"]+)"', txt)
print("full_name occurrences:", len(names), "unique:", len(set(names)))

# split on the start of a top-level repo object
parts = re.split(r'(?=\{\s*"id":\s*\d+,\s*"node_id")', txt)
print("parts:", len(parts))

rows = []
for p in parts:
    m = re.search(r'"full_name":\s*"MisaZhu/([^"]+)"', p)
    if not m:
        continue
    name = m.group(1)
    lm = re.search(r'"language":\s*"([^"]*)"', p)
    dm = re.search(r'"description":\s*"([^"]*)"', p)
    sm = re.search(r'"stargazers_count":\s*(\d+)', p)
    um = re.search(r'"updated_at":\s*"([^"]*)"', p)
    rows.append((name,
                 lm.group(1) if lm else "-",
                 int(sm.group(1)) if sm else 0,
                 (um.group(1) if um else "")[:10],
                 (dm.group(1) if dm else "").replace("\\_", "_")[:80]))

seen, out = set(), []
for r in rows:
    if r[0] in seen:
        continue
    seen.add(r[0])
    out.append(r)

print("\n%d unique repos" % len(out))
print("%-26s %-11s %6s %-11s %s" % ("name", "lang", "stars", "updated", "description"))
for r in sorted(out, key=lambda x: -x[2]):
    print("%-26s %-11s %6d %-11s %s" % r)

KW = ("cuda", "gpu", "nvidia", "tensor", "neighbor", "radius", "knn", "octree", "kdtree",
      "ball", "point", "search", "vector", "ascend", "npu", "spatial", "parallel", "simd",
      "aarch64", "risc", "gpio")
print("\n=== keyword hits ===")
hits = [r for r in out if any(k in (r[0] + " " + r[4]).lower() for k in KW)]
for r in hits:
    print("HIT %-26s %s" % (r[0], r[4]))
if not hits:
    print("(none)")
