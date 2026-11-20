import io
s = io.open("ops/radius/LEDGER.md", encoding="utf-8").read()
L = s.splitlines()
hits = [n for n, l in enumerate(L) if ("by" in l and ("\u95e8\u63a7" in l or "by=1" in l or "by>1" in l)) or "v141" in l or "v142" in l]
print("hits:", len(hits))
for n in hits[:40]:
    print("%4d %s" % (n+1, L[n][:150]))
