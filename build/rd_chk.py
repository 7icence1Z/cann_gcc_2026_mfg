import io
L = io.open("ops/radius/LEDGER.md", encoding="utf-8").read().splitlines()
print("LEDGER 行数:", len(L))
for i, l in enumerate(L[:120], 1):
    if l.startswith("##") or l.startswith("###"):
        print("%4d| %s" % (i, l))
