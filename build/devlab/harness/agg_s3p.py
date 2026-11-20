"""Aggregate the S3' grid (s3p vs v373-ntab), 13 tags x 2 passes."""
import collections
import re

RAW = "build/devlab/c2/s3p_raw.txt"
TAGS = ["A256", "A512", "A1k", "A2k", "A1kK4", "A2kK4", "B1k20", "B2k20",
        "E512", "E1k", "E2k", "Z192", "U2kE"]
VARIANTS = ["v373-ntab", "s3p"]
MIN = re.compile(r"min=([0-9.]+)")
P10 = re.compile(r"p10=([0-9.]+)")

best = collections.defaultdict(dict)
for line in open(RAW, encoding="utf-8", errors="replace"):
    f = line.rstrip("\n").split("\t")
    if len(f) < 10 or f[0] not in TAGS or f[2] not in VARIANTS:
        continue
    m, p = MIN.search(f[9]), P10.search(f[9])
    if not (m and p):
        continue
    c = best[(f[0], f[2])]
    c["min"] = min(c.get("min", 1e9), float(m.group(1)))
    c["p10"] = min(c.get("p10", 1e9), float(p.group(1)))
    c["ok"] = c.get("ok", True) and f[7] == "PASS" and f[8] == "0"
    c["rows"] = c.get("rows", 0) + 1

print("tag       base_min   s3p_min | base/s3p  base_p10  s3p_p10 | PASS")
print("-" * 74)
tb = ts = 0.0
for t in TAGS:
    b, s = best.get((t, "v373-ntab")), best.get((t, "s3p"))
    if not (b and s):
        print("%-9s  (missing %s)" % (t, [v for v, c in (("base", b), ("s3p", s)) if not c]))
        continue
    tb += b["min"]; ts += s["min"]
    print("%-9s  %8.2f  %8.2f | %8.3f  %8.2f  %8.2f | %s/%s" %
          (t, b["min"], s["min"], b["min"] / s["min"], b["p10"], s["p10"],
           "P" if b["ok"] else "F", "P" if s["ok"] else "F"))
print("-" * 74)
print("%-9s  %8.2f  %8.2f | %8.3f" % ("SUM", tb, ts, tb / ts if ts else 0))
np = sum(1 for t in TAGS for v in VARIANTS if (best.get((t, v)) or {}).get("ok"))
print("PASS cells: %d / %d   rows: %d / 52" % (np, len(TAGS) * 2, sum(c["rows"] for c in best.values())))
for v in VARIANTS:
    bad = [t for t in TAGS if not (best.get((t, v)) or {}).get("ok", False)]
    print("  %-10s fail/missing: %s" % (v, " ".join(bad) if bad else "none"))
