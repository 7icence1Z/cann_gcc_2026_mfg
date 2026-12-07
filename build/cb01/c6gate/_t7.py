import io, sys
sys.stdout.reconfigure(encoding="utf-8")
L = io.open(r"build/cb01/c6gate/COV_REPORT.txt", encoding="utf-8").read().split("\n")
for i, l in enumerate(L):
    if any(t in l for t in ("c6-256", "c6-257", "c1 ", "c3 ", "c7 ")) and "----" not in l:
        print("%3d %s" % (i + 1, l))
