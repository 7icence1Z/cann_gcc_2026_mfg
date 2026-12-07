import io, sys, re
sys.stdout.reconfigure(encoding="utf-8")
L = io.open(r"build/cb01/c6gate/COV_REPORT.txt", encoding="utf-8").read().split("\n")
on = False
for l in L:
    if "\u2461" in l:
        on = True
    if on:
        print(l)
        if l.strip() == "" and on and "==" not in l and len(l.strip()) == 0 and "c7" in "".join(L[:1]):
            pass
