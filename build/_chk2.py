import io, os
for P in [r"build\POSTMORTEM_1204.md", r"build\c3shape_REPORT.md"]:
    if not os.path.exists(P):
        print("MISSING", P); continue
    b = io.open(P, "rb").read()
    t = b.decode("utf-8")
    secs = [l for l in t.split("\n") if l.startswith("## ")]
    print("%-34s %8d B  %5d lines  CRLF=%d BOM=%s FFFD=%d CTRL=%d  secs=%d"
          % (P, len(b), t.count("\n"), t.count("\r\n"), t.startswith("\ufeff"),
             t.count("\ufffd"), len([c for c in t if ord(c) < 32 and c not in "\n\t"]), len(secs)))
    for s in secs[:16]:
        print("      ", s)
    print()
