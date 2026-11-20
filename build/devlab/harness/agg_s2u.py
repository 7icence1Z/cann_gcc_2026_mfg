"""Aggregate the 3-way c2 oracle grid (s2u / s2ub / v373-ntab).

Input: raw stdout of c2_s2u_dump.sh saved to build/devlab/c2/s2u_raw.txt
Per (tag, variant): min over the 2 passes of the reported `min=` and `p10=`.
Verify: PASS only if every row for that (tag,variant) says PASS and mismatches=0.
"""
import collections
import re
import sys

RAW = "build/devlab/c2/s2u_raw.txt"
TAGS = ["A128", "A192", "A256", "A384", "A512", "A1k", "A2k", "B1k20", "B2k20",
        "E512", "E1k", "E2k", "Z192", "Z512", "U2kE"]
VARIANTS = ["v373-ntab", "s2ub", "s2u"]

MIN = re.compile(r"min=([0-9.]+)")
P10 = re.compile(r"p10=([0-9.]+)")

best = collections.defaultdict(dict)      # (tag, variant) -> dict(min, p10, ok)
for line in open(RAW, encoding="utf-8", errors="replace"):
    f = line.rstrip("\n").split("\t")
    if len(f) < 10 or f[0] not in TAGS:
        continue
    tag, pas, var, ver, mis, tim = f[0], f[1], f[2], f[7], f[8], f[9]
    m, p = MIN.search(tim), P10.search(tim)
    if not (m and p):
        continue
    k = (tag, var)
    cur = best[k]
    ok = (ver == "PASS" and mis == "0")
    cur["min"] = min(cur.get("min", 1e9), float(m.group(1)))
    cur["p10"] = min(cur.get("p10", 1e9), float(p.group(1)))
    cur["ok"] = cur.get("ok", True) and ok
    cur["rows"] = cur.get("rows", 0) + 1

print("tag       base_min  s2ub_min  s2u_min | s2ub/base  s2u/base  s2u/s2ub | PASS b/ub/u")
print("-" * 92)
tot = {"base": 0.0, "s2ub": 0.0, "s2u": 0.0}
for t in TAGS:
    row = []
    for v in VARIANTS:
        c = best.get((t, v))
        row.append(c)
    def g(c, key):
        return c[key] if c else float("nan")
    b, u, n = row
    if not (b and u and n):
        print("%-9s  (missing: %s)" % (t, [v for v, c in zip(VARIANTS, row) if not c]))
        continue
    rb, ru, rn = g(b, "min"), g(u, "min"), g(n, "min")
    tot["base"] += rb
    tot["s2ub"] += ru
    tot["s2u"] += rn
    print("%-9s  %8.2f  %8.2f  %8.2f | %8.3f  %8.3f  %8.3f | %s" %
          (t, rb, ru, rn, rb / ru, rb / rn, ru / rn,
           "%s/%s/%s" % ("P" if b["ok"] else "F", "P" if u["ok"] else "F", "P" if n["ok"] else "F")))
print("-" * 92)
print("%-9s  %8.2f  %8.2f  %8.2f | %8.3f  %8.3f  %8.3f" %
      ("SUM", tot["base"], tot["s2ub"], tot["s2u"],
       tot["base"] / tot["s2ub"], tot["base"] / tot["s2u"], tot["s2ub"] / tot["s2u"]))
np = sum(1 for t in TAGS for v in VARIANTS if (best.get((t, v)) or {}).get("ok"))
print("PASS cells: %d / %d" % (np, len(TAGS) * len(VARIANTS)))
rows = sum(c.get("rows", 0) for c in best.values())
print("rows parsed: %d (expect 90)" % rows)
for v in VARIANTS:
    bad = [t for t in TAGS if not (best.get((t, v)) or {}).get("ok", False)]
    print("  %-10s fail/missing: %s" % (v, " ".join(bad) if bad else "none"))
