import io, re, sys, os
sys.path.insert(0, os.path.join(os.path.abspath("."), "build", "v2202_suite"))
import run_suite as RS
for nm in ("SHIMBASE", "SHIMTXT", "DECL", "DUMP"):
    s = getattr(RS, nm, "")
    print("%-10s %d B / %d lines" % (nm, len(s), s.count("\n")))
txt = RS.SHIMBASE + "\n" + RS.SHIMTXT
L = txt.split("\n")
pat = re.compile(r"g_v2202_(get|set)\b|\bget\b.*atomic|atomic.*\bget\b")
print("\n=== 计数点 ===")
for i, s in enumerate(L, 1):
    if "g_v2202_get" in s or "g_v2202_set" in s:
        print("%4d | %s" % (i, s.rstrip()[:170]))
