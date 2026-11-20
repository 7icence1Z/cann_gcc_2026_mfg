import io
L = io.open("ops/radius/LEDGER.md", encoding="utf-8").read().splitlines()
print("lines:", len(L))
for l in L[-14:]: print(l[:150])
