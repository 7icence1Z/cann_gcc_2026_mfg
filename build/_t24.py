import io, hashlib, os, glob
for p in ["build\\c4ovh_REPORT.md", "build\\qvs_REPORT.md", "build\\qvs2_REPORT.md",
          "build\\perhit_REPORT.md", "build\\c4roof_REPORT.md", "build\\redund_REPORT.md"]:
    if os.path.exists(p):
        raw = io.open(p, "rb").read(); t = raw.decode("utf-8", "replace")
        print("%-34s %6d B %5d lines md5 %s" % (p, len(raw), t.count("\n")+1, hashlib.md5(raw).hexdigest()[:16]))
    else:
        print("%-34s MISSING" % p)
print()
print("=== build/*REPORT*.md 里名字带 qt/qvs/perhit/ovh 的 ===")
for p in sorted(glob.glob("build\\**\\*REPORT*.md", recursive=True)):
    b = os.path.basename(p).lower()
    if any(k in b for k in ("qt", "qvs", "perhit", "ovh", "redund", "plan")):
        print("  %-52s %7d B" % (p, os.path.getsize(p)))
