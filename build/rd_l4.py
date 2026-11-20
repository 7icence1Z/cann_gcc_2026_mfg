import io
L = io.open("ops/radius/LEDGER.md", encoding="utf-8").read().splitlines()
for i in range(558, 600):
    print("%4d| %s" % (i+1, L[i]))
