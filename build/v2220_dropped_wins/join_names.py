# -*- coding: utf-8 -*-
"""v2220 audit step 2 -- join packages to platform readings by VARIANT NAME.

Rationale: many NOTES.md self-report "未发" while the package *was* fired later
(e.g. v2217-c4c5-ignlane says 未发 but build/shots_pending.tsv has
6b0fff9585ad43bbe0d196a2).  So the authoritative key is the variant name in
build/shots_pending.tsv / build/shotlog.tsv / build/shots_cache.json.

Writes _scan/name_join.tsv and _scan/unread.tsv (packages with a sid but no
cached per-cell row -> to be queried read-only).
"""
import io
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "build", "v2220_dropped_wins", "_scan")
SID = re.compile(r"\b6b[0-9a-f]{22}\b")
PKG = re.compile(r"^v(\d{3,4})")


def read_lines(p, enc="utf-8"):
    with io.open(p, "r", encoding=enc, newline="") as f:
        return f.read().splitlines()


# variant -> [sid...]   (submission order preserved)
sub = {}
for ln in read_lines(os.path.join(ROOT, "build", "shots_pending.tsv")):
    p = ln.split("\t")
    if len(p) < 2:
        continue
    for x in p:
        if SID.fullmatch(x):
            sub.setdefault(p[0], []).append((x, p[-1] if p[-1] else ""))
            break

# per-sid cells from cache + shotlog
cells = {}
cache = json.load(io.open(os.path.join(ROOT, "build", "shots_cache.json"), encoding="utf-8"))
for sid, rec in cache.items():
    ts = [c.get("time_us") for c in rec.get("cases", [])]
    if len(ts) == 8 and all(isinstance(x, (int, float)) for x in ts):
        cells[sid] = [float(x) for x in ts]

FLOAT = re.compile(r"^\d+\.\d{2,3}$")
for ln in read_lines(os.path.join(ROOT, "build", "shotlog.tsv")):
    if ln.startswith("#") or not ln.strip():
        continue
    p = ln.split("\t")
    sid = next((x for x in p if SID.fullmatch(x)), None)
    if not sid or sid in cells:
        continue
    fl = [float(x) for x in p if FLOAT.match(x)]
    if len(fl) >= 8:
        cand = fl[-8:]
        if 2 < cand[0] < 40 and 30 < cand[2] < 200 and 60 < cand[3] < 3000:
            cells[sid] = cand

# package names
names = [d for d in sorted(os.listdir(os.path.join(ROOT, "ops", "radius")))
         if os.path.isdir(os.path.join(ROOT, "ops", "radius", d))
         and 1950 <= (int(PKG.match(d).group(1)) if PKG.match(d) else -1) <= 2217]

rows, unread, nosub = [], [], []
for n in names:
    hits = sub.get(n, [])
    got = [(sid, cells[sid]) for sid, _ in hits if sid in cells]
    if not hits:
        nosub.append(n)
        continue
    if got:
        sid, v = got[-1]
        rows.append((n, sid, v, len(hits)))
    else:
        unread.append((n, hits[-1][0], len(hits)))

with io.open(os.path.join(OUT, "name_join.tsv"), "w", encoding="utf-8", newline="\n") as f:
    f.write("pkg\tsid\tnshots\tc1\tc2\tc3\tc4\tc5\tc6\tc7\tc8\n")
    for n, sid, v, k in sorted(rows):
        f.write("%s\t%s\t%d\t%s\n" % (n, sid, k, "\t".join("%.3f" % x for x in v)))
with io.open(os.path.join(OUT, "unread.tsv"), "w", encoding="utf-8", newline="\n") as f:
    f.write("pkg\tsid\tnshots\n")
    for n, sid, k in unread:
        f.write("%s\t%s\t%d\n" % (n, sid, k))

print("target packages      : %d" % len(names))
print("submitted (by name)  : %d" % (len(names) - len(nosub)))
print("  with cached cells  : %d  -> name_join.tsv" % len(rows))
print("  need platform query: %d  -> unread.tsv" % len(unread))
print("never submitted      : %d" % len(nosub))
